"""The 'needs your yes' queue. Nothing outward happens until the owner approves it here."""

from __future__ import annotations

import os
import re
import smtplib
import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from agentco.store import Store
from agentco.workspace import Workspace


def describe(a: dict) -> str:
    p = a["payload"]
    act = a["action"]
    if act == "send_email":
        return f"Email to {p['to']}: {p['subject']}"
    if act == "post_content":
        return f"Post on {p['channel']}: {p['text'][:80]}"
    if act == "book_call":
        return f"Call with {p['contact_email']}, {p['when']} ({p['duration_minutes']} min)"
    if act == "send_invoice":
        return f"Invoice {p['currency']} {p['amount']:,.2f} to {p['customer_email']}"
    if act == "issue_refund":
        return f"Refund {p['currency']} {p['amount']:,.2f} to {p['customer_email']}"
    if act == "spend_budget":
        return f"Spend {p['currency']} {p['amount']:,.2f} on {p['channel']}"
    return act


def reject(store: Store, approval_id: int, note: str = "") -> str:
    if not store.claim_approval(approval_id, "rejected"):
        return _not_pending(store, approval_id)
    store.set_approval(approval_id, "rejected", note=note)
    a = store.approval(approval_id)
    store.log("owner", "rejected", f"#{approval_id} {describe(a)}", status="rejected")
    return f"Rejected #{approval_id}."


def approve(ws: Workspace, store: Store, approval_id: int, note: str = "") -> str:
    if not store.claim_approval(approval_id, "executing"):
        return _not_pending(store, approval_id)
    a = store.approval(approval_id)
    try:
        result = execute(ws, a)
    except Exception as e:
        store.set_approval(approval_id, "failed", note=note, result=f"{type(e).__name__}: {e}")
        store.log("owner", "approved", f"#{approval_id} failed: {e}", status="failed")
        return f"Approved #{approval_id}, but it failed: {e}"
    store.set_approval(approval_id, "executed", note=note, result=result)
    store.log("owner", "approved", f"#{approval_id} {describe(a)}: {result}")
    return f"Approved #{approval_id}. {result}"


def _not_pending(store: Store, approval_id: int) -> str:
    a = store.approval(approval_id)
    if a is None:
        return f"No approval #{approval_id}."
    return f"#{approval_id} is already {a['status']}."


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", s)[:40].strip("-") or "item"


def execute(ws: Workspace, a: dict) -> str:
    """Carry out an approved action. Email can go out over SMTP; everything else is written to outbox/
    for you to finish in the real app (payments, ads, social), because those need your own accounts."""
    ws.outbox.mkdir(parents=True, exist_ok=True)
    p, act, n = a["payload"], a["action"], a["id"]
    if act == "send_email":
        msg = EmailMessage()
        msg["To"] = p["to"]
        msg["Subject"] = p["subject"]
        msg["From"] = os.environ.get("AGENTCO_SMTP_FROM", "owner@localhost")
        msg.set_content(p["body"])
        if os.environ.get("AGENTCO_SMTP_HOST"):
            _smtp_send(msg)
            path = _write(ws.outbox / f"{n:05d}-email-SENT-{_safe(p['to'])}.eml", msg.as_string())
            return f"Sent by SMTP to {p['to']}. Copy: {path.name}"
        path = _write(ws.outbox / f"{n:05d}-email-{_safe(p['to'])}.eml", msg.as_string())
        return f"Saved to outbox/{path.name}. Open it in your mail app to send (SMTP not set up)."
    if act == "post_content":
        path = _write(ws.outbox / f"{n:05d}-post-{_safe(p['channel'])}.md", f"# {p['channel']}\n\n{p['text']}\n")
        return f"Saved to outbox/{path.name}. Paste it into {p['channel']}."
    if act == "book_call":
        path = _write(ws.outbox / f"{n:05d}-call-{_safe(p['contact_email'])}.ics", _ics(p))
        return f"Saved invite to outbox/{path.name}. Open it to add to your calendar; requested time: {p['when']}."
    if act in ("send_invoice", "issue_refund", "spend_budget"):
        kind = {"send_invoice": "invoice", "issue_refund": "refund", "spend_budget": "spend"}[act]
        body = "\n".join(f"{k}: {v}" for k, v in p.items())
        path = _write(ws.outbox / f"{n:05d}-{kind}.txt",
                      f"APPROVED {kind.upper()} #{n}\n{body}\n\nDo this in your payment / ads app. "
                      "No money has moved yet.\n")
        return f"Saved to outbox/{path.name}. Finish it in your payment or ads app; no money has moved."
    raise ValueError(f"Unknown action {act}")


def _write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def _smtp_send(msg: EmailMessage) -> None:
    host = os.environ["AGENTCO_SMTP_HOST"]
    port = int(os.environ.get("AGENTCO_SMTP_PORT", "587"))
    user = os.environ.get("AGENTCO_SMTP_USER")
    password = os.environ.get("AGENTCO_SMTP_PASSWORD")
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        if user and password:
            s.login(user, password)
        s.send_message(msg)


def _ics(p: dict) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary = p["purpose"].replace("\n", " ")[:200]
    return (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//agentco//EN\r\nBEGIN:VEVENT\r\n"
        f"UID:{uuid.uuid4()}@agentco\r\nDTSTAMP:{stamp}\r\n"
        f"SUMMARY:{summary}\r\n"
        f"DESCRIPTION:Requested time: {p['when']}. Set the real date and time before sending. "
        f"Duration {p['duration_minutes']} min.\r\n"
        f"ATTENDEE:mailto:{p['contact_email']}\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
