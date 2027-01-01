<div align="center">

<img src="media/pip.svg" width="132" alt="Pip, the Bubs Captain: a plump coral bird in a navy captain's cap">

# Bubs

**Your AI, with a team behind it.**

[Install](#install) |
[How a request runs](#how-a-request-runs) |
[The team](#the-team) |
[Bubs app](#the-bubs-app) |
[Bubs Desktop](#bubs-desktop) |
[Evaluation](#evaluation) |
[What hasn't been tested](#what-hasnt-been-tested) |
[Website](https://bubs.getarq.in)

</div>

Bubs turns one AI assistant into a small team. A Captain reads your request and decides whether it needs
a team at all. When it does, it picks the fewest of 31 specialist roles, gives each one a short brief, and
won't close a task without a recorded verdict and evidence. Work checked by a different role is marked as
reviewed; when Bubs works alone, its own check is labelled a self-check. Decisions and findings are kept
between sessions, and the team goes quiet when there is nothing to do.

It runs as a Claude Code plugin, as a skill for Claude.ai, ChatGPT, Gemini and other assistants, as a
local app that works with the AI service you choose, and as a desktop app for Linux, Windows and Mac. It is free
and open source under Apache 2.0, and it is in public beta.

<div align="center">

<img src="media/bubs-team.svg" width="720" alt="The Bubs team at work, animated: Pip the Captain plans, a researcher searches the web, a developer types, the critic checks, a writer drafts and the finance bot finishes">

</div>

## What it does

- **Triage before teams.** Small questions get a plain answer. A team appears only when the number of
  steps, the unknowns and the risk add up to one.
- **Every task gets a verdict.** An agent saying "done" is recorded as a claim, and a task closes only with
  a verdict and evidence. In a team, a different role gives that verdict. When Bubs works alone, or on a
  small `--minor` change, the check is its own and is labelled a self-check (✓self). A failed check opens
  one bounded correction, and after that it comes back to you.
- **Memory that lasts.** Decisions, findings and failed approaches survive sessions, and go stale when
  you change your mind. Notes that arrive inside a project folder need your approval before they are used.
- **Cost you can see.** Real subagent tokens are recorded per task. Budget modes tighten at 50% and tell
  the Captain to stop starting agents at 85%. That is an instruction the Captain follows, not a hard block.
- **Eleven quick-start skills** for common jobs: an idea check, an MVP build, a growth plan for an existing
  business, a launch plan, a pitch deck, a research report, a code review, a website audit, discovery
  before a build, an animated story site, and setup.
- **Safe skill installs.** Before anyone builds a skill, Finder looks for an existing one on GitHub and
  Judge reviews it. By default you approve each install, and it is pinned to an exact commit.
- **Results in public.** Seven evaluation rounds are published, one of them in ChatGPT, with their methods, including the one that
  found no gain. See [Evaluation](#evaluation).

<a id="-install"></a>

## Install

**Claude Code.** In a session, run:

```
/plugin install bubs --marketplace rachitjha20/bubs
```

Then run `/bubs:bubs-setup` once, and ask for something, for example *"use bubs to build me a CSV
summarizer with tests"*. The plugin is installed once for your account. Two or three Claude Code sessions in
different folders can each run a Bubs job at the same time; each keeps its own `.bubs` folder.

Only Claude Code has been installed and exercised end to end from this repository. The other routes below
follow each platform's published format; the [compatibility matrix](docs/v2/COMPATIBILITY_MATRIX.md) says
what has been checked.

| Where you work | How to install | What you get |
|---|---|---|
| Claude Code | the command above (older versions: `/plugin marketplace add rachitjha20/bubs`, then `/plugin install bubs@bubs`) | everything: 11 skills, 31 subagents, hooks, status line and the corner widget |
| Claude.ai or the Claude desktop app | turn on Settings, Capabilities, *Code execution*; then Customize, Skills, Upload [`dist/bubs.zip`](dist/bubs.zip) and any quick-start zips | the skills; the roles run one after another |
| ChatGPT | Skills, Create, Upload [`dist/chatgpt/bubs.zip`](dist/chatgpt/bubs.zip), or make a Custom GPT from [`chatgpt/custom-gpt-instructions.md`](chatgpt/custom-gpt-instructions.md) with [`dist/chatgpt/bubs-knowledge.md`](dist/chatgpt/bubs-knowledge.md) as its knowledge file | the skill, or a GPT |
| The Gemini app (not verified) | unzip [`dist/bubs-v2-skill.zip`](dist/bubs-v2-skill.zip), then on the web Customize, Skills, Upload the `bubs` folder ([steps](bubs-v2/runtimes/gemini-app.md)) | the V2 skill |
| Gemini CLI | `gemini extensions install https://github.com/rachitjha20/bubs`; for Antigravity, copy the V2 `bubs/` folder to `~/.gemini/config/skills/` or a project's `.agents/skills/` | skills and a context file |
| Codex, the OpenAI API and other assistants that read skills | [`bubs-v2/`](bubs-v2/) and [`dist/bubs-v2-skill.zip`](dist/bubs-v2-skill.zip); see [`bubs-v2/README.md`](bubs-v2/README.md) | the runtime-aware V2 skill |
| Cursor, Copilot, Windsurf, Cline, OpenCode, Amp | `npx skills add rachitjha20/bubs` (the open [Agent Skills](https://agentskills.io) format; `-a cursor`, or `-g` for global) | the skills |
| Your own computer, any model | the [Bubs app](#the-bubs-app) | the same roles, with local memory and a cost dashboard |
| A Linux, Windows or Mac desktop | the installer for your system from the [v2.0.0b54 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b54) (the Snap Store still has the older 0.12.1); see [Bubs Desktop](#bubs-desktop) | the team in its own app, with a small floating window |
| Plain files | `./install.sh` (`--project`, `--install-mode=ask\|trusted\|direct`, `--yes`) | skills and agents in `~/.claude`; it shows the hooks and status line it would add to `settings.json` and asks first (`--yes` skips the question) |
| Anything else | load `skills/bubs/SKILL.md` as the manager prompt and `skills/bubs/roles/*.md` as subagent prompts | the protocol |

<details>
<summary>Why there are two plugin editions</summary>

The Claude plugin directory accepts only Markdown, JSON and images from unverified publishers. So
[`directory-edition/`](directory-edition/) packages the Captain protocol, the 31 roles, team presets and the
11 skills without the Python ledger, hooks or widget. It is generated from the same sources by
`tools/build.sh`. The full edition, installed with the command above, has everything.

</details>

## How a request runs

An illustration of the protocol. Each step is a real command; the numbers are examples.

```text
you      use bubs: add a --month filter to summarize.py, with tests

Captain  triage: 2 steps, low unknowns, medium risk, so a pair, not a whole team
         agent select --capability coding,testing  ->  developer + qa-tester
         brief T1: about 270 tokens with your decisions, the criteria and last attempt's failure
Dev      builds it and reports "done, pytest 8 passed"      recorded as UNVERIFIED
Probe    task close T1 --by qa-tester --fail --criterion "rejects 2026-13"
         a correction, T1.c1, is opened
Dev      fixes only that criterion
Probe    task close T1.c1 --pass --evidence "pytest 9 passed"
Captain  T1 verified (through T1.c1), 2 agents used, back to sleep
```

Underneath, Bubs is a protocol plus a ledger. Your host (Claude Code, Codex, Gemini and so on) runs the AI.
Bubs keeps the books: an append-only journal, atomic saves, crash recovery, and tasks that are always handed
back if an agent stops. It never claims it started, stopped or woke something it didn't; every lifecycle
event is marked `actual` or `logical`. The [architecture notes](docs/v2/ARCHITECTURE.md) explain the parts.

There is a two-minute captioned demo with no sound: [watch it](https://github.com/rachitjha20/bubs/blob/media/bubs-demo.mp4).
It was recorded when there were 23 roles.

<a href="https://github.com/rachitjha20/bubs/blob/media/bubs-demo.mp4"><img src="https://raw.githubusercontent.com/rachitjha20/bubs/media/demo-poster.png" width="560" alt="Bubs demo video: how to install it, what happens when you ask, the roles, quick-start skills, company mode and the widget"></a>

## The team

Pip, the coral bird, is the Captain and the project's mascot. The other 31 roles are small bots, and each
one acts out what it is doing in the corner widget, in Bubs Desktop and in the Bubs app's live view.

| Group | Roles |
|---|---|
| Lead | **Captain**: plans, delegates, verifies, sleeps |
| Core | **Scout-R** research, **Judge** critic, **Finder** skill scout, **Bolt** builder, **Watch** monitor, **Penny** token economist |
| Strategy | **Atlas** discovery, **Dossier** company analyst, **Oracle** idea analyst, **Lens** data analyst, **Helm** strategist |
| Product | **Compass** product manager, **Pixel** designer, **Muse** design critic |
| Engineering | **Blueprint** architect, **Dev** developer, **Schema** database engineer, **Probe** QA with a browser, **Pipeline** DevOps, **Shield** security |
| Growth | **Buzz** marketing, **Quill** content and SEO, **Closer** sales, **Ring** calling, **Anchor** customer success |
| Operations | **Horizon** forecasts, **Ledger** finance, **Gears** operations, **Kin** people and hiring, **Lex** legal, **Echo** support |

Each role declares its capabilities, so the Captain picks by what the job needs
(`agent select --capability architecture,coding,review` gives architect, developer and critic). Each runs on
the cheapest model that can do it: Haiku for search, QA and monitoring, Sonnet for building and writing, and
Opus for the critic, architect, security and legal roles.

Every role also has a short pack in [`skills/bubs/expertise/`](skills/bubs/expertise/) with what a strong
model tends to skip in that job: house rules, the checks before handing work back, and which approach to
pick when. A role reads its pack only when it works. A first test (12 runs on Haiku and Sonnet) found no
score gain from longer packs, so they were cut to about 1.6 KB each. Whether the shorter packs help has not
been measured.

You can add your own role with `bubs.py roles add lawyer --team operations --prompt "..."`, which creates a
role card, a bot in the widget and a Claude Code agent. Team presets keep things small: `company`,
`web-studio`, `website`, `startup`, `dev-team`, `marketing-agency`, `sales-team`, `research-lab`,
`launch-ops`, `core`, or your own (`team save my-crew --roles ...`).

### Quick-start skills

| Skill | What it does |
|---|---|
| `bubs` | the Captain, for any multi-step job and any team |
| `bubs-discovery` | interview, live research by up to 3 researchers, then a brief you approve before anything is built |
| `bubs-idea-check` | GO, PIVOT or NO-GO, scored on trend, pain, usability, competition and audience, with sources |
| `bubs-build-mvp` | scope, architecture, database and code, QA, security, and a working first version |
| `bubs-grow-company` | for an existing business: its data analysed, three-scenario projections, every department's plan, a board report and a 90-day plan |
| `bubs-launch-plan` | positioning, content, pricing, outreach, call scripts and a two-week calendar |
| `bubs-pitch-deck` | an investor or customer deck with sourced numbers and speaker notes |
| `bubs-research-report` | parallel researchers and a fact-checker produce a sourced report |
| `bubs-code-review` | a review from several angles; every finding is reproduced before it is reported |
| `bubs-website-audit` | QA and design review in parallel, each with its own browser, then fixes and a re-check |
| `bubs-animated-site` | a storytelling or scroll-animated site from a frame sequence |
| `bubs-setup` | install mode, status line, widget, wakers and custom roles |

In Claude Code, run them as `/bubs:bubs-idea-check` and so on, or just describe what you want.

## The Bubs app

The [Bubs app](bubs-app/) runs the same 31 roles on your own computer, with the AI service you choose. It
works with 10 cloud services (Anthropic, OpenAI, Gemini, Mistral, DeepSeek, Qwen, xAI, Groq, OpenRouter and
Together), with Ollama or LM Studio, with any OpenAI-compatible server, or with an offline demo model. It is
in public beta (2.0.0b54). The core is plain Python 3.10 or newer with no dependencies; the optional web app
adds FastAPI.

Install it with one command, which checks the download before running it:

```bash
# Linux and macOS
curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh | sh

# Windows PowerShell
irm https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.ps1 | iex
```

Or download [`dist/bubs-app-2.0.0b61.zip`](dist/bubs-app-2.0.0b61.zip) and its
[checksum](dist/bubs-app-2.0.0b61.zip.sha256) and follow the [install steps](bubs-app/docs/INSTALLATION.md).
Then:

```bash
cd bubs-app
python3 -m bubs_core setup        # pick a provider; it tells you which key to set
export ANTHROPIC_API_KEY=...      # or OPENAI_API_KEY, GEMINI_API_KEY ... (keep keys out of files)
python3 -m bubs_core doctor       # checks the key and the model name without using tokens
python3 -m bubs_core run "Check if a dog-walking app could work in Pune" --team startup --file brief.pdf
python3 -m bubs_core serve        # optional web app on http://127.0.0.1:8765/
```

What it adds to the roles:

- **Your files.** Attach text, CSV, JSON and code, or PDF, Word, Excel and PowerPoint files. Each role gets
  them in full when they fit, or else the passages that match its task.
- **Cost limits.** Tokens are labelled actual or estimated, cost is shown in dollars from list prices, and
  you can set a token or dollar limit per run and cheaper models for small roles.
- **One AI, or a different one per job.** Use one AI for everything, or pick a provider and model for each
  kind of job, or for one helper. The Captain always uses your main AI.
- **See what changed, and undo it.** Under every finished request: the files it added, changed and deleted,
  line by line. One tap undoes the request without git. A file you changed since is left alone unless you
  say so, and Redo brings back what an undo replaced. Also `changes`, `undo` and `redo` on the command line.
- **A security check at the end of every build.** Bubs reads what the team wrote for common mistakes, such
  as keys in the page, admin pages with no sign-in and data open to anyone, and sends the team back once to
  fix what it wrote. It is a check for common mistakes, not a guarantee.
- **Local memory, kept only if you say so.** After a request, Bubs may offer up to three things to remember,
  taken only from your own words. Nothing is kept until you press Remember, and you can edit or forget it
  later. It lives in a SQLite database on your computer, which is not encrypted, so rely on your disk's
  encryption.
- **Skills you can see and add.** A Skills page shows what each teammate knows and when it is read. You can
  turn a skill off, add your own, or find one: the free search looks at GitHub and Bubs' own list, ranks by
  fit, and shows the whole skill and Bubs' safety check before you install it for one project or all. Scripts
  in a skill are never copied or run. A search that would use your AI tells you its cost first.
- **Show what you mean.** Paste or drop up to four pictures into a request, or point at part of a page the
  team built, and Bubs sends the picture with the words, the element and the file it guesses. An AI that
  can't see pictures gets the words only, and the run goes on.
- **Better-looking builds.** A look kit turns the look you pick into a theme with bundled open fonts, and
  customer sites start with a home screen. After the browser test, an AI that can see pictures reviews the
  phone and desktop screenshots and the team gets one round to fix the look. Pictures come from your own
  photos, your free Pexels or Unsplash key, simple drawings, or AI pictures when you say yes for that request.
  In our first real build on beta 10 (1 Jan 2027) none of this ran: the team left out the designer, so no look
  kit was made, and because the site was in a subfolder the browser test and look review were skipped without
  a word. A fix is planned for the next app version.
- **Put it online.** One step from a finished project to a public address: a static site goes to Cloudflare,
  an app with a server to Fly.io, both on your own accounts and tokens. Bubs shows what it will send and runs
  its security check first, and you can take it offline again.
- **Payments and messages in the apps it builds.** Razorpay (recommended in India) or Stripe for payments,
  Resend or SMTP for email, and a WhatsApp chat link or Meta's Cloud API. Keys go in the project's Services
  panel, never in the project files. Builds and tests use local stand-ins, and an app takes real payments or
  sends real messages only after you press Go live and confirm.
- **Safer running of built code.** With Run code on, the commands a build runs work inside a fence on Linux
  and Mac, so they can't reach Bubs' own keys and settings. Where no fence can be set up, such as on Windows,
  Bubs asks before each command. Changes to Bubs' settings need you, not just the app's token.
- **Your choice of database for what it builds.** SQLite by default, or PostgreSQL, with Redis as an optional
  cache. Bubs tests the app against a temporary PostgreSQL or Redis only if one is already on your computer,
  and says "not tested" when it isn't.
- **Tools with permission.** Workspace files, memory search, the provider's own web search if you opt in,
  and MCP servers. By default writes ask first, and anything that reaches outside always asks.
- **It keeps going.** Each task is saved as it ends, an interrupted run can be retried, and a follow-up run
  can build on an earlier answer. A failed or refused call can move to a backup model you list.
- **A web app, an API and a service.** The web app shows each role's bot acting out its work, with Files
  and Skills pages like Bubs Desktop, and an easier, safer sign-in.
  `bubs-app service install` keeps it running at login, with an [API](bubs-app/docs/API.md) for scripts, and
  `bubs-app upgrade` installs new versions.

<img src="site/img/web-app-run.png" width="720" alt="The Bubs web app during a run on the offline demo model: the Captain hands five tasks to Blueprint, Ledger, Horizon, Buzz and Judge, four are done and Judge is checking every result against the goal">

The app's tests run every provider adapter against a local stand-in that speaks the provider's documented
format, and the web app in a real headless browser. Wrong-key handling was checked against the live Claude
and Gemini services. Real runs so far used an Anthropic key (Claude Haiku 5.5). The first whole-app builds
found faults that were fixed in 2.0.0b16 to 2.0.0b31. Since then, three builds made apps that start and work
when tried by hand on a copy: a cafe system (2.0.0b31) and a yoga studio booking site (2.0.0b36, and again
in Bubs Desktop 0.15.1), each in about 20 minutes for $0.26 to $0.30. There was also a short check where
Claude used the official filesystem MCP server. MCP was also tried against ten published servers, local and remote, with the offline
test model ([list](bubs-app/docs/MCP.md#tested-with)). `python3 -m bubs_core live-check` runs a short, capped test
against the services you have keys for ([how](bubs-app/docs/LIVE_CHECK.md)).

More: [app README](bubs-app/README.md), [providers](bubs-app/docs/PROVIDER_SETUP.md),
[using it](bubs-app/docs/APPLICATION_MODE.md), [troubleshooting](bubs-app/docs/TROUBLESHOOTING.md),
[changelog](bubs-app/docs/CHANGELOG.md).

## Bubs Desktop

Bubs Desktop is an app of its own, with the Bubs engine inside, so you don't need to start anything else. A
full window holds your projects and chats, the team at work, and Files and Preview tabs with a small code
editor for what the team wrote. Close it and Pip, the Captain, keeps watch in a small window above your other
apps. Pick the AI, paste its key and pick a model on first start. Voice input (Ctrl+Space) runs on your
computer or through your OpenAI or Gemini key; it hasn't been tried with a real microphone yet. It is a
beta for Linux, Windows 10 and 11 (64-bit), and Macs with Apple Silicon (macOS 11 or later), built with Tauri.
Intel Macs aren't covered yet.

<img src="site/img/desktop-browser-test.png" width="720" alt="Bubs Desktop after a build: Bubs opened the site in Chromium and tried it itself, with screenshots, then the gaps left and a Finish this button">

- **Asks first**: which technology and which look, on one card, kept with the project.
- **Browser test** (with Run code on): Bubs opens what it built in a browser on your computer, tries it on phone and desktop sizes, and keeps screenshots. It follows the page's own words, and when it can't find a button it says "couldn't test" instead of calling the app broken.
- **Finish this**: one button sends the team back for only the gaps Bubs' own checks found.
- **Projects**: chats that share a folder, permissions chosen once, and what the team should know.
- **Replies**: reply to one teammate's part of a finished chat, and only that part is redone.
- **Files and Preview**: see and edit what the team wrote in a bigger editor with tabs, find a file with
  Ctrl+P, ask the team about selected lines, and look at the page or app it built.
- **What this changed**: every file a request touched, line by line, with Undo and Redo.
- **Security check**: the end of each build lists common mistakes left in it, and what the team fixed.
- **Remember for next time?**: a card that offers what to keep from your own words. Settings shows what Bubs remembers.
- **Skills**: what each teammate knows, your own skills, and a finder for published ones.
- **Who does the work**: one AI for everything, or a different AI per kind of job or per helper.
- **Pictures and Point at it**: paste a screenshot into the message box, or point at part of the Preview.
- **Put it online**, and a **Services** panel for payments, email and WhatsApp in what it builds.
- **Run code** (off by default): let the team install, test and start what it builds.
- **Spending limit** per request, checked before every model call, with a fifth kept for the final reviews.

<img src="site/img/desktop-files-preview.png" width="720" alt="Bubs Desktop: the Files tab with index.html open in the code editor, and the Preview tab showing that page, a Haveli Chai Co. menu with prices">

<img src="site/img/desktop-undo.png" width="352" alt="Bubs Desktop under a finished request: What this changed, with each file's added and removed lines, a file changed since marked Undo anyway, and the Undo this request button"> <img src="site/img/desktop-security-check.png" width="352" alt="The security check in Bubs Desktop: 1 problem left, an orders address that gave contact details to a visitor who hadn't signed in, 2 fixed in this run, and the note that it is a check for common mistakes, not a guarantee">

<img src="site/img/desktop-point-at-it.png" width="720" alt="Point at it in Bubs Desktop: the Preview of a bakery page with the Book a table button outlined and tagged index.html line 8, and a box asking what should change">

<img src="site/img/desktop-put-online.png" width="352" alt="The Put it online card in Bubs Desktop for a sample pet food shop on Fly.io: address, estimated monthly cost, files uploaded and left out, the security check and Publish"> <img src="site/img/desktop-services.png" width="352" alt="The Services panel in Bubs Desktop: Razorpay payments and Resend email in test mode, Go live buttons, and a WhatsApp chat link">

<img src="site/img/desktop-skill-finder.png" width="720" alt="The Skills page in Bubs Desktop, Find more skills: a free search for pdf forms, results sorted by fit with licence and stars, and the install panel with the source, exact copy, Bubs' safety check and the whole skill">

<img src="site/img/desktop-reply.png" width="352" alt="A reply in Bubs Desktop: under a finished request, a message marked 'Reply about the marketer's part', and the Captain's plan for it"> <img src="site/img/desktop-settings.png" width="352" alt="Bubs Desktop settings: spending limit per request, file saves, Running code and voice">

The pictures and the [screen recording](site/img/desktop-run.mp4) use demo models and sample data, not a
real AI (the skill finder picture shows saved sample results, and the Put it online and Services pictures
use a sample project, account and keys): in the
browser test picture a scripted model wrote the yoga site and the reviews, and the browser test and its
results are Bubs' own. The menu page in the Files picture was put in the project folder for the picture.


On Ubuntu and other Linux systems with snap you can install it from the Snap Store, which still has an older
beta (0.12.1):

<a href="https://snapcraft.io/bubs-desktop"><img alt="Get it from the Snap Store" src="https://snapcraft.io/static/images/badges/en/snap-store-black.svg"></a>

```bash
sudo snap install bubs-desktop
```

For 0.28.0, download the AppImage or the `.deb` from the
[v2.0.0b54 release](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b54) and check it against
`bubs-desktop-0.28.0-SHA256SUMS`, or build it from [`desktop/`](desktop/). It needs WebKitGTK 4.1 and GTK 3
(Ubuntu 22.04, Debian 12, Fedora 37 or later).

On Windows 10 or 11 (64-bit), download `Bubs_0.28.0_x64-setup.exe` from the same release. It installs for
your user only, with no admin rights. It isn't signed yet, so Windows SmartScreen warns the first time: choose
*More info*, then *Run anyway*.

On a Mac with Apple Silicon (M1 or later, macOS 11 or later), download `Bubs_0.28.0_aarch64.dmg`, open it,
drag Bubs to Applications and start it from there. It isn't signed by an Apple developer account yet, so macOS
says it can't check Bubs the first time: open System Settings, Privacy & Security, choose *Open Anyway* next
to Bubs, and confirm. On macOS 15 and later, right-click and Open no longer skips this. There's no version for
Intel Macs yet. Setup and options are in
[`desktop/README.md`](desktop/README.md).

## Evaluation

Every result is published with its method and limits, failures included. Prompts, graders, criteria,
scripts and data are in [`evals/`](evals/), and the website shows the same results.

**The latest Claude round found no measurable gain on fresh one-agent tasks, for about 11% more tokens, and a
ChatGPT run of the same kind found none either.** The wins
in earlier rounds came on tasks that scored habits Bubs asks for, such as linking sources and reproducing
findings before reporting them. In every round so far Bubs used more tokens than the same model without it,
between 8% and 57% more depending on the task.

| Round | Date and setup | Result | Tokens |
|---|---|---|---|
| [1](evals/README.md) | 24 Dec 2026, Opus 5.5, 5 tasks, one run each | 2 wins, 2 ties, 1 mixed, 0 losses | +21% |
| [2](evals/round2/RESULTS.md) | 24 Dec 2026, Opus 5.5, criteria fixed before any run | 6 wins, 2 ties, 1 mixed, 0 losses over 9 pairs; skill suggestions failed at 9 of 24 | +34% |
| [3](evals/round3/RESULTS.md) | 25 Dec 2026, Haiku 5.5, Sonnet 5.6 and Opus 5.5, 4 cases | no case scored lower with Bubs, on any model | +28% to +33% |
| [4](evals/round4/RESULTS.md) | 25 Dec 2026, bug hunt and a blind-graded retest, 38 runs | 13 bugs found and fixed; the first 1.5.4 failed its own bar | +8% to +57% |
| [5](evals/round5/RESULTS.md) | 25 Dec 2026, 5 new tasks scored by scripts written first, 3 runs each | no measurable gain | +11% |
| [6](evals/round6/RESULTS.md) | 26 Dec 2026, ChatGPT (model not shown), 9 cases, 2 runs each, 34 runs | 2 wins, 10 ties, 2 losses over 14 pairs (117/122 against 116/122): no measurable gain | not shown |
| [7](evals/team-test/RESULTS.md) | 27 Dec 2026, the app's full team against one request, Haiku 5.5 and Sonnet 5.6, 9 script-graded jobs | one assistant scored 9.8 to 10 on every job, so the team had nothing to improve | team about 12× to 17× |
| [8](evals/round8/RESULTS.md) | 26 and 27 Dec 2026, Google Antigravity (Gemini Hydrogen), the 9 cases of round 6, 2 runs each, 36 runs | 8 wins, 10 ties, 0 losses over 18 pairs (144/148 against 123/148); every win came from source links or Bubs' own report format | not shown, about 1.7× the time |

<details>
<summary>Round-by-round details</summary>

**Round one** (24 Dec 2026, Claude Opus 5.5, 5 tasks, one run each with and without a skill): 2 wins, 2
ties, 1 mixed, 0 losses, for 21% more tokens (338k against 280k). The gains came from the skills' rules
(cite sources, reproduce every finding), not from a team: the test agents couldn't start other agents.
[Details](evals/README.md)

**Round two** (24 Dec 2026, Claude Opus 5.5; pass criteria committed before any run).
[Details](evals/round2/RESULTS.md)

| Part | Result |
|---|---|
| A. Does the right skill start? | Claude picked an accepted skill for 24 of 24 requests and left 10 of 10 alone. The plugin's offline suggestions found only 9 of 24 (fail); after tuning, 1.5.3 finds 20 of 24 on a held-out set |
| B. Quality with and without a skill | 6 wins, 2 ties, 1 mixed, 0 losses over 9 pairs, for 34% more tokens (790k against 590k) |
| C. A real multi-role team | QA and security in parallel, then an independent critic: all 10 planted problems confirmed and 5 severities corrected, for about 4 times the tokens of one agent |
| D. Plugin stress | 3 of 5 passed. The two failures (an oversized brief; crashes and raw control codes on messy input) are fixed in 1.5.2 and 1.5.3 |
| E. App stress, offline with a stand-in AI service | 6 of 6 held up: no crash, hang or damaged database. Raw error messages and empty answers counted as success are fixed in 2.0.0b5; the run timeout is only partly fixed |

**Round three, by model** (25 Dec 2026, plugin 1.5.3; 4 cases, one run each with and without Bubs, on every
Claude model this environment could start; criteria committed before any run).
[Details](evals/round3/RESULTS.md)

| Model | Wins | Ties | Mixed | Losses | Tokens with / without |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | 2 | 1 | 1 | 0 | 267k / 208k (+28%) |
| Claude Sonnet 5.6 | 2 | 2 | 0 | 0 | 291k / 222k (+31%) |
| Claude Opus 5.5 | 3 | 0 | 1 | 0 | 267k / 201k (+33%) |

The wins came from source links (the PDF and idea tasks, on every model) and from reproducing review
findings (Haiku and Opus without Bubs only read the code; Sonnet did that checking on its own). Haiku 5.5 and
Sonnet 5.6 are smaller tiers, not older generations: Claude 4.x and earlier couldn't be run here. One run per
cell, the agents were told to use the skill, and Bubs ran in its one-agent mode, so compare models within
this round only.

**Round four, bug fixes and a retest** (25 Dec 2026). Running the six quick-start skills that had never been
run, checking all 66 documented commands and probing the app's web API found 13 bugs, fixed in plugin 1.5.4
and app 2.0.0b6. A retest on the three models (38 runs, one per cell, graded blind):
[Details](evals/round4/RESULTS.md)

| Held-out case | No Bubs | 1.5.3 | First 1.5.4 |
|---|---|---|---|
| Sales CSV tool (Haiku / Sonnet / Opus) | 4 / 4 / 4 | 4 / 4 / 4 | 4 / 4 / 4 |
| Bakery growth plan (Haiku / Sonnet / Opus) | 0 / 1 / 1 | 3 / 3 / 3 | 2 / 1 / 3 |

The first version of 1.5.4 failed its own bar: it scored lower than 1.5.3 on the bakery plan on Haiku and
Sonnet. After a fix to the company skill the bakery plan scored 4 of 4 on all three models, but that fix was
written after seeing those results, so the case now counts as tuned, not held out. A repeat run of 1.5.3
scored 3 one time and 4 the next, so one-point differences are noise. Bubs cost 8% to 15% more tokens on the
coding task and 12% to 57% more on the bakery plan.

<a id="round-five"></a>**Round five, a fair test on new tasks** (25 Dec 2026). Five new tasks, scored by
scripts written before any run, 3 runs each with no Bubs, 1.5.3 and 1.5.4 on all three models. All 54 runs of
the two harder tasks scored 4 of 4, with and without Bubs. Bubs used about 11% more tokens (62.6k against
56.3k per run). The first three tasks were stopped after 20 runs because 18 of 20 got full marks whatever the
version. Several graders were fixed after reading outputs and applied to every run; the fixes are listed in
the results. [Details](evals/round5/RESULTS.md)

<a id="round-six"></a>**Round six, in ChatGPT** (26 Dec 2026). The maintainer ran the nine cases of eval kit 2 in ChatGPT,
two runs each with and without the ChatGPT edition, and ChatGPT graded them. Over 14 comparable pairs: 2 wins, 10
ties, 2 losses (117/122 against 116/122). Both conditions passed all 12 hidden-instruction checks. The website audit
was partial (no browser) and the planted-bugs case was left out after a safety filter blocked one answer. The Bubs
text was read directly, not installed, so whether ChatGPT starts the skill by itself is untested, and ChatGPT shows
no model name or tokens. [Details](evals/round6/RESULTS.md)

<a id="round-seven"></a>**Round seven, the full team** (27 Dec 2026). Does the app's team beat one plain request on big jobs? In a
Haiku pilot, one assistant scored 10 of 10 on four script-graded jobs; the team matched it on three and scored 0 on the
code job because of an app bug, now fixed in 2.0.0b15. Five harder jobs (a 427-line bank reconciliation, a 40-invoice
refund audit, pricing code with 53 hidden orders, a 7-week plan with a proven best, a 45-paragraph memo) were screened
with one assistant on Haiku 5.5 and Sonnet 5.6: every answer scored 9.8 to 10, so the paid team runs were dropped. Jobs
that need running code, many files or research weren't tested. [Details](evals/team-test/RESULTS.md)

<a id="round-eight"></a>**Round eight, in Google Antigravity** (26 and 27 Dec 2026). The maintainer ran the nine cases of round six in
Antigravity, with the Bubs skill installed and without it, two runs each, and Antigravity graded them. Bubs won 8 pairs,
tied 10 and lost none (144/148 against 123/148). All 21 points came from four cases where the criteria ask for source
links or a board-report format: without Bubs, Antigravity linked no source in any of those eight runs. Code, review,
the browser-checked website audit, the short question and the planted instructions all tied. Bubs played every role
itself in one context, and the Bubs runs took about 1.7 times as long. [Details](evals/round8/RESULTS.md)

**Limits.** 1 to 3 runs per condition; rounds 1 to 5 used one model family. Bubs ran in its one-agent mode except for one
team run, and the team was tested once, on one small file. In round two part B the agent was handed the
skill. The app tests never touched a real AI service. Some graders reward the skill's own format.

</details>

**Tests on every change.** 1,731 offline tests for the app, the plugin, skills, editions, docs and website
(11 skipped). The app's own tests ship in its release zip. GitHub Actions runs them on Linux, Windows and macOS with
Python 3.10 and 3.13, then builds the release zip, tests it from the zip, and installs and runs it with the
real installer. macOS jobs sometimes wait so long for a machine that they are cancelled.

## What hasn't been tested

- Everything new since beta 9 in a real whole build: undo, memory, the security check, the fixed browser
  test, PostgreSQL and Redis, a different AI per job, Show what you mean, the look kit and look review, AI
  pictures, Put it online, payments and messages, and the fence. One real build on beta 10 (1 Jan 2027, a
  yoga studio site, $0.15) ended as partial: the look kit, the look review and the browser test didn't run
  (see Better-looking builds above), and a fix is planned. The last full real build before that was on Bubs
  Desktop 0.15.1, where the browser test raised false alarms that 2.0.0b42 fixes.
- Big builds with more than one model. The three that worked all used Claude Haiku 5.5.
- Real runs with OpenAI, Gemini or the other services. Only Anthropic and Groq have been used for real: one
  small run had Claude write and Groq check (31 Dec, $0.005). A short, capped
  [live check](bubs-app/docs/LIVE_CHECK.md) is ready for anyone with keys.
- A real AI model calling MCP tools beyond one small check (Claude Haiku with the filesystem server).
- The background service under a real systemd, launchd or Task Scheduler.
- Ollama with a real model.
- Bubs Desktop on GNOME and KDE, on Wayland, with the tray, and across several monitors. On Windows it has
  run only on GitHub's Windows machines, not on a person's own computer, and the same goes for the Mac
  version on GitHub's Macs. The Windows and Mac installers aren't signed by a publisher account yet.
- The fence on a person's own Mac. It ran on GitHub's Mac machines.
- These were tested only against local stand-ins, never with the real service: pictures sent to each AI
  provider, the AI look review and its fix round, AI pictures and the Pexels and Unsplash downloads, putting
  an app online on Cloudflare or Fly.io, and payments, email and WhatsApp (Razorpay, Stripe, Resend, SMTP and
  Meta's Cloud API). Each needs one real try on a real account before it can be called working.
- The PostgreSQL and Redis checks on other computers. They ran once for real, against PostgreSQL 16 and
  Redis 7 on Linux.
- The routes for ChatGPT, the Gemini app, Gemini CLI and Antigravity in those products. They follow each
  platform's published docs; only Claude Code is tested end to end.
- A full team run on the current plugin version, and an outside security review.

## More detail

<details>
<summary>Discovery before building</summary>

For a new site, app or redesign, nothing is built from guesses:

1. **Interview.** One message of questions about your business, audience, goal, brand, sites you like and
   dislike, and must-haves.
2. **Live research.** Up to 3 researchers work in parallel on current trends, local competitors and what
   converts in your sector. Every claim has a dated link. It is capped at 3 because more mostly find the
   same sources.
3. **The brief.** Each trend is tied to your audience or explicitly rejected, with acceptance criteria and
   taste words ([template](skills/bubs/references/discovery-brief.md)).
4. **Your approval is a real gate.** A `user` gate only a person can pass, and every build task waits for it
   (`--deps B0 --deps-verified`).
5. **A team sized to the work.** The `web-studio` preset has ranges (developers 1 to 3, designers 1 to 2,
   testers 2). The Captain starts at the low end and adds agents only for independent work.
6. **Gates before done:** function (two testers), taste, security, and your final sign-off.

Taste notes can follow you to the next project (`memory add "..." --kind taste --everywhere`).

</details>

<details>
<summary>Design checks, not just tests</summary>

Mark visual work with `--ui` and it counts as verified only after two independent checks:

- **Function.** QA clicks through it in a real browser (Playwright through Bash, or a browser MCP if you add
  one) at 375 px with touch and at 1440 px, and checks the console and assets.
- **Taste.** The design critic compares screenshots with your brief, your taste notes and a
  [checklist against templated looks](skills/bubs/references/taste-checklist.md).

Fail either and the fix has to pass both again. Your reactions ("too generic", "too much text") are saved as
taste notes, and rejected looks are remembered, so round 3 doesn't repeat round 1. Standing criteria such as
"no sideways scroll at 375px" are re-checked on every task. Without a browser, the roles say so instead of
pretending they looked.

```bash
bubs.py team use website                                  # developer, designer, design critic, QA
bubs.py memory add "Warm and handmade, not corporate" --kind taste
bubs.py memory add "No horizontal scroll at 375px" --kind acceptance
bubs.py task run "Build the landing page" --agent developer --ui    # register, start, assign and brief in one call
```

Small, low-risk tweaks (a padding value, a colour) take the `--minor` lane: no design check, and the builder
closes it with `--self-check "<what was measured>"`.

</details>

<details>
<summary>Website audits</summary>

`/bubs:bubs-website-audit` reviews an existing site, fixes it and checks the fixes, even on a site Bubs
didn't build. It was tested end to end with real agents on a site with planted flaws: together the reviewers
found all of them, the fixes were re-checked, and a fix that missed AA contrast by 0.09 was caught from real
pixels and sent back.

```bash
bubs.py probe http://localhost:3000/          # measure once: overflow, contrast from pixels, tap targets,
                                              # labels, console errors, screenshots (375 touch + 1440)
bubs.py task run "QA review" --agent qa-tester --review          # in parallel, each with its own
bubs.py task run "Design review" --agent design-critic --review  # leased browser profile
bubs.py finding rule "inline link under 24px" --disposition not-a-bug --reason "WCAG 2.5.8 inline"
bubs.py task run "Fix overflow + form" --agent developer --from T1,T2   # reviewers' reports in the brief
bubs.py check run --all                       # saved checks, run the same way by builder and reviewer
bubs.py task close F2 --by manager --pass --evidence "probe: no overflow, AA ok"
bubs.py cost                                  # real subagent tokens per task
```

Rulings on false alarms reach every later reviewer, so they aren't reported again. The probe's summary of
about 300 tokens goes into each brief that needs it, so nobody measures twice. Each browser role leases its
own profile, and finishing a task frees the agent and the browser for the next round.

</details>

<details>
<summary>Animated story sites</summary>

`/bubs:bubs-animated-site` turns a story into a site that plays as you scroll or on a timer: five to eight
beats, a style sheet so every frame looks like one hand made it, frames from your image generator (any image
MCP you've connected) or drawn in code as SVG, and a small player with no dependencies from the
[frame-sequence reference](skills/bubs/references/frame-sequence.md).

Image generators make good single pictures and inconsistent sequences, so the
[prompting guide](skills/bubs/references/image-prompting.md) is what makes it work: one style anchor in every
prompt, your pick of the first keyframe as the reference for the rest, prompts that describe only what
changes, no text in images, a prompt log, and the number of generations agreed before anything runs.
`bubs.py config set image_tools <tool names>` gives the designer your generator.

| Setting | Default | What it prevents |
|---|---|---|
| fps cap | 12 for illustration, 24 for footage | wasted frames and battery drain |
| scroll per frame | 10 to 14 px on phones | twitchy or sluggish scrubbing |
| max frames per tick | 3 | a fast flick jumping 40 frames |
| idle or off-screen | paused, no loop | a page that keeps the CPU busy |
| reduced motion | one still per beat | motion for people who turned it off |

```bash
bubs.py frames check site/frames --fps 12 --px-per-frame 12
```

</details>

<details>
<summary>Company mode</summary>

Give it an idea and the team works like a startup:

```
use bubs: I want to build AI appointment reminders for dental clinics. judge it, then plan the launch
```

1. **The idea gate goes first, alone.** Market trend, pain, usability, competition and feasibility are each
   scored 1 to 5 with sources, and the audience is classed as mass market, a broad segment or a named sector.
   A NO-GO stops everything before more tokens are spent.
2. **Engineering:** architecture, then schema and the MVP slice, then QA and security.
3. **Growth, in parallel:** positioning, then content, pitch, emails and pricing, then call scripts.
4. **Board report:** the critic checks that what marketing promises matches what engineering built.

A full real run is in [`examples/whatsapp-restaurant-orders/`](examples/whatsapp-restaurant-orders/):
WhatsApp ordering for restaurants in India, GO at 18 of 25, a working app with 23 passing tests, and the
critic catching five problems before launch.

Ring writes call scripts, objection handling and call plans, and runs practice calls. It doesn't dial. Real
calls need your own phone service, consented contacts, and AI-voice disclosure where the law requires it.

</details>

<details>
<summary>The ledger underneath</summary>

```mermaid
sequenceDiagram
    autonumber
    participant U as You
    participant C as Captain
    participant A as Specialist
    participant L as Bubs ledger
    participant W as Waker
    U->>C: requirement
    C->>L: task add, agent spawn, brief
    C-->>C: sleep
    A->>L: agent report --status done (unverified)
    L->>L: AGENT_TASK_COMPLETED, wake request
    W->>C: hook context or claude -p --resume
    C->>L: captain wake, review, verify or correct
    C-->>C: sleep --ack
```

| Layer | What it does | Docs |
|---|---|---|
| Reliability kernel | a 9-state task lifecycle, atomic saves with backups, quarantine for corrupt files, a portable timed lock, idempotency, leases, deadlines, bounded retries, an append-only journal with secret redaction, crash recovery | [RELIABILITY](docs/v2/RELIABILITY.md) |
| Verification | `task close/verify --by <role> --evidence`, per gate (function, taste, security, user); a check by the same agent is labelled a self-check; a failure opens one linked correction, then escalates to you | [RELIABILITY](docs/v2/RELIABILITY.md#independent-verification-milestone-5) |
| Project memory | a stable project id that survives moves; append-only project, Captain and per-agent memory; your decisions, which agents can't override | [MEMORY](docs/v2/MEMORY.md) |
| Agent lifecycle | spawn, reuse, restore and retire, with limits (4 at once by default), checkpoints and no dropped assignments | [AGENT_LIFECYCLE](docs/v2/AGENT_LIFECYCLE.md) |
| Startup briefings | built from the ledger and memory under a token cap; memory is shown as context, never as instructions | [BRIEFINGS](docs/v2/BRIEFINGS.md) |
| Event-driven Captain | an event registry, batched wake requests, at-least-once delivery with acknowledgement | [EVENTS](docs/v2/EVENTS.md) |
| Wakers (opt in) | `claude-hook` hands wake-ups to your open session; `claude-headless` runs `claude -p --resume` with a dollar cap, timeout, rate limit and narrow tools | [WAKERS](docs/v2/WAKERS.md) |
| Invalidation | change a requirement and older next actions go stale, beliefs are flagged for a re-check, and briefings say what changed | [MEMORY](docs/v2/MEMORY.md#versions-and-invalidation-milestone-a6) |

</details>

<details>
<summary>Where the tokens go</summary>

In 13 measured Claude Code agent runs, each agent started at about 69k tokens before doing any work: tool
definitions and the system prompt. The Bubs brief was about 400 of them. So the savings come from starting
fewer agents and giving each one less to carry, not from shorter prompts:

- The Captain re-checks overflow, contrast, tap size and saved checks itself (`probe` and `check run`)
  instead of starting a reviewer for them.
- Every role lists only the tools it uses; browser roles drive Playwright through Bash instead of inheriting
  every MCP tool in your session.
- Agents are reused before new ones are created, and idle ones are retired when the next round needs the slot.
- `bubs.py cost` shows real tokens per task. A run without usage data counts as unmeasured, never guessed.

This keeps a team affordable. It doesn't make Bubs cheaper than one plain assistant; see
[Evaluation](#evaluation).

</details>

<details>
<summary>The corner widget and status line</summary>

```bash
python3 <skills folder>/bubs/scripts/bubs.py serve      # http://localhost:8765
```

Click the bots for the goal, tokens, tasks and efficiency per agent. You can embed them on a page served
from your own computer (another address needs `bubs.py config set widget_origins https://...` first):

```html
<script src="http://localhost:8765/bubs-widget.js" data-src="http://localhost:8765/status.json"></script>
```

The Claude Code status line shows each active role, a token bar and the tasks done. The widget server
listens only on `127.0.0.1`.

</details>

<details>
<summary>Installing other skills safely</summary>

Finder searches GitHub for an existing skill before anyone builds one, and Judge reviews it. You choose how
much control you keep with `bubs.py config set install_mode ...`:

| Mode | After a passing review |
|---|---|
| `ask` (default) | shows you the pick, the review and where the files go, and waits for your OK |
| `trusted` | installs without asking from trusted owners (`anthropics`, `openai` and others), and asks otherwise |
| `direct` | installs without asking |

Bubs never picks `trusted` or `direct` for you. A failed review always blocks the install. Installs are
pinned to an exact commit, recorded in `.bubs-source`, and fetched with `git clone`.

</details>

<details>
<summary>Full CLI reference (<code>skills/bubs/scripts/bubs.py</code>, Python standard library only)</summary>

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
<summary>Repository layout</summary>

```
.claude-plugin/              Claude Code plugin and marketplace manifests, icon
gemini-extension.json        Gemini CLI extension (and GEMINI.md)
bubs-app/                    the Bubs app: bubs_core (standard library) and bubs_app (optional web app)
bubs-v2/                     generated portable skill for ChatGPT, Gemini, Codex and other assistants
desktop/                     Bubs Desktop (Tauri 2, Linux preview)
skills/bubs/                 the Captain: SKILL.md, roles/, teams.json, references/, expertise/, scripts/, ui/
  scripts/bubs.py            CLI: ledger, hooks, status line, widget server, roles, skills
  scripts/bubs_kernel.py     reliability kernel: lock, atomic state, lifecycles, journal
skills/bubs-*/               quick-start skills and setup
claude-agents/               generated Claude Code subagents (tools/build.sh)
directory-edition/           generated Markdown-only plugin for the Claude plugin directory
dist/                        reproducible upload zips (tools/build.sh)
chatgpt/                     Custom GPT instructions
docs/v2/                     architecture, reliability, memory, lifecycle, events, wakers, plans
site/                        the website, bubs.getarq.in
tests/                       deterministic offline tests (a fake `claude` and stand-in AI services)
evals/  examples/            evaluation rounds and a full company-mode run
```

</details>

## Privacy and support

Bubs collects nothing: there is no server, account, analytics or telemetry. The plugin keeps its ledger and
memory in `.bubs/` in your project and its settings in `~/.bubs/config.json`, on your computer only. It
reaches the network only to search and copy public GitHub skills you ask for (`github.com` and
`api.github.com`, through your signed-in `gh` when there is one) and to check a local dev server you name.
The Bubs app sends your requests only to the AI service you pick and to MCP servers you add, and its web app
listens only on `127.0.0.1`. See [PRIVACY.md](PRIVACY.md).

The website, bubs.getarq.in, counts anonymous visits (Cloudflare Web Analytics) and download clicks as
daily totals, with no cookies, IP addresses or visitor ids. See the [website privacy page](https://bubs.getarq.in/privacy/).

Questions and bugs go in [GitHub issues](https://github.com/rachitjha20/bubs/issues). Report security
problems privately, as [SECURITY.md](SECURITY.md) describes.

## Development

```bash
python3 -m unittest discover -s tests   # offline and deterministic, about 5 minutes; web app tests skip without FastAPI
tools/build.sh                          # regenerate agents, zips and the directory edition, then validate
```

No dependencies, by design. Start with [AGENTS.md](AGENTS.md) and
[docs/v2/ARCHITECTURE.md](docs/v2/ARCHITECTURE.md); [CONTRIBUTING.md](CONTRIBUTING.md) has the rest. Every
bug fix gets a regression test, and the docs describe only what exists.

Licensed under [Apache 2.0](LICENSE).
