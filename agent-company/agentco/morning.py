"""The one-page morning report. Built from the database; costs nothing to run."""

from __future__ import annotations

from datetime import date

from agentco.approvals import describe
from agentco.llm import estimate_cost
from agentco.store import Store
from agentco.workspace import Workspace


def report(ws: Workspace, store: Store, title: str, model: str) -> str:
    s = store.scoreboard()
    pending = store.approvals("pending")
    failed = [t for t in store.tasks(200) if t["status"] == "failed"][:10]
    cost = estimate_cost(model, s["input_tokens_today"], s["output_tokens_today"],
                         s["cache_write_tokens_today"], s["cache_read_tokens_today"])
    lines = [
        f"# Morning page, {date.today().isoformat()}",
        f"_{title}_",
        "",
        "## Scoreboard",
        f"- Pipeline: {s['pipeline']:,.0f}",
        f"- Cash recorded: {s['cash']:,.2f}",
        f"- Tasks done / failed: {s['tasks_done']} / {s['tasks_failed']}",
        f"- Calls booked: {s['calls_booked']}   Posts: {s['posts']}   Emails: {s['emails_sent']}",
        f"- Agent runs (all time): {s['runs']}",
        f"- API today: {s['api_calls_today']} calls, {s['tokens_today']:,} tokens, about ${cost:,.2f}",
        "",
        f"## Needs your yes ({len(pending)})",
    ]
    lines += [f"- #{a['id']} [{a['agent_id']}] {describe(a)}" for a in pending] or ["- Nothing waiting."]
    lines += ["", "## Failed tasks (check these)"]
    lines += [f"- #{t['id']} {t['agent_id'] or 'unrouted'}: {(t['result'] or '')[:160]}" for t in failed] or ["- None."]
    text = "\n".join(lines) + "\n"
    ws.outbox.mkdir(parents=True, exist_ok=True)
    (ws.outbox / f"morning-{date.today().isoformat()}.md").write_text(text, encoding="utf-8")
    return text
