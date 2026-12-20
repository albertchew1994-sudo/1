from agentco.tools import ToolContext, run_tool, tools_for


def ctx_for(co, agent_id, depth=0):
    agent = co.company.get(agent_id)
    tid = co.store.add_task("test", agent_id=agent_id, depth=depth)
    return ToolContext(co.ws, co.store, co.company, co.settings, agent, co.store.task(tid))


def test_tools_are_strict_with_closed_schemas(co53):
    for agent in co53.company.agents() + [co53.company.router]:
        for t in tools_for(co53.company, agent):
            assert t["strict"] is True
            sch = t["input_schema"]
            assert sch["additionalProperties"] is False
            assert sorted(sch["required"]) == sorted(sch["properties"])


def test_outward_action_only_queues_approval(co53):
    ctx = ctx_for(co53, "cro.speed-responder")
    out, err = run_tool(ctx, "send_email", {"to": "a@b.com", "subject": "Hi", "body": "Hello"})
    assert not err and "approval" in out
    assert len(co53.store.approvals("pending")) == 1
    assert list(co53.ws.outbox.iterdir()) == []  # nothing left the building


def test_agent_cannot_use_actions_it_does_not_own(co53):
    ctx = ctx_for(co53, "cmo.writer")
    out, err = run_tool(ctx, "issue_refund", {"customer_email": "a@b.com", "amount": 5,
                                              "currency": "USD", "reason": "x"})
    assert err and "not available" in out
    assert co53.store.approvals("pending") == []


def test_money_cap_and_validation(co53):
    ctx = ctx_for(co53, "cfo.refund-desk")
    out, err = run_tool(ctx, "issue_refund", {"customer_email": "a@b.com", "amount": 999999,
                                              "currency": "USD", "reason": "x"})
    assert err and "limit" in out
    out, err = run_tool(ctx, "issue_refund", {"customer_email": "not-an-email", "amount": 5,
                                              "currency": "USD", "reason": "x"})
    assert err
    out, err = run_tool(ctx, "issue_refund", {"customer_email": "a@b.com", "amount": -5,
                                              "currency": "USD", "reason": "x"})
    assert err
    out, err = run_tool(ctx, "issue_refund", {"customer_email": "a@b.com", "amount": True,
                                              "currency": "USD", "reason": "x"})
    assert err


def test_crm_upsert_and_lookup(co53):
    ctx = ctx_for(co53, "cro.sales-manager")
    out, err = run_tool(ctx, "crm_upsert", {"email": "Jo@Acme.com", "name": "Jo", "company": "Acme",
                                            "stage": "proposal", "value": 4000, "notes": "wants a call"})
    assert not err
    out, err = run_tool(ctx, "crm_lookup", {"query": "acme"})
    assert "jo@acme.com" in out and "proposal" in out
    assert co53.store.scoreboard()["pipeline"] == 4000


def test_handoff_depth_limit(co53):
    ctx = ctx_for(co53, "cro.sales-manager", depth=2)
    out, err = run_tool(ctx, "hand_off", {"agent_id": "cro.follow-up", "note": "chase"})
    assert err and "limit" in out
    ctx = ctx_for(co53, "cro.sales-manager", depth=0)
    out, err = run_tool(ctx, "hand_off", {"agent_id": "cro.follow-up", "note": "chase"})
    assert not err
    out, err = run_tool(ctx, "hand_off", {"agent_id": "nobody", "note": "x"})
    assert err
    out, err = run_tool(ctx, "hand_off", {"agent_id": "ceo", "note": "x"})
    assert err


def test_knowledge_topics_are_fixed(co53):
    ctx = ctx_for(co53, "cro.proposal-writer")
    out, err = run_tool(ctx, "read_knowledge", {"topic": "price-book"})
    assert not err and "Price book" in out
    out, err = run_tool(ctx, "read_knowledge", {"topic": "../settings"})
    assert err


def test_bad_input_never_raises(co53):
    ctx = ctx_for(co53, "cro.speed-responder")
    out, err = run_tool(ctx, "send_email", "not a dict")
    assert err
    out, err = run_tool(ctx, "send_email", {"to": "a@b.com"})
    assert err
