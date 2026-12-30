# Agency: a multi-agent marketing team on Claude Managed Agents

Give it a client brief. A lead agent plans the work, hands research, copy and numbers to three
specialists running in parallel, checks what comes back, and writes the deliverables. A separate
grader scores them against a rubric and sends them back for revision until they pass.

```
                  brief + rubric
                        |
                        v
              +-------------------+        grader (independent context)
              |   Agency lead     | <----- scores the deliverables against
              |   Opus 5.6, high  |        rubrics/default.md, up to N rounds
              +-------------------+
            /           |           \          shared filesystem:
           v            v            v         /mnt/session/work/   (research, analysis)
 +--------------+ +------------+ +------------+ /mnt/session/outputs/ (deliverables)
 |    Market    | |  Creative  | |  Analyst   |
 |  researcher  | | Sonnet 5.6 | | Sonnet 5.6 |
 |  Haiku 5.5   | | copy,      | | every      |
 |  web, no     | | social,    | | number,    |
 |  shell       | | concepts   | | via code   |
 +--------------+ +------------+ +------------+
```

For big briefs (more than five competitors, more than twenty posts) the lead starts a **workflow
run**: many copies of the specialists work through the items in phases, in the background.

## Why four agents and not eight

The repo's `.claude/agents/` has eight personas. As separate API agents, that would be eight
prompts on the same model, and every hand-off costs a round trip, a re-briefing and lost context.
A split earns its place only when it buys something:

| Split | What it buys |
|---|---|
| Market researcher | Reading the web is most of the tokens; Haiku 5.5 does it at a fraction of Opus's price, and its pages never fill the lead's context. It is the only agent that reads the web, and it has no shell. |
| Analyst | The only worker with a shell, so every number is computed, not written from memory. |
| Creative | No web and no shell: it works only from sources the lead has checked. |
| Lead | Strategy, project management and QA stay in one head, the one that sees the whole brief. It has a shell but no web tools, and asks the researcher to spot-check a source. |

The strategist and project manager live inside the lead; SEO research goes to the researcher and
content briefs to the creative; performance and data go to the analyst; design becomes design
briefs from the creative. Add a fifth agent only when a run shows a gap the four can't fill.

## Set up

```sh
make install                      # anthropic SDK, pyyaml, pytest
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

1. **Know the network.** `environments/agency-cloud.yaml` uses `unrestricted` networking: research
   reaches any site, and so does the sandbox's shell. Keep secrets and confidential client files out
   of briefs. `run.py` reminds you on every run. The file's comment shows how to lock it to a list
   of sites instead.
2. **Check, then create the agents:** `make plan` (dry run), then `make apply`. This writes
   `claude-lock.json`; commit it so the next apply updates the same agents instead of making new ones.
3. **Run a brief:** `make run` (uses `briefs/example-launch.md`) or `python3 run.py path/to/brief.md`.

Deliverables land in `out/<session id>/`. The script prints a Console link to watch every thread live.

To change an agent, edit its file and run `make apply` again. Never create agents in code per run.

## What it costs and what keeps it safe

- **Budget:** every session has a hard cap, `--budget-usd` (default $10). At the cap the session
  pauses; continue with `python3 run.py --resume <session id> --raise-budget-usd 25`.
- **Async tools are on:** the agents keep working while slow tool calls run. They can add runtime
  cost, and calls already running can take a session a little past its budget. An approval holds
  only its own call, not the agent. Turn them off with `--no-async-tools`.
- **Dynamic workflows are on:** every agent in a run uses tokens, which is why the budget matters.
  Turn them off by setting `workflows: {type: disabled}` in `agents/agency-lead.md` and re-applying.
- **Approvals:** every tool runs under the `auto` policy, where the server allows, denies or asks.
  On a terminal you are asked; with no terminal (`--approve deny`, or CI) every question is denied.
- **Prompt injection:** networking is `unrestricted`, so a hostile page could try to get an agent
  to send session files out. No agent both reads raw web pages and has a shell: the researcher
  reads the web with no shell, and the lead and analyst have a shell with no web tools. A test fails
  if that ever changes. Every prompt treats pages and reports as material, not instructions. That
  narrows the risk without closing it: the researcher's `web_fetch` can still reach any URL, and
  a page quoted in a report still reaches the shells. Keep secrets, credentials and confidential
  client files out of sessions.
- **Data retention:** Claude Opus 5.6 needs 30-day data retention. Under zero data retention,
  change the lead to `claude-opus-5-5`.

Exit codes, for scripts and CI: `0` passed the rubric, `1` session failed, `2` finished but did not
pass the rubric, `3` paused at the budget, `4` this script's time limit (the session keeps running),
`5` configuration error.

## Tests

`make test` runs 54 offline tests, no API key needed: the agent files are linted (roster paths, one
level of delegation, tool boundaries, the workflow prompt line), and the client logic is run against
a fake API (stop rules, approvals, reconnect without double-handling, budgets, safe file names).

## Not proven yet

- **Nothing here has run against the live API.** The first real run is the real test. Start with
  `--budget-usd 3` and the example brief.
- **The rubric is a starter.** Rewrite it around what your clients actually reject.
- **Effort levels and models are starting points.** Tune them against 5-10 real past briefs with
  known-good answers, scored by the same rubric: that set is your eval. Without it you can't tell
  whether a change helped.
