"""The folder on your laptop where one company lives: database, inbox, outbox, knowledge, workflows."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from agentco import config

DEFAULT_SETTINGS = {
    # Model and effort. Effort is the cost lever: low is cheapest, high is most thorough.
    "model": "claude-opus-5-5",
    "effort_router": "medium",
    "effort_agent": "low",
    "max_tokens": 8000,
    # Safety limits. A task stops when it hits any of these.
    "max_turns_per_task": 8,
    "max_handoff_depth": 2,
    "daily_call_limit": 300,
    "daily_token_limit": 1500000,
    "max_money_per_action": 5000,
    # Mock mode runs everything with a fake model: no API key, no cost. Turn off when ready.
    "mock": True,
    "morning_report_time": "07:00",
    "business": {
        "name": "Your business",
        "offer": "Describe what you sell, who buys it and the price, in two sentences.",
        "owner_name": "Owner",
        "currency": "USD",
    },
}

KNOWLEDGE_TEMPLATES = {
    "sops": "# SOPs\n\nWrite how your business does each job, step by step. Agents read this.\n",
    "brand-voice": "# Brand voice\n\nHow you sound: words you use, words you never use, an example email.\n",
    "price-book": "# Price book\n\nEvery product or service with its price. Agents must not quote anything not listed here.\n",
    "contracts": "# Contracts\n\nStandard terms: payment terms, refund policy, cancellation.\n",
}

SAMPLE_INBOX = """From: jamie@example.com
Subject: Pricing question

Hi, we run a small accounting firm with 12 staff. What would it cost to work with you,
and could we get on a call next week?

Jamie
"""


@dataclass
class Workspace:
    home: Path

    @property
    def db_path(self) -> Path:
        return self.home / "agentco.db"

    @property
    def inbox(self) -> Path:
        return self.home / "inbox"

    @property
    def processed(self) -> Path:
        return self.home / "inbox" / "processed"

    @property
    def outbox(self) -> Path:
        return self.home / "outbox"

    @property
    def knowledge_dir(self) -> Path:
        return self.home / "knowledge"

    @property
    def workflows_dir(self) -> Path:
        return self.home / "workflows"

    @property
    def settings_path(self) -> Path:
        return self.home / "settings.json"

    @property
    def company_path(self) -> Path:
        return self.home / "company.txt"

    def exists(self) -> bool:
        return self.company_path.is_file()

    def company(self) -> config.Company:
        if not self.exists():
            raise FileNotFoundError(
                f"No company set up in {self.home}. Run: agentco init --company 53   (or 137)"
            )
        return config.load(self.company_path.read_text(encoding="utf-8").strip())

    def settings(self) -> dict:
        data = dict(DEFAULT_SETTINGS)
        if self.settings_path.is_file():
            user = json.loads(self.settings_path.read_text(encoding="utf-8"))
            business = {**DEFAULT_SETTINGS["business"], **user.get("business", {})}
            data.update(user)
            data["business"] = business
        if os.environ.get("AGENTCO_MOCK") in ("1", "true", "yes"):
            data["mock"] = True
        return data

    def workflow_path(self, agent: config.Agent) -> Path:
        return self.workflows_dir / agent.department / f"{agent.id.split('.', 1)[-1]}.md"

    def knowledge_path(self, topic: str) -> Path:
        return self.knowledge_dir / f"{topic}.md"


def default_home() -> Path:
    env = os.environ.get("AGENTCO_HOME")
    return Path(env).expanduser() if env else Path.cwd() / "agentco-data"


def init(home: Path, company_name: str, force: bool = False) -> Workspace:
    company = config.load(company_name)
    ws = Workspace(Path(home).expanduser().resolve())
    if ws.exists() and not force:
        current = ws.company_path.read_text(encoding="utf-8").strip()
        if current != company.id:
            raise FileExistsError(
                f"{ws.home} already holds company '{current}'. Use another --home, or --force to switch."
            )
    for d in (ws.home, ws.inbox, ws.processed, ws.outbox, ws.knowledge_dir, ws.workflows_dir):
        d.mkdir(parents=True, exist_ok=True)
    ws.company_path.write_text(company.id + "\n", encoding="utf-8")
    if not ws.settings_path.is_file():
        ws.settings_path.write_text(json.dumps(DEFAULT_SETTINGS, indent=2) + "\n", encoding="utf-8")
    for topic in company.knowledge:
        p = ws.knowledge_path(topic)
        if not p.is_file():
            p.write_text(KNOWLEDGE_TEMPLATES.get(topic, f"# {topic}\n"), encoding="utf-8")
    for agent in company.agents():
        p = ws.workflow_path(agent)
        if not p.is_file():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(workflow_doc(company, agent), encoding="utf-8")
    sample = ws.inbox / "example-pricing-question.txt"
    if not any(ws.inbox.glob("*.txt")) and not any(ws.processed.iterdir()):
        sample.write_text(SAMPLE_INBOX, encoding="utf-8")
    return ws


def workflow_doc(company: config.Company, agent: config.Agent) -> str:
    dept = company.department(agent.department)
    actions = ", ".join(agent.actions) if agent.actions else "none (internal work only)"
    origin = "Named on the original board." if agent.on_board else (
        "Invented to fill the board's headcount. Rename, rewrite or delete it."
    )
    return f"""# {agent.name}

Team: {dept.name if dept else agent.department}
Agent id: `{agent.id}`
{origin}

## Job
{agent.job}

## Steps
1. Read the task. If it is not this job, hand it off to the right agent.
2. Look up the person or company in the CRM.
3. Read the knowledge base pages you need (price book, brand voice, SOPs, contracts).
4. Do the work. Draft anything outward through an action tool so it goes to the owner for approval.
5. Update the CRM if anything changed.
6. Finish with a short summary of what you did and what waits on the owner.

## Outward actions this agent may draft
{actions}

## Done means
- The result is in the CRM or the approval queue.
- Nothing promised that is not in the price book or contracts.

Edit this file to teach the agent how your business does this job. The agent reads it on every task.
"""
