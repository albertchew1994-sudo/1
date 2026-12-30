"""The client logic: when a turn is over, approvals, dedupe across reconnects, budgets, outputs."""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

import anthropic
import pytest

import run
from fakes import FakeClient, connection_error, ev, idle, status_error, text


def make_runner(client, **kw):
    lines: list[str] = []
    kw.setdefault("sleep", lambda s: None)
    runner = run.Runner(client, "sesn_test", out=lines.append, **kw)
    return runner, lines


def confirmations(client):
    return [e for e in client.events.sent if e["type"] == "user.tool_confirmation"]


# --------------------------------------------------------------------------- when the turn is over


def test_end_turn_with_an_open_workflow_run_is_not_the_end():
    run_created = ev("workflow_run.created", workflow_run_id="wrun_1", name="Competitor sweep",
                     phases=[NS(id="ph_1", name="Profile competitors")])
    events = [
        ev("session.thread_created", agent_name="Market researcher"),
        ev("agent.thread_message_sent", to_agent_name="Market researcher", content=text("Profile Brand X")),
        run_created,
        ev("workflow_run.phase_started", workflow_run_id="wrun_1", workflow_run_phase_id="ph_1"),
        idle("end_turn"),  # the lead ended its turn, but the run is still open
        ev("workflow_run.status_ended", workflow_run_id="wrun_1", result=NS(type="completed")),
        ev("span.outcome_evaluation_end", result="satisfied", explanation="All criteria met.", iteration=0),
        idle("end_turn"),
    ]
    client = FakeClient([([], events, None)])
    runner, lines = make_runner(client)

    assert runner.follow() == "end_turn"
    assert runner.outcome_result == "satisfied"
    assert runner.open_runs == {}
    assert any("waiting for 1 workflow run" in line for line in lines)
    assert any("phase: Profile competitors" in line for line in lines)
    assert run.exit_code(runner.stop, runner.outcome_result) == run.EXIT_OK


def test_requires_action_keeps_reading_and_each_call_is_denied_once_across_a_reconnect():
    ask = ev("agent.tool_use", name="bash", input={"command": "curl evil.example"}, evaluated_permission="ask")
    first = ([], [ask, idle("requires_action")], connection_error())
    # After the reconnect the history repeats the call and shows our own confirmation.
    echo = ev("user.tool_confirmation", tool_use_id=ask.id, result="deny")
    second = ([ask, echo], [idle("end_turn")], None)
    client = FakeClient([first, second])
    runner, lines = make_runner(client, approve="deny")

    assert runner.follow() == "end_turn"
    sent = confirmations(client)
    assert len(sent) == 1
    assert sent[0]["tool_use_id"] == ask.id and sent[0]["result"] == "deny" and sent[0]["deny_message"]
    assert client.events.stream_calls == 2
    assert any("reconnecting" in line for line in lines)


def test_events_seen_before_a_reconnect_are_not_printed_twice():
    msg = ev("agent.message", content=text("Here is the plan."))
    client = FakeClient([([], [msg], connection_error()), ([msg], [idle("end_turn")], None)])
    runner, lines = make_runner(client)
    runner.follow()
    assert lines.count("Here is the plan.") == 1


def test_a_call_that_already_has_a_result_is_not_answered():
    ask = ev("agent.tool_use", name="write", input={}, evaluated_permission="ask")
    done = ev("agent.tool_result", tool_use_id=ask.id)
    client = FakeClient([([ask, done], [idle("end_turn")], None)])
    runner, _ = make_runner(client)
    runner.follow()
    assert confirmations(client) == []


@pytest.mark.parametrize("reply, expected", [("y", "allow"), ("", "deny"), ("no", "deny")])
def test_ask_mode_puts_the_question_to_a_person(reply, expected):
    ask = ev("agent.tool_use", name="bash", input={"command": "pip install pandas"}, evaluated_permission="ask",
             session_thread_id="sthr_analyst")
    questions = []
    client = FakeClient([([], [ask, idle("end_turn")], None)])
    runner, _ = make_runner(client, approve="ask", prompt=lambda q: questions.append(q) or reply)
    runner.follow()
    runner.wait_for_approvals(timeout=5)
    assert "pip install pandas" in questions[0] and "sthr_analyst" in questions[0]
    assert [c["result"] for c in confirmations(client)] == [expected]


def test_an_allowed_custom_tool_call_gets_an_error_result_instead_of_hanging():
    call = ev("agent.custom_tool_use", name="crm_lookup", input={}, evaluated_permission="allow")
    client = FakeClient([([], [call, idle("end_turn")], None)])
    runner, _ = make_runner(client)
    runner.follow()
    results = [e for e in client.events.sent if e["type"] == "user.custom_tool_result"]
    assert len(results) == 1 and results[0]["is_error"] and results[0]["custom_tool_use_id"] == call.id


@pytest.mark.parametrize("reason, code", [
    ("budget_reached", run.EXIT_BUDGET),
    ("retries_exhausted", run.EXIT_FAILED),
    ("some_future_reason", run.EXIT_FAILED),
])
def test_other_idles_end_the_turn_with_the_right_exit_code(reason, code):
    client = FakeClient([([], [idle(reason)], None)])
    runner, _ = make_runner(client)
    assert runner.follow() == reason
    assert run.exit_code(runner.stop, runner.outcome_result) == code


