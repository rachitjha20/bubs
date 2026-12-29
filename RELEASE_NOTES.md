# Bubs public beta 7: plugin 1.6.5, app 2.0.0b24, Bubs Desktop 0.8.2 and Bubs V2 2.1.1

This is the seventh public beta of Bubs (the last one was v2.0.0b20): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). It comes in four parts:

- **The plugin and skills (1.6.5, unchanged)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI
  and other assistants that read skills. Nothing to install beyond the skill, and no API key.
- **Bubs Desktop (0.8.2, preview, Linux)**, an app of its own: a full window with your chats, the
  conversation and the team, and Pip, the captain bird, as the small companion. The Bubs engine is inside,
  now app 2.0.0b24. See [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/desktop/README.md).
- **The Bubs app (2.0.0b24, beta)**, the same engine as a command line and a web app, on the AI service you
  choose, with memory on your computer, a cost dashboard and tool permissions.
- **Bubs V2 (2.1.1, unchanged)**, the portable skill for other assistants, with a runner for the OpenAI API.

"Beta" means it works and is tested, but it isn't finished. Read **Known limits** below before you give it a
big job. Please tell us what breaks.

## On main since this release (not released yet)

- **App 2.0.0b25:** a build is checked as one program. The fifth real cafe-system run wrote 47 files, but
  the app crashed on start because one file imported a name another didn't export. Bubs now finds that
  kind of problem without running anything, and the task that caused it fixes it. Code tasks build on
  one core in turn. If you turn on the new run check, Bubs asks you, then installs the app and starts it
  briefly.
- **App 2.0.0b26:** Bubs as an MCP server. AI apps on your computer (Claude Desktop, Cursor, Claude Code) can
  start a Bubs team and read its results through `bubs-app mcp-server`. It's local only, with your own keys.
  A run that could bill you needs a cost limit, and approvals stay with you in Bubs.
- **Bubs Desktop 0.9.0 and app 2.0.0b27:** easier to start and to trust. The first start asks for the AI,
  its key and a model picked from the list your key can use. Each chat asks which folder to save its
  files in. An approval shows the file, the folder and what would be written before you say yes.
- **App 2.0.0b28:** a task no longer times out while it waits for your yes. In a real pet food run the
  developer's file save waited until its time ran out, so no code was built. The time limit now pauses
  while Bubs waits for you and counts from the task's latest progress. A question nobody answered is no
  longer logged as a no.
- **App 2.0.0b29:** Bubs' team can run and test what it builds. With *Run code* on, the developer, tester
  and critic install the build, run its tests, start it and open its pages, then fix or report what
  fails. You choose how often it asks: never, once per run, or every command.
- **Bubs Desktop 0.11.0 and app 2.0.0b30:** projects, replies and voice. A project groups chats with one
  folder, one set of permissions chosen once at setup, and one shared knowledge base. You can reply to a
  single message and only that part is redone. Voice turns speech into words on your computer, free, or
  through your provider's key. The web app gets the same.
- **Bubs Desktop 0.12.0 and app 2.0.0b31:** whole builds get further. One yes covers creating and
  replacing files (Bubs keeps a copy of what it replaces), waiting requests show a system notification,
  unfinished work is never shown as done, the critic's fixes go back to the code, developers get more
  steps and reply room, and the code check finds pages the server serves that nobody wrote.
- **Bubs Desktop 0.12.1 and app 2.0.0b32:** the cost limit holds inside a task and for the final
  summary, 20% of it is kept for the security review and critic, and test data stays out of the app.
- **Bubs Desktop 0.13.0 and app 2.0.0b33:** before a build, Pip asks which technology to use (once per
  project, with a recommendation and "You choose"), every role sticks to it and Bubs checks the files, and
  for a technology Bubs doesn't know it can read the official docs first and keep them as a skill.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/bubs-v2/README.md) |
