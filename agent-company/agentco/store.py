"""SQLite storage: CRM, tasks, runs, API usage, approvals, log, payments."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT, company TEXT,
    stage TEXT, value REAL DEFAULT 0, notes TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY, created_at TEXT, source TEXT, text TEXT, status TEXT,
    agent_id TEXT, depth INTEGER DEFAULT 0, parent_id INTEGER, result TEXT, started_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY, task_id INTEGER, agent_id TEXT, started_at TEXT, finished_at TEXT,
    status TEXT, turns INTEGER DEFAULT 0, error TEXT
);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY, ts TEXT, day TEXT, agent_id TEXT, model TEXT,
    input_tokens INTEGER, output_tokens INTEGER, stop_reason TEXT,
    cache_write_tokens INTEGER DEFAULT 0, cache_read_tokens INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY, created_at TEXT, task_id INTEGER, agent_id TEXT, action TEXT,
    payload TEXT, status TEXT, decided_at TEXT, note TEXT, result TEXT
);
CREATE TABLE IF NOT EXISTS log (
    id INTEGER PRIMARY KEY, ts TEXT, agent_id TEXT, event TEXT, detail TEXT, status TEXT
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY, ts TEXT, customer TEXT, amount REAL, currency TEXT, note TEXT
);
"""

OPEN_STAGES = ("lead", "qualified", "meeting", "proposal")
STAGES = OPEN_STAGES + ("won", "lost", "customer")


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def today() -> str:
    return datetime.now().astimezone().date().isoformat()


