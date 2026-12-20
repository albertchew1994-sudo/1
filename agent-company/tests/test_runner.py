from types import SimpleNamespace

import pytest

from agentco import approvals
from agentco.llm import AnthropicLLM, Block, Response, Usage
from agentco.runner import BudgetExceeded, Company


def test_inbox_to_approval_to_outbox(co53):
    ids = co53.ingest_inbox()
    assert len(ids) == 1
    assert list(co53.ws.processed.iterdir())  # sample moved out of the inbox
    out = co53.run_queue()
    assert out[0].status == "done" and out[0].agent_id
    pending = co53.store.approvals("pending")
    assert pending and list(co53.ws.outbox.iterdir()) == []
    msg = approvals.approve(co53.ws, co53.store, pending[0]["id"])
    assert "Approved" in msg
    assert len(list(co53.ws.outbox.iterdir())) == 1
    # approving twice does nothing
    assert "already" in approvals.approve(co53.ws, co53.store, pending[0]["id"])
    assert len(list(co53.ws.outbox.iterdir())) == 1


def test_reject_leaves_outbox_empty(co53):
    tid = co53.submit("Reply to jo@example.com about pricing", agent_id="cro.speed-responder")
    co53.run_task(tid)
    a = co53.store.approvals("pending")[0]
    approvals.reject(co53.store, a["id"])
    assert co53.store.approval(a["id"])["status"] == "rejected"
    assert list(co53.ws.outbox.iterdir()) == []


def test_137_company_runs(ws137):
    co = Company(ws137)
    tid = co.submit("Invoice acme@example.com for the March project")
    o = co.run_task(tid)
    assert o.status == "done"
    assert co.store.task(tid)["agent_id"] == o.agent_id


class ScriptedLLM:
    """Plays back fixed responses and records every request."""
    model = "test-model"

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def create(self, **kw):
        self.requests.append(kw)
        return self.responses.pop(0)


def tool_use(name, inp, i="t1"):
    return Response([Block(type="tool_use", id=i, name=name, input=inp)], "tool_use", Usage(10, 5), "test-model")


def text(t, stop="end_turn"):
    return Response([Block(type="text", text=t)], stop, Usage(10, 5), "test-model")


def test_bad_tool_input_is_returned_as_error_and_loop_continues(ws53):
    llm = ScriptedLLM([tool_use("send_email", {"to": "bad", "subject": "s", "body": "b"}), text("ok")])
    co = Company(ws53, llm=llm)
    o = co.run_task(co.submit("x", agent_id="cro.speed-responder"))
    assert o.status == "done"
    user_turns = [m for m in llm.requests[1]["messages"] if m["role"] == "user"]
    result = user_turns[1]["content"][0]
    assert result["type"] == "tool_result" and result["is_error"] is True


def test_refusal_fails_task_cleanly(ws53):
    co = Company(ws53, llm=ScriptedLLM([text("", stop="refusal")]))
    o = co.run_task(co.submit("x", agent_id="cro.speed-responder"))
    assert o.status == "failed" and "declined" in o.summary


def test_turn_limit_stops_runaway_agent(ws53):
    loops = [tool_use("crm_lookup", {"query": "a"}, f"t{i}") for i in range(20)]
    co = Company(ws53, llm=ScriptedLLM(loops))
    o = co.run_task(co.submit("x", agent_id="cro.sales-manager"))
    assert o.status == "failed" and "turns" in o.summary
    assert co.store.usage_today()["calls"] == co.settings["max_turns_per_task"]


def test_daily_budget_stops_and_requeues(ws53):
    co = Company(ws53, llm=ScriptedLLM([text("ok")] * 5))
    co.settings["daily_call_limit"] = 1
    co.run_task(co.submit("first", agent_id="cro.sales-manager"))
    tid = co.submit("second", agent_id="cro.sales-manager")
    with pytest.raises(BudgetExceeded):
        co.run_task(tid)
    assert co.store.task(tid)["status"] == "queued"


def test_router_rejects_unknown_agent_then_accepts(ws53):
    llm = ScriptedLLM([tool_use("assign", {"agent_id": "nope", "instructions": "x"}),
                       tool_use("assign", {"agent_id": "cfo.invoicer", "instructions": "bill them"}, "t2"),
                       text("done")])
    co = Company(ws53, llm=llm)
    o = co.run_task(co.submit("bill acme"))
    assert o.agent_id == "cfo.invoicer"


def test_router_skip(ws53):
    co = Company(ws53, llm=ScriptedLLM([text("skip: spam")]))
    o = co.run_task(co.submit("buy cheap watches"))
    assert o.status == "skipped"


def test_api_errors_fail_one_task_not_the_company(ws53):
    class Boom:
        model = "test-model"

        def create(self, **kw):
            raise ConnectionError("network down")

    co = Company(ws53, llm=Boom())
    o = co.run_task(co.submit("x", agent_id="cro.sales-manager"))
    assert o.status == "failed" and "network down" in o.summary


def test_anthropic_request_shape(ws53):
    calls = []

    def create(**kw):
        calls.append(kw)
        return Response([Block(type="text", text="ok")], "end_turn", Usage(1, 1), "claude-opus-5-5")

    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    llm = AnthropicLLM("claude-opus-5-5", 8000, client=fake)
    co = Company(ws53, llm=llm)
    co.run_task(co.submit("hello", agent_id="cro.speed-responder"))
    kw = calls[0]
    assert kw["model"] == "claude-opus-5-5"
    assert kw["thinking"] == {"type": "adaptive"}
    assert kw["output_config"] == {"effort": "low"}
    assert kw["betas"] == ["server-side-fallback-2026-07-01"]
    assert kw["fallbacks"] == "default"
    assert kw["tool_choice"] == {"type": "auto"}
    assert all(t["strict"] for t in kw["tools"])
    assert kw["cache_control"] == {"type": "ephemeral"}
    assert "budget_tokens" not in str(kw)


def test_cost_estimate_counts_cache_tokens():
    from agentco.llm import estimate_cost
    assert estimate_cost("claude-opus-5-5", 1_000_000, 0) == 4.0
    assert estimate_cost("claude-opus-5-5", 0, 1_000_000) == 20.0
    assert round(estimate_cost("claude-opus-5-5", 0, 0, 1_000_000, 1_000_000), 2) == 5.2


def test_task_runs_only_once(co53):
    tid = co53.submit("x", agent_id="cro.sales-manager")
    assert co53.run_task(tid).status == "done"
    assert co53.run_task(tid).status == "skipped"


def test_stuck_running_task_is_requeued(co53):
    tid = co53.submit("x", agent_id="cro.sales-manager")
    co53.store.claim_task(tid)
    co53.store.update_task(tid, started_at="2000-01-01T00:00:00+00:00")
    out = co53.run_queue()
    assert [o.task_id for o in out] == [tid] and out[0].status == "done"
