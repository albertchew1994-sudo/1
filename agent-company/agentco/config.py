"""Company rosters: which agents exist, what each one does, what it may do."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

COMPANIES_DIR = Path(__file__).parent / "companies"
ALIASES = {"53": "zero_human_53", "137": "agents_137"}

# Outward actions. None of these run until the owner approves them.
ACTION_TYPES = ("send_email", "post_content", "book_call", "send_invoice", "issue_refund", "spend_budget")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    job: str
    department: str
    actions: tuple[str, ...] = ()
    on_board: bool = True
    is_lead: bool = False


@dataclass(frozen=True)
class Department:
    id: str
    name: str
    agents: tuple[Agent, ...]

    @property
    def lead(self) -> Agent | None:
        return next((a for a in self.agents if a.is_lead), None)


@dataclass(frozen=True)
class Company:
    id: str
    title: str
    router: Agent
    router_counts: bool
    expected_agents: int
    knowledge: tuple[str, ...]
    interrupts: tuple[str, ...]
    departments: tuple[Department, ...]

    def agents(self) -> list[Agent]:
        """Every working agent, not counting the router."""
        return [a for d in self.departments for a in d.agents]

    @property
    def agent_count(self) -> int:
        return len(self.agents()) + (1 if self.router_counts else 0)

    def get(self, agent_id: str) -> Agent | None:
        if agent_id == self.router.id:
            return self.router
        return next((a for a in self.agents() if a.id == agent_id), None)

    def department(self, dept_id: str) -> Department | None:
        return next((d for d in self.departments if d.id == dept_id), None)


def available() -> list[str]:
    return sorted(p.stem for p in COMPANIES_DIR.glob("*.json"))


def resolve_id(name: str) -> str:
    return ALIASES.get(str(name), str(name))


class ConfigError(ValueError):
    pass


def load(name: str) -> Company:
    cid = resolve_id(name)
    path = COMPANIES_DIR / f"{cid}.json"
    if not path.is_file():
        raise ConfigError(f"Unknown company '{name}'. Choose one of: 53, 137 ({', '.join(available())}).")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return parse(raw)


def parse(raw: dict) -> Company:
    r = raw["router"]
    router = Agent(id=r["id"], name=r["name"], job=r["job"], department="router")
    depts = []
    seen: set[str] = {router.id}
    for d in raw["departments"]:
        agents = []
        for a in d["agents"]:
            if a["id"] in seen:
                raise ConfigError(f"Duplicate agent id {a['id']}")
            seen.add(a["id"])
            bad = [x for x in a.get("actions", []) if x not in ACTION_TYPES]
            if bad:
                raise ConfigError(f"{a['id']} has unknown actions {bad}")
            agents.append(Agent(
                id=a["id"], name=a["name"], job=a["job"], department=d["id"],
                actions=tuple(a.get("actions", [])), on_board=bool(a.get("on_board", True)),
                is_lead=bool(a.get("is_lead", False)),
            ))
        depts.append(Department(id=d["id"], name=d["name"], agents=tuple(agents)))
    company = Company(
        id=raw["id"], title=raw["title"], router=router, router_counts=bool(raw.get("router_counts", False)),
        expected_agents=int(raw["expected_agents"]), knowledge=tuple(raw.get("knowledge", [])),
        interrupts=tuple(raw.get("interrupts", [])), departments=tuple(depts),
    )
    if company.agent_count != company.expected_agents:
        raise ConfigError(f"{company.id}: expected {company.expected_agents} agents, found {company.agent_count}")
    return company
