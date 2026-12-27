# Bubs public beta 6: plugin 1.6.5, app 2.0.0b20, Bubs Desktop 0.8.1 and Bubs V2 2.1.1

This is the sixth public beta of Bubs (the last one was v2.0.0b13): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). It comes in four parts:

- **The plugin and skills (1.6.5)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI and
  other assistants that read skills. Nothing to install beyond the skill, and no API key.
- **Bubs Desktop (0.8.1, preview, Linux)**, now an app of its own: a full window with your chats, the
  conversation and the team, and Pip, the captain bird, as the small companion. The Bubs engine is inside,
  so you don't need to start anything else. See [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/desktop/README.md).
- **The Bubs app (2.0.0b20, beta)**, the same engine as a command line and a web app, on the AI service you
  choose, with memory on your computer, a cost dashboard and tool permissions.
- **Bubs V2 (2.1.1)**, the portable skill for other assistants, with a runner for the OpenAI API.

"Beta" means it works and is tested, but it isn't finished. Read **Known limits** below before you give it a
big job. Please tell us what breaks.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-v2/README.md) |
| Bubs on your Linux desktop | `Bubs_0.8.1_amd64.AppImage` (no install) or `Bubs_0.8.1_amd64.deb`, with `bubs-desktop-0.8.1-SHA256SUMS` | [Bubs Desktop](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or `bubs-app-2.0.0b20.zip` and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Bubs Desktop carries its own
Python, so it needs nothing else. Check each download against its `.sha256` or SHA256SUMS file first.
`bubs-app-2.0.0b20.verification.md` records the tests that were run from that exact zip. If you have an
earlier app installed, `bubs-app upgrade` moves you to this one.

## What's new since v2.0.0b13

**Bubs Desktop is its own app (0.7.0 to 0.8.1).**
- A full window: your chats on the left, the conversation in the middle and the team on the right. Pip stays
  as the small window that floats above your other apps.
- The Bubs engine is inside the package, so Desktop works without the web app. The two share your settings,
  keys and history in `~/.bubs`.
- Chats: a chat list, new chat, old chats with their history, and follow-ups that remember.
- Set everything up in Desktop's Settings: the AI provider, model, spending limit per run, reply length,
  models by task size, a backup AI, and an API key saved where only you can read it. The message box says
  why it's off and offers the fix.

**A different AI for each kind of task (app 2.0.0b19, Desktop 0.8.1), if you want one.** Code, design,
strategy, marketing, operations, helpers and checking can each get their own provider and model. One main
AI stays the default for everything else and for the Captain. Desktop has a key picker for each provider.

**Big jobs that used to fail (app 2.0.0b14 to 2.0.0b20).**
- A reply that hits the output limit is noticed on every provider and asked again with more room (setting
  `max_tokens_ceiling`). Before, a big job could stop with nothing.
- Big builds are written file by file. A developer that tries to write a whole app in one reply is asked to
  go on one file at a time, a role can take up to 20 tool steps and sums up when it runs out, and the critic
  checks what finished when one stage fails.
- A software build that Bubs plans itself gets developers and a designer in stages.
- Every role, the critic and the final answer get your request in your own words, and attached files in
  full when they fit. Code keeps its indentation on the way to the critic.
- Failed calls now count in the cost and in the spending limit.

**Fewer false alarms from the critic (plugin 1.6.5, app 2.0.0b18).** The Judge now blocks only on faults it
can show, and lists other suggestions as notes that don't change the verdict. In our checking test it raised
fewer false alarms than a plain review on a fresh set, and still caught every planted mistake.

**OpenAI runner fixes (Bubs V2 2.1.1).** Six faults in the runner for the OpenAI API are fixed. The app
carries the fixed skill too.

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/CHANGELOG.md),
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-app/docs/CHANGELOG.md) and
[Bubs V2 changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-v2/CHANGELOG.md). What came in earlier
betas is in the [v2.0.0b13 notes](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b13).

## Known limits

Please read these before giving Bubs a big job.

- **A request for a whole app can come back unfinished.** In a real run, a cafe system with a QR menu,
  orders, payments and WhatsApp, Bubs saved 26 files (plans, admin pages and some code), but the result
  couldn't be started: the customer menu, the order and payment code and the database code were missing.
  Ask for one part at a time, or treat the result as a starting point.
- **A run can say "ok" even when the critic asked for fixes.** Read the critic's verdict at the end of the
  run, not only the status.
- **Big jobs can reach your spending limit.** That cafe run cost $0.20 on Claude Haiku 5.5, close to its
  $0.25 limit. A larger model costs more. Set a limit per run in Settings.
- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Token counts are labelled actual (from the service) or estimated (counted by Bubs).
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-app/README.md#honest-limits).


## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change: 1,140 tests. The app's own tests
  ship inside its zip and were run from the extracted zip for this release.
- The app's CI on Linux and Windows with Python 3.10 and 3.13. macOS jobs often wait without a machine.
- Every AI service adapter against a local stand-in that speaks that service's documented format, streamed
  and not.
- Real runs with an Anthropic key (Claude Haiku 5.5): three real cafe-system builds, which found
  the big-job faults fixed in this release, and the team test in evaluation round seven.
- Bubs Desktop 0.8.1 built from this release, with the engine inside running app 2.0.0b20. Earlier 0.8
  builds were tried in a real window in a virtual display, with settings and a test key saved to the
  private keys file.
- The Claude Code plugin, installed and used end to end. ChatGPT and Google Antigravity, in real runs
  of evaluation kit 2 inside those products (evaluation rounds six and eight).

Not yet tested:

- **The Desktop 0.8.1 AppImage and .deb on a real desktop.** They were built and checked here, but not yet
  installed on a real Linux computer.
- **Two real AI providers in one run** (a different AI per kind of task) with real keys. Settings were saved
  and checked, but no run has used two providers.
- Real runs with OpenAI, Gemini or the other services. Only Anthropic has been used for real so far.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for and
  writes a report without your keys in it
  ([how](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/bubs-app/docs/LIVE_CHECK.md)).
- MCP servers other than a stand-in, and web search on the real services.
- Bubs Desktop on Wayland (it runs through XWayland by default), with more than one monitor, and on macOS or
  Windows (not built yet). The packages aren't signed: check them against the SHA256SUMS file.

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b20/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- A real MCP server tried end to end.
- An outside security review of the app.
- Steady macOS results in CI (its jobs are often cancelled before a machine picks them up).
