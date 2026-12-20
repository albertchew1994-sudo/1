# agentco: the 53-agent and 137-agent companies, on your laptop

These are working versions of the two boards: "53 AI agents running a zero human company" and "137 AI agents run this entire company".

- **53-agent board:** an AI CEO plus four chiefs (CMO, CRO, COO, CFO), with 12 agents under each chief.
- **137-agent board:** a router that hands work to seven teams (Sales 22, Customer 14, Back Office 18, Marketing 23, Operations 19, Deals 24, Intelligence 17).

**Nothing goes out without your yes.** Agents can read, think, update the CRM and hand work to each other. Anything that touches the outside world goes into an approval queue: emails, posts, call bookings, invoices, refunds and ad spend. You approve or reject each one from the dashboard or the command line.

## Read this first

- **The 137 board names only 26 roles.** The other 111 were invented to reach the headcount. The dashboard shows them in grey italics, and `agentco agents` marks them `[invented]`. Rename, rewrite or delete them freely.
- **Agents know nothing about your business until you tell them.** Fill in the four pages in `knowledge/` (SOPs, brand voice, price book, contracts). Agents are told not to quote anything that isn't in them.
- **Mock mode is on at first.** A fake model routes tasks by keyword and writes placeholder drafts. This lets you see the whole system work for free. Its routing is often wrong, and its drafts are not real work.
- **Approving a payment does not move money.** Approved invoices, refunds and ad spend are written to `outbox/`, and you finish them in your own payment or ads app. Approved emails are saved as `.eml` files, or sent over SMTP if you set it up. Approved posts and calls also land in `outbox/`.
- **More agents is not better.** Each hand-off is another chance for a mistake. That is why the hand-off chain is capped at 2.

## Install on Windows

1. Install Python 3.10 or newer from https://www.python.org/downloads/. Tick **"Add python.exe to PATH"**.
2. Get this folder onto your laptop: `git clone` the repository, or download it as a ZIP and unzip it.
3. Double-click **`install-windows.bat`**. It:
   - creates `.venv`,
   - installs the package,
   - runs the tests,
   - sets up both companies in `%USERPROFILE%\agentco-53` and `%USERPROFILE%\agentco-137`.
4. Double-click **`start-53.bat`** or **`start-137.bat`**. The dashboard opens at http://127.0.0.1:8753/ (53) or http://127.0.0.1:8737/ (137).

On Mac or Linux:

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest -q
.venv/bin/agentco --home ~/agentco-53 init --company 53
.venv/bin/agentco --home ~/agentco-53 dashboard --port 8753
```

## Go live with Claude

1. **Sign in once.** Run `ant auth login` (the browser sign-in for a Claude Console account; no key to copy). The other option is to set an `ANTHROPIC_API_KEY` environment variable. Never paste a key into a chat.
   - If you use Claude Code and it warns that its own `/login` is expiring, run `/login` there first.
2. **Fill in `knowledge/`** in the company folder, and the `business` block in `settings.json` (name, offer, currency).
3. **Turn on live mode.** In `settings.json`, set `"mock": false`.
4. **Check the setup.** Run `agentco --home %USERPROFILE%\agentco-53 doctor`.

How it calls the API:

- Model `claude-opus-5-5`, with adaptive thinking.
- Effort is `medium` for the router and `low` for agents. Raise it in `settings.json` if quality isn't good enough.
- Prompt caching is on.
- **Refusal fallbacks are on.** If the model declines a request for policy reasons, the API retries it on a default fallback model. If that also declines, the task is marked failed for you to handle yourself.

## Daily use

| What | Command (add `--home <folder>`) |
|---|---|
| Give it a task | `agentco task "Draft a reply to jamie@example.com about pricing"` |
| Give it to one agent directly | `agentco task "..." --agent cfo.invoicer` |
| Process files dropped in `inbox/` | `agentco inbox` |
| See what needs your yes | `agentco approvals` |
| Approve / reject | `agentco approve 3 4` / `agentco reject 5` |
| Scoreboard and today's API cost | `agentco score` |
| Morning page (free, no API) | `agentco morning` (written to `outbox/`) |
| Keep running in the background | `agentco loop --every 300` |
| Dashboard, with a background worker | `agentco dashboard` |
| CRM and cash | `agentco crm add --email ... --stage proposal --value 4000`, `agentco payment --customer ... --amount 250` |
| List every agent | `agentco agents` |

## Limits that stop runaway cost

These are set in `settings.json`. When a limit is hit, the task stops and is logged; nothing crashes.

| Setting | Default | What it stops |
|---|---|---|
| `max_turns_per_task` | 8 | An agent looping on one task |
| `max_handoff_depth` | 2 | Agents passing work around in circles |
| `daily_call_limit` | 300 | Too many API calls in a day. Tasks wait until tomorrow. |
| `daily_token_limit` | 1,500,000 | Too much spend in a day |
| `max_money_per_action` | 5,000 | Any invoice, refund or ad spend draft above this is refused |

**Cost (an estimate, not a measurement).** A routed task usually takes 2 to 5 API calls. Expect very roughly US$0.05 to US$0.30 per task at list price. Run 10 real tasks, then check `agentco score` for your own number.

## Safety model

- Inbox text is treated as data. Agents are told to ignore instructions hidden in emails. The approval queue is the real protection: even a fooled agent can only make a draft.
- Each agent can draft only the actions its role allows. A Writer cannot draft a refund.
- The dashboard listens on 127.0.0.1 only. Every button needs a secret token that changes on each start, and requests whose Host is not localhost are refused, so other websites cannot click Approve for you.
- An approval runs once. Approving the same item twice does nothing.

## Optional: send approved emails over SMTP

Set these environment variables before starting:

- `AGENTCO_SMTP_HOST`
- `AGENTCO_SMTP_PORT` (default 587)
- `AGENTCO_SMTP_USER`
- `AGENTCO_SMTP_PASSWORD`
- `AGENTCO_SMTP_FROM`

For Gmail, use an app password. Without SMTP, approved emails are saved as `.eml` files that you open and send yourself.

## Files

```
agent-company/
  agentco/companies/*.json   the two rosters (edit to change agents)
  agentco/runner.py          router + agent loop + limits
  agentco/tools.py           what agents can do; outward tools only queue approvals
  agentco/approvals.py       the "needs your yes" queue and what happens on approve
  agentco/dashboard.py       local web dashboard
<company folder>/
  settings.json  knowledge/  workflows/<team>/<agent>.md  inbox/  outbox/  agentco.db
```

**Another option: Managed Agents.** If you'd rather not keep a laptop running, Anthropic can host the agent loop and its sandbox for you. That service is in beta and bills session time on top of tokens. This project runs everything on your own machine instead.
