"""Command line: `agentco <command>`. Run `agentco --help` for the list."""

from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from agentco import __version__, approvals, config, morning, workspace
from agentco.llm import CredentialsError, estimate_cost
from agentco.runner import BudgetExceeded, Company


def _ws(args) -> workspace.Workspace:
    return workspace.Workspace(Path(args.home).expanduser().resolve())


def _company(args) -> Company:
    co = Company(_ws(args))
    if co.mock:
        print("[mock mode: free, placeholder text. Set \"mock\": false in settings.json to use Claude]")
    return co


def cmd_init(args) -> int:
    ws = workspace.init(Path(args.home), args.company, force=args.force)
    co = ws.company()
    print(f"Set up '{co.title}' ({co.agent_count} agents) in {ws.home}")
    print(f"  settings:   {ws.settings_path}   (mock mode is ON until you turn it off)")
    print(f"  knowledge:  {ws.knowledge_dir}   (fill these in: agents read them)")
    print(f"  workflows:  {ws.workflows_dir}   (one file per agent)")
    print(f"  inbox:      {ws.inbox}   (drop .txt or .eml files here)")
    print(f"  outbox:     {ws.outbox}   (approved actions land here)")
    print("Next: agentco inbox   then   agentco dashboard")
    return 0


def cmd_agents(args) -> int:
    co = _ws(args).company()
    print(f"{co.title}: {co.agent_count} agents")
    print(f"\nROUTER  {co.router.id}  {co.router.name}{'' if co.router_counts else '  (not counted)'}")
    for d in co.departments:
        print(f"\n{d.name.upper()} ({len(d.agents)})")
        for a in d.agents:
            flag = "" if a.on_board else "  [invented]"
            acts = f"  can draft: {', '.join(a.actions)}" if a.actions else ""
            print(f"  {a.id:<34} {a.name}{flag}{acts}")
    return 0


def _print_outcomes(outcomes) -> None:
    for o in outcomes:
        print(f"#{o.task_id} {o.status:<8} {o.agent_id or '-':<30} {o.summary[:200]}")


def cmd_task(args) -> int:
    co = _company(args)
    tid = co.submit(" ".join(args.text), source="owner", agent_id=args.agent)
    print(f"Queued task #{tid}")
    if not args.later:
        _print_outcomes([co.run_task(tid)])
        _print_outcomes(co.run_queue(limit=args.max))  # hand-offs
        _pending_hint(co)
    return 0


def cmd_run(args) -> int:
    co = _company(args)
    out = co.run_queue(limit=args.max)
    _print_outcomes(out) if out else print("Queue is empty.")
    _pending_hint(co)
    return 0


def cmd_inbox(args) -> int:
    co = _company(args)
    ids = co.ingest_inbox()
    print(f"Read {len(ids)} new inbox item(s).")
    _print_outcomes(co.run_queue(limit=args.max))
    _pending_hint(co)
    return 0


def _pending_hint(co: Company) -> None:
    n = len(co.store.approvals("pending"))
    if n:
        print(f"\n{n} action(s) need your yes:  agentco approvals")


def cmd_approvals(args) -> int:
    co = Company(_ws(args))
    rows = co.store.approvals(None if args.all else "pending")
    if not rows:
        print("Nothing waiting for you." if not args.all else "No approvals yet.")
        return 0
    for a in rows:
        print(f"\n#{a['id']} [{a['status']}] {a['agent_id']}: {approvals.describe(a)}")
        for k, v in a["payload"].items():
            print(f"    {k}: {str(v)[:1000]}")
    if not args.all:
        print("\nApprove: agentco approve ID    Reject: agentco reject ID")
    return 0


def cmd_approve(args) -> int:
    ws = _ws(args)
    co = Company(ws)
    for i in args.ids:
        print(approvals.approve(ws, co.store, i, note=args.note or ""))
    return 0


def cmd_reject(args) -> int:
    co = Company(_ws(args))
    for i in args.ids:
        print(approvals.reject(co.store, i, note=args.note or ""))
    return 0


def cmd_score(args) -> int:
    co = Company(_ws(args))
    s = co.store.scoreboard()
    cost = estimate_cost(co.settings["model"], s["input_tokens_today"], s["output_tokens_today"],
                         s["cache_write_tokens_today"], s["cache_read_tokens_today"])
    for k, v in s.items():
        print(f"{k:<22} {v:,}" if isinstance(v, (int, float)) else f"{k:<22} {v}")
    print(f"{'est_cost_today_usd':<22} {cost:,.2f}")
    return 0


def cmd_morning(args) -> int:
    co = Company(_ws(args))
    print(morning.report(co.ws, co.store, co.company.title, co.settings["model"]))
    return 0


def cmd_dashboard(args) -> int:
    from agentco.dashboard import serve
    ws = _ws(args)
    ws.company()  # fail early with a clear message if not set up
    serve(ws, port=args.port, worker=not args.no_worker, interval=args.every)
    return 0


def cmd_loop(args) -> int:
    co = _company(args)
    report_at = co.settings.get("morning_report_time", "07:00")
    last_report = None
    print(f"Running every {args.every}s. Morning page at {report_at}. Ctrl+C to stop.")
    try:
        while True:
            try:
                ids = co.ingest_inbox()
                out = co.run_queue(limit=args.max)
                if ids or out:
                    _print_outcomes(out)
                    _pending_hint(co)
            except BudgetExceeded as e:
                print(f"Paused: {e}")
            today = datetime.now().date()
            if datetime.now().strftime("%H:%M") >= report_at and last_report != today:
                morning.report(co.ws, co.store, co.company.title, co.settings["model"])
                print(f"Morning page written to outbox/morning-{today}.md")
                last_report = today
            time.sleep(args.every)
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def cmd_crm(args) -> int:
    co = Company(_ws(args))
    if args.crm_cmd == "add":
        row = co.store.upsert_contact(args.email, args.name, args.company_name, args.stage, args.value, args.notes)
        print(f"Saved {row['email']} ({row['stage']}, value {row['value']})")
    else:
        for r in co.store.contacts():
            print(f"{r['email']:<32} {r['name'] or '-':<20} {r['company'] or '-':<20} {r['stage']:<10} {r['value']:,.0f}")
    return 0