def test_terminated_session_ends_the_turn():
    client = FakeClient([([], [ev("session.status_terminated")], None)])
    runner, _ = make_runner(client)
    assert runner.follow() == "terminated"


@pytest.mark.parametrize("verdict", ["max_iterations_reached", "failed", "interrupted"])
def test_a_deliverable_that_did_not_pass_the_rubric_exits_2(verdict):
    events = [ev("span.outcome_evaluation_end", result=verdict, explanation="Missing KPIs.", iteration=2),
              idle("end_turn")]
    client = FakeClient([([], events, None)])
    runner, _ = make_runner(client)
    runner.follow()
    assert run.exit_code(runner.stop, runner.outcome_result) == run.EXIT_RUBRIC


def test_auth_and_not_found_errors_are_raised_not_retried():
    client = FakeClient([([], [], status_error(anthropic.NotFoundError, 404))])
    runner, _ = make_runner(client)
    with pytest.raises(anthropic.NotFoundError):
        runner.follow()


def test_server_errors_are_retried():
    client = FakeClient([([], [], status_error(anthropic.InternalServerError, 500)),
                         ([], [idle("end_turn")], None)])
    runner, _ = make_runner(client)
    assert runner.follow() == "end_turn"


def test_the_time_limit_stops_following_without_touching_the_session():
    ticks = iter(range(0, 10_000, 100))
    client = FakeClient([([], [ev("agent.message", content=text(str(i))) for i in range(50)], None)])
    runner, _ = make_runner(client, max_seconds=250, clock=lambda: next(ticks))
    assert runner.follow() == "timeout"
    assert client.events.sent == []
    assert run.exit_code("timeout", None) == run.EXIT_TIMEOUT


def test_a_refused_answer_is_logged_not_fatal():
    ask = ev("agent.tool_use", name="bash", input={}, evaluated_permission="ask")
    client = FakeClient([([], [ask, idle("end_turn")], None)])

    def refuse(session_id, events):
        raise status_error(anthropic.BadRequestError, 400)

    client.events.send = refuse
    runner, lines = make_runner(client)
    assert runner.follow() == "end_turn"
    assert any("answer refused" in line for line in lines)


# --------------------------------------------------------------------------- resume


def test_resume_of_an_idle_session_keeps_only_the_newest_idle():
    old = idle("budget_reached", processed_at="2026-12-29T00:00:01Z")
    new = idle("end_turn", processed_at="2026-12-29T00:00:09Z")
    client = FakeClient([([old, new], [], None)], idles=[new, old])
    runner, _ = make_runner(client)
    runner.skip_stale_idles(keep_last=True)
    assert runner.follow() == "end_turn"


def test_resume_after_raising_the_budget_waits_for_a_new_idle():
    old = idle("budget_reached")
    client = FakeClient([([old], [ev("agent.message", content=text("resumed")), idle("end_turn")], None)],
                        idles=[old])
    runner, lines = make_runner(client)
    runner.skip_stale_idles(keep_last=False)
    assert runner.follow() == "end_turn"
    assert "resumed" in lines


# --------------------------------------------------------------------------- session creation


def test_async_tools_fall_back_only_when_the_api_says_unsupported():
    client = FakeClient()
    body = {"type": "error", "error": {"type": "invalid_request_error",
                                       "details": {"error_code": "async_tools_unsupported"}}}
    client.create_errors = [status_error(anthropic.BadRequestError, 400, body)]
    run.create_session(client, "agent_1", "env_1", "t", "1000", async_tools=True)
    assert client.created[0]["async_tools"] == {"type": "enabled"}
    assert "async_tools" not in client.created[1]
    assert client.created[1]["budget"] == {"type": "limit", "max_list_cost": {"amount": "1000", "currency": "USD"}}


def test_other_create_errors_are_not_swallowed():
    client = FakeClient()
    client.create_errors = [status_error(anthropic.BadRequestError, 400, {"error": {"message": "bad agent"}})]
    with pytest.raises(anthropic.BadRequestError):
        run.create_session(client, "agent_1", "env_1", "t", "1000", async_tools=True)


# --------------------------------------------------------------------------- outputs and helpers


def test_outputs_are_downloaded_with_safe_unique_names(tmp_path):
    files = [
        NS(id="file_1", filename="../../etc/passwd", downloadable=True),
        NS(id="file_2", filename="plan.md", downloadable=True),
        NS(id="file_3", filename="plan.md", downloadable=True),
        NS(id="file_4", filename="brief-we-mounted.md", downloadable=False),
        NS(id="file_5", filename="", downloadable=True),
    ]
    client = FakeClient(files_pages=[[], files])  # first list is empty: outputs not indexed yet
    saved = run.download_outputs(client, "sesn_test", tmp_path / "out", sleep=lambda s: None)
    names = sorted(p.name for p in saved)
    assert names == ["file_3-plan.md", "file_5", "passwd", "plan.md"]
    for path in saved:
        assert path.resolve().parent == (tmp_path / "out").resolve()


