# Bubs public beta 5: plugin 1.6.4, app 2.0.0b13 and Bubs Desktop 0.6.3

This is the fifth public beta of Bubs (the last one was v2.0.0b12): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). It comes in three parts:

- **The plugin and skills (1.6.4)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI and
  other assistants that read skills. Nothing to install beyond the skill, and no API key.
- **The Bubs app (2.0.0b13, beta)**, a local program that runs the same roles on the AI service you choose,
  with memory on your computer, a cost dashboard, tool permissions and a web app.
- **Bubs Desktop (0.6.3, preview, Linux)**, your team in a small window that floats above your other apps,
  with Pip, the captain bird, as its mascot. It shows every Bubs job on your computer and the team working
  as a chat. See [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/desktop/README.md).

"Beta" means it works and is tested offline, but no app run with a real AI key, and no full team run with
this version, has been reported yet. Please tell us what breaks.

## On main since this release (not released yet)

- **App 2.0.0b25:** a build is checked as one program. The fifth real cafe-system run wrote 47 files, but
  the app crashed on start because one file imported a name another didn't export. Bubs now finds that
  kind of problem without running anything, and the task that caused it fixes it. Code tasks build on
  one core in turn. If you turn on the new run check, Bubs asks you, then installs the app and starts it
  briefly.
- **App 2.0.0b24:** MCP tried against ten published servers, such as the official filesystem, git and
  fetch servers, DeepWiki and Hugging Face. With Gemini, any official MCP server broke the request; servers
  that fetch the web failed behind a proxy; Cloudflare-hosted servers refused Bubs. All fixed.
- **App 2.0.0b23:** the fourth real cafe-system run stopped when Anthropic refused the developer's next
  call, because 2.0.0b22 changed earlier turns of a thinking model's conversation. History now stays
  unchanged, the security review and the critic still check what exists when work before them failed,
  and a failed task lists the files it wrote.
- **App 2.0.0b22:** a big build starts with a core that runs, and costs far fewer tokens. Files a role
  already wrote aren't sent again on every step, the first code task must deliver something that starts,
  and roles pick sensible defaults instead of stopping to ask. Found by the third real cafe-system run,
  which finished every role but saved nothing that could start.
- **App 2.0.0b21:** workload balancing and a shared task board. Tasks start when their own inputs are
  ready (no more waiting for a whole wave), work goes to the least-loaded worker of its role, finished work
  waits in Review until a separate critic approves it, and a rejected task gets a linked correction task.
  The run page shows the board live.
- **App 2.0.0b20:** big builds are written file by file. A developer that tries to write a whole app in
  one reply is asked to go on one file at a time, a role can take up to 20 tool steps and sums up when it
  runs out, the critic checks what finished when one stage fails, and only one role decides the colours.
  Found by the second real cafe-system run, which still saved no code.
- **Bubs Desktop 0.8.1 and app 2.0.0b19:** a different AI for each kind of task, if you want one (code,
  design, strategy, marketing, operations, helpers, checking), with one main AI as the default for the rest
  and for the Captain. Set in Desktop's Settings, with a key picker for each provider.
- **Bubs Desktop 0.8.0:** Desktop is its own app, with the Bubs engine inside, a full window (chats, the
  conversation, the team) and Pip as the small companion. It shares `~/.bubs` with the web app.
- **Plugin 1.6.5 and app 2.0.0b18:** the Judge (critic) now blocks only on faults it can show and lists
  extra suggestions as notes that don't change the verdict. In the checking test it had called correct work
  wrong far more often than a plain review; after the change it raised fewer false alarms than a plain review
  on a fresh set, while catching every planted mistake.
- **Bubs Desktop 0.7.0 and app 2.0.0b17:** chats in Desktop (a chat list, new chat, old chats with their
  history, follow-ups that remember), and the Bubs app set up from Desktop's Settings: start and stop it,
  start at login, AI provider, model, limit per run, reply length, models by task size, a backup AI, and an
  API key saved where only you can read it. The message box says why it's off and offers the fix.
- **App 2.0.0b16:** big jobs no longer fail when a reply hits the output limit. Bubs notices the cut-off
  on every provider and asks again with more room (new setting `max_tokens_ceiling`), failed calls now count
  in the cost and spending limits, and a software build that Bubs plans itself gets developers and a
  designer in stages. Found by a real cafe-system run that produced nothing.
- **App 2.0.0b15:** code a role writes keeps its indentation on its way to the critic and the final answer
  (it arrived flat, so copied Python didn't run), and the Captain's plan is found even with other JSON
  around it.
- **App 2.0.0b14:** every role, the critic and the final answer now get the request in your own words, and
  attached files in full when they fit. Before, anything pasted into a request reached only the Captain,
  and each role saw at most 8 short passages of a file. Found while preparing the full-team test.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/bubs-v2/README.md) |
