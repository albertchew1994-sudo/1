---
name: omniroute
description: Set up and troubleshoot OmniRoute, the free open-source (MIT) local AI gateway that gives Claude Code, Codex, Cursor and other tools one OpenAI/Anthropic-compatible endpoint (http://localhost:20128) and routes requests across your subscriptions, API keys, free tiers and local models with automatic fallback and token compression. Use when the user asks to install OmniRoute, route Claude Code through a gateway, combine several AI providers, avoid rate limits, or fix an OmniRoute connection.
---

# OmniRoute

Project: https://github.com/diegosouzapw/OmniRoute (MIT). OmniRoute runs on the user's own
machine; Claude cannot install it inside a cloud session for them. Walk the user through it and
give exact commands.

## Install and start

Requires Node.js 22.22.2+ (22.x) or 24–26.

```bash
npm install -g --ignore-scripts --include=optional omniroute
omniroute                     # starts the gateway + dashboard on http://localhost:20128
```

Docker alternative:

```bash
docker run -d -p 20128:20128 -v omniroute-data:/app/data cheaperinference/omniroute:latest
```

Then in the dashboard (http://localhost:20128):
1. Set a dashboard password.
2. Connect at least one provider (subscription, API key, free tier or local model).
3. **API Keys** → create an OmniRoute key and save it.

Check it works:

```bash
curl http://localhost:20128/v1/models -H "Authorization: Bearer YOUR_OMNIROUTE_KEY"
```

## Connect Claude Code

Easiest: `omniroute run claude --model auto` (or `omniroute launch`), which sets the variables for
that session only. Manual alternative, in `~/.claude/settings.json`:

```json
{
  "env": {
    "ANTHROPIC_BASE_URL": "http://localhost:20128",
    "ANTHROPIC_AUTH_TOKEN": "<your OmniRoute API key>",
    "ANTHROPIC_MODEL": "<provider/model or combo name>"
  }
}
```

Other tools: point any OpenAI-compatible client at `http://localhost:20128/v1`
(`export OPENAI_BASE_URL=http://localhost:20128/v1`). OmniRoute also exposes MCP:
`claude mcp add --transport http omniroute http://localhost:20128/api/mcp/stream`.

## Tell the user plainly

- While a gateway credential is set, their claude.ai plan limits no longer apply; billing and
  terms follow whichever upstream provider handles the request.
- Anthropic does not support routing Claude Code to non-Claude models; quality may drop.
- It is a third-party proxy that sees all prompts and keys. Keep it on localhost, keep it
  updated, and don't expose port 20128 to the internet.
- Respect each provider's terms of service; don't pool or share accounts.

## Troubleshooting

| Symptom | Check |
|---|---|
| Connection refused | Is `omniroute` running? Port 20128 free? |
| 401 | Using the OmniRoute key (not a provider key) as `ANTHROPIC_AUTH_TOKEN` |
| Model not found | `GET /v1/models` and use an exact ID or combo name |
| `/model` picker empty | Set `CLAUDE_CODE_ENABLE_GATEWAY_MODEL_DISCOVERY=1` (only `claude*`/`anthropic*` IDs show) |
| Undo | Remove the `env` block from settings, restart Claude Code |
