"""Model backends: the real Claude API, and a free mock for trying things out."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

# Claude Opus 5.5 list price per million tokens, for the cost estimate only.
PRICE_PER_MTOK = {"claude-opus-5-5": (4.00, 20.00)}

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def estimate_cost(model: str, input_tokens: int, output_tokens: int,
                  cache_write_tokens: int = 0, cache_read_tokens: int = 0) -> float:
    """List-price estimate. Cache writes bill at 1.25x input, cache reads at 0.05x."""
    inp, out = PRICE_PER_MTOK.get(model, (4.00, 20.00))
    return (input_tokens * inp + cache_write_tokens * inp * 1.25 + cache_read_tokens * inp * 0.05
            + output_tokens * out) / 1e6


class LLM(Protocol):
    model: str

    def create(self, *, system: str, messages: list, tools: list, effort: str) -> Any: ...


class CredentialsError(RuntimeError):
    pass


class AnthropicLLM:
    """Calls Claude through the official SDK.

    Credentials: run `ant auth login` once, or set ANTHROPIC_API_KEY. The SDK finds either.
    Refusal fallbacks are on: if the model declines for policy reasons, the API retries
    on its default fallback model server-side.
    """

    def __init__(self, model: str = "claude-opus-5-5", max_tokens: int = 8000, client: Any = None):
        self.model = model
        self.max_tokens = max_tokens
        if client is None:
            try:
                import anthropic
            except ImportError as e:  # pragma: no cover
                raise CredentialsError("The anthropic package is not installed. Run: pip install anthropic") from e
            client = anthropic.Anthropic(max_retries=4)
        self.client = client

    def create(self, *, system: str, messages: list, tools: list, effort: str) -> Any:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
            # Cache the repeated prefix (tools, system prompt, earlier turns). The router's agent
            # list is identical on every task, so later tasks read it at a fraction of the price.
            cache_control={"type": "ephemeral"},
        )
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = {"type": "auto"}
        try:
            return self.client.beta.messages.create(**kwargs)
        except Exception as e:  # map auth failures to a clear message
            name = type(e).__name__
            if name in ("AuthenticationError", "PermissionDeniedError") or "api_key" in str(e).lower():
                raise CredentialsError(
                    "Claude API sign-in failed. Run `ant auth login` once (or set ANTHROPIC_API_KEY), "
                    "then try again. To keep testing for free, set \"mock\": true in settings.json."
                ) from e
            raise


# ---------------- Mock backend ----------------

@dataclass
class Block:
    type: str
    text: str = ""
    id: str = ""
    name: str = ""
    input: dict = field(default_factory=dict)


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Response:
    content: list
    stop_reason: str
    usage: Usage
    model: str = "mock"


_ids = itertools.count(1)
_WORD = re.compile(r"[a-z]+")
_STOP = {"the", "a", "an", "and", "or", "to", "of", "for", "in", "on", "with", "is", "it", "we", "you",
         "our", "your", "this", "that", "be", "can", "could", "would", "from", "at", "hi", "next", "week"}


def _stem(w: str) -> str:
    return w[:5]  # crude but good enough for a demo router: invoice/invoices, post/posts


def _words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP and len(w) > 2}


class MockLLM:
    """A deterministic stand-in for Claude. Routes by keywords and drafts placeholder actions.

    It exists so you can see the whole system work (routing, approvals, outbox, dashboard)
    before spending anything. Its writing is placeholder text, not real work.
    """

    model = "mock"

    def __init__(self, agents: list | None = None):
        self.agents = agents or []

    def create(self, *, system: str, messages: list, tools: list, effort: str) -> Response:
        names = [t["name"] for t in tools]
        last = messages[-1]["content"]
        after_tools = isinstance(last, list) and any(
            (b.get("type") if isinstance(b, dict) else getattr(b, "type", "")) == "tool_result" for b in last)
        task_text = _first_text(messages)
        if after_tools:
            return self._text("Done. Drafted the next step; anything outward is waiting for the owner's approval.")
        if "assign" in names:
            return self._route(task_text)
        action = next((n for n in names if n in _ACTION_DRAFTS), None)
        if action:
            return self._tool(action, _ACTION_DRAFTS[action](task_text))
        return self._text("Reviewed the task. No outward action needed from this role. Notes added to the log.")

    def _route(self, text: str) -> Response:
        want = _words(text)
        best, best_score = None, -1
        for a in self.agents:
            score = (3 * len(want & _words(a.name)) + 2 * len(want & _words(a.job))
                     + (1 if a.actions else 0) - (1 if a.is_lead else 0))
            if score > best_score:
                best, best_score = a, score
        if best is None:
            return self._text("skip: no agents configured")
        return self._tool("assign", {"agent_id": best.id, "instructions": text[:500]})

    def _tool(self, name: str, inp: dict) -> Response:
        return Response([Block(type="tool_use", id=f"mock_{next(_ids)}", name=name, input=inp)],
                        "tool_use", Usage(500, 120))

    def _text(self, text: str) -> Response:
        return Response([Block(type="text", text=text)], "end_turn", Usage(400, 60))


def _first_text(messages: list) -> str:
    c = messages[0]["content"]
    return c if isinstance(c, str) else " ".join(getattr(b, "text", "") or b.get("text", "") for b in c)


def _email_in(text: str) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    return m.group(0) if m else "customer@example.com"


_ACTION_DRAFTS = {
    "send_email": lambda t: {"to": _email_in(t), "subject": "Re: your message",
                             "body": "[MOCK DRAFT] Thanks for getting in touch. Here is the next step."},
    "book_call": lambda t: {"contact_email": _email_in(t), "when": "next available weekday, 10:00",
                            "duration_minutes": 30, "purpose": "[MOCK] Intro call"},
    "post_content": lambda t: {"channel": "linkedin", "text": "[MOCK DRAFT] Post based on: " + t[:200]},
    "send_invoice": lambda t: {"customer_email": _email_in(t), "amount": 100.0, "currency": "USD",
                               "description": "[MOCK] Invoice for work completed"},
    "issue_refund": lambda t: {"customer_email": _email_in(t), "amount": 10.0, "currency": "USD",
                               "reason": "[MOCK] Refund request"},
    "spend_budget": lambda t: {"channel": "meta_ads", "amount": 50.0, "currency": "USD",
                               "purpose": "[MOCK] Test campaign"},
}
