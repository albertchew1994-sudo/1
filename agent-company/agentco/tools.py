"""Tools the agents can call. Internal tools act at once; outward tools only queue an approval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from agentco import config
from agentco.store import STAGES, Store
from agentco.workspace import Workspace

EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")


def _tool(name: str, description: str, props: dict) -> dict:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {"type": "object", "properties": props,
                         "required": list(props), "additionalProperties": False},
    }


S = {"type": "string"}
N = {"type": "number"}

INTERNAL_TOOLS = {
    "crm_lookup": lambda c: _tool(
        "crm_lookup", "Search the CRM by email, name or company. Returns up to 10 contacts.",
        {"query": S}),
    "crm_upsert": lambda c: _tool(
        "crm_upsert", "Add or update a CRM contact. Internal record only; nothing is sent. "
        "Use value 0 when unknown. Notes are appended.",
        {"email": S, "name": S, "company": S, "stage": {"type": "string", "enum": list(STAGES)},
         "value": N, "notes": S}),
    "read_knowledge": lambda c: _tool(
        "read_knowledge", "Read a page of the company knowledge base. Use it before quoting prices, "
        "terms or policies.",
        {"topic": {"type": "string", "enum": list(c.knowledge) or ["sops"]}}),
    "read_workflow": lambda c: _tool(
        "read_workflow", "Read your own workflow document: how this business wants your job done.", {}),
    "hand_off": lambda c: _tool(
        "hand_off", "Pass work to another agent by id when it is their job. Give them a self-contained note.",
        {"agent_id": S, "note": S}),
}

ACTION_TOOLS = {
    "send_email": _tool(
        "send_email", "Draft an email or message to a person. It goes to the owner's approval queue; "
        "it is NOT sent until approved.", {"to": S, "subject": S, "body": S}),
    "post_content": _tool(
        "post_content", "Draft a public post or reply. Queued for owner approval, not published.",
        {"channel": S, "text": S}),
    "book_call": _tool(
        "book_call", "Propose a call booking. Queued for owner approval, not booked.",
        {"contact_email": S, "when": S, "duration_minutes": N, "purpose": S}),
    "send_invoice": _tool(
        "send_invoice", "Draft an invoice. Queued for owner approval, not sent. Use prices from the price book only.",
        {"customer_email": S, "amount": N, "currency": S, "description": S}),
    "issue_refund": _tool(
        "issue_refund", "Propose a refund. Queued for owner approval; no money moves until the owner acts.",
        {"customer_email": S, "amount": N, "currency": S, "reason": S}),
    "spend_budget": _tool(
        "spend_budget", "Propose ad or tool spend. Queued for owner approval; nothing is spent.",
        {"channel": S, "amount": N, "currency": S, "purpose": S}),
}

ROUTER_TOOL = _tool(
    "assign", "Send this task to exactly one agent by id, with clear instructions for them.",
    {"agent_id": S, "instructions": S})


def tools_for(company: config.Company, agent: config.Agent) -> list[dict]:
    if agent.id == company.router.id:
        return [ROUTER_TOOL]
    return [f(company) for f in INTERNAL_TOOLS.values()] + [ACTION_TOOLS[a] for a in agent.actions]


@dataclass
class ToolContext:
    ws: Workspace
    store: Store
    company: config.Company
    settings: dict
    agent: config.Agent
    task: dict


class ToolError(ValueError):
    pass


def _need(inp: dict, key: str, kind: type = str) -> Any:
    if key not in inp:
        raise ToolError(f"Missing field '{key}'.")
    v = inp[key]
    if kind is float:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ToolError(f"Field '{key}' must be a number.")
        return float(v)
    if not isinstance(v, str):
        raise ToolError(f"Field '{key}' must be text.")
    return v.strip()


def _email(v: str, key: str) -> str:
    if not EMAIL_RE.match(v):
        raise ToolError(f"'{v}' in '{key}' is not a valid email address.")
    return v


def run_tool(ctx: ToolContext, name: str, inp: dict) -> tuple[str, bool]:
    """Returns (result text, is_error). Never raises for bad model input."""
    try:
        if not isinstance(inp, dict):
            raise ToolError("Tool input must be an object.")
        return _dispatch(ctx, name, inp), False
    except ToolError as e:
        return f"Error: {e}", True


def _dispatch(ctx: ToolContext, name: str, inp: dict) -> str:
    agent, company, store = ctx.agent, ctx.company, ctx.store
    allowed = {t["name"] for t in tools_for(company, agent)}
    if name not in allowed:
        raise ToolError(f"Tool '{name}' is not available to {agent.name}.")

    if name == "crm_lookup":
        rows = store.find_contacts(_need(inp, "query"))
        if not rows:
            return "No matching contacts."
        return "\n".join(f"{r['email']} | {r['name'] or '-'} | {r['company'] or '-'} | stage={r['stage']} "
                         f"| value={r['value']} | notes={(r['notes'] or '')[-300:]}" for r in rows)

    if name == "crm_upsert":
        stage = _need(inp, "stage")
        if stage not in STAGES:
            raise ToolError(f"stage must be one of {', '.join(STAGES)}.")
        value = _need(inp, "value", float)
        if value < 0:
            raise ToolError("value cannot be negative.")
        row = store.upsert_contact(_email(_need(inp, "email"), "email"), _need(inp, "name"),
                                   _need(inp, "company"), stage, value, _need(inp, "notes"))
        store.log(agent.id, "crm_upsert", f"{row['email']} -> {row['stage']}")
        return f"Saved {row['email']} (stage {row['stage']})."

    if name == "read_knowledge":
        topic = _need(inp, "topic")
        if topic not in company.knowledge:
            raise ToolError(f"Unknown topic. Choose from: {', '.join(company.knowledge)}.")
        p = ctx.ws.knowledge_path(topic)
        text = p.read_text(encoding="utf-8") if p.is_file() else ""
        return text[:20000] or "(This page is empty. Say that the information is missing.)"

    if name == "read_workflow":
        p = ctx.ws.workflow_path(agent)
        return p.read_text(encoding="utf-8")[:20000] if p.is_file() else agent.job

    if name == "hand_off":
        target = company.get(_need(inp, "agent_id"))
        if target is None or target.id == company.router.id:
            raise ToolError("Unknown agent_id. Use an id from the list in your instructions.")
        if target.id == agent.id:
            raise ToolError("You cannot hand off to yourself.")
        depth = int(ctx.task.get("depth") or 0) + 1
        limit = int(ctx.settings.get("max_handoff_depth", 2))
        if depth > limit:
            raise ToolError(f"Hand-off chain limit ({limit}) reached. Finish the work yourself or "
                            "say what the owner needs to do.")
        note = _need(inp, "note")
        if not note:
            raise ToolError("note cannot be empty.")
        tid = store.add_task(note, source=f"handoff:{agent.id}", agent_id=target.id,
                             depth=depth, parent_id=ctx.task.get("id"))
        store.log(agent.id, "hand_off", f"to {target.id} as task #{tid}")
        return f"Handed off to {target.name} as task #{tid}."

    if name in ACTION_TOOLS:
        payload = _validate_action(ctx, name, inp)
        aid = store.add_approval(ctx.task.get("id"), agent.id, name, payload)
        store.log(agent.id, name, f"approval #{aid} waiting", status="waiting for you")
        return (f"Queued for the owner's approval as #{aid}. Nothing has been sent or done yet. "
                "Do not tell anyone it was sent.")

    raise ToolError(f"Unknown tool '{name}'.")


def _validate_action(ctx: ToolContext, name: str, inp: dict) -> dict:
    cap = float(ctx.settings.get("max_money_per_action", 5000))

    def money(key: str = "amount") -> float:
        v = _need(inp, key, float)
        if v <= 0:
            raise ToolError("amount must be more than 0.")
        if v > cap:
            raise ToolError(f"amount {v} is over the per-action limit of {cap}. Tell the owner instead.")
        return round(v, 2)

    def currency() -> str:
        c = _need(inp, "currency").upper()
        if not re.fullmatch(r"[A-Z]{3}", c):
            raise ToolError("currency must be a 3-letter code such as USD or MYR.")
        return c

    def text(key: str, limit: int = 20000) -> str:
        v = _need(inp, key)
        if not v:
            raise ToolError(f"'{key}' cannot be empty.")
        return v[:limit]

    if name == "send_email":
        return {"to": _email(text("to", 320), "to"), "subject": text("subject", 300), "body": text("body")}
    if name == "post_content":
        return {"channel": text("channel", 50), "text": text("text", 5000)}
    if name == "book_call":
        mins = _need(inp, "duration_minutes", float)
        if not 5 <= mins <= 240:
            raise ToolError("duration_minutes must be between 5 and 240.")
        return {"contact_email": _email(text("contact_email", 320), "contact_email"), "when": text("when", 200),
                "duration_minutes": int(mins), "purpose": text("purpose", 1000)}
    if name in ("send_invoice", "issue_refund"):
        key = "description" if name == "send_invoice" else "reason"
        return {"customer_email": _email(text("customer_email", 320), "customer_email"),
                "amount": money(), "currency": currency(), key: text(key, 2000)}
    if name == "spend_budget":
        return {"channel": text("channel", 50), "amount": money(), "currency": currency(),
                "purpose": text("purpose", 2000)}
    raise ToolError(f"Unknown action '{name}'.")
