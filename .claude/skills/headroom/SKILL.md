---
name: headroom
description: Set up and use Headroom, the open-source context-compression layer for AI agents (headroom-ai) that shrinks tool outputs, JSON, code and long prompts before they reach the model to cut token use and stay under context limits. Use when the user asks to install Headroom, "wrap" Claude Code with it, reduce token usage or costs, compress context, add the Headroom MCP tools, or check their savings.
---

# Headroom

Project: https://github.com/headroomlabs-ai/headroom · Docs: https://docs.headroomlabs.ai

Headroom runs on the user's machine as a local proxy, an agent wrapper, an MCP server or a
Python/TypeScript library. Give the user the commands for the mode they need.

## Install

```bash
uv tool install --python 3.13 "headroom-ai[all]"   # recommended: CLI in its own env
# or
pip install "headroom-ai[all]"                     # Python, includes the `headroom` CLI
npm install headroom-ai                            # TypeScript SDK only (no CLI)
```

## Pick a mode

| Goal | Command |
|---|---|
| Compress everything Claude Code sends | `headroom wrap claude` (launch Claude Code this way each time) |
| Extras for Claude Code | `--memory` (cross-agent memory), `--code-graph`, `--code-memory serena` |
| Give Claude compression tools instead | `headroom mcp install` → tools `headroom_compress`, `headroom_retrieve`, `headroom_stats` |
| Any app, zero code changes | `headroom proxy --port 8787`, then point the app's base URL at it |
| Turnkey local setup | `headroom deploy` |
| Undo | `headroom unwrap claude` |

In your own code:

```python
from headroom import compress
result = compress(messages, model="claude-sonnet-5-5")
# send result.messages; result.tokens_saved, result.compression_ratio
```

## Verify and measure

```bash
headroom doctor       # confirms traffic is routing through Headroom
headroom perf         # benchmark
headroom dashboard    # live token savings (proxy must be running)
```

`headroom learn` mines failed sessions and writes corrections to `CLAUDE.local.md`; review what
it writes before keeping it.

## Notes for the user

- Compressed originals are stored locally; the model can call `headroom_retrieve` to get the
  full text back, so compression is reversible.
- `headroom wrap` is session-scoped: the proxy it starts stops when no wrapped agent is running.
- For third-party OpenAI-compatible providers pass `--openai-api-url <provider URL>`, otherwise the
  provider key is sent to OpenAI and rejected with 401.
- If outputs look wrong (missing details from tool results), test once with `headroom unwrap claude`
  to see whether compression is the cause.
