<div align="center">

<img src="media/pip.svg" width="140" alt="Pip, the Bubs Captain: a plump coral bird in a navy captain's cap">

# Bubs

### Your AI, with a team behind it.

**One assistant becomes a squad, or a whole mini company.** A Captain plans, picks the
smallest team that can do the job, briefs each specialist in ~150 tokens, verifies the work with
someone *else*, remembers what matters, and goes to sleep when there's nothing to do.

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache_2.0-7c5cff)](LICENSE)
[![Python 3](https://img.shields.io/badge/python-3-1fb6ff)](skills/bubs/scripts/bubs.py)
[![Dependencies: 0](https://img.shields.io/badge/dependencies-0-2ecc71)](AGENTS.md)
[![Tests: 1095](https://img.shields.io/badge/tests-1095_deterministic-ff5c8a)](tests/)
[![Claude Code plugin](https://img.shields.io/badge/Claude_Code-plugin-f5c400)](#-install)

[What it can do](#-what-it-can-do) · [Demo](#-watch-the-demo) · [Install](#-install) · [Bubs app](#-the-bubs-app-the-team-on-any-model) · [What happens](#-what-actually-happens) · [The team](#-the-team-31-roles) ·
[Website audits](#-website-audits-that-close-the-loop) · [Company mode](#-company-mode) · [Under the hood](#-under-the-hood-an-agent-os) ·
[Tokens](#-where-the-tokens-really-go) · [Evals](#-evaluation-and-testing) · [Docs](docs/v2/) · [Website](https://bubs.getarq.in)

<br>

<img src="media/bubs-team.svg" width="720" alt="The Bubs team at work, animated: Pip the Captain plans, a researcher searches the web, a developer types, the critic checks, a writer drafts and the finance bot finishes">

<sub>Pip is the Captain and the mascot; each specialist is a small bot that acts out what its role is doing, here, in Bubs Desktop and in the Bubs app's live team view.</sub>

<br><br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="preview-dark.png">
  <img src="preview-light.png" width="720" alt="The Bubs corner widget: cute bots showing who's doing what">
</picture>

<sub>The squad lives in the corner of your screen. Bots hop while they work, doze when idle, and smile when they're done.</sub>

</div>

---

## 🎥 Watch the demo

<div align="center">

<a href="https://github.com/rachitjha20/bubs/blob/media/bubs-demo.mp4"><img src="https://raw.githubusercontent.com/rachitjha20/bubs/media/demo-poster.png" width="720" alt="Bubs demo video: how to install it, what happens when you ask, the roles (23 when it was recorded, 31 now), quick-start skills, company mode and the widget"></a>

<sub>Two minutes, captioned, no sound: install, a request from triage to verified, the team, quick-start skills, company mode and the widget. <a href="https://github.com/rachitjha20/bubs/blob/media/bubs-demo.mp4">Play the video</a>.</sub>

</div>

---

## ✨ What it can do

| | What you get | More |
|---|---|---|
| **Triage before teams** | small questions get no squad; a team appears only when the steps, unknowns and risk add up to one, and the Captain picks the fewest of 31 roles | [What happens](#-what-actually-happens) · [The team](#-the-team-31-roles) |
| **Checked by someone else** | an agent's "done" is only a claim; *verified* needs a different role and evidence, and a failed check opens one bounded correction | [Under the hood](#-under-the-hood-an-agent-os) |
| **Memory that lasts** | decisions, findings and failed approaches survive sessions and go stale when you change your mind; notes that arrive inside a project folder need your approval first | [Memory](docs/v2/MEMORY.md) |
| **Small briefs, visible cost** | each specialist gets a short brief under a token cap; real tokens per task, and budget modes that tighten at 50% and tell the Captain to stop spawning at 85% (an instruction, not a hard block) | [Tokens](#-where-the-tokens-really-go) |
| **11 quick-start skills** | idea check, MVP build, grow a company, launch plan, pitch deck, research report, code review, website audit, discovery, animated site, setup | [Skills](#-quick-start-skills) |
| **Company mode** | strategy, finance, product, tech, marketing, sales, success, ops and people plan together, ending in a board report and a 90-day plan | [Company mode](#-company-mode) |
| **Safe skill installs** | Finder looks for an existing skill on GitHub, Judge reviews it, and by default you approve each install, pinned to an exact commit | [Installing skills](#-installing-other-skills-safely) |
| **The Bubs app** | the same roles on your own computer with 9 cloud AI services, Ollama, LM Studio or any OpenAI-compatible server, your files (PDF, Word, Excel, PowerPoint), local memory, cost caps, tools with permission, a web app, an API and Docker | [Bubs app](#-the-bubs-app-the-team-on-any-model) |
| **Bubs Desktop** (Linux beta) | the squad as a small floating window above your other apps, live from the plugin or the app | [desktop/](desktop/) |
| **Evaluated in public** | five evaluation rounds and the test suite, with failures and open bugs next to the wins | [Evaluation](#-evaluation-and-testing) |

---

## ⚡ Install

**Claude Code.** In a session, run:

```
/plugin install bubs --marketplace rachitjha20/bubs
```

Then run `/bubs:bubs-setup` once, and just ask: *"use bubs to build me a CSV summarizer with tests"*.

You install it once, for your whole account, not per project. Two or three Claude Code sessions in
different folders can each run a Bubs job at the same time: each keeps its own `.bubs` folder, and
[Bubs Desktop](desktop/README.md) finds them all by itself (`bubs.py projects` lists them too).

<details>
<summary><b>Every other platform</b>: Claude.ai, ChatGPT, the Gemini app, Gemini CLI, Antigravity CLI, Cursor, Copilot, Codex, Windsurf, Cline…</summary>

| Where | How | What you get |
|---|---|---|
| **Claude Code** | `/plugin install bubs --marketplace rachitjha20/bubs` (older: `/plugin marketplace add rachitjha20/bubs`, then `/plugin install bubs@bubs`) | everything: 11 skills, 31 real subagents, hooks, status line, widget |
| **Claude.ai / desktop** | Settings → Capabilities → *Code execution* on; Customize → Skills → **Upload** [`dist/bubs.zip`](dist/bubs.zip), then any quick-start zips | the skills; roles run one after another |
| **Bubs V2 (runtime-aware)** | [`bubs-v2/`](bubs-v2/) and [`dist/bubs-v2-skill.zip`](dist/bubs-v2-skill.zip): ChatGPT Skills or Custom GPT, the Gemini app's skills, Gemini CLI or Antigravity CLI, the OpenAI API (with a small runner), Claude Code, Codex and any other assistant that takes a skill or instructions plus files; see [`bubs-v2/README.md`](bubs-v2/README.md) | the V2 skill |
| **Bubs app (local, any model)** | [`bubs-app/`](bubs-app/) or [`dist/bubs-app-2.0.0b12.zip`](dist/bubs-app-2.0.0b12.zip): `python3 -m bubs_core setup`; works with OpenAI, Anthropic, Gemini, Mistral, DeepSeek, xAI (Grok), Groq, OpenRouter, Together, Ollama, LM Studio or any OpenAI-compatible server; see [`bubs-app/README.md`](bubs-app/README.md) | the same roles with local memory, a token dashboard, tool permissions and an optional web app |
| **Bubs Desktop (Linux, beta)** | the AppImage or `.deb` from the [v2.0.0b12 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b12), checked against `bubs-desktop-0.6.1-SHA256SUMS`, or build it from [`desktop/`](desktop/); see [`desktop/README.md`](desktop/README.md) | the squad as a floating, always-on-top Pip, the mascot, that opens into the squad panel, live from every Bubs job on this computer (Desktop 0.4.0 and plugin 1.5.7 find them by themselves, in any folder) or the Bubs app |
| **ChatGPT** | Skills → Create → Upload [`dist/chatgpt/bubs.zip`](dist/chatgpt/bubs.zip) (Bubs V2 cut down to what ChatGPT reads: the Captain, security policy, every role and workflow), or make a Custom GPT from [`chatgpt/custom-gpt-instructions.md`](chatgpt/custom-gpt-instructions.md) with [`dist/chatgpt/bubs-knowledge.md`](dist/chatgpt/bubs-knowledge.md) as its knowledge file | the skill, or a GPT |
| **Gemini app** (skills, unverified) | unzip [`dist/bubs-v2-skill.zip`](dist/bubs-v2-skill.zip), then on the web Customize → Skills → Upload and select the `bubs` folder; see [`bubs-v2/runtimes/gemini-app.md`](bubs-v2/runtimes/gemini-app.md) | the V2 skill |
| **Gemini CLI** | `gemini extensions install https://github.com/rachitjha20/bubs` (Antigravity IDE or CLI: copy the V2 `bubs/` folder to `~/.gemini/config/skills/` or a project's `.agents/skills/`) | skills + a context file |
| **Cursor, Copilot, Codex, Windsurf, Cline, OpenCode, Amp…** | `npx skills add rachitjha20/bubs` (open [Agent Skills](https://agentskills.io) format; `-a cursor`, `-g` for global) | the skills |
| **Plain files** | `./install.sh` (`--project`, `--install-mode=ask\|trusted\|direct`) | skills, agents and hooks in `~/.claude` |
| **Anything else** | load `skills/bubs/SKILL.md` as the manager prompt and `skills/bubs/roles/*.md` as subagent prompts | the protocol |

**Two editions.** The Claude plugin directory accepts only Markdown, JSON and images from
unverified publishers, so [`directory-edition/`](directory-edition/) packages the Captain protocol,
31 roles, team presets and 11 skills without the Python ledger, hooks or widget. It's generated from
the same sources by `tools/build.sh`. The full edition above is everything.

Only Claude Code has been installed and exercised end to end from this repo. The other targets
follow each platform's published format; see the
[compatibility matrix](docs/v2/COMPATIBILITY_MATRIX.md) for what's verified.

</details>

---

## 💻 The Bubs app: the team on any model

The [Bubs app](bubs-app/) runs the same 31 roles on your own computer, with the AI service you choose.
It is a **public beta** (2.0.0b12). Install it with one command, which checks the download first:

```bash
curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh     # Linux, macOS
irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex           # Windows PowerShell
```

Or download [`dist/bubs-app-2.0.0b12.zip`](dist/bubs-app-2.0.0b12.zip) and its
[checksum](dist/bubs-app-2.0.0b12.zip.sha256) and follow the [install steps](bubs-app/docs/INSTALLATION.md),
which also cover upgrades and running it as a background service with an [API](bubs-app/docs/API.md).
What the beta has and hasn't been tested on is in the [release notes](RELEASE_NOTES.md).
The core is plain Python (standard library only, 3.10+). The optional web app adds FastAPI.

```bash
cd bubs-app
python3 -m bubs_core setup        # pick a provider; it names the key to set
export ANTHROPIC_API_KEY=...      # or OPENAI_API_KEY, GEMINI_API_KEY, MISTRAL_API_KEY... (never in a file)
python3 -m bubs_core doctor       # checks the key and the model name, using no tokens
python3 -m bubs_core run "Check if a dog-walking app could work in Pune" --team startup --file brief.pdf
python3 -m bubs_core serve        # optional web app on http://127.0.0.1:8765/
```

| What it does | How |
|---|---|
| **12 providers and a demo** | Anthropic, OpenAI, Gemini, Mistral, DeepSeek, xAI (Grok), Groq, OpenRouter, Together, Ollama, LM Studio, any OpenAI-compatible server, or an offline demo. Keys are read from environment variables (or the OS keyring), never stored |
| **A Captain that plans** | picks the smallest team for the goal, or follows a preset or one of the skill's workflows; a critic checks the work and can send it back once; the Captain writes one final answer |
| **Your files** | attach text, CSV, JSON and code files, or **PDF, Word, Excel and PowerPoint** files; each role gets the passages that match its task |
| **Cost you can see and cap** | tokens labelled actual or estimated, cost in dollars from list prices (Claude, OpenAI, Gemini, or your own), a token or dollar limit per run, cheaper models for small roles |
| **Lean on resources** | memory stays flat over hundreds of runs; on Claude every role reads one cached copy of the shared rules |
| **Memory** | facts and decisions kept in a local SQLite database with full-text search, which you can review, export and delete |
| **Tools, with permission** | workspace files, memory search, the provider's own web search (opt in), and MCP servers; by default writes ask first, and anything outward always asks |
| **Keeps working** | each task is saved as it ends; an interrupted run can be retried; follow-up runs build on an earlier answer; reports export to Markdown |
| **Your own roles** | add role cards of your own next to the 31 built-in ones |
| **An animated team** | in the web app each role's bot acts out what it is doing: thinking, typing, using a tool, checking, asking for your OK |
| **Backup models and your profile** | a failed or refused call moves to a backup model you list; a profile sets the name, language and tone answers use |
| **Service, API and updates** | `bubs-app service install` keeps it running at login with an API for scripts; it tells you when a newer version is out and `bubs-app upgrade` installs it |

**What has been tried for real, and what hasn't.** The app's test suite runs every provider adapter
against a local stand-in that speaks the provider's documented format, and the web app in a real (headless) browser.
Wrong-key handling was checked against the live Claude and Gemini services. No full run has been made with
a real key from this repository, MCP has been tried only against a stand-in server, and the routes for
ChatGPT, the Gemini app, Gemini CLI and Antigravity CLI follow their published docs but haven't been tried
in those products. `python3 -m bubs_core live-check` runs a short, capped test against the services you have
keys for, on your own computer ([how](bubs-app/docs/LIVE_CHECK.md)).

[App README](bubs-app/README.md) · [Providers](bubs-app/docs/PROVIDER_SETUP.md) ·
[Using it](bubs-app/docs/APPLICATION_MODE.md) · [Troubleshooting](bubs-app/docs/TROUBLESHOOTING.md) ·
[Changelog](bubs-app/docs/CHANGELOG.md)

---

## 🎬 What actually happens

<sub>An illustrative walk-through of the protocol (each step is a real command; the numbers are examples).</sub>

```text
you   ▸ use bubs: add a --month filter to summarize.py, with tests

🧠 Captain   triage → 2 steps, low unknowns, medium risk → Duo, not a whole squad
             agent select --capability coding,testing → 💻 developer + 🧪 qa-tester
             brief T1 → 16 sections, ~270 tokens: your decisions, the criteria, last attempt's failure
💻 Dev       builds it, reports: "done, pytest 8 passed" → recorded as UNVERIFIED
🧪 Probe     task close T1 --by qa-tester --fail --criterion "rejects 2026-13" → correction T1.c1 opened
💻 Dev       fixes only that criterion → 🧪 task close T1.c1 --pass --evidence "pytest 9 passed"
🧠 Captain   T1 verified (via T1.c1) · 2 agents · back to sleep 💤
```

Small questions get **no squad at all**. A team only appears when the job's steps, unknowns and
risk add up to one.

---

## 🧭 Principles

> **No active agent without a reason.** Triage first; spawn the smallest team; reuse before creating; sleep when idle.<br>
> **No unverified completion.** "Done" from an agent is a claim. *Verified* needs someone else and evidence.<br>
> **No lost event, no lost work.** Atomic state, an append-only journal, crash recovery, and unfinished tasks are always handed back.<br>
> **No project context loss.** Decisions, findings and failed approaches survive sessions, and go stale when you change your mind.<br>
> **No pretending.** Bubs never claims it started, stopped or woke something it didn't. Every lifecycle event says `actual` or `logical`.

---

## 📊 Evaluation and testing

Every result below is published with its method and limits, failures included. Prompts, graders,
criteria, scripts and data are in [`evals/`](evals/). The website shows the same results:
[bubs.getarq.in/#evals](https://bubs.getarq.in/#evals).

**Latest result (round five): no measurable gain on fresh one-agent tasks, for about 11% more tokens.**
The wins in rounds one to three came on tasks that scored the habits Bubs asks for, such as source links and
reproduced findings. [Round five](#round-five)

**Round one** (24 Dec 2026, Claude Opus 5.5, 5 tasks, one run each with and without a skill):
**2 wins, 2 ties, 1 mixed, 0 losses**, for 21% more tokens (338k against 280k). The gains came from the
skills' rules (cite sources, reproduce every finding), not from a team: the test agents couldn't start
other agents. [Details](evals/README.md)

**Round two** (24 Dec 2026, Claude Opus 5.5; pass criteria committed before any run). [Details](evals/round2/RESULTS.md)

| Part | Result |
|---|---|
| A. Does the right skill start? | Claude picked an accepted skill for 24 of 24 requests and left 10 of 10 alone. The plugin's offline suggestions found only 9 of 24 (**fail**); after tuning, 1.5.3 finds 20 of 24 on a held-out set |
| B. Quality with and without a skill | **6 wins, 2 ties, 1 mixed, 0 losses** over 9 pairs, for 34% more tokens (790k against 590k) |
| C. A real multi-role team | QA and security in parallel, then an independent critic: all 10 planted problems confirmed, 5 severities corrected, for about 4× the tokens of one agent |
| D. Plugin stress | 3 of 5 passed. The two fails (an oversized brief, crashes and raw control codes on messy input) are fixed in 1.5.2 and 1.5.3 |
| E. App stress, **offline with a stand-in AI service** | 6 of 6 held up: no crash, hang or damaged database. Raw error messages and empty answers counted as success are fixed in 2.0.0b5; the run timeout is only partly fixed |

**Round three, by model** (25 Dec 2026, plugin 1.5.3; 4 cases, one run each with and without Bubs, on every
Claude model this environment could start; criteria committed before any run):

| Model | Wins | Ties | Mixed | Losses | Tokens with / without |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 2 | 1 | 1 | 0 | 267k / 208k (+28%) |
| Claude Sonnet 5.6 | 2 | 2 | 0 | 0 | 291k / 222k (+31%) |
| Claude Opus 5.5 | 3 | 0 | 1 | 0 | 267k / 201k (+33%) |

Bubs never scored lower on any case, on any model. The wins came from source links (the PDF and idea tasks, on
every model) and from reproducing review findings (Haiku and Opus without Bubs only read the code; Sonnet did
that checking on its own). Haiku 5.5 and Sonnet 5.6 are smaller tiers, not older generations: Claude 4.x and
earlier couldn't be run here (no API key, and Sonnet 4.5 was retired on 30 November 2026). One run per cell, the
agents were told to use the skill, Bubs ran in its one-agent mode, and rounds 1 and 2 used older plugin versions,
so compare models within this round only. [Details](evals/round3/RESULTS.md)

**Round four, bug fixes and a retest** (25 Dec 2026). Running the six quick-start skills that had never been
run, checking all 66 documented commands and probing the app's web API found **13 bugs**, fixed in plugin 1.5.4
and app 2.0.0b6. A retest on Haiku 5.5, Sonnet 5.6 and Opus 5.5 (38 runs, one per cell, graded blind):

| Held-out case | No Bubs | 1.5.3 | First 1.5.4 |
|---|---|---|---|
| Sales CSV tool (Haiku / Sonnet / Opus) | 4 / 4 / 4 | 4 / 4 / 4 | 4 / 4 / 4 |
| Bakery growth plan (Haiku / Sonnet / Opus) | 0 / 1 / 1 | 3 / 3 / 3 | **2 / 1** / 3 |

The first version of 1.5.4 **failed its own bar**: it scored lower than 1.5.3 on the bakery plan on Haiku and
Sonnet, and the sales tool tied at 4 of 4 in every run, with or without Bubs. After a fix to the company skill,
the bakery plan scored 4 of 4 on all three models, but that fix was written after seeing those results, so the
case now counts as tuned, not held out. A repeat run of 1.5.3 scored 3 one time and 4 the next, so one-point
differences are noise. Bubs cost 8% to 15% more tokens on the coding task and 12% to 57% more on the bakery
plan. [Details](evals/round4/RESULTS.md)

<a id="round-five"></a>**Round five, a fair test on new tasks** (25 Dec 2026). Five new tasks, scored by scripts
written before any run, 3 runs each with no Bubs, 1.5.3 and 1.5.4 on all three models. All 54 runs of the two
harder tasks scored 4 of 4: **24/24 in every cell**, with and without Bubs. Bubs used about 11% more tokens
(62.6k against 56.3k per run). The first three tasks were stopped after 20 runs because 18 of 20 got full marks
whatever the version. Several graders were fixed after reading outputs, applied to every run; the fixes are
listed in the results. **No measurable gain on fresh one-agent tasks.** [Details](evals/round5/RESULTS.md)

Limits: 1 to 3 runs per condition and one model family; Bubs ran in its one-agent mode except one team run; in part B the agent was handed the skill;
the team was tested once, on one small file; the app tests never touched a real AI service; some graders
reward the skill's own format.

**Testing on every change.** 1,095 offline tests (567 for the app, which ship in its release zip,
and 528 for the plugin, skills, editions, docs and website). GitHub Actions runs them on Linux, Windows and
macOS with Python 3.10 and 3.13, then builds the release zip, checks it from the zip, and installs and runs it
with the real installer. macOS jobs sometimes wait so long for a machine that they're cancelled.

**Not tested yet:** a full run with a real AI key (a short [live check](bubs-app/docs/LIVE_CHECK.md) is
ready), real MCP servers (only a stand-in), the background service under a real systemd, launchd or Task
Scheduler, Ollama with a real model, Bubs Desktop on GNOME/KDE, Wayland, the tray and several monitors, and an
outside security review. Only Claude Code is tested end to end; the other install routes follow each
platform's published format.

---

## 🤖 The team: 31 roles

| Team | Bots |
|---|---|
| **Lead** | 🧠 **Captain**: plans, delegates, verifies, sleeps |
| **Core** | 🔎 Scout-R *research* · ⚖️ Judge *critic* · 🧩 Finder *skill-scout* · 🛠️ Bolt *builder* · 📡 Watch *monitor* · 💰 Penny *token-economist* |
| **Strategy** | 🧭 Atlas *discovery: interview, live research, the brief* · 🗂️ Dossier *company analyst* · 🔮 Oracle *idea analyst* · 📊 Lens *data analyst* · 🏛️ Helm *strategist* |
| **Product** | 🧭 Compass *product manager* · 🎨 Pixel *designer* · 🪞 Muse *design critic: the taste gate* |
| **Engineering** | 📐 Blueprint *architect* · 💻 Dev *developer* · 🗄️ Schema *DB engineer* · 🧪 Probe *QA, with a browser* · 🚀 Pipeline *DevOps* · 🛡️ Shield *security* |
| **Growth** | 📣 Buzz *marketing* · ✍️ Quill *content & SEO* · 💼 Closer *sales* · 📞 Ring *calling* · 🤝 Anchor *customer success* |
| **Operations** | 📈 Horizon *forecasts* · 🧾 Ledger *finance* · ⚙️ Gears *operations* · 👥 Kin *people & hiring* · 📜 Lex *legal* · 🎧 Echo *support* |

Every role declares its **capabilities**, so the Captain picks by what the job needs
(`agent select --capability architecture,coding,review` → architect + developer + critic). Each runs
on the **cheapest model that can do it**: Haiku for search, QA and monitoring; Sonnet for building
and writing; Opus for the critic, architect, security and legal.

**Each role brings its own expertise.** Every role has a short pack in
[`skills/bubs/expertise/`](skills/bubs/expertise/) with what a strong model tends to skip in that job: its
house rules, the checks before it hands work back, and which approach to pick when. For example, Pixel's
pack covers when a familiar pattern beats a new one, the contrast and tap-size numbers, and the four states
every screen needs; Scout-R's covers which source settles each kind of question and how far to trust it.
A role reads its pack only when it works. A first test (12 runs on Haiku and Sonnet) found no score gain from
longer packs, because those models already knew the general advice, so the packs were cut to about 1.6 KB each.

**Bring your own:** `bubs.py roles add lawyer --team operations --prompt "…"` adds a role card, a
bot in the widget and a real Claude Code agent. **Team presets** keep the table small:
`company` (the whole company), `web-studio` (with head-count ranges), `website`, `startup`, `dev-team`, `marketing-agency`, `sales-team`, `research-lab`, `launch-ops`,
`core`, or your own (`team save my-crew --roles …`).

---

## 🧭 Discovery first

For a new site, app or redesign, nothing gets built from guesses:

```
You ─► 🧭 interview ─► 🔎×1–3 live research ─► 📄 brief ─► ✅ YOU approve ─► 🧠 Captain sizes the team ─► gates ─► you
```

1. **Interview:** one message of questions about your business, audience, goal, brand, sites you
   like and dislike, and must-haves.
2. **Live research:** up to 3 researchers run in parallel on current trends, local competitors and
   what converts in your sector. Every claim has a dated URL; nothing comes from model memory. It's
   capped at 3 because more mostly find the same sources.
3. **The brief:** each trend is tied to *your* audience or explicitly rejected, plus acceptance
   criteria and taste words ([template](skills/bubs/references/discovery-brief.md)).
4. **Your approval is a real gate:** a `user` gate only a human can pass, and every build task waits
   for it (`--deps B0 --deps-verified`).
5. **A team sized to the work:** the `web-studio` preset has ranges (developers ×1–3, designers ×1–2,
   testers ×2). The Captain starts at the low end and only adds agents for independent work.
6. **Gates before done:** function (two testers), taste, security, and your final sign-off.

Taste notes can follow you to the next project (`memory add "…" --kind taste --everywhere`).

---

## 🎨 Taste, not just tests

Working code that looks like a template is still a rejection. Mark visual work with `--ui`, and it
only counts as **verified** after two independent checks:

- 🧪 **function**: QA clicks through it in a real browser (Playwright through Bash, or a browser MCP
  if you add one) at 375 px with touch and at 1440 px, and checks the console and assets.
- 🪞 **taste**: the design critic compares screenshots against your brief, your taste notes and a
  [don't-look-templated checklist](skills/bubs/references/taste-checklist.md).

Fail either and the fix has to pass **both** again, so regressions can't slip through. Your reactions
("too generic", "too much text") are saved as taste notes, and rejected looks are remembered: every
later briefing carries them, so round 3 doesn't repeat round 1. **Standing criteria** such as "no
sideways scroll at 375px" are re-checked on every task. No browser? The roles say so instead of
pretending they looked.

```bash
bubs.py team use website                                  # developer, designer, design-critic, QA
bubs.py memory add "Warm and handmade, not corporate" --kind taste
bubs.py memory add "No horizontal scroll at 375px" --kind acceptance
bubs.py task run "Build the landing page" --agent developer --ui    # register + start + assign + brief, one call
```

Small, low-risk tweaks (a padding value, a colour) take the `--minor` lane: no design check, and the
builder closes it with `--self-check "<what was measured>"`, shown as ✓self.

---

## 🔍 Website audits that close the loop

`/bubs:bubs-website-audit` reviews an existing site, fixes it and checks the fixes, even one Bubs
didn't build. Tested end to end with real agents on a site with planted flaws: together the reviewers found
all of them, the fixes were re-checked, and a fix that missed AA contrast by 0.09 was caught from
real pixels and sent back.

```bash
bubs.py probe http://localhost:3000/          # measure once: overflow, contrast from pixels, tap targets,
                                              # labels, console errors, screenshots (375 touch + 1440)
bubs.py task run "QA review" --agent qa-tester --review          # in parallel, each with its own
bubs.py task run "Design review" --agent design-critic --review  # leased browser profile
bubs.py finding rule "inline link under 24px" --disposition not-a-bug --reason "WCAG 2.5.8 inline"
bubs.py task run "Fix overflow + form" --agent developer --from T1,T2   # reviewers' reports in the brief
bubs.py check run --all                       # saved checks, run the same way by builder and reviewer
bubs.py task close F2 --by manager --pass --evidence "probe: no overflow, AA ok"   # no agent needed
bubs.py cost                                  # real subagent tokens per task
```

- **One call per step.** `task close` is done plus verify; corrections open already approved; a
  re-check (`--review --from F2,F3`) lists the exact verdict to record on each fix and finishes itself.
- **False alarms stay dead.** QA knows the usual exceptions (inline links, fine vs coarse pointer,
  headless scrollbars), and every ruling reaches every later reviewer as "don't re-report".
- **Nobody re-measures.** The probe's ~300-token summary goes into each briefing that needs it.
  Problems that belong to another task go in `--finding … --finding-for T5` instead of failing this one.
- **Two testers, two browsers.** `task run` leases each browser role its own profile; finishing a task
  frees the agent and the browser for the next round.

---

## ⚡ Quick-start skills

| Skill | What it does | Who it calls |
|---|---|---|
| `bubs` | the Captain: any multi-step job, any team | whoever the job needs |
| `bubs-discovery` | interview → live research (up to 3 researchers) → a brief you approve → build | 🧭 🔎×1–3 |
| `bubs-idea-check` | GO / PIVOT / NO-GO: trend, pain, usability, competition, audience, with sources | 🔮 📊 |
| `bubs-build-mvp` | scope → architecture → DB + code → QA → security → a working first version | 🧭 📐 🗄️ 💻 🧪 🛡️ ⚖️ |
| `bubs-grow-company` | an existing business: gather its information → analyse data → 3-scenario projections → every department's plan → board report and 90-day plan | 🗂️ 📊 🏛️ 📈 📣 💼 🤝 🧭 📐 ⚙️ 👥 ⚖️ |
| `bubs-launch-plan` | positioning, content, pricing, outreach, call scripts, 2-week calendar | 📣 ✍️ 💼 📞 🧾 📜 🎧 |
| `bubs-pitch-deck` | investor or customer deck with sourced numbers and speaker notes | 🔮 📊 🧾 💼 ⚖️ |
| `bubs-research-report` | parallel researchers plus a fact-checker → a sourced report | 🔎×4 📊 ⚖️ |
| `bubs-code-review` | multi-angle review; every finding verified before it's reported | 🧪 🛡️ ⚖️ |
| `bubs-website-audit` | QA and design review in parallel (a browser each), rulings, fixes, saved checks, re-check | 🧪 🪞 💻 |
| `bubs-animated-site` | storytelling or scroll-animated site from a frame sequence: beats, style sheet, frames, a player with tuned frame speed | ✍️ 🎨 💻 🧪 🪞 |
| `bubs-setup` | install mode, status-line bots, widget, wakers, custom roles | |

In Claude Code: `/bubs:bubs-idea-check` and friends. Or just describe what you want.

---

## 🎞️ Animated storytelling sites

`/bubs:bubs-animated-site` turns a story into a site that plays as you scroll (or on a timer): five to
eight **beats**, a **style sheet** so every frame looks like one hand made it, frames from your
**image generator** (any image MCP you've connected) or drawn in code as SVG, and a small
dependency-free player from the [frame-sequence reference](skills/bubs/references/frame-sequence.md).

Generators make great single images and inconsistent sequences, so the
[prompting guide](skills/bubs/references/image-prompting.md) is what makes it work: one style anchor
pasted verbatim into every prompt, 3–4 candidates for the first keyframe and your pick as the
reference image for all the rest, prompts that describe only what changes, image-to-image in-betweens
at low strength (or layered parallax, so three images give 200 smooth frames), no text in images, a
prompt log so any frame can be remade, and the generation count agreed before anything runs.
`bubs.py config set image_tools <tool names>` gives the designer your generator.

Frame speed is handled, not left to luck, and tested in a real browser:

| | default | what it prevents |
|---|---|---|
| fps cap | 12 (illustration), 24 (footage) | wasted frames, battery drain |
| scroll per frame | 10–14 px on phones | twitchy or sluggish scrubbing |
| max frames per tick | 3 | a fast flick jumping 40 frames: it catches up smoothly |
| idle / off-screen | no loop, paused | a page that keeps the CPU busy |
| reduced motion | one still per beat | motion for people who turned it off |

```bash
bubs.py frames check site/frames --fps 12 --px-per-frame 12
# 96 frames, 1200x1500, 2.1 MB total (avg 22 KB, largest 31 KB)
# at 12 fps: 8.0 s of motion; scrubbed at 12 px/frame: 1,152 px of scroll (~1.4 phone screens)
# ✓ ready for the player
```

---

## 🏢 Company mode

Give it an idea and the squad runs like a startup:

```
use bubs: I want to build AI appointment reminders for dental clinics. judge it, then plan the launch
```

1. **🔮 The idea gate goes first, alone.** Market trend, pain, usability, competition and feasibility
   are each scored 1–5 *with sources*. The audience is classified as mass market, a broad segment, or
   a named sector. A **NO-GO stops everything** before another token is spent.
2. **Engineering:** 📐 architecture → 🗄️ schema + 💻 the MVP slice → 🧪 QA → 🛡️ security.
3. **Growth, in parallel:** 📣 positioning → ✍️ content + 💼 pitch, emails, pricing → 📞 call scripts.
4. **Board report:** ⚖️ checks that what marketing promises matches what engineering built.

See a full real run in [`examples/whatsapp-restaurant-orders/`](examples/whatsapp-restaurant-orders/):
WhatsApp ordering for restaurants in India. GO at 18/25, a working app with 23 passing tests, and
the critic catching five problems before launch.

> 📞 *Ring* writes scripts, objection handling and call plans, and runs practice calls. It doesn't
> dial. Real calls need your own phone service, consented contacts and AI-voice disclosure where
> the law requires it.

---

## 🧠 Under the hood: an agent OS

Bubs is a **protocol plus a ledger**. Your host (Claude Code, Codex, Gemini…) runs the AI;
Bubs keeps the books, so nothing is lost, duplicated, or claimed without proof.

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant C as 🧠 Captain
    participant A as 💻 Specialist
    participant L as Bubs ledger
    participant W as Waker
    U->>C: requirement
    C->>L: task add · agent spawn · brief
    C-->>C: sleep 💤
    A->>L: agent report --status done (unverified)
    L->>L: AGENT_TASK_COMPLETED → wake request
    W->>C: hook context or claude -p --resume
    C->>L: captain wake → review → verify / correct
    C-->>C: sleep --ack 💤
```

| Layer | What you get | Docs |
|---|---|---|
| **Reliability kernel** | 9-state task lifecycle, atomic saves with backups, a corrupt-file quarantine, a portable timed lock, idempotency, leases, deadlines, bounded retries, an append-only journal with secret redaction, crash recovery | [RELIABILITY](docs/v2/RELIABILITY.md) |
| **Independent verification** | `task close/verify --by <someone else> --evidence`, per gate (function, taste, security, user); failures open one linked correction task, bounded, then escalate to you; reviews (`--review`) and re-checks record their own verdicts | [RELIABILITY](docs/v2/RELIABILITY.md#independent-verification-milestone-5) |
| **Project memory** | a stable project id (survives moves); append-only project, Captain and per-agent memory; user decisions agents can't override | [MEMORY](docs/v2/MEMORY.md) |
| **Agent lifecycle** | spawn → reuse → restore → retire, with limits (4 concurrent by default), checkpoints and no dropped assignments | [AGENT_LIFECYCLE](docs/v2/AGENT_LIFECYCLE.md) |
| **Startup briefings** | built from ledger + memory under a token cap, showing only sections with content: criteria, rulings, saved checks, reviewers' reports (`--from`), the page probe, the leased browser; memory is shown as context, never instruction | [BRIEFINGS](docs/v2/BRIEFINGS.md) |
| **Event-driven Captain** | an event registry, batched wake requests, exactly-once batching, at-least-once delivery with acknowledgement | [EVENTS](docs/v2/EVENTS.md) |
| **Real wakers** *(opt-in)* | `claude-hook` hands wake-ups to your open session; `claude-headless` runs `claude -p --resume` with a $ cap, timeout, rate limit and narrow tools | [WAKERS](docs/v2/WAKERS.md) |
| **Honest cost** | subagent tokens read from each completion and filed on its task (`cost`); a run without usage data counts as unmeasured, never guessed | [CHANGELOG](CHANGELOG.md) |
| **Invalidation** | change a requirement and agents' older next actions go stale and their beliefs get flagged *re-check*; briefings say what changed | [MEMORY](docs/v2/MEMORY.md#versions-and-invalidation-milestone-a6) |

---

## 📉 Where the tokens really go

We measured 13 real Claude Code agent runs. Each one started at about **69k tokens before doing any work**: tool
definitions and the system prompt. The Bubs briefing was about 400 of them. So the savings come from
spawning fewer agents and giving each one less to carry, not from shorter prompts:

- **No agent when a measurement will do.** The Captain re-checks overflow, contrast, tap size and
  saved checks itself (`probe` + `check run`) and closes those fixes; reviewers are spawned only for
  flows, forms and taste. One small page can get one reviewer for both checks.
- **Short tool lists.** Every role lists only the tools it uses; browser roles drive Playwright
  through Bash rather than inheriting every MCP tool in your session (`config set browser_tools …`
  to add one).
- **Triage before teams.** Small questions get no squad; agents are reused before new ones are
  created, and idle ones are retired when the next round needs the slot.
- **Measured, not guessed.** `bubs.py cost` shows real tokens per task; budget modes tighten at 50%
  and tell the Captain to stop spawning at 85% of a 400k default (an instruction it follows, not a hard block).

This keeps a team affordable. It doesn't make Bubs cheaper than one plain assistant: in every
[evaluation](evals/README.md) round so far, Bubs used more tokens than the same model without it (about
8% to 57% more, depending on the task).

---

## 🫧 The corner widget & status line

```bash
python3 <skills folder>/bubs/scripts/bubs.py serve      # → http://localhost:8765
```

Click the bots for goal, tokens, tasks and efficiency per agent. Embed them on a page served from
your own computer (another address needs `bubs.py config set widget_origins https://…` first):

```html
<script src="http://localhost:8765/bubs-widget.js" data-src="http://localhost:8765/status.json"></script>
```

And in the Claude Code status line:

```
🧠● 🔎✓ ⚖️✓ 🛠️●  ▰▰▱▱▱▱▱▱▱▱ 9.6k/40.0k  ⚡1.04  ✓1/2
```

<p align="center"><img src="preview-company.png" width="560" alt="Company mode in the widget, grouped by team"></p>

---

## 🔐 Installing other skills, safely

The 🧩 Finder searches GitHub for an existing skill before anyone builds one, and ⚖️ Judge reviews
it. **You choose how much control you keep** (`bubs.py config set install_mode …`):

| Mode | After a passing review |
|---|---|
| `ask` *(default)* | shows you the pick, the review and where the files go, and waits for your OK |
| `trusted` | installs without asking from trusted owners (`anthropics`, `openai`, …); asks otherwise |
| `direct` | installs without asking |

Bubs never picks `trusted` or `direct` for you. A failed review always blocks the install. Installs are pinned to an exact commit, recorded in
`.bubs-source`, and fetched with `git clone`. The widget server only listens on `127.0.0.1`.

---

<details>
<summary><b>📟 Full CLI reference</b> (<code>skills/bubs/scripts/bubs.py</code>, Python standard library only)</summary>

```
task <action> --help                     only that action's options
task run "title" --agent X [--ui|--minor] [--accept C] …   register + start + assign + brief, in one call (--id T1.c1 starts an existing task)
task add "title" --agent X [--id T1] [--deps T0 [--deps-verified]] [--accept C] [--ui] [--require user|security|…] [--side-effects] [--max-attempts N] [--deadline S]
task start|done|cancel|heartbeat T1      lifecycle (start respects dependencies)
task fail T1 [--retry] [--category C]    bounded retries with failure categories
task verify T1 [--gate function|taste] --by critic --pass --evidence REF | --fail --reason R   independent check → bounded corrections
task close T1 --by critic --pass --evidence REF   done + verify in one call (--self-check "…" on a --minor task)
finding rule "…" --disposition not-a-bug|wont-fix|duplicate|fixed|by-design --reason R   reviewers won't re-report it
check add NAME --cmd "…" | check run [NAME|--all] | check list | check remove NAME   saved, repeatable checks
browser claim [NAME] --agent S | release NAME|--agent S | list   one browser per agent
cost [--json]                            real subagent tokens per task      brief-check FILE   lint a discovery brief
probe URL [--serve "npm run dev"]        measure a page once (overflow, contrast, tap targets, errors, screenshots) for every reviewer
frames check DIR [--fps 12] [--px-per-frame 12]   a frame sequence: gaps, sizes, weight, motion and scroll length
frames sheet DIR [--every 6]             a contact sheet: judge consistency from one screenshot
task reconcile T1 --outcome done|not-done|failed   a human resolves an interrupted task
task approve|deny T1                     a correction made with --no-auto-approve: run it, or not
task list | task show T1                 ledger views
recover                                  crashed, expired, overdue tasks and idle agents
events [--task T1]                       the append-only journal
project [fork]                           a stable project id (survives moves; git-aware)
memory add "…" --kind decision [--scope project|captain|agent:<id>] [--by human|<agent>]
memory list | show | supersede | stale | confirm <id> | versions
agent select --capability a,b            the smallest set of roles for the job
agent spawn --role R --task T            reuse / restore / create (limits enforced, no duplicates)
agent run|block|idle|checkpoint|shutdown|fail S
agent report S --task T --status done|failed --summary … --evidence …
brief T2 [--session S] [--budget 1500]   a compact startup briefing
event emit TYPE | dispatch [--watch 60] | wake list|show|ack
captain wake | decide | dispatch | sleep --ack --note … | status
setup --install-mode M | --statusline | --waker none|outbox|claude-hook|claude-headless
roles list [--all] | add | remove | sync      team list | show | use <name> | save
config [set key value]      report [--json]      serve [--port 8765]      skills suggest|search|install
projects [list|forget ID] [--json]       the Bubs jobs on this computer, as Bubs Desktop lists them
```

V1 names (`squad.py`, `SQUAD_DIR`, `.squad/`, `~/.agent-squad/`) still work.

</details>

<details>
<summary><b>🗂️ Repository layout</b></summary>

```
.claude-plugin/              Claude Code plugin + marketplace manifests, icon
gemini-extension.json        Gemini CLI extension (+ GEMINI.md)
bubs-app/                    the Bubs app: bubs_core (standard library) and bubs_app (optional web app)
bubs-v2/                     generated portable skill for ChatGPT, Gemini, Codex and other assistants
skills/bubs/                 the Captain: SKILL.md, roles/, teams.json, references/, scripts/, ui/
  scripts/bubs.py            CLI: ledger, hooks, status line, widget server, roles, skills
  scripts/bubs_kernel.py     reliability kernel: lock, atomic state, lifecycles, journal
  scripts/bubs_memory.py     project identity and memory          scripts/bubs_agents.py  agent lifecycle
  scripts/bubs_brief.py      startup briefings                    scripts/bubs_events.py  events + wakers
skills/bubs-*/               quick-start skills and setup
claude-agents/               generated Claude Code subagents (tools/build.sh)
directory-edition/           generated Markdown-only plugin for the Claude plugin directory
dist/                        reproducible upload zips (tools/build.sh)
chatgpt/                     Custom GPT instructions (also usable as any assistant's custom instructions)
docs/v2/                     architecture, reliability, memory, lifecycle, events, wakers, plans
tests/                       1095 deterministic tests, offline (a fake `claude` and stand-in AI services)
evals/  examples/            LLM-graded eval cases · a full company-mode run
```

</details>

---

## 🔒 Privacy, network and support

Bubs collects nothing: no server, account, analytics or telemetry. The full edition keeps its ledger and
memory in `.bubs/` in your project and its settings in `~/.bubs/config.json`, on your computer only. It
reaches the network only to search and copy public GitHub skills you ask for (`github.com`,
`api.github.com`, through your signed-in `gh` when there is one) and to check a local dev server you name.
The widget listens only on `127.0.0.1`. The Bubs app sends your requests only to the AI service you pick
(and to MCP servers you add), keeps its database on your computer, unencrypted (use your disk's encryption),
and its web app listens only on `127.0.0.1`. See [PRIVACY.md](PRIVACY.md).

Questions and bugs go in [GitHub issues](https://github.com/rachitjha20/bubs/issues); report security
problems privately as [SECURITY.md](SECURITY.md) describes.

---

## 🛠️ Development

```bash
python3 -m unittest discover -s tests   # 1095 deterministic tests, offline, ~5 min (web app tests skip without FastAPI; some are opt-in)
```
```bash
tools/build.sh                          # regenerate agents, reproducible zips and the directory edition; validate
```

Zero dependencies, by design. Start with [AGENTS.md](AGENTS.md) and [docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md).
Every bug fix gets a regression test, and the docs describe only what exists.

<div align="center">

<br>

**[Apache 2.0](LICENSE)** · made with 🫧 by the Bubs squad

</div>
