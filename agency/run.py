#!/usr/bin/env python3
"""Run a client brief through the agency (Claude Managed Agents).

Control plane: the agents and the environment live as files in agents/ and environments/ and
are synced with `ant apply`, which records their IDs in claude-lock.json. This script is the
data plane: one session per brief.

    python run.py briefs/example-launch.md                 # new session
    python run.py --resume sesn_...                        # re-attach after a crash or timeout
    python run.py --resume sesn_... --raise-budget-usd 25  # continue a session paused at its budget

The brief goes in as a user.message and the rubric as a user.define_outcome, so a separate
grader checks the deliverables and sends them back for revision until they pass, or until
--max-iterations runs out.

Exit codes: 0 done and the rubric passed, 1 the session failed, 2 finished but the rubric did
not pass, 3 paused at the budget, 4 this script's time limit (the session keeps running),
5 configuration error.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterable

import anthropic

HERE = Path(__file__).resolve().parent
LEAD_FILE = "agents/agency-lead.md"
ENV_FILE = "environments/agency-cloud.yaml"
FILES_BETA = "managed-agents-2026-04-01"  # files.list(scope_id=...) needs it; client.beta.files doesn't add it

EXIT_OK, EXIT_FAILED, EXIT_RUBRIC, EXIT_BUDGET, EXIT_TIMEOUT, EXIT_CONFIG = range(6)

OUTCOME_DESCRIPTION = (
    "Deliver everything the client brief above asks for, as files in /mnt/session/outputs/ "
    "with a README.md index, meeting every criterion in the rubric."
)
TOOL_USE_TYPES = ("agent.tool_use", "agent.mcp_tool_use", "agent.custom_tool_use")


class ConfigError(Exception):
    pass


# --------------------------------------------------------------------------- configuration


def load_ids(lock_path: Path) -> tuple[str, str]:
    """Agent and environment IDs: from the environment variables, else from claude-lock.json."""
    agent_id = os.environ.get("AGENCY_AGENT_ID")
    env_id = os.environ.get("AGENCY_ENVIRONMENT_ID")
    if agent_id and env_id:
        return agent_id, env_id
    if not lock_path.exists():
        raise ConfigError(
            f"{lock_path} not found. Run `make apply` (ant apply) first, "
            "or set AGENCY_AGENT_ID and AGENCY_ENVIRONMENT_ID."
        )
    resources = json.loads(lock_path.read_text()).get("resources", {})

    def find(suffix: str) -> str | None:
        for key, value in resources.items():
            norm = key[2:] if key.startswith("./") else key
            if norm == suffix or norm.endswith("/" + suffix):
                return value.get("id")
        return None

    agent_id = agent_id or find(LEAD_FILE)
    env_id = env_id or find(ENV_FILE)
    if not agent_id or not env_id:
        raise ConfigError(f"{lock_path} has no entry for {LEAD_FILE} and {ENV_FILE}. Re-run `make apply`.")
    return agent_id, env_id


def network_warning(env_path: Path) -> str | None:
    """Warn when the web tools would reach nothing, or remind that they and the shell reach everything."""
    try:
        import yaml
    except ImportError:  # the check is advisory
        return None
    if not env_path.exists():
        return None
    net = (yaml.safe_load(env_path.read_text()) or {}).get("config", {}).get("networking", {})
    if net.get("type") == "limited" and not net.get("allowed_hosts"):
        return (
            f"WARNING: {env_path.name} uses `limited` networking with no allowed_hosts, so web search "
            "and fetch return nothing and research will be empty. See the comment in that file."
        )
    if net.get("type") == "unrestricted":
        return (
            f"NOTE: {env_path.name} uses `unrestricted` networking: the agents can reach any site. "
            "Keep secrets and confidential client files out of the brief."
        )
    return None


def usd_to_cents(usd: float) -> str:
    cents = int(round(usd * 100))
    if cents <= 0:
        raise ConfigError("the budget must be more than $0.00")
    return str(cents)


def dollars(cents: Any) -> str:
    try:
        return f"${int(cents) / 100:,.2f}"
    except (TypeError, ValueError):
        return "unknown"


def safe_name(filename: str | None, fallback: str) -> str:
    """A file name the agent chose, made safe to write inside the output folder."""
    name = os.path.basename((filename or "").replace("\\", "/"))
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).lstrip(".")
    return name or fallback


def text_of(blocks: Any) -> str:
    if isinstance(blocks, str):
        return blocks
    parts = []
    for block in blocks or []:
        if getattr(block, "type", None) == "text":
            parts.append(getattr(block, "text", ""))
    return "".join(parts)


def preview(text: str, limit: int = 160) -> str:
    one_line = " ".join(text.split())
    return one_line if len(one_line) <= limit else one_line[: limit - 1] + "…"


# --------------------------------------------------------------------------- session


def create_session(client, agent_id: str, env_id: str, title: str, budget_cents: str, async_tools: bool):
    """Create the session; fall back to no async tools only if the API says they are unsupported."""
    kwargs = dict(
        agent=agent_id,
        environment_id=env_id,
        title=title,
        budget={"type": "limit", "max_list_cost": {"amount": budget_cents, "currency": "USD"}},
    )
    if async_tools:
        try:
            return client.beta.sessions.create(**kwargs, async_tools={"type": "enabled"})
        except anthropic.BadRequestError as error:
            if "async_tools_unsupported" not in str(getattr(error, "body", "")) + str(error):
                raise
            print("NOTE: async tools are not available for this configuration; continuing without them.")
    return client.beta.sessions.create(**kwargs)


class Runner:
    """Follows one session to the end of its turn: answers approvals, dedupes, reconnects."""

    def __init__(
        self,
        client,
        session_id: str,
        approve: str = "deny",
        max_seconds: float = 90 * 60,
        out: Callable[[str], None] = print,
        prompt: Callable[[str], str] = input,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if approve not in ("ask", "deny"):
            raise ValueError("approve must be 'ask' or 'deny'")
        self.client = client
        self.session_id = session_id
        self.approve = approve
        self.max_seconds = max_seconds
        self._out, self._prompt, self._clock, self._sleep = out, prompt, clock, sleep
        self.seen: set[str] = set()       # event IDs already handled
        self.closed: set[str] = set()     # tool calls that already have a result
        self.answered: set[str] = set()   # tool calls already confirmed or denied
        self.open_runs: dict[str, str] = {}
        self.phase_names: dict[str, str] = {}
        self.outcome_result: str | None = None
        self.stop: str | None = None      # end_turn, budget_reached, retries_exhausted, terminated, timeout, ...
        self._print_lock = threading.Lock()
        self._approval_lock = threading.Lock()
        self._approvals: list[threading.Thread] = []

    # -- output and sending

    def log(self, line: str) -> None:
        with self._print_lock:
            self._out(line)

    def send(self, *events: dict) -> None:
        try:
            self.client.with_options(max_retries=10).beta.sessions.events.send(self.session_id, events=list(events))
        except anthropic.BadRequestError as error:
            # e.g. the call was closed by the server, or its thread ended, before we answered
            self.log(f"   ! answer refused by the API: {getattr(error, 'message', error)}")

    def kickoff(self, brief: str, rubric: str, max_iterations: int) -> None:
        self.send(
            {"type": "user.message", "content": [{"type": "text", "text": brief}]},
            {
                "type": "user.define_outcome",
                "description": OUTCOME_DESCRIPTION,
                "rubric": {"type": "text", "content": rubric},
                "max_iterations": max_iterations,
            },
        )

    # -- approvals

    def _decide(self, call) -> None:
        name = getattr(call, "name", "tool")
        try:
            with self._approval_lock:  # one question at a time
                who = getattr(call, "session_thread_id", None) or "lead"
                question = (
                    f"\n?? Approve {name} from {who}?\n   input: {preview(json.dumps(getattr(call, 'input', {}), default=str), 400)}\n"
                    "   [y/N] "
                )
                allow = self._prompt(question).strip().lower() in ("y", "yes")
        except Exception:
            allow = False
        event = {"type": "user.tool_confirmation", "tool_use_id": call.id, "result": "allow" if allow else "deny"}
        if not allow:
            event["deny_message"] = "The operator denied this call. Find another way, or report what you need."
        self.send(event)
        self.log(f"   {'allowed' if allow else 'denied'}: {name}")

    def _on_tool_use(self, event) -> None:
        if event.id in self.closed or event.id in self.answered:
            return
        permission = getattr(event, "evaluated_permission", None)
        if permission == "ask":
            self.answered.add(event.id)
            if self.approve == "ask":
                worker = threading.Thread(target=self._decide, args=(event,), daemon=True)
                self._approvals.append(worker)
                worker.start()
            else:
                self.send({
                    "type": "user.tool_confirmation",
                    "tool_use_id": event.id,
                    "result": "deny",
                    "deny_message": "Unattended run: calls that need approval are denied. Find another way, "
                                    "or report what you need.",
                })
                self.log(f"   denied (unattended): {getattr(event, 'name', 'tool')}")
        elif permission == "allow" and event.type == "agent.custom_tool_use":
            # This client serves no custom tools; answer so the call can't wait forever.
            self.answered.add(event.id)
            self.send({
                "type": "user.custom_tool_result",
                "custom_tool_use_id": event.id,
                "content": [{"type": "text", "text": f"No handler for custom tool {getattr(event, 'name', '')}."}],
                "is_error": True,
            })

    def wait_for_approvals(self, timeout: float | None = None) -> None:
        for worker in self._approvals:
            worker.join(timeout)

    # -- events

    def note_result(self, event) -> None:
        kind = event.type
        if kind == "user.tool_confirmation":
            self.answered.add(event.tool_use_id)
        elif kind == "user.custom_tool_result":
            self.closed.add(event.custom_tool_use_id)
        elif kind in ("agent.tool_result", "user.tool_result"):
            self.closed.add(event.tool_use_id)
        elif kind == "agent.mcp_tool_result":
            self.closed.add(event.mcp_tool_use_id)

    def handle(self, event) -> bool:
        """Process one event. Returns True when the turn is over."""
        if event.id in self.seen:
            return False
        self.seen.add(event.id)
        self.note_result(event)
        kind = event.type

        if kind in TOOL_USE_TYPES:
            self._on_tool_use(event)
        elif kind == "agent.message":
            text = text_of(event.content)
            if text.strip():
                self.log(text)
        elif kind == "session.thread_created":
            self.log(f"   + {getattr(event, 'agent_name', 'agent')} started")
        elif kind == "agent.thread_message_sent":
            self.log(f"   → {event.to_agent_name}: {preview(text_of(event.content))}")
        elif kind == "agent.thread_message_received":
            self.log(f"   ← {event.from_agent_name}: {preview(text_of(event.content))}")
        elif kind == "workflow_run.created":
            self.open_runs[event.workflow_run_id] = event.name
            for phase in getattr(event, "phases", None) or []:
                self.phase_names[phase.id] = phase.name
            self.log(f"   ▶ workflow run '{event.name}' ({len(self.phase_names)} phases known)")
        elif kind == "workflow_run.phase_started":
            phase = event.workflow_run_phase_id
            self.log(f"     phase: {self.phase_names.get(phase, phase)}")
        elif kind == "workflow_run.error":
            self.log(f"   ! workflow error: {event.error.message}")
        elif kind == "workflow_run.status_ended":
            name = self.open_runs.pop(event.workflow_run_id, event.workflow_run_id)
            result = event.result
            detail = f": {result.error.message}" if getattr(result, "type", None) == "error" else ""
            self.log(f"   ■ workflow run '{name}' ended: {result.type}{detail}")
        elif kind == "span.outcome_evaluation_end":
            self.outcome_result = event.result
            self.log(f"\n== grader, iteration {event.iteration + 1}: {event.result}\n{event.explanation}\n")
        elif kind == "session.error":
            self.log(f"   ! session error: {event.error.message}")  # the session may retry; keep reading
        elif kind == "session.status_idle":
            details = getattr(event, "stop_details", None)
            if details is not None and getattr(details, "type", None) == "refusal":
                self.log("   ! the model declined part of this task (refusal)")
            reason = event.stop_reason.type
            if reason == "requires_action":
                return False  # waiting on an approval: keep reading
            if reason == "end_turn" and self.open_runs:
                self.log(f"   … waiting for {len(self.open_runs)} workflow run(s) to finish")
                return False
            self.stop = reason
            return True
        elif kind == "session.status_terminated":
            self.stop = "terminated"
            return True
        return False

    def follow(self) -> str:
        """Read the session until its turn is over. Reconnects on drops; never handles an event twice."""
        deadline = self._clock() + self.max_seconds
        while True:
            if self._clock() > deadline:
                self.stop = "timeout"
                return self.stop
            try:
                with self.client.beta.sessions.events.stream(self.session_id) as stream:
                    # A stream only carries new events, so read what we missed from the history.
                    history = [e for e in self.client.beta.sessions.events.list(self.session_id)
                               if getattr(e, "processed_at", None)]
                    for event in history:
                        self.note_result(event)
                    for event in itertools.chain(history, stream):
                        if self.handle(event):
                            return self.stop
                        if self._clock() > deadline:
                            self.stop = "timeout"
                            return self.stop
            except anthropic.APIError as error:
                if getattr(error, "status_code", None) in (400, 401, 403, 404):
                    raise
                self.log(f"   (stream interrupted: {type(error).__name__}; reconnecting)")
            self._sleep(1)  # the stream failed or ended early: reconnect

    def skip_stale_idles(self, keep_last: bool) -> None:
        """On --resume: idles from before now must not end the turn (keep the newest if the session is idle)."""
        idles = list(self.client.beta.sessions.events.list(self.session_id, types=["session.status_idle"]))
        idles.sort(key=lambda e: str(getattr(e, "processed_at", "") or ""))
        for event in idles[:-1] if keep_last and idles else idles:
            self.seen.add(event.id)


def download_outputs(client, session_id: str, out_dir: Path, sleep=time.sleep, tries: int = 3) -> list[Path]:
    files = []
    for attempt in range(tries):
        files = [f for f in client.beta.files.list(scope_id=session_id, betas=[FILES_BETA])
                 if getattr(f, "downloadable", False)]  # the list also holds files you mounted
        if files or attempt == tries - 1:
            break
        sleep(2)  # outputs are indexed a moment after the session goes idle
    out_dir.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in files:
        path = out_dir / safe_name(getattr(f, "filename", None), f.id)
        if path.exists() or path in saved:
            path = out_dir / f"{f.id}-{path.name}"
        client.beta.files.download(f.id).write_to_file(path)
        saved.append(path)
    return saved


# --------------------------------------------------------------------------- CLI


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("brief", nargs="?", help="brief file (Markdown), or - for stdin")
    p.add_argument("--rubric", default=str(HERE / "rubrics/default.md"))
    p.add_argument("--budget-usd", type=float, default=10.0, help="hard spend cap for the session (default 10)")
    p.add_argument("--max-iterations", type=int, default=3, help="grader rounds, 1-20 (default 3)")
    p.add_argument("--max-minutes", type=float, default=90, help="stop following after this long (default 90)")
    p.add_argument("--approve", choices=("ask", "deny"), help="calls that need approval: ask on the terminal, or deny")
    p.add_argument("--out", default=str(HERE / "out"), help="where to save the deliverables")
    p.add_argument("--lock", default=str(HERE / "claude-lock.json"))
    p.add_argument("--title", help="session title (default: the brief's first heading)")
    p.add_argument("--resume", metavar="SESSION_ID", help="re-attach to an existing session")
    p.add_argument("--raise-budget-usd", type=float, help="with --resume: set a new budget cap, then continue")
    p.add_argument("--no-async-tools", action="store_true", help="create the session without async tools")
    args = p.parse_args(list(argv) if argv is not None else None)
    if not args.resume and not args.brief:
        p.error("give a brief file, or --resume SESSION_ID")
    if args.raise_budget_usd is not None and not args.resume:
        p.error("--raise-budget-usd only works with --resume")
    if not 1 <= args.max_iterations <= 20:
        p.error("--max-iterations must be between 1 and 20")
    return args


def read_brief(arg: str) -> str:
    text = sys.stdin.read() if arg == "-" else Path(arg).read_text()
    if not text.strip():
        raise ConfigError("the brief is empty")
    return text


def title_for(brief: str) -> str:
    for line in brief.splitlines():
        if line.strip():
            return preview(line.lstrip("# ").strip(), 120)
    return "Agency brief"


def console_url(session_id: str) -> str:
    workspace = os.environ.get("AGENCY_CONSOLE_WORKSPACE", "default")
    return f"https://platform.claude.com/workspaces/{workspace}/agents/sessions/{session_id}"


def exit_code(stop: str | None, outcome: str | None) -> int:
    if stop == "end_turn":
        return EXIT_OK if outcome in (None, "satisfied") else EXIT_RUBRIC
    return {"budget_reached": EXIT_BUDGET, "timeout": EXIT_TIMEOUT}.get(stop or "", EXIT_FAILED)


def main(argv: Iterable[str] | None = None, client=None) -> int:
    args = parse_args(argv)
    try:
        approve = args.approve or ("ask" if sys.stdin.isatty() and args.brief != "-" else "deny")
        if approve == "ask" and args.brief == "-":
            raise ConfigError("--approve ask needs the terminal, but the brief came on stdin")
        warning = network_warning(HERE / ENV_FILE)
        if warning:
            print(warning)
        client = client or anthropic.Anthropic()

        if args.resume:
            session_id = args.resume
            if args.raise_budget_usd is not None:
                client.beta.sessions.update(session_id, budget={
                    "type": "limit",
                    "max_list_cost": {"amount": usd_to_cents(args.raise_budget_usd), "currency": "USD"},
                })
                print(f"Budget raised to ${args.raise_budget_usd:,.2f}")
            status = client.beta.sessions.retrieve(session_id).status
            runner = Runner(client, session_id, approve=approve, max_seconds=args.max_minutes * 60)
            runner.skip_stale_idles(keep_last=(status == "idle" and args.raise_budget_usd is None))
        else:
            brief = read_brief(args.brief)
            rubric = Path(args.rubric).read_text()
            agent_id, env_id = load_ids(Path(args.lock))
            session = create_session(client, agent_id, env_id, args.title or title_for(brief),
                                     usd_to_cents(args.budget_usd), async_tools=not args.no_async_tools)
            session_id = session.id
            runner = Runner(client, session_id, approve=approve, max_seconds=args.max_minutes * 60)
            runner.kickoff(brief, rubric, args.max_iterations)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return EXIT_CONFIG

    print(f"Session {session_id}\nWatch it live: {console_url(session_id)}\n")
    stop = runner.follow()

    saved = download_outputs(client, session_id, Path(args.out) / session_id)
    usage = getattr(client.beta.sessions.retrieve(session_id), "usage", None)
    cost = dollars(getattr(getattr(usage, "list_cost", None), "amount", None))

    print("\n" + "-" * 60)
    print(f"Stopped: {stop}   grader: {runner.outcome_result or 'no verdict'}   list cost: {cost}")
    for path in saved:
        print(f"  saved {path}")
    if not saved:
        print("  no output files")
    if stop == "budget_reached":
        print(f"Paused at the budget. To continue: python run.py --resume {session_id} --raise-budget-usd <amount>")
    elif stop == "timeout":
        print(f"Still running on the server. Re-attach with: python run.py --resume {session_id}")
    return exit_code(stop, runner.outcome_result)


if __name__ == "__main__":
    sys.exit(main())