def cmd_payment(args) -> int:
    co = Company(_ws(args))
    pid = co.store.add_payment(args.customer, args.amount, args.currency.upper(), args.note or "")
    co.store.log("owner", "payment", f"{args.currency.upper()} {args.amount:,.2f} from {args.customer}")
    print(f"Recorded payment #{pid}")
    return 0


def cmd_doctor(args) -> int:
    ok = True
    print(f"agentco {__version__}, Python {sys.version.split()[0]}")
    if sys.version_info < (3, 10):
        print("  FAIL Python 3.10 or newer is needed.")
        ok = False
    try:
        import anthropic
        print(f"  ok   anthropic SDK {anthropic.__version__}")
    except ImportError:
        print("  FAIL anthropic SDK missing: pip install anthropic")
        ok = False
    ws = _ws(args)
    if ws.exists():
        s = ws.settings()
        print(f"  ok   company: {ws.company().title} in {ws.home}")
        print(f"  {'ok  ' if s.get('mock') else 'live'} mock mode: {s.get('mock')}")
        if not s.get("mock"):
            has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
            profile = (Path.home() / ".config" / "anthropic").exists()
            if has_key or profile:
                print("  ok   Claude credentials found (" + ("ANTHROPIC_API_KEY" if has_key else "ant auth profile") + ")")
            else:
                print("  FAIL no Claude credentials: run `ant auth login` or set ANTHROPIC_API_KEY")
                ok = False
    else:
        print(f"  --   no company in {ws.home} yet: agentco init --company 53")
    print("  ok   SMTP set up" if os.environ.get("AGENTCO_SMTP_HOST") else
          "  --   SMTP not set: approved emails are saved to outbox/ instead of sent")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="agentco", description="Run the 53- or 137-agent company on your laptop.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--home", default=str(workspace.default_home()),
                   help="company folder (default: $AGENTCO_HOME or ./agentco-data)")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="set up a company folder")
    s.add_argument("--company", default="53", help="53 or 137")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    sub.add_parser("agents", help="list every agent").set_defaults(fn=cmd_agents)

    s = sub.add_parser("task", help="give the company a task")
    s.add_argument("text", nargs="+")
    s.add_argument("--agent", help="skip the router and give it to this agent id")
    s.add_argument("--later", action="store_true", help="queue only, do not run now")
    s.add_argument("--max", type=int, default=5, help="max hand-off tasks to run after it")
    s.set_defaults(fn=cmd_task)

    s = sub.add_parser("run", help="run queued tasks")
    s.add_argument("--max", type=int, default=20)
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("inbox", help="read new files in inbox/ and run them")
    s.add_argument("--max", type=int, default=20)
    s.set_defaults(fn=cmd_inbox)

    s = sub.add_parser("approvals", help="show what needs your yes")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_approvals)

    for name, fn in (("approve", cmd_approve), ("reject", cmd_reject)):
        s = sub.add_parser(name, help=f"{name} one or more approvals by id")
        s.add_argument("ids", nargs="+", type=int)
        s.add_argument("--note")
        s.set_defaults(fn=fn)

    sub.add_parser("score", help="scoreboard and today's API cost").set_defaults(fn=cmd_score)
    sub.add_parser("morning", help="write the one-page morning report").set_defaults(fn=cmd_morning)

    s = sub.add_parser("dashboard", help="open the local web dashboard")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--every", type=int, default=20, help="seconds between worker passes")
    s.add_argument("--no-worker", action="store_true", help="do not run tasks in the background")
    s.set_defaults(fn=cmd_dashboard)

    s = sub.add_parser("loop", help="keep running: inbox, queue, morning page")
    s.add_argument("--every", type=int, default=300, help="seconds between passes")
    s.add_argument("--max", type=int, default=10)
    s.set_defaults(fn=cmd_loop)

    s = sub.add_parser("crm", help="add or list CRM contacts")
    csub = s.add_subparsers(dest="crm_cmd", required=True)
    a = csub.add_parser("add")
    a.add_argument("--email", required=True)
    a.add_argument("--name", default="")
    a.add_argument("--company-name", default="")
    a.add_argument("--stage", default="lead", choices=["lead", "qualified", "meeting", "proposal", "won", "lost", "customer"])
    a.add_argument("--value", type=float, default=0.0)
    a.add_argument("--notes", default="")
    csub.add_parser("list")
    s.set_defaults(fn=cmd_crm)

    s = sub.add_parser("payment", help="record cash received")
    s.add_argument("--customer", required=True)
    s.add_argument("--amount", type=float, required=True)
    s.add_argument("--currency", default="USD")
    s.add_argument("--note")
    s.set_defaults(fn=cmd_payment)

    sub.add_parser("doctor", help="check the setup").set_defaults(fn=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles: never crash on a character
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except (FileNotFoundError, FileExistsError, config.ConfigError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except CredentialsError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 3
    except BudgetExceeded as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 4
    except BrokenPipeError:  # output piped into head/more and closed early
        return 0
