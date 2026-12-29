"""A stand-in for the parts of the Anthropic client that run.py uses. No network, no API key."""
from __future__ import annotations

import itertools
from pathlib import Path
from types import SimpleNamespace as NS

import anthropic
import httpx2 as httpx

_ids = itertools.count(1)
_REQUEST = httpx.Request("GET", "https://api.anthropic.com/v1/sessions")


def ev(type_: str, **fields) -> NS:
    """An event as the SDK returns it: attribute access, an id and a processed_at."""
    fields.setdefault("id", f"sevt_{next(_ids)}")
    fields.setdefault("processed_at", f"2026-12-29T00:00:{next(_ids) % 60:02d}Z")
    return NS(type=type_, **fields)


def idle(reason: str, **fields) -> NS:
    return ev("session.status_idle", stop_reason=NS(type=reason), stop_details=None, **fields)


def text(s: str) -> list:
    return [NS(type="text", text=s)]


def connection_error() -> anthropic.APIConnectionError:
    return anthropic.APIConnectionError(request=_REQUEST)


def status_error(cls, code: int, body=None):
    return cls("boom", response=httpx.Response(code, request=_REQUEST), body=body)


class FakeStream:
    def __init__(self, events, error=None):
        self.events, self.error = events, error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        yield from self.events
        if self.error:
            raise self.error


class FakeEvents:
    """Each stream() call is one connection: (history the list call returns, stream events, error at end)."""

    def __init__(self, connections, idles=()):
        self.connections = list(connections)
        self.current_history: list = []
        self.idles = list(idles)
        self.sent: list[dict] = []
        self.stream_calls = 0

    def stream(self, session_id):
        self.stream_calls += 1
        if not self.connections:
            raise AssertionError("runner reconnected more times than the test scripted")
        history, events, error = self.connections.pop(0)
        self.current_history = history
        return FakeStream(events, error)

    def list(self, session_id, types=None):
        if types:
            return [e for e in self.idles if e.type in types]
        return list(self.current_history)

    def send(self, session_id, events):
        self.sent.extend(events)


class FakeDownload:
    def __init__(self, data: bytes):
        self.data = data

    def write_to_file(self, path):
        Path(path).write_bytes(self.data)


class FakeClient:
    def __init__(self, connections=(), files_pages=None, idles=(), status="idle", list_cost="1234"):
        self.events = FakeEvents(connections, idles)
        self.created: list[dict] = []
        self.updated: list[dict] = []
        self.create_errors: list[Exception] = []
        self.files_pages = list(files_pages or [[]])
        self.status = status
        self.list_cost = list_cost
        self.beta = NS(
            sessions=NS(
                events=self.events,
                create=self._create,
                retrieve=self._retrieve,
                update=self._update,
            ),
            files=NS(list=self._files_list, download=self._download),
        )

    def with_options(self, **_):
        return self

    def _create(self, **kwargs):
        self.created.append(kwargs)
        if self.create_errors:
            raise self.create_errors.pop(0)
        return NS(id="sesn_test", status="idle")

    def _retrieve(self, session_id):
        return NS(id=session_id, status=self.status,
                  usage=NS(list_cost=NS(amount=self.list_cost, currency="USD")))

    def _update(self, session_id, **kwargs):
        self.updated.append(kwargs)

    def _files_list(self, scope_id, betas):
        assert betas == ["managed-agents-2026-04-01"], "scope_id filtering needs the managed-agents beta"
        return self.files_pages.pop(0) if len(self.files_pages) > 1 else self.files_pages[0]

    def _download(self, file_id):
        return FakeDownload(f"contents of {file_id}".encode())
