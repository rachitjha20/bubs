# Bubs public beta 8: plugin 1.6.5, app 2.0.0b32, Bubs Desktop 0.12.1 and Bubs V2 2.1.1

This is the eighth public beta of Bubs (the last one was v2.0.0b24): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). It comes in four parts:

- **The plugin and skills (1.6.5, unchanged)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI
  and other assistants that read skills. Nothing to install beyond the skill, and no API key.
- **Bubs Desktop (0.12.1, preview, Linux)**, an app of its own with the Bubs engine inside: projects and chats,
  the team at work, a small code editor and preview, voice input, and Pip, the captain bird, as the small
  companion. See [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/desktop/README.md).
- **The Bubs app (2.0.0b32, beta)**, the same engine as a command line, a web app and now an MCP server, on the
  AI service you choose, with memory on your computer, a cost dashboard and tool permissions.
- **Bubs V2 (2.1.1, unchanged)**, the portable skill for other assistants, with a runner for the OpenAI API.

"Beta" means it works and is tested, but it isn't finished. Read **Known limits** below before you give it a
big job. Please tell us what breaks.

## On main since this release (not released yet)

- **Bubs Desktop 0.13.0 and app 2.0.0b33:** before a build, Pip asks which technology to use (once per
  project, with a recommendation and "You choose"), every role sticks to it and Bubs checks the files, and
  for a technology Bubs doesn't know it can read the official docs first and keep them as a skill.
- **Plugin 1.6.6 and app 2.0.0b34:** all 31 roles' packs take ideas from the best published skills
  (Anthropic, Google Chrome, Google Labs, Meta's Astryx, Supabase and others, credited), with new packs for
  the web, Postgres, system design, browser testing and the Material, Apple and Astryx looks.
- **Bubs Desktop 0.14.0 and app 2.0.0b35:** the technology card also asks the look (its own, Material, Apple
  style or Astryx), kept with the project; a request that names a look is the answer.
- **Bubs Desktop 0.15.0 and app 2.0.0b36:** with Run code on, Bubs opens each build in a browser already on
  the computer and tries it itself, with screenshots; **Finish this** sends the team back for only the gaps.
- **App 2.0.0b39:** Bubs' own local test server for a plain site starts at once on a Mac whose network name lookup is slow.
- **App 2.0.0b38:** Bubs' own checks are trustworthy: no false alarm for an option such as `maxAge: '1h'`, long files are read in parts, the browser test sends the main form (such as booking a class), and tests run in a scratch copy so test data never reaches the build.
- **App 2.0.0b37:** the Captain's first plan comes back readable, so builds don't pay for a repair call.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/bubs-v2/README.md) |
| Bubs on your Linux desktop | `Bubs_0.12.1_amd64.AppImage` (no install) or `Bubs_0.12.1_amd64.deb`, with `bubs-desktop-0.12.1-SHA256SUMS` | [Bubs Desktop](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or `bubs-app-2.0.0b32.zip` and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Bubs Desktop carries its own
Python, so it needs nothing else. Check each download against its `.sha256` or SHA256SUMS file first.
`bubs-app-2.0.0b32.verification.md` records the tests that were run from that exact zip. If you have an
earlier app installed, `bubs-app upgrade` moves you to this one.

## What's new since v2.0.0b24

**Bubs Desktop, easier to start and to use (0.9.0 to 0.12.1).**
- First start in three steps: pick the AI, paste its key, pick a model from the list that key can use.
- **Projects** group chats under one folder, one set of permissions chosen once at setup, and shared
  knowledge (notes, text files and results you add). Each chat outside a project asks for its folder.
- **Reply** to one message of a finished chat, and only that part is redone.
- **Files and Preview** tabs: see what the team wrote, edit it in a small code editor (CodeMirror), and preview
  the page or app it built. Neither can reach Bubs, your keys or files outside the folder.
- **Voice input** (Ctrl+Space): speech to words on your computer for free, after a one-time 82 MB model
  download, or through your OpenAI or Gemini key.
- **Approvals say what they're for** (Save a file, Delete a file, Start the app it built), with the file and
  folder. One yes covers a build's file saves, and Bubs keeps a copy of each file it replaces. A request that
  waits for you shows a system notification.
- Copy on every message. The web app gets the same projects, replies, voice and approvals.

**The team builds, runs and checks code (app 2.0.0b25 to 2.0.0b32).**
- A build is checked as one program: missing imports and exports, dependencies, the start file and pages the
  server serves are found without running anything, and the task that caused a problem fixes it. One task
  owns the core and the other code tasks build on it.
- With **Run code** on, the developer, tester and critic can install the build, run its tests, start it and
  open its pages, then fix or report what fails. You choose how often it asks: never, once per run, or before
  every command.
- A task no longer times out while it waits for your yes, and an unanswered question is no longer logged as a
  no.
- Work that saved nothing, ran out of steps or was cut off shows as **not finished**, never as done. The
  critic's fixes go back to the code. Developers get twice the tool steps and more reply room.
- **The cost limit is a limit (app 2.0.0b32).** It's checked before every model call, not only between tasks,
  and the security review and the critic keep a fifth of it, so they aren't what gets dropped. Developers who
  run the build test against separate data, so a finished app doesn't come with test orders and accounts.

**Bubs as a local MCP server (app 2.0.0b26).** `bubs-app mcp-server` lets AI apps on your computer (Claude
Desktop, Cursor, Claude Code) start a Bubs team and read its results. It's local only, with your own keys. A
run that could bill you needs a cost limit, and approvals stay with you in Bubs.

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/CHANGELOG.md) and
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/bubs-app/docs/CHANGELOG.md). Earlier betas
are in the [v2.0.0b24 notes](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b24).

