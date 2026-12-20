import http.client
import threading
import socket
from urllib.parse import urlencode

import pytest

from agentco.dashboard import App, make_server
from agentco.runner import Company


@pytest.fixture
def server(ws53):
    co = Company(ws53)
    co.run_task(co.submit("Reply to jo@example.com", agent_id="cro.speed-responder"))
    app = App(ws53, worker=False)
    srv = make_server(app, 0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield app, srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def req(port, method, path, body=None, host="127.0.0.1"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Host": host}
    if body is not None:
        body = urlencode(body)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    c.request(method, path, body=body, headers=headers)
    r = c.getresponse()
    return r.status, r.read().decode()


def test_pages_render(server):
    _, port = server
    for path in ("/", "/agents", "/approvals", "/log", "/tasks"):
        status, body = req(port, "GET", path)
        assert status == 200, path
    status, body = req(port, "GET", "/agents")
    assert "Speed Responder" in body


def test_post_without_token_is_refused(server):
    app, port = server
    status, _ = req(port, "POST", "/approve", {"id": 1})
    assert status == 403
    assert app.store.approval(1)["status"] == "pending"


def test_foreign_host_is_refused(server):
    app, port = server
    status, _ = req(port, "GET", "/", host="evil.example.com")
    assert status == 403
    status, _ = req(port, "POST", "/approve", {"id": 1, "token": app.token}, host="evil.example.com")
    assert status == 403
    assert app.store.approval(1)["status"] == "pending"


def test_approve_with_token(server):
    app, port = server
    status, _ = req(port, "POST", "/approve", {"id": 1, "token": app.token})
    assert status == 303
    assert app.store.approval(1)["status"] == "executed"


def test_html_is_escaped(server):
    app, port = server
    app.store.log("x", "<script>alert(1)</script>", "d")
    _, body = req(port, "GET", "/log")
    assert "<script>alert(1)</script>" not in body


def test_idle_browser_connection_does_not_block_pages(server):
    """Browsers pre-open a connection and send nothing on it. The page must still load."""
    _, port = server
    idle = socket.create_connection(("127.0.0.1", port))
    try:
        status, _ = req(port, "GET", "/")
        assert status == 200
    finally:
        idle.close()
