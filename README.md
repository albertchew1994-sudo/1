# Claude Code Skills

Custom skills, subagents and plugins for Claude Code. Open this folder in Claude Code (or copy
`.claude/` into another project, or into `~/.claude/` to use them everywhere).

## Skills that live in this repo

| Skill | What it does | Path |
|---|---|---|
| **google-maps-scraper** | Business leads from Google Maps (browser scraper or official Places API) → CSV/JSON | `.claude/skills/google-maps-scraper` |
| **agency-agents** | A virtual marketing agency: 8 specialist subagents plus an orchestration playbook | `.claude/skills/agency-agents`, `.claude/agents/agency-*.md` |
| **social-media-suite** | LinkedIn, Instagram, Facebook and Xiaohongshu (XHS) posts, calendars and repurposing | `.claude/skills/social-media-suite` |
| **open-seo** | Free SEO audits (script), keyword research, content briefs, schema, local SEO | `.claude/skills/open-seo` |
| **free-llm-apis** | Pick a free LLM provider and set up its key (copied from [mnfst/awesome-free-llm-apis](https://github.com/mnfst/awesome-free-llm-apis), CC0) | `.claude/skills/free-llm-apis` |
| **omniroute** | Install and run the OmniRoute gateway; points Claude Code and other tools at free or cheaper models | `.claude/skills/omniroute` |

## The 25 from the GitHub list

Most of these are Claude Code **plugins**. They are not copied in here: `.claude/settings.json`
registers each one's GitHub marketplace and switches it on, so Claude Code installs the real,
up-to-date version from its author when you open this folder.

| # | Name | Source | How it's added | State |
|---|---|---|---|---|
| 1 | Ponytail | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | plugin | on |
| 2 | Unslop | [heydamir/unslop](https://github.com/heydamir/unslop) | plugin | on |
| 3 | EGM (Elephant-Goldfish Model) | [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model) | plugin | on |
| 4 | Agent Reach | [Panniantong/Agent-Reach](https://github.com/Panniantong/Agent-Reach) | its own installer, see Setup | install once |
| 5 | CC Setup | `claude-code-setup` in Anthropic's official marketplace | plugin | on |
| 6 | Higgsfield | [higgsfield-ai/skills](https://github.com/higgsfield-ai/skills) | plugin | on |
| 7 | HyperFrames | `hyperframes` in the official marketplace | plugin | on |
| 8 | Blender MCP | [ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender) | plugin (MCP server) | on |
| 9 | Playwright MCP | `playwright` in the official marketplace | plugin (MCP server) | on |
| 10 | Karpathy Skills | [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | plugin | on |
| 11 | Security Audit | [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) | already in your Claude account (same files) | on everywhere |
| 12 | Graphify | [Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify) | plugin (skill, MCP server, hooks) | on |
| 13 | Lemo Opuscar | [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) | plugin | on |
| 14 | Last 30 Days | [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) | plugin | on |
| 15 | OmniRoute | [cheaper-inference/OmniRoute](https://github.com/cheaper-inference/OmniRoute) | `omniroute` skill in this repo | on |
| 16 | Everything Claude Code | [affaan-m/ECC](https://github.com/affaan-m/ECC) | plugin, registered | **off**, see below |
| 17 | Matt Pocock Skills | `mattpocock-skills` in the official marketplace | plugin | on |
| 18 | REA (Reverse Engineer Anything) | [morluto/rea](https://github.com/morluto/rea) | plugin (installs from npm) | on |
| 19 | Claude SEO | [AgriciDaniel/claude-seo](https://github.com/AgriciDaniel/claude-seo) | plugin | on |
| 20 | Free LLM API | [mnfst/awesome-free-llm-apis](https://github.com/mnfst/awesome-free-llm-apis) | `free-llm-apis` skill in this repo | on |
| 21 | Superpowers | `superpowers` in the official marketplace | plugin | on |
| 22 | Remotion Skills | [remotion-dev/skills](https://github.com/remotion-dev/skills) | its own installer, per video project | install per project |
| 23 | Craft Anything | [storytold/craft-anything](https://github.com/storytold/craft-anything) | MCP server in `.mcp.json` | approve after installing |
| 24 | Claude-Mem | [thedotmack/claude-mem](https://github.com/thedotmack/claude-mem) | plugin, registered | **off**, see below |
| 25 | Caveman | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) | plugin | on, but only when you type `/caveman` |

## Setup on your laptop

1. Open this folder in Claude Code and trust it. Accept the prompts to add the marketplaces and
   install the plugins (or run `/plugin` to see and install them). Restart Claude Code.
2. Install the tools the plugins call:
   - Node.js 22 or newer
   - uv: `winget install --id=astral-sh.uv -e` (Graphify, Blender MCP and Agent Reach need it)
   - Python 3.11 to 3.14 (Claude SEO)
3. One-time setup per tool:
   - **Agent Reach:** `uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip`
     then `agent-reach setup` (it installs its own skill for every project).
     Do **not** run `pip install agent-reach`: that PyPI package is a different project.
   - **Blender MCP:** `uvx mcp-for-blender setup` (installs the Blender add-on), and keep Blender open while you use it.
   - **Higgsfield:** install the Higgsfield CLI and run `higgsfield auth login`. Its install script is for macOS and Linux;
     on Windows follow [higgsfield-ai/cli](https://github.com/higgsfield-ai/cli). Generations use your paid Higgsfield credits.
   - **Claude SEO:** run `/seo setup` once inside Claude Code.
   - **Remotion:** inside a Remotion video project run `npx remotion skills add`
     (outside one: `npx skills add remotion-dev/skills`).
   - **Craft Anything:** install it from its [Releases page](https://github.com/storytold/craft-anything/releases)
     (alpha builds), check it with `craft-anything-cli doctor`, then approve the `craft-anything`
     MCP server when Claude Code asks.
   - **OmniRoute:** ask Claude "set up OmniRoute"; the `omniroute` skill walks through it.

## Switched off on purpose

**Everything Claude Code.** Measured with `claude plugin details`: it loads about **50,100 tokens
into every session** (428 skills, 72 agents, 8 hooks). That is a quarter of the context window
gone before you type, and 428 skill names push your own skills out of the list Claude sees. To try it
anyway, set `"ecc@ecc": true` in `.claude/settings.json`. Better: copy the two or three ECC skills you
actually want into `.claude/skills/`.

**Claude-Mem.** Claude Code already has memory, and you use it. Claude-Mem adds a background worker,
nine hooks that run on every tool call, and extra AI calls (on your usage) to compress each session.
It also ships about two dozen of its author's own workflow skills (release, version-bump, standup,
handoff, "childhood"…) that will grab ordinary requests. To try it anyway, set `"claude-mem@thedotmack": true`.
Do not install its `cmem-pro` sibling: it streams your sessions to a third-party cloud (cmem.ai) under a
non-commercial licence.

**Caveman** is on, but `.caveman.json` sets it to manual. Out of the box it turns caveman speech on
for every reply in every session. Type `/caveman` to turn it on, "stop caveman" to turn it off.

## What the plugins cost

Tokens each one adds to every session before you type anything, from `claude plugin details`:

| Plugin | Always-on tokens |
|---|---|
| Claude SEO | ~5,450 |
| HyperFrames | ~3,950 |
| Higgsfield | ~2,560 |
| Caveman | ~1,990 |
| Matt Pocock Skills | ~1,650 |
| EGM | ~1,140 |
| Superpowers | ~850 (plus what its start-up hook injects) |
| Ponytail | ~830 |
| Lemo Opuscar | ~390 |
| Unslop | ~250 |
| CC Setup | ~140 |
| Graphify | ~120 |
| Karpathy Skills | ~105 |
| Last 30 Days | ~40 |
| Blender MCP, Playwright MCP | ~0 (tools load on demand) |
| REA | not measured (installs from npm) |
| **Total switched on** | **~19,500**, about 10% of a 200k context window |
| Everything Claude Code (off) | ~50,100 |
| Claude-Mem (off) | ~3,280 |

## Before you rely on this

- **Five coding playbooks at once.** Superpowers, Matt Pocock, EGM, Ponytail and Karpathy all tell
  Claude how to plan and write code, and Superpowers (process first) and Ponytail (do the least)
  pull in opposite directions. Use them for a week, keep the one that fits how you work, switch the others off.
- **Duplicates in your Claude account.** You already have account-level copies of caveman, graphify,
  hyperframes and seven Matt Pocock skills (grill-me, grill-with-docs, handoff,
  improve-codebase-architecture, setup-matt-pocock-skills, tdd, triage). The plugins are the fuller
  upstream versions (HyperFrames alone is 21 skills against your 1). Remove the account copies, or the
  same request will match two skills. Your `cc-project-setup` overlaps CC Setup the same way. Your
  `blender-3d` (Python scripts) and Blender MCP (drives a running Blender) are different tools: keep both.
- **Name clashes.** Matt Pocock's `code-review` has the same name as Claude Code's built-in `/code-review`.
  Call his by its full name, `/mattpocock-skills:code-review`.
- **Three SEO stacks.** Claude SEO, your `open-seo` skill with the OpenSEO connector, and the
  marketing plugin's `seo-audit`. Pick one.
- **Graphify runs `uvx` before every file read and search.** Without uv installed you get a hook error on every tool call.
- **Licences.** Lemo Opuscar's style prompts are CC BY-NC 4.0 with an extra grant for making your own
  and client films: client work is fine, reselling or repackaging the styles is not. Unslop is CC BY 4.0.
  This repo is public, so Remotion's skills are installed with Remotion's own command instead of being copied here.
- **Free model tiers often log or train on prompts.** Keep client data off them, and don't route your
  Claude subscription login through OmniRoute.
- **Logged-in scraping.** Agent Reach and Last 30 Days can use your logged-in sessions for some sites,
  and platforms restrict accounts that scrape. Use a secondary account for anything you care about.

## Example prompts

- "Scrape 50 dentists in Kuala Lumpur from Google Maps into a CSV"
- "Act as my agency and build a launch plan for our new skincare line"
- "Turn this blog post into a LinkedIn post, an IG carousel, a FB post and a 小红书 note"
- "Run an SEO audit on https://mysite.com and give me quick wins"
- "What has Reddit and X said about Claude Code plugins in the last 30 days?"
- "Unslop this landing page"
- "Find me a free LLM API with the fastest inference and set it up"
