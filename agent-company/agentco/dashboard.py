"""Local web dashboard: scoreboard, approvals with Approve / Reject, agents, log.

Binds to 127.0.0.1 only. Every POST needs a per-start secret token, and the Host header must be
localhost, so other web pages you visit cannot click Approve for you.
"""

from __future__ import annotations

import html
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from agentco.approvals import approve, describe, reject
from agentco.llm import estimate_cost
from agentco.runner import BudgetExceeded, Company
from agentco.store import Store
from agentco.workspace import Workspace

CSS = """
body{margin:0;background:#0b0d0c;color:#e8ece6;font:15px/1.5 system-ui,Segoe UI,sans-serif}
a{color:#c6f135}header{padding:18px 28px;border-bottom:1px solid #222;display:flex;gap:24px;align-items:center}
header b{font-size:18px}nav a{margin-right:16px;text-decoration:none}main{padding:24px 28px;max-width:1200px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}
.stat{background:#141815;border:1px solid #232923;border-radius:12px;padding:14px}
.stat .v{font:600 26px/1.2 ui-monospace,Consolas,monospace;color:#c6f135}.stat .k{color:#9aa39a;font-size:13px}
table{width:100%;border-collapse:collapse;margin:10px 0 28px}td,th{padding:8px;border-bottom:1px solid #222;
text-align:left;vertical-align:top}th{color:#9aa39a;font-weight:500}pre{white-space:pre-wrap;margin:0;
font:13px ui-monospace,Consolas,monospace;color:#cfd6cc}button{background:#c6f135;color:#0b0d0c;border:0;
border-radius:8px;padding:6px 12px;font-weight:600;cursor:pointer}button.no{background:#33302c;color:#e8ece6}
textarea{width:100%;min-height:70px;background:#141815;color:#e8ece6;border:1px solid #2a312a;border-radius:8px;
padding:8px}.tag{font-size:12px;padding:2px 8px;border-radius:99px;background:#232923;color:#9aa39a}
.warn{background:#3a2f12;color:#f3d27a;padding:10px 14px;border-radius:10px;margin-bottom:16px}
.invented{color:#9aa39a;font-style:italic}form.inline{display:inline}
"""


def esc(v) -> str:
    return html.escape(str(v), quote=True)