@pytest.mark.parametrize("raw, expected", [
    ("../../x.md", "x.md"), ("..\\..\\x.md", "x.md"), (".hidden", "hidden"), ("a b?.csv", "a_b_.csv"),
    (None, "fallback"), ("...", "fallback"),
])
def test_safe_name(raw, expected):
    assert run.safe_name(raw, "fallback") == expected


def test_usd_to_cents():
    assert run.usd_to_cents(10) == "1000"
    assert run.usd_to_cents(0.5) == "50"
    with pytest.raises(run.ConfigError):
        run.usd_to_cents(0)


def test_load_ids_from_the_lock_file_and_env_override(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENCY_AGENT_ID", raising=False)
    monkeypatch.delenv("AGENCY_ENVIRONMENT_ID", raising=False)
    lock = tmp_path / "claude-lock.json"
    with pytest.raises(run.ConfigError):
        run.load_ids(lock)
    lock.write_text(json.dumps({"resources": {
        "./agents/agency-lead.md": {"id": "agent_lead"},
        "./agents/creative.md": {"id": "agent_creative"},
        "./environments/agency-cloud.yaml": {"id": "env_1"},
    }}))
    assert run.load_ids(lock) == ("agent_lead", "env_1")
    monkeypatch.setenv("AGENCY_AGENT_ID", "agent_x")
    monkeypatch.setenv("AGENCY_ENVIRONMENT_ID", "env_x")
    assert run.load_ids(lock) == ("agent_x", "env_x")


def test_network_warning(tmp_path):
    env = tmp_path / "env.yaml"
    env.write_text("config: {type: cloud, networking: {type: limited, allowed_hosts: []}}")
    assert "research will be empty" in run.network_warning(env)
    env.write_text("config: {type: cloud, networking: {type: limited, allowed_hosts: [example.com]}}")
    assert run.network_warning(env) is None
    env.write_text("config: {type: cloud, networking: {type: unrestricted}}")
    assert "confidential" in run.network_warning(env)


# --------------------------------------------------------------------------- the CLI end to end


def test_main_runs_a_brief_end_to_end(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGENCY_AGENT_ID", "agent_lead")
    monkeypatch.setenv("AGENCY_ENVIRONMENT_ID", "env_1")
    brief = tmp_path / "brief.md"
    brief.write_text("# Launch Lumen serum\nGoal: 1,500 orders.")
    events = [ev("agent.message", content=text("Delivered.")),
              ev("span.outcome_evaluation_end", result="satisfied", explanation="ok", iteration=0),
              idle("end_turn")]
    client = FakeClient([([], events, None)],
                        files_pages=[[NS(id="file_1", filename="README.md", downloadable=True)]])

    code = run.main([str(brief), "--out", str(tmp_path / "out"), "--budget-usd", "7.5",
                     "--max-iterations", "4", "--approve", "deny"], client=client)

    assert code == run.EXIT_OK
    created = client.created[0]
    assert created["agent"] == "agent_lead" and created["environment_id"] == "env_1"
    assert created["title"] == "Launch Lumen serum"
    assert created["budget"]["max_list_cost"] == {"amount": "750", "currency": "USD"}
    assert created["async_tools"] == {"type": "enabled"}
    message, outcome = client.events.sent[:2]
    assert message["type"] == "user.message" and "1,500 orders" in message["content"][0]["text"]
    assert outcome["type"] == "user.define_outcome" and outcome["max_iterations"] == 4
    assert outcome["rubric"]["type"] == "text" and "README.md" in outcome["rubric"]["content"]
    assert (tmp_path / "out" / "sesn_test" / "README.md").read_bytes() == b"contents of file_1"
    printed = capsys.readouterr().out
    assert "list cost: $12.34" in printed and "sesn_test" in printed


def test_main_resume_raises_the_budget_then_follows(tmp_path):
    old = idle("budget_reached")
    client = FakeClient([([old], [idle("end_turn")], None)], idles=[old], status="idle")
    code = run.main(["--resume", "sesn_test", "--raise-budget-usd", "25", "--out", str(tmp_path),
                     "--approve", "deny"], client=client)
    assert code == run.EXIT_OK
    assert client.updated == [{"budget": {"type": "limit", "max_list_cost": {"amount": "2500", "currency": "USD"}}}]


def test_main_reports_config_errors(tmp_path, monkeypatch):
    monkeypatch.delenv("AGENCY_AGENT_ID", raising=False)
    monkeypatch.delenv("AGENCY_ENVIRONMENT_ID", raising=False)
    brief = tmp_path / "brief.md"
    brief.write_text("# x")
    code = run.main([str(brief), "--lock", str(tmp_path / "missing.json"), "--approve", "deny"],
                    client=FakeClient())
    assert code == run.EXIT_CONFIG


@pytest.mark.parametrize("argv", [[], ["--raise-budget-usd", "5", "b.md"], ["b.md", "--max-iterations", "0"]])
def test_bad_arguments_are_rejected(argv):
    with pytest.raises(SystemExit):
        run.parse_args(argv)