class Store:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self.db = sqlite3.connect(self.path, timeout=30)
        self.db.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=30000")
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        cur = self.db.execute(sql, args)
        self.db.commit()
        return cur

    def _all(self, sql: str, args: tuple = ()) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def _one(self, sql: str, args: tuple = ()) -> dict | None:
        r = self.db.execute(sql, args).fetchone()
        return dict(r) if r else None

    # ---- log
    def log(self, agent_id: str, event: str, detail: str = "", status: str = "done") -> None:
        self._exec("INSERT INTO log (ts, agent_id, event, detail, status) VALUES (?,?,?,?,?)",
                   (now(), agent_id, event, detail[:2000], status))

    def recent_log(self, limit: int = 50) -> list[dict]:
        return self._all("SELECT * FROM log ORDER BY id DESC LIMIT ?", (limit,))

    # ---- tasks
    def add_task(self, text: str, source: str = "cli", agent_id: str | None = None,
                 depth: int = 0, parent_id: int | None = None) -> int:
        cur = self._exec(
            "INSERT INTO tasks (created_at, source, text, status, agent_id, depth, parent_id) VALUES (?,?,?,?,?,?,?)",
            (now(), source, text, "queued", agent_id, depth, parent_id))
        return int(cur.lastrowid)

    def task(self, task_id: int) -> dict | None:
        return self._one("SELECT * FROM tasks WHERE id=?", (task_id,))

    def queued_tasks(self, limit: int = 50) -> list[dict]:
        return self._all("SELECT * FROM tasks WHERE status='queued' ORDER BY id LIMIT ?", (limit,))

    def claim_task(self, task_id: int) -> bool:
        """Mark a queued task running only if nobody else has. Safe across processes."""
        cur = self._exec("UPDATE tasks SET status='running', started_at=? WHERE id=? AND status='queued'",
                         (now(), task_id))
        return cur.rowcount == 1

    def requeue_stale(self, minutes: int = 30) -> int:
        """Put back tasks left 'running' by a crash, sleep or kill."""
        cutoff = (datetime.now(timezone.utc).astimezone() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
        cur = self._exec("UPDATE tasks SET status='queued' WHERE status='running' AND started_at < ?", (cutoff,))
        return cur.rowcount

    def update_task(self, task_id: int, **fields) -> None:
        cols = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE tasks SET {cols} WHERE id=?", (*fields.values(), task_id))

    def tasks(self, limit: int = 50) -> list[dict]:
        return self._all("SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,))

    # ---- runs and usage
    def start_run(self, task_id: int, agent_id: str) -> int:
        cur = self._exec("INSERT INTO runs (task_id, agent_id, started_at, status) VALUES (?,?,?,?)",
                         (task_id, agent_id, now(), "running"))
        return int(cur.lastrowid)

    def finish_run(self, run_id: int, status: str, turns: int, error: str = "") -> None:
        self._exec("UPDATE runs SET finished_at=?, status=?, turns=?, error=? WHERE id=?",
                   (now(), status, turns, error[:2000], run_id))

    def record_usage(self, agent_id: str, model: str, input_tokens: int, output_tokens: int, stop_reason: str,
                     cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> None:
        self._exec(
            "INSERT INTO usage (ts, day, agent_id, model, input_tokens, output_tokens, stop_reason, "
            "cache_write_tokens, cache_read_tokens) VALUES (?,?,?,?,?,?,?,?,?)",
            (now(), today(), agent_id, model, int(input_tokens or 0), int(output_tokens or 0), stop_reason or "",
             int(cache_write_tokens or 0), int(cache_read_tokens or 0)))

    def usage_today(self) -> dict:
        """Real API usage today. Mock calls are free and are not counted."""
        r = self._one("SELECT COUNT(*) AS calls, COALESCE(SUM(input_tokens),0) AS input_tokens, "
                      "COALESCE(SUM(output_tokens),0) AS output_tokens, "
                      "COALESCE(SUM(cache_write_tokens),0) AS cache_write_tokens, "
                      "COALESCE(SUM(cache_read_tokens),0) AS cache_read_tokens "
                      "FROM usage WHERE day=? AND model != 'mock'", (today(),))
        return r

    # ---- approvals
    def add_approval(self, task_id: int | None, agent_id: str, action: str, payload: dict) -> int:
        cur = self._exec(
            "INSERT INTO approvals (created_at, task_id, agent_id, action, payload, status) VALUES (?,?,?,?,?,?)",
            (now(), task_id, agent_id, action, json.dumps(payload, ensure_ascii=False), "pending"))
        return int(cur.lastrowid)

    def approval(self, approval_id: int) -> dict | None:
        r = self._one("SELECT * FROM approvals WHERE id=?", (approval_id,))
        if r:
            r["payload"] = json.loads(r["payload"])
        return r

    def approvals(self, status: str | None = "pending", limit: int = 200) -> list[dict]:
        if status:
            rows = self._all("SELECT * FROM approvals WHERE status=? ORDER BY id LIMIT ?", (status, limit))
        else:
            rows = self._all("SELECT * FROM approvals ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["payload"] = json.loads(r["payload"])
        return rows

    def set_approval(self, approval_id: int, status: str, note: str = "", result: str = "") -> None:
        self._exec("UPDATE approvals SET status=?, decided_at=?, note=?, result=? WHERE id=?",
                   (status, now(), note, result, approval_id))

    def claim_approval(self, approval_id: int, status: str) -> bool:
        """Move a pending approval to `status` only if it is still pending. Stops double execution."""
        cur = self._exec("UPDATE approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
                         (status, now(), approval_id))
        return cur.rowcount == 1

    # ---- CRM
    def upsert_contact(self, email: str, name: str = "", company: str = "", stage: str = "lead",
                       value: float = 0.0, notes: str = "") -> dict:
        email = email.strip().lower()
        existing = self._one("SELECT * FROM contacts WHERE email=?", (email,))
        if existing:
            merged_notes = (existing.get("notes") or "")
            if notes:
                merged_notes = (merged_notes + "\n" + notes).strip()[-4000:]
            self._exec("UPDATE contacts SET name=?, company=?, stage=?, value=?, notes=?, updated_at=? WHERE email=?",
                       (name or existing["name"], company or existing["company"], stage or existing["stage"],
                        value if value else existing["value"], merged_notes, now(), email))
        else:
            self._exec("INSERT INTO contacts (email, name, company, stage, value, notes, updated_at) VALUES (?,?,?,?,?,?,?)",
                       (email, name, company, stage or "lead", value or 0, notes, now()))
        return self._one("SELECT * FROM contacts WHERE email=?", (email,))

    def find_contacts(self, query: str, limit: int = 10) -> list[dict]:
        q = f"%{query.strip().lower()}%"
        return self._all("SELECT * FROM contacts WHERE lower(email) LIKE ? OR lower(name) LIKE ? "
                         "OR lower(company) LIKE ? ORDER BY updated_at DESC LIMIT ?", (q, q, q, limit))

    def contacts(self, limit: int = 500) -> list[dict]:
        return self._all("SELECT * FROM contacts ORDER BY updated_at DESC LIMIT ?", (limit,))

    # ---- payments
    def add_payment(self, customer: str, amount: float, currency: str, note: str = "") -> int:
        cur = self._exec("INSERT INTO payments (ts, customer, amount, currency, note) VALUES (?,?,?,?,?)",
                         (now(), customer, amount, currency, note))
        return int(cur.lastrowid)

    # ---- scoreboard
    def scoreboard(self) -> dict:
        def scalar(sql: str, args: tuple = ()) -> float:
            r = self.db.execute(sql, args).fetchone()
            return (r[0] or 0) if r else 0

        marks = ",".join("?" * len(OPEN_STAGES))
        executed = {r["action"]: r["n"] for r in self._all(
            "SELECT action, COUNT(*) AS n FROM approvals WHERE status='executed' GROUP BY action")}
        use = self.usage_today()
        return {
            "pipeline": scalar(f"SELECT SUM(value) FROM contacts WHERE stage IN ({marks})", OPEN_STAGES),
            "cash": scalar("SELECT SUM(amount) FROM payments"),
            "tasks_done": scalar("SELECT COUNT(*) FROM tasks WHERE status='done'"),
            "tasks_failed": scalar("SELECT COUNT(*) FROM tasks WHERE status='failed'"),
            "calls_booked": executed.get("book_call", 0),
            "posts": executed.get("post_content", 0),
            "emails_sent": executed.get("send_email", 0),
            "invoices_sent": executed.get("send_invoice", 0),
            "refunds": executed.get("issue_refund", 0),
            "runs": scalar("SELECT COUNT(*) FROM runs"),
            "pending_approvals": scalar("SELECT COUNT(*) FROM approvals WHERE status='pending'"),
            "api_calls_today": use["calls"],
            "tokens_today": use["input_tokens"] + use["output_tokens"] + use["cache_write_tokens"]
            + use["cache_read_tokens"],
            "cache_write_tokens_today": use["cache_write_tokens"],
            "cache_read_tokens_today": use["cache_read_tokens"],
            "input_tokens_today": use["input_tokens"],
            "output_tokens_today": use["output_tokens"],
        }
