import json

import pytest

from agentco import config


def test_53_board_counts():
    c = config.load("53")
    assert c.agent_count == 53
    assert c.router_counts is True
    assert [len(d.agents) for d in c.departments] == [13, 13, 13, 13]  # chief + 12 each
    assert all(a.on_board for a in c.agents())


def test_137_board_counts_match_the_board():
    c = config.load("137")
    assert c.agent_count == 137
    assert c.router_counts is False
    assert {d.id: len(d.agents) for d in c.departments} == {
        "sales": 22, "customer": 14, "back_office": 18, "marketing": 23,
        "operations": 19, "deals": 24, "intelligence": 17}


def test_names_from_137_board_are_flagged_on_board():
    c = config.load("137")
    on_board = {a.name for a in c.agents() if a.on_board}
    for name in ("Lead Finder", "Fit Scoring", "First Email", "Call Booker", "Ticket Answers",
                 "Health Scoring", "Quiet Accounts", "Invoice Sender", "Late Chaser", "Budget Tracking",
                 "Email Triage", "Post Writer", "Hook Writing", "Comment Replier", "Publishing",
                 "Kickoff Pack", "Status Updates", "Data Migration", "Proposal Sender", "Follow-up",
                 "Person Research", "Pricing Research"):
        assert name in on_board


def test_ids_unique_and_actions_valid():
    for name in ("53", "137"):
        c = config.load(name)
        ids = [a.id for a in c.agents()] + [c.router.id]
        assert len(ids) == len(set(ids))
        for a in c.agents():
            assert set(a.actions) <= set(config.ACTION_TYPES)
        assert all(d.lead is not None for d in c.departments)


def test_wrong_count_is_rejected():
    raw = json.loads((config.COMPANIES_DIR / "zero_human_53.json").read_text(encoding="utf-8"))
    raw["departments"][0]["agents"].pop()
    with pytest.raises(config.ConfigError):
        config.parse(raw)


def test_unknown_company():
    with pytest.raises(config.ConfigError):
        config.load("999")
