# Bubs public beta 2: plugin 1.5.3, app 2.0.0b5 and Bubs Desktop 0.1.0

Since this release, main carries plugin 1.6.0, app 2.0.0b9 and Bubs Desktop 0.6.1: fixes from the round 4 tests, a shorter main skill file, a list of every Bubs job for Bubs Desktop, an expertise pack for every role and a new look for the app's page and Bubs Desktop (see CHANGELOG.md and
bubs-app/docs/CHANGELOG.md). The download table below points at the current files.

This is the second public beta of Bubs (the first was v2.0.0b3): a Captain that plans and checks the work, and a team of 31 AI
roles (research, strategy, finance, marketing, sales, operations, hiring, product, design, engineering,
QA and security). It comes in three parts:

- **The plugin and skills (1.5.3)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI and
  other assistants that read skills. Nothing to install beyond the skill, and no API key.
  Since the first beta (1.5.1), plugin 1.5.2 treats memory notes that came with a project folder as notes, not
  as your decisions, until you approve them. Plugin 1.5.3 suggests the right skill more often and keeps
  briefs within their size.
- **The Bubs app (2.0.0b5, beta)**, a local program that runs the same roles on the AI service you
  choose, with memory on your computer, a cost dashboard, tool permissions and an optional web app.
  2.0.0b4 adds the squad view (`GET /api/squad`) that Bubs Desktop reads. 2.0.0b5 fixes what the stress
  tests found: an empty or garbled answer no longer counts as done, and a locked or full disk gives a plain
  message.
- **Bubs Desktop (0.1.0, preview, Linux)**, the squad as a floating mascot above your other apps, which
  opens into the squad panel. It reads the plugin's widget server or the Bubs app. See
  [desktop/README.md](desktop/README.md).

"Beta" means it works and is tested offline, but no full app run with a real AI key has been reported
yet. Please tell us what breaks.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](README.md#-install) |
| Claude.ai or the Claude desktop app | `dist/bubs.zip` (and any quick-start zips in `dist/`) | [Install](README.md#-install) |
| ChatGPT | `dist/chatgpt/bubs.zip`, or a Custom GPT from `chatgpt/` | [Install](README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `dist/bubs-v2-skill.zip` | [Bubs V2](bubs-v2/README.md) |
| A floating squad on your Linux desktop | `Bubs_0.1.0_amd64.AppImage` (no install) or `Bubs_0.1.0_amd64.deb`, attached to this release, with `bubs-desktop-0.1.0-SHA256SUMS` | [Bubs Desktop](desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or `dist/bubs-app-2.0.0b9.zip` and its `.sha256` | [App install](bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Check the zip with its
`.sha256` file before you unzip it; `dist/bubs-app-2.0.0b9.verification.md` records the tests that were
run from that exact zip.

## What's new since 1.4.0 and the app alphas

- **Suggests a skill, then asks.** Before a bigger task the Captain names the skill that fits best and
  asks whether to use it or look for another. Nothing is installed without your yes.
- **The app runs on 13 services**: Anthropic, OpenAI, Gemini, Mistral, DeepSeek, xAI (Grok), Groq,
  OpenRouter, Together, Ollama, LM Studio, any OpenAI-compatible server, or an offline demo.
- **Cost you can see and cap**: dollars per run from built-in list prices (or yours), a token or dollar
  limit per run, and cheaper models for small roles.
- **Your files in a run**: text, CSV, JSON and code, and PDF, Word, Excel and PowerPoint files.
- **Workflows, follow-up runs and your own roles** in the app.
- **A smoother first run**: `setup` lists every service and says where the key goes; `doctor` checks
  the key and the model name without spending tokens and ends with what to do; a wrong key or model
  stops a run at once with the fix; Ctrl-C at a question stops cleanly.
- **Install with one command** on Linux, macOS and Windows, with the download checked first; `bubs-app
  upgrade` moves to a newer version, and Bubs tells you (at most once a day) when one is out.
- **Runs on its own**: `bubs-app service install` keeps the web app and its API running at login, with a
  stable API token for scripts and other programs ([API](bubs-app/docs/API.md)). It works with a cloud key
  or a local model.
- **Backup models**: when the main model fails or refuses, the task moves to a model you listed.
- **Writes for you**: a profile with your name, language, tone and format; learning stays off unless you
  turn it on.
- **Docker**: an image and a compose file that runs Bubs next to a local Ollama model, so nothing goes to a
  cloud service; `bubs-app open` opens the web app, starting it first if needed.
- **An animated team**: in the web app each role's bot acts out what it is doing, live.
- **Smarter memory**: briefs get only the memories that match, and memories that may disagree are flagged.

Full lists: [plugin changelog](CHANGELOG.md) · [app changelog](bubs-app/docs/CHANGELOG.md).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change; the app's own tests also ship
  inside its zip and are run from the extracted zip before each release.
- The app's CI runs on Linux, macOS and Windows with Python 3.10 and 3.13.
- Every AI service adapter against a local stand-in that speaks that service's documented format,
  streamed and not. Wrong-key handling against the real Claude and Gemini services.
- The web app in a real headless Chromium browser.
- The Claude Code plugin, installed and used end to end.
- The app installer on Linux from a freshly built zip (and a refused bad checksum); CI runs it on Linux,
  macOS and Windows. The background service is tested with its commands faked: it hasn't been started by
  a real systemd, launchd or Task Scheduler yet.
- The Docker image, built from the release zip and run on Linux: health check, API token and a demo run.
  The compose file with Ollama was checked for valid syntax only; it hasn't run with a real model.
- Bubs Desktop on Linux under X11 (a virtual display with a compositor): the mascot, the squad panel,
  dragging, reading a live Bubs app run. CI builds the AppImage and `.deb`. One person has installed it on
  their own Linux computer and reports it working.

Not yet tested:

- **A full app run with a real AI key.** `python3 -m bubs_core live-check` does a short, capped check
  against the services you have keys for and writes a report without your keys in it
  ([how](bubs-app/docs/LIVE_CHECK.md)). Reports are very welcome.
- MCP servers other than a stand-in, and web search on the real services.
- The ChatGPT, Gemini app, Gemini CLI and Antigravity CLI routes inside those products. They follow each
  product's published format.
- The web app in browsers other than Chromium.
- Bubs Desktop on Wayland (it runs through XWayland by default), with more than one monitor, and on macOS
  or Windows (not built yet). The packages aren't signed: check them against the SHA256SUMS file.

## Known limits

- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Token counts are labelled actual (from the service) or estimated (counted by Bubs).
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](bubs-app/README.md#honest-limits).

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

## Before a stable release

- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- A real MCP server tried end to end.
- An outside security review of the app.
- Steady macOS results in CI (its jobs are often cancelled before a machine picks them up).