class App:
    def __init__(self, ws: Workspace, worker: bool = True, interval: int = 20):
        self.ws = ws
        self.token = secrets.token_urlsafe(24)
        self._local = threading.local()
        self.company = ws.company()
        self.settings = ws.settings()
        self.worker = worker
        self.interval = interval
        self._stop = threading.Event()
        self.last_worker_error = ""

    @property
    def store(self) -> Store:
        """One SQLite connection per thread."""
        st = getattr(self._local, "store", None)
        if st is None:
            st = self._local.store = Store(self.ws.db_path)
        return st

    # ---------- background worker: inbox + queue
    def start_worker(self) -> threading.Thread | None:
        if not self.worker:
            return None
        t = threading.Thread(target=self._work, daemon=True)
        t.start()
        return t

    def _work(self) -> None:
        co = Company(self.ws)  # own database connection for this thread
        while not self._stop.is_set():
            try:
                co.ingest_inbox()
                co.run_queue(limit=5)
                self.last_worker_error = ""
            except BudgetExceeded as e:
                self.last_worker_error = str(e)
            except Exception as e:  # keep the dashboard alive whatever happens
                self.last_worker_error = f"{type(e).__name__}: {e}"
            self._stop.wait(self.interval)

    def stop(self) -> None:
        self._stop.set()

    # ---------- pages
    def page(self, title: str, body: str) -> str:
        mode = ('<span class="tag">MOCK MODE: no API calls, placeholder text</span>'
                if self.settings.get("mock") else '<span class="tag">LIVE: Claude API</span>')
        warn = f'<div class="warn">Worker stopped: {esc(self.last_worker_error)}</div>' if self.last_worker_error else ""
        return (f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport "
                f"content='width=device-width,initial-scale=1'><title>{esc(title)}</title><style>{CSS}</style>"
                f"</head><body><header><b>{esc(self.company.title)}</b>{mode}<nav><a href='/'>Overview</a>"
                f"<a href='/approvals'>Approvals</a><a href='/agents'>Agents</a><a href='/log'>Log</a>"
                f"<a href='/tasks'>Tasks</a></nav></header><main>{warn}{body}</main></body></html>")

    def _form(self, path: str, fields: dict, label: str, cls: str = "") -> str:
        hidden = "".join(f"<input type=hidden name='{esc(k)}' value='{esc(v)}'>" for k, v in fields.items())
        return (f"<form class=inline method=post action='{esc(path)}'><input type=hidden name=token "
                f"value='{esc(self.token)}'>{hidden}<button class='{cls}'>{esc(label)}</button></form>")

    def overview(self) -> str:
        s = self.store.scoreboard()
        cost = estimate_cost(self.settings["model"], s["input_tokens_today"], s["output_tokens_today"],
                         s["cache_write_tokens_today"], s["cache_read_tokens_today"])
        stats = [("Agents", self.company.agent_count), ("Pipeline", f"{s['pipeline']:,.0f}"),
                 ("Cash recorded", f"{s['cash']:,.0f}"), ("Needs your yes", s["pending_approvals"]),
                 ("Tasks done", s["tasks_done"]), ("Tasks failed", s["tasks_failed"]),
                 ("Calls booked", s["calls_booked"]), ("Posts", s["posts"]), ("Emails", s["emails_sent"]),
                 ("Agent runs", s["runs"]), ("API calls today", s["api_calls_today"]),
                 ("Est. cost today", f"${cost:,.2f}")]
        grid = "".join(f"<div class=stat><div class=v>{esc(v)}</div><div class=k>{esc(k)}</div></div>"
                       for k, v in stats)
        task_form = (f"<h2>Give the company a task</h2><form method=post action='/task'><input type=hidden "
                     f"name=token value='{esc(self.token)}'><textarea name=text required "
                     "placeholder='e.g. Draft a reply to the pricing question from jamie@example.com'></textarea>"
                     "<p><button>Queue task</button> <span class=tag>The worker picks it up within "
                     f"{self.interval}s</span></p></form>")
        return self.page("Overview", f"<div class=grid>{grid}</div>{self.approvals_table('pending')}"
                         f"{task_form}{self.log_table(15)}")

    def approvals_table(self, status: str | None) -> str:
        rows = self.store.approvals(status)
        head = "Needs your yes" if status == "pending" else "All approvals"
        if not rows:
            return f"<h2>{head}</h2><p>Nothing here.</p>"
        out = [f"<h2>{head} ({len(rows)})</h2><table><tr><th>#</th><th>Agent</th><th>What</th>"
               "<th>Draft</th><th></th></tr>"]
        for a in rows:
            agent = self.company.get(a["agent_id"])
            draft = "\n".join(f"{k}: {v}" for k, v in a["payload"].items())
            actions = (self._form("/approve", {"id": a["id"]}, "Approve") + " " +
                       self._form("/reject", {"id": a["id"]}, "Reject", "no")) if a["status"] == "pending" \
                else f"<span class=tag>{esc(a['status'])}</span><pre>{esc(a.get('result') or '')}</pre>"
            out.append(f"<tr><td>{a['id']}</td><td>{esc(agent.name if agent else a['agent_id'])}</td>"
                       f"<td>{esc(describe(a))}</td><td><pre>{esc(draft)}</pre></td><td>{actions}</td></tr>")
        return "".join(out) + "</table>"

    def log_table(self, limit: int = 100) -> str:
        rows = self.store.recent_log(limit)
        out = ["<h2>Agent log</h2><table><tr><th>Time</th><th>Agent</th><th>Event</th><th>Detail</th>"
               "<th>Status</th></tr>"]
        out += [f"<tr><td>{esc(r['ts'][11:19])}</td><td>{esc(r['agent_id'])}</td><td>{esc(r['event'])}</td>"
                f"<td>{esc(r['detail'])}</td><td><span class=tag>{esc(r['status'])}</span></td></tr>" for r in rows]
        return "".join(out) + "</table>"

    def agents_page(self) -> str:
        out = [f"<p>{self.company.agent_count} agents. Grey italic names were invented to fill the board's "
               "headcount; edit or delete them in the workflows folder.</p>",
               f"<h2>{esc(self.company.router.name)}</h2><p>{esc(self.company.router.job)}</p>"]
        for d in self.company.departments:
            out.append(f"<h2>{esc(d.name)} ({len(d.agents)})</h2><table><tr><th>Agent</th><th>Job</th>"
                       "<th>Can draft</th></tr>")
            for a in d.agents:
                cls = "" if a.on_board else " class=invented"
                out.append(f"<tr><td{cls}>{esc(a.name)}{' (lead)' if a.is_lead else ''}</td><td>{esc(a.job)}</td>"
                           f"<td>{esc(', '.join(a.actions) or '-')}</td></tr>")
            out.append("</table>")
        return self.page("Agents", "".join(out))

    def tasks_page(self) -> str:
        rows = self.store.tasks(100)
        out = ["<h2>Tasks</h2><table><tr><th>#</th><th>Status</th><th>Agent</th><th>Task</th><th>Result</th></tr>"]
        out += [f"<tr><td>{t['id']}</td><td><span class=tag>{esc(t['status'])}</span></td>"
                f"<td>{esc(t['agent_id'] or '-')}</td><td><pre>{esc((t['text'] or '')[:400])}</pre></td>"
                f"<td><pre>{esc((t['result'] or '')[:600])}</pre></td></tr>" for t in rows]
        return self.page("Tasks", "".join(out) + "</table>")


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        # Browsers open spare connections and leave them idle. Drop any that send nothing.
        timeout = 15

        def log_message(self, *args):  # keep the console quiet
            pass

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            return host in ("127.0.0.1", "localhost", "::1")

        def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8") -> None:
            data = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                             "form-action 'self'; frame-ancestors 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, to: str) -> None:
            self.send_response(303)
            self.send_header("Location", to)
            self.end_headers()

        def do_GET(self):
            if not self._host_ok():
                return self._send(403, "Forbidden host", "text/plain")
            path = urlparse(self.path).path
            pages = {"/": app.overview, "/agents": app.agents_page, "/tasks": app.tasks_page,
                     "/log": lambda: app.page("Log", app.log_table(300)),
                     "/approvals": lambda: app.page("Approvals", app.approvals_table("pending") +
                                                    app.approvals_table(None))}
            fn = pages.get(path)
            if fn is None:
                return self._send(404, "Not found", "text/plain")
            self._send(200, fn())

        def do_POST(self):
            if not self._host_ok():
                return self._send(403, "Forbidden host", "text/plain")
            length = min(int(self.headers.get("Content-Length") or 0), 100_000)
            form = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode("utf-8", "replace")).items()}
            if not secrets.compare_digest(form.get("token", ""), app.token):
                return self._send(403, "Bad or missing token. Reload the page and try again.", "text/plain")
            path = urlparse(self.path).path
            try:
                if path == "/approve":
                    approve(app.ws, app.store, int(form["id"]))
                elif path == "/reject":
                    reject(app.store, int(form["id"]))
                elif path == "/task":
                    text = form.get("text", "").strip()
                    if text:
                        app.store.add_task(text[:20000], source="owner")
                        app.store.log("owner", "task", text[:200], status="queued")
                else:
                    return self._send(404, "Not found", "text/plain")
            except (KeyError, ValueError):
                return self._send(400, "Bad request", "text/plain")
            self._redirect("/")

    return Handler


def make_server(app: App, port: int) -> ThreadingHTTPServer:
    """One thread per connection, so an idle browser connection can't block the page."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    server.daemon_threads = True
    return server


def serve(ws: Workspace, port: int = 8765, worker: bool = True, interval: int = 20) -> None:
    app = App(ws, worker=worker, interval=interval)
    server = make_server(app, port)
    app.start_worker()
    print(f"Dashboard: http://127.0.0.1:{server.server_address[1]}/   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()
        server.server_close()
        time.sleep(0.1)