| Your team on your Linux desktop | `Bubs_0.6.3_amd64.AppImage` (no install) or `Bubs_0.6.3_amd64.deb`, with `bubs-desktop-0.6.3-SHA256SUMS` | [Bubs Desktop](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or the release's `bubs-app-<version>.zip` and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Check each download against its
`.sha256` or SHA256SUMS file first. `bubs-app-2.0.0b13.verification.md` records the tests that were run
from that exact zip. If you have an earlier app installed, `bubs-app upgrade` moves you to this one.

## What's new since v2.0.0b12

Pip, the captain bird, is now everywhere and moves like a bird. There are no new features, fixes or
settings, and the API and data are the same as v2.0.0b12. The plugin's one-line description no longer
calls Bubs token-efficient, since it uses more tokens than one plain assistant.

- The corner widget draws the Captain as Pip, and the panel header shows Pip instead of a robot (plugin
  1.6.3). The plugin icon is Pip too.
- Bubs Desktop has Pip app and tray icons instead of the old robot (0.6.2).
- Pip turns its head, pecks, flaps its wings and ruffles its feathers among its idle moves in Bubs Desktop
  (0.6.3) and on the Bubs app's page (2.0.0b13). In the corner widget's dock it breathes, blinks, looks
  around, pecks, hops and flaps (plugin 1.6.4). With "reduce motion" set, Pip stays still.

## In v2.0.0b12: two security fixes

- The app's web API now checks its token in a way that doesn't leak timing information (app 2.0.0b12).
- An unattended Captain started by the opt-in headless waker can use only Bubs' own task-tracking commands.
  It can no longer run saved checks, install skills, or change setup, settings or memory approvals (plugin
  1.6.2).

## What's new since v2.0.0b5

**Every role has its own expertise (plugin 1.6.0, app 2.0.0b7).** Each of the 31 roles has a short pack
with what a strong model tends to skip in that job: the house rules, the checks before handing work back,
and which approach to pick when. The designer knows when a familiar pattern beats a new one, the
researchers know what to gather and how far to trust it, and the developer has a Laravel pack that loads
only in a Laravel project. A pack loads only when its role works. Whether the packs raise scores hasn't
been measured yet; a first, larger version made no difference in a test and was cut down.

**Several projects at once (plugin 1.5.7, Desktop 0.4.0).** Two or three Claude Code sessions can each run
a Bubs job in its own folder. Every job is listed in one place, and Bubs Desktop finds them all by itself,
with nothing to start and no port to share. A job in a subfolder no longer writes into its parent's.

**Bubs Desktop grows up (0.1.0 to 0.6.3).**
- A team chat: your request, the Captain checking it and handing out tasks, and each teammate starting,
  typing and reporting back. It's built only from what really happened in the run.
- A message box to start or stop an app run from the window.
- A Projects view that puts the job that needs you first.
- A new look, and Pip: a plump coral bird in a navy captain's cap who breathes, blinks, follows your
  pointer, does a move of its own every few seconds, flaps when something waits for your OK and cheers when
  a run ends well. With "reduce motion" set, Pip stays still.

**A new look for the app's web page (app 2.0.0b8 and 2.0.0b9).** A navy side menu, a Home page that shows
what's running and what needs you, and a run page that reads as a team chat, with the plan ticking itself
off beside it. Pip is the Captain here too.

**Fixes.**
- The corner widget (`bubs.py serve`) answers only this computer: other web pages you open can no longer
  read your goal and tasks from it. Embedding it on a page at another address now needs that address
  allowed first (1.6.1).
- The one-command app installers and the app's update notice now follow published GitHub releases, not
  unreleased work on the main branch; `--main` keeps the old way for testers (2.0.0b11).
- Corrected claims in the README and website: 31 subagents (not 25), the 85% budget stop is an instruction
  to the Captain rather than a hard block, and Bubs uses more tokens than one plain assistant (1.6.1).
- The app refuses a missing, empty or oversized goal with a plain message (2.0.0b6).
- Plugin hooks show only what really ran: a new session isn't counted as a finished run, and a turn that
  ends on an error no longer leaves the Captain "planning" for good (1.5.6).
- Solo work reads a much shorter main skill file (1.5.5), and the default budget really is 400k.
- The app's package info and the Bubs V2 README now name the right licence, Apache-2.0, as the
  repository's LICENSE file does (they said MIT before; 2.0.0b10).
- Reviews are labelled honestly: a task checked by another role shows as reviewed, one agent checking its
  own work shows as a self-check, and a task can't be closed without a verdict (1.5.4).

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/CHANGELOG.md) and
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/bubs-app/docs/CHANGELOG.md).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change. The app's own tests ship inside its
  zip and were run from the extracted zip for this release.
- The app's CI on Linux, macOS and Windows with Python 3.10 and 3.13.
- Every AI service adapter against a local stand-in that speaks that service's documented format, streamed
  and not. Wrong-key handling against the real Claude and Gemini services.
- The web app in a real headless Chromium browser.
- The Claude Code plugin, installed and used end to end.
- Evaluations, all published with their methods: in the latest one, on fresh one-agent tasks, Bubs gave no
  measurable gain and used about 11% more tokens. Bubs helps most when a job needs several roles.
- Bubs Desktop on Linux under X11 in a virtual display, and installed on one real Linux computer, where it
  runs with the Bubs app.

Not yet tested:

- **A full team run with this version.** No run of the whole team on plugin 1.6.0 has been reported yet.
- **An app run with a real AI key.** So far the app has run only with its offline demo model or stand-ins.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for and
  writes a report without your keys in it
  ([how](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/bubs-app/docs/LIVE_CHECK.md)). Reports are very
  welcome.
- MCP servers other than a stand-in, and web search on the real services.
- The ChatGPT, Gemini app, Gemini CLI and Antigravity routes inside those products. They follow each
  product's published format.
- The web app in browsers other than Chromium.
- Bubs Desktop on Wayland (it runs through XWayland by default), on GNOME and KDE in depth, with more than
  one monitor, and on macOS or Windows (not built yet). The packages aren't signed: check them against the
  SHA256SUMS file.

## Known limits

- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Token counts are labelled actual (from the service) or estimated (counted by Bubs).
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/bubs-app/README.md#honest-limits).

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b13/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- A real MCP server tried end to end.
- An outside security review of the app.
- Steady macOS results in CI (its jobs are often cancelled before a machine picks them up).