## Known limits

Please read these before giving Bubs a big job.

- **A whole app is a starting point, not a finished product.** In the latest real run (app 2.0.0b31, Claude
  Haiku 5.5, Run code on), a cafe system with a QR menu, orders, payments and WhatsApp, Bubs built an app a
  cafe could click through: the QR link opens the table's menu, the cart, offer and tax sums were right, the
  order reached the kitchen board, and all 13 admin pages worked. Its own 43 tests passed. What it still
  lacked: QR images, a working payment gateway and WhatsApp sending (no keys to try them), and the checkout
  said "prices include 5% GST" while adding it on top. It built plain Node with a JSON file instead of the
  stack its architect designed, and the folder it handed over held its own test order and staff accounts (fixed in this release).
- **Read the critic's verdict and the "not finished" marks.** They say what is missing.
- **Big jobs take time and money.** That run took 20 minutes and cost $0.30 on Claude Haiku 5.5. It went
  over its $0.25 limit, because the limit was checked only between tasks, and the security review and the
  critic were skipped when it stopped. This release fixes that: the limit is checked before every model call and before the final summary, and a fifth of it is kept for the security review and the critic. Set a limit per run in Settings.
- **Run code runs what the team wrote on your computer.** It's off by default. Turn it on only in a folder you
  trust Bubs to work in.
- The Captain sometimes plans more roles than the team size allows, and its first plan sometimes needs a
  repair.
- On Ubuntu 22.04, Bubs Desktop started from a terminal prints a warning that `GLIBC_2.39` isn't found. It's harmless: that part of the C library is optional, and the app runs.
- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/bubs-app/README.md#honest-limits).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change: 1,321 tests (9 skipped). The app's own tests
  ship inside its zip and were run from the extracted zip for this release.
- The app's CI on Linux, Windows and macOS with Python 3.10 and 3.13.
- Real runs with an Anthropic key (Claude Haiku 5.5): seven whole-app cafe builds and one pet food shop build, which found most of
  the build fixes in this release. The last one, on app 2.0.0b31, ran in Bubs Desktop 0.12.0 on a real Linux
  desktop, and the app it built was checked by hand afterwards: customer and admin sides both worked.
- MCP: ten published MCP servers with the app's MCP client, and one short run where Claude used the official
  filesystem server. Bubs' own MCP server with the official MCP Python SDK as the client.
- Bubs Desktop 0.12.1 built from this release, with the engine inside running app 2.0.0b32. The .deb installs
  and starts on Ubuntu 22.04 and 24.04. Desktop 0.12.0 (the same app without the cost-limit fix) ran the cafe
  build above on a real Linux desktop.
- The Claude Code plugin, installed and used end to end. ChatGPT and Google Antigravity, in real runs of
  evaluation kit 2 inside those products (evaluation rounds six and eight).

Not yet tested:

- **Voice input with a real microphone**, and transcription through OpenAI or Gemini. The local speech model
  and the recording code were tested without a microphone.
- **Two real AI providers in one run** (a different AI per kind of task) with real keys.
- Real runs with OpenAI, Gemini or the other services. Only Anthropic has been used for real so far.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for
  ([how](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/bubs-app/docs/LIVE_CHECK.md)).
- Bubs' MCP server inside Claude Desktop or Cursor, and on Windows or macOS.
- Bubs Desktop on Wayland (it runs through XWayland by default), with more than one monitor, and on macOS or
  Windows (not built yet). The packages aren't signed: check them against the SHA256SUMS file.

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b32/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- A big build that starts and does what was asked.
- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- An outside security review of the app.
