# 🤖 Bubs

**Bubs gives your AI a small, token-efficient team, or a whole mini company.** A Manager takes your instruction, splits
it into tasks, picks only the specialists it needs, delegates, checks the work, and reports. A row
of cute bots sits in the corner of your screen and shows who is doing what.

![widget](preview-light.png)

## ⚡ Quick-start skills

| Skill | What it does | Team it calls |
|---|---|---|
| `bubs` | The manager: any multi-step job, any team | whoever the job needs |
| `bubs-idea-check` | GO / PIVOT / NO-GO on an idea: trend, pain, usability, competition, audience | 🔮 📊 |
| `bubs-build-mvp` | Scope → architecture → DB + code → QA → security → working first version | 🧭 📐 🗄️ 💻 🧪 🛡️ ⚖️ |
| `bubs-launch-plan` | Positioning, content, pricing, outreach, call scripts, 2-week launch calendar | 📣 ✍️ 💼 📞 🧾 📜 🎧 |
| `bubs-pitch-deck` | Investor or customer deck, slide by slide, with sourced numbers and speaker notes | 🔮 📊 🧾 💼 ⚖️ |
| `bubs-research-report` | Parallel researchers plus a fact-checker, as a sourced report | 🔎×4 📊 ⚖️ |
| `bubs-code-review` | Multi-angle review where every finding is verified before it's reported | 🧪 🛡️ ⚖️ |
| `bubs-setup` | Install mode, status-line bots, widget, custom roles | — |

In Claude Code they're `/bubs:bubs-idea-check` and so on. You can also just describe what you want.

## 🤖 The team: 23 roles

| Team | Bots |
|---|---|
| **Lead** | 🧠 Captain (manager) |
| **Core helpers** | 🔎 Scout-R researcher · ⚖️ Judge critic · 🧩 Finder skill-scout · 🛠️ Bolt builder · 📡 Watch monitor · 💰 Penny token-economist |
| **Strategy** | 🔮 Oracle idea-analyst · 📊 Lens data-analyst |
| **Product** | 🧭 Compass product-manager · 🎨 Pixel designer |
| **Engineering** | 📐 Blueprint architect · 💻 Dev developer · 🗄️ Schema DB engineer · 🧪 Probe QA tester · 🚀 Pipeline DevOps · 🛡️ Shield security |
| **Growth** | 📣 Buzz marketer · ✍️ Quill content & SEO · 💼 Closer sales · 📞 Ring calling |
| **Operations** | 🧾 Ledger finance · 📜 Lex legal · 🎧 Echo support |

Each role uses the cheapest model that can do its job: Haiku for search, QA, monitoring and support;
Sonnet for building and writing; Opus for the critic, architect, security and legal.

## 👥 Team presets

Pick a team and only those roles are on the table, which means fewer tokens spent considering the rest:

```bash
bubs.py team list                 # see presets
bubs.py team use dev-team         # this project
bubs.py team use startup --global # everywhere
bubs.py team save my-crew --roles researcher,designer,legal --summary "tiny crew"
```

| Preset | Roles |
|---|---|
| `startup` | 🔮 🧭 📐 💻 🗄️ 📣 💼 ⚖️ 🔎 |
| `dev-team` | 🧭 📐 💻 🗄️ 🧪 🚀 🛡️ ⚖️ 🔎 |
| `marketing-agency` | 🔎 📊 📣 ✍️ 🎨 ⚖️ |
| `sales-team` | 🔎 📣 💼 📞 ✍️ ⚖️ |
| `research-lab` | 🔎 📊 ⚖️ 🧩 |
| `launch-ops` | 📜 🧾 🎧 🚀 ✍️ ⚖️ |
| `core` | 🔎 ⚖️ 🧩 🛠️ 📡 💰 |

Or just tell your AI: "use my dev team" or "act like a marketing agency".

## 🏢 Company mode

Give it a product idea and the squad runs like a small startup:

```
use bubs: I want to build AI appointment reminders for dental clinics. judge it, then plan the launch
```

