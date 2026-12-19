---
name: omniroute
description: Install, run and operate OmniRoute, the self-hosted OpenAI-compatible AI gateway that routes one endpoint (localhost:20128/v1) across hundreds of providers with free-tier fallback. Use when the user asks for OmniRoute by name, wants Claude Code, Codex or another coding tool pointed at free or cheaper models through one local endpoint, or wants to manage OmniRoute providers, routing combos, API keys, budgets or its MCP server.
---

# OmniRoute

OmniRoute is a gateway you run yourself, not a model. Claude drives it through its CLI
(`omniroute ...`) or its REST API on `http://localhost:20128`. Source:
[cheaper-inference/OmniRoute](https://github.com/cheaper-inference/OmniRoute) (MIT).

Pair it with the `free-llm-apis` skill: that one picks a free provider and gets the key,
this one plugs the key into OmniRoute and routes traffic through it.

## Quick start

1. Check Node: `node --version` must be 22.22.2+ (22.x) or 24 to 26. Otherwise use Docker.
2. Install, one of:
   - `npm install -g --ignore-scripts --include=optional omniroute`
   - `docker run -d -p 20128:20128 -v omniroute-data:/app/data cheaperinference/omniroute:latest`
3. Start it: `omniroute`, then open `http://localhost:20128`, set a password,
   connect a provider and create an OmniRoute API key (shown once: tell the user to save it).
4. Test: `POST http://localhost:20128/v1/chat/completions` with `"model": "auto"`;
   `GET /v1/models` lists what the key can reach.
5. Connect a coding tool:
   - One run of Claude Code through OmniRoute: `omniroute run claude --model auto`
   - Permanent: `omniroute configure claude` (this rewrites `~/.claude/settings.json`;
     say so and get the user's go-ahead before running it).
   - Give Claude Code the OmniRoute toolset over MCP:
     `omniroute mcp enable --transport streamable-http`, then
     `claude mcp add --transport http omniroute http://localhost:20128/api/mcp/stream --header "Authorization: Bearer <key-with-manage-scope>"`

## Guardrails

- Keys go in the dashboard or environment variables, never in chat, code or a commit.
- Use API keys and genuine free tiers. Do not route a personal Claude.ai or ChatGPT
  subscription login through it, or share one subscription across people: that can break
  the provider's terms and get the account suspended.
- Free tiers often log or train on prompts. Keep client data and personal data off them.
- `omniroute configure ...` overwrites another tool's config: back the file up first.

## Detailed guides (fetch on demand)

OmniRoute publishes one generated guide per area. Fetch only the one the task needs from
`https://raw.githubusercontent.com/cheaper-inference/OmniRoute/main/skills/<id>/SKILL.md`:

| Task | `<id>` |
|---|---|
| First-time setup, env vars, autostart | `cli-setup` |
| Start/stop server, daemon, port | `cli-serve` |
| Add/test providers, rotate keys | `cli-providers` (CLI) or `omni-providers` (API) |
| Routing combos and fallback chains | `cli-routing` or `omni-combos-routing` |
| List and resolve models | `cli-models` or `omni-models` |
| Authenticate REST calls | `omni-auth` |
| Chat, embeddings, images, audio endpoints | `omni-inference` |
| OmniRoute API keys, scopes, spend limits | `omni-api-keys`, `omni-budget` |
| Usage, cost and logs | `cli-cost-usage`, `omni-usage-logs` |
| Health, circuit breakers | `cli-health`, `omni-resilience` |
| Token compression (RTK, Caveman) | `omni-compression` |
| MCP server | `omni-mcp` |

The full catalog is in `skills/README.md` in the same repository.