| Bubs on your Linux desktop | `Bubs_0.8.2_amd64.AppImage` (no install) or `Bubs_0.8.2_amd64.deb`, with `bubs-desktop-0.8.2-SHA256SUMS` | [Bubs Desktop](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or the `bubs-app-<version>.zip` attached to the release and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Bubs Desktop carries its own
Python, so it needs nothing else. Check each download against its `.sha256` or SHA256SUMS file first.
`bubs-app-<version>.verification.md` records the tests that were run from that exact zip. If you have an
earlier app installed, `bubs-app upgrade` moves you to this one.

## What's new since v2.0.0b20

**Workload balancing and a live task board (app 2.0.0b21).**
- Tasks start as soon as their own inputs are ready instead of waiting for a whole wave, and go to the
  least-loaded worker of their role.
- Finished work waits in Review until a separate critic approves it. Rejected work gets a linked
  correction task.
- A run whose critic asked for fixes that were never made now ends as **partial**, not "ok".
- The run page shows the board live. Local models run one call at a time by default.

**Big builds (app 2.0.0b22 and 2.0.0b23).**
- The first code task must deliver a core that starts, and roles pick sensible defaults instead of
  stopping to ask.
- Files a role already wrote aren't sent again on every step, and Anthropic caches the conversation, so a
  big build costs far fewer tokens.
- A thinking model's conversation is sent back unchanged. Before, Anthropic could refuse a developer's next
  call halfway through a build.
- The security review and the critic still check what exists when work before them failed, and a failed
  task lists the files it wrote.
- The Captain's plan survives trailing commas and role aliases, and the Captain is asked once to fit the
  team size.

**MCP tools tested against 10 real servers (app 2.0.0b24).**
- Tried with the official filesystem, memory, everything, git, time and fetch servers, a Python SDK server
  over HTTP, and the remote DeepWiki, Hugging Face and Cloudflare docs servers.
- Fixes found there: Gemini no longer rejects tool schemas with `$schema` or `additionalProperties`, proxy
  settings reach servers started by Bubs, remote servers behind Cloudflare accept Bubs' requests, `npx`
  servers start on Windows, a server that fails to start shows the end of its error output, and resource
  links in tool results are shown.

**The manual installer asks first.** `install.sh` lists the hooks and status line it would add to Claude
Code's `settings.json` and changes the file only after you say yes. A status line you already have is kept.

**macOS checks finish again in CI.**

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/CHANGELOG.md) and
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/bubs-app/docs/CHANGELOG.md). What came in
earlier betas is in the [v2.0.0b20 notes](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b20).

## Known limits

Please read these before giving Bubs a big job.

- **A request for a whole app can still come back unfinished.** In the latest real run (app 2.0.0b23,
  Claude Haiku 5.5), a cafe system with a QR menu, orders, payments and WhatsApp, Bubs wrote 47 files: an
  Express app with customer pages, a database schema, payments in test mode, WhatsApp, offers and tests.
  The security, QA and critic roles all ran. But the app didn't start: one file used a function another
  didn't provide, the developers disagreed on the database, and there were no admin pages. The critic
  said so, and the run ended as partial. Ask for one part at a time, or treat the result as a starting
  point.
- **Read the critic's verdict.** A run now ends as partial when the critic's requested fixes weren't made,
  but the verdict says what is wrong.
- **Big jobs can reach your spending limit.** That run cost $0.24 of its $0.25 limit on Claude Haiku 5.5
  and took 16 minutes. A larger model costs more. Set a limit per run in Settings.
- The Captain sometimes plans more roles than the team size allows, and its first plan sometimes needs a
  repair.
- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Token counts are labelled actual (from the service) or estimated (counted by Bubs).
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/bubs-app/README.md#honest-limits).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change: 1,218 tests. The app's own tests
  ship inside its zip and were run from the extracted zip for this release.
- The app's CI on Linux, Windows and macOS with Python 3.10 and 3.13.
- Every AI service adapter against a local stand-in that speaks that service's documented format.
- Real runs with an Anthropic key (Claude Haiku 5.5): five real cafe-system builds, which found the
  big-build faults fixed since the last beta, and the team test in evaluation round seven.
- A real MCP server with a real AI: one run where Claude used the official filesystem server on a
  throwaway folder, called the right tools and put the file's contents in its answer ($0.004).
- 10 real MCP servers with the app's MCP client (no AI model).
- Bubs Desktop 0.8.2 built from this release, with the engine inside running app 2.0.0b24.
- The Claude Code plugin, installed and used end to end. ChatGPT and Google Antigravity, in real runs
  of evaluation kit 2 inside those products (evaluation rounds six and eight).

Not yet tested:

- **The Desktop 0.8.2 AppImage and .deb on a real desktop.** They were built and checked here, but not yet
  installed on a real Linux computer.
- **Two real AI providers in one run** (a different AI per kind of task) with real keys.
- Real runs with OpenAI, Gemini or the other services. Only Anthropic has been used for real so far.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for
  ([how](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/bubs-app/docs/LIVE_CHECK.md)).
- Whether OpenAI and Anthropic accept every real MCP server's tool schemas, and `npx` servers on a real
  Windows computer.
- Bubs Desktop on Wayland (it runs through XWayland by default), with more than one monitor, and on macOS or
  Windows (not built yet). The packages aren't signed: check them against the SHA256SUMS file.

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b24/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- A big build that starts and works.
- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- An outside security review of the app.