1. **Idea gate first.** 🔮 *Oracle* researches the market trend, user pain, usability, competition and
   feasibility (each scored 1–5 with sources) and classifies the audience: **mass market**, **broad
   segment**, or **sector-specific** (naming the sector). Verdict: GO, PIVOT or NO-GO. A NO-GO stops
   everything before any other team spends a token.
2. **Engineering:** 📐 *Blueprint* (architect) → 🗄️ *Schema* (DB engineer) + 💻 *Dev* (developer) build the MVP slice.
3. **Growth** (in parallel): 📣 *Buzz* (marketing) → 💼 *Closer* (sales pitch, emails, pricing) → 📞 *Ring* (call scripts).
4. **Board report:** ⚖️ *Judge* checks that marketing claims match what was built, and you get one summary.

The audience decides the go-to-market: mass market leans on content and self-serve; a sector gets
trade events, demos to the named buyer, and targeted calls.

> 📞 *Ring* prepares calls (scripts, objection handling, call plans, practice role-play). It doesn't dial.
> Live calling needs a phone service you connect yourself, consented contacts and AI-voice disclosure
> where the law requires it.

## 🧑‍💼 Add your own roles

```bash
bubs.py roles add lawyer --name Lex --emoji 📜 --team strategy \
  --summary "Checks contracts and regulatory risk" \
  --prompt "You are Lex, the legal reviewer. Flag legal risks in ≤6 bullets, naming the law."
```
The role appears in `bubs.py roles list`, in the widget under its team, and as a real Claude Code agent
(`bubs-lawyer`). Roles are plain Markdown cards in `skills/bubs/roles/`. Copy one to
`~/.bubs/roles/` (yours, everywhere) or `.bubs/roles/` (one project) and edit it, or override a
built-in role by reusing its id. `bubs.py roles remove <id>` deletes a custom role.

### How it saves tokens
- **Triage first.** Small requests get no squad at all. Agents are only spawned when a task's steps,
  unknowns and risk add up to enough.
- **Compact briefs.** Each agent gets about 150 tokens: goal, inputs as *paths*, a scope fence, and a
  **capped return format**.
- **Cheapest model that works.** Search, monitoring and ledger roles run on small models. A task only
  moves up a tier after a failed check.
- **Parallel when independent.** Independent tasks are spawned in the same turn.
- **Budget modes.** Past 50% of the budget the squad tightens, and past 85% it stops spawning.
- **Efficiency metric.** `tasks done ÷ (tokens / 10k)` is tracked live and shown in the report and the widget.

## Install

| Where | How | What you get |
|---|---|---|
| **Claude Code** | `/plugin install bubs --marketplace rachitjha20/bubs` | everything: 8 skills, 23 real subagents, live hooks, widget |
| **Claude.ai / Claude desktop** | upload [`dist/bubs.zip`](dist/bubs.zip), then any quick-start zips | the skills; roles run one after another |
| **ChatGPT** | upload [`dist/bubs.zip`](dist/bubs.zip) as a skill, or paste [`chatgpt/custom-gpt-instructions.md`](chatgpt/custom-gpt-instructions.md) into a GPT | the skill or a Custom GPT |
| **Gemini CLI** | `gemini extensions install https://github.com/rachitjha20/bubs` | both skills plus a context file |
| **Cursor, Copilot, Codex, Windsurf, Cline, OpenCode, Amp…** | `npx skills add rachitjha20/bubs` | both skills, in each tool's skills folder |

### Claude Code (recommended)
In a Claude Code session:
```
/plugin install bubs --marketplace rachitjha20/bubs
```
On older versions:
```
/plugin marketplace add rachitjha20/bubs
```
```
/plugin install bubs@bubs
```
Then run `/bubs:bubs-setup` once. It asks how GitHub skill installs should work (ask, trusted or direct),
turns on the status-line bots, and shows you the corner widget. Start working with `/bubs:bubs` or a quick-start skill like `/bubs:bubs-idea-check`,
or just ask for a squad, a team or a company.

Prefer plain files instead of a plugin? `./install.sh` copies the skills and agents into `~/.claude`
(`--project` for this project only, `--install-mode=ask|trusted|direct`).

### Claude.ai and the Claude desktop app
Settings → Capabilities: turn on **Code execution and file creation**. Then Customize → Skills → **+** →
**Upload a skill** → choose `dist/bubs.zip`. Then upload any quick-start skills you want
(`dist/bubs-idea-check.zip`, `dist/bubs-build-mvp.zip`, …). They rely on `bubs`, so upload that one first.
There are no subagents here, so the Manager plays each role in turn, still briefing each one tightly.

### ChatGPT
If your plan has Skills: Skills → Create → **Upload from your computer** → `dist/bubs.zip`.
Otherwise make a Custom GPT and paste [`chatgpt/custom-gpt-instructions.md`](chatgpt/custom-gpt-instructions.md)
into its Instructions. **Codex CLI:** `npx skills add rachitjha20/bubs -a codex`.

### Gemini CLI
```bash
gemini extensions install https://github.com/rachitjha20/bubs
```
Gemini web (Gems) has no skills, so paste the ChatGPT instructions file into a Gem.

### Cursor, GitHub Copilot, Windsurf, Cline and other agentic IDEs
```bash
npx skills add rachitjha20/bubs
```
This uses the open [Agent Skills](https://agentskills.io) format. Pick tools with `-a cursor -a github-copilot`, and
install for all your projects with `-g`. Needs Node 22.20+. *(Not yet tested end to end from this repo.)*

### Any other agent framework
`skills/bubs/SKILL.md` and `skills/bubs/roles/*.md` are plain Markdown. Load SKILL.md as the
manager's system prompt and each role card as a subagent prompt.

## The corner UI

```bash
python3 <skills folder>/bubs/scripts/bubs.py serve      # or ask: "start the bubs widget"
```
Open http://localhost:8765. Bots hop and show typing dots while working, look up while thinking, doze
with a "z" when idle, smile when done, and get ✗ eyes on error. Click them for the panel: goal,
tokens, tasks and efficiency, plus each agent's current task and spend.

Put it on **any** page (a dashboard, your app's dev build):
```html
<script src="http://localhost:8765/bubs-widget.js" data-src="http://localhost:8765/status.json"></script>
```
Options: `data-position="bottom-left|top-right|top-left"`. Opened as a plain file, it runs a demo.

In the **Claude Code terminal**, the bots also appear in the status line:
```
🧠● 🔎✓ ⚖️✓ 🛠️●  ▰▰▱▱▱▱▱▱▱▱ 9.6k/40.0k  ⚡1.04  ✓1/2
```

## CLI reference (`skills/bubs/scripts/bubs.py`, Python standard library only)
```
task add "title" --agent X [--id T1] [--deps T0] [--key K] [--side-effects] [--max-attempts N] [--deadline S]
task start|done|cancel|heartbeat T1      lifecycle (start respects dependencies)
task fail T1 [--retry] [--category C]    bounded retries with failure categories
task reconcile T1 --outcome done|not-done|failed   a human resolves an interrupted task
task verify T1 --by critic --pass --evidence REF   independent check (not the task's own agent)
task verify T1 --by critic --fail --reason R       opens one correction task T1.c1 (bounded)
task approve|deny T1                     let a correction that repeats side effects run, or not
task list | task show T1                 ledger views (show includes the task's journal)
recover                                  handle crashed, expired or overdue tasks
events [--task T1]                       append-only execution journal (.bubs/events.jsonl)
project [fork]                           stable project id (survives moves; git-aware)
memory add "…" --kind decision [--scope project|captain|agent:<id>] [--by human|<agent>]
memory list | show | supersede | stale   append-only project memory; user decisions can't be overridden by agents
memory versions | confirm <id>           context versions; a human requirement change flags agents' old beliefs
agent select --capability coding,review  smallest set of roles for the job
agent spawn --role R --task T            reuse / restore / create a session (limits enforced, no duplicates)
agent checkpoint|shutdown|idle|fail S    lifecycle; shutdown never drops an unfinished task
brief T2 [--session S] [--budget 1500]   compact startup briefing (16 sections, ledger + memory, capped)
agent report S --task T --status done …  structured completion report (unverified; wakes the Captain)
event emit TYPE | dispatch | wake list   events → one batched wake request (none/outbox delivery)
captain wake | decide | sleep --ack      the Captain's event-driven cycle
setup --waker claude-hook|claude-headless  how a sleeping Captain wakes (headless spends tokens; capped)
dispatch --watch 60                      optional lightweight dispatcher loop
report [--json]                          one-line Bubs report / full JSON
roles list [--all] | add | remove | sync manage roles; sync writes Claude Code agent files
team list | show | use <name> | save     team presets (--global for everywhere)
setup --install-mode M | --statusline    one-time setup
config [set key value]                   install_mode, trusted_owners, budget, team
skills search "kw" | install repo path   find / install GitHub skills (mode-gated, commit-pinned)
serve [--port 8765]                      corner widget
statusline | hook                        used by Claude Code
```

## Reliability

State is written atomically with a backup, so a crash can't corrupt it. Corrupt files are
quarantined, not overwritten. Every task has a validated lifecycle with capped retries, dependencies,
leases and deadlines, and every change lands in an append-only journal with secrets redacted.
Interrupted work that may have side effects goes to a human instead of being re-run. Work counts as
**verified** only when a different agent (or you) checks it and names the evidence. Failed checks
become a bounded number of linked correction tasks, then escalate to you. Details:
[docs/v2/RELIABILITY.md](docs/v2/RELIABILITY.md). V1 names (`squad.py`, `SQUAD_DIR`, `.squad/`) still
work.

## Development

```bash
python3 -m unittest discover -s tests   # 213 deterministic tests, offline, about 2 min
```
```bash
tools/build.sh                          # regenerate agents and reproducible zips, validate the plugin
```
See [AGENTS.md](AGENTS.md) and [docs/v2/](docs/v2/).

## Skill installs: you choose how much control
Setup asks once (change it any time with `bubs.py config set install_mode <mode>`):

| Mode | What happens after the Critic reviews a skill |
|---|---|
| `ask` | Always shows you the pick and the review, then waits for your OK. Full control. |
| `trusted` (default) | Installs straight away if it passes and comes from a trusted owner (`anthropics`, `openai`, …); otherwise asks. |
| `direct` | Installs straight away whenever it passes. |

A failed review always blocks the install. Installs are pinned to an exact commit, recorded in
`.bubs-source`, and fetched with `git clone` (falling back from the GitHub API). Edit the trusted list
with `bubs.py config set trusted_owners anthropics,openai,yourorg`. The widget server binds to
`127.0.0.1` only.

## Layout
```
.claude-plugin/                     Claude Code plugin + marketplace manifests, icon
gemini-extension.json, GEMINI.md    Gemini CLI extension
skills/bubs/SKILL.md         manager protocol
skills/bubs/teams.json       team presets
skills/bubs-*/               quick-start skills + setup (Agent Skills format, works everywhere)
skills/bubs/roles/*.md       role cards: 23 built-in; edit or add your own
skills/bubs/references/      company mode, delegation patterns, token playbook (loaded on demand)
skills/bubs/scripts/bubs.py ledger, hooks, status line, widget server, skill scout, roles, setup
skills/bubs/ui/              bubs-widget.js (embeddable) + widget.html
skills/bubs-setup/                  one-time setup skill
claude-agents/                      generated Claude Code subagents (tools/build.sh)
dist/                               upload zips for Claude.ai and ChatGPT (tools/build.sh)
chatgpt/                            Custom GPT / Gem instructions
evals/                              test cases used to benchmark the skill
examples/                           a full company-mode run (WhatsApp ordering for restaurants in India)
install.sh                          manual Claude Code installer
```
After editing roles or the skill, run `tools/build.sh` to regenerate the agents and zips.

## License

[Apache 2.0](LICENSE)
