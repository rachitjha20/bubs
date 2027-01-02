# Bubs public beta 10: plugin 1.6.6, app 2.0.0b54, Bubs Desktop 0.28.0 and Bubs V2 2.1.1

This is the tenth public beta of Bubs (the last one was v2.0.0b38): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). **Bubs Desktop now comes for Windows and Mac as well as Linux.**
It comes in four parts:

- **The plugin and skills (1.6.6)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI and other
  assistants that read skills. Nothing to install beyond the skill, and no API key. Unchanged since beta 9.
- **Bubs Desktop (0.28.0, preview)** for Linux, Windows 10 and 11 (64-bit) and Macs with Apple Silicon, an app
  of its own with the Bubs engine inside. See
  [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/desktop/README.md).
- **The Bubs app (2.0.0b54, beta)**, the same engine as a command line, a web app and an MCP server, on the
  AI service you choose.
- **Bubs V2 (2.1.1)**, the portable skill for other assistants, with a runner for the OpenAI API. Unchanged.

"Beta" means it works and is tested, but it isn't finished. Read **Known limits** below before you give it a
big job. Please tell us what breaks.

## On main since beta 10 (not released yet)

- **App 2.0.0b64 and Bubs Desktop 0.38.0:** two AIs race, off by default. Turn it on in Settings, pick the
  second AI, and a "Race two AIs" switch appears for each request. Both AIs do the request, each in its own copy
  of the folder, and a checker picks the better result: Bubs' own checks first, then a comparison that doesn't
  know which AI made which. Only the pick reaches your folder, Undo takes it back, and you can use the other
  one instead. A race costs about twice as much.
- **App 2.0.0b63 and Bubs Desktop 0.37.0:** scheduled jobs. A new Jobs page in Bubs Desktop and the web app:
  a request Bubs starts by itself every day, on some weekdays, every few hours or once, each with its own cost
  limit per run (and per month if you like). Jobs run on your computer with your own key, only while Bubs is
  open. A time that passed while Bubs was closed is missed, never made up when Bubs opens, unless you ask for
  one run when it opens.
- **App 2.0.0b62 and Bubs Desktop 0.36.0:** shops that look current. A different drawing for each product,
  stock template colours deepened, two design skills per task instead of five, a design that wasn't saved
  shows as unfinished, and the look review uses another saved AI that can see pictures when the reviewer's
  can't.
- **App 2.0.0b61 and Bubs Desktop 0.35.0:** fixes from the first real build, a plant shop with Razorpay,
  email and WhatsApp. A request that mentions email is no longer mistaken for a document, so shops get their
  technology and services question, the look kit and the look review. A tool call that a model writes out
  as text is now carried out. Finish this asks once before it starts a paid run. Services has its own entry
  in each project, and keys can go in before a build picks the service.
- **App 2.0.0b60 and Bubs Desktop 0.34.0:** work on GitHub projects. Open a repository of yours as a project,
  let the team change it, then press Send as pull request: you see the branch, the title and text, every
  changed file and its change, what stays behind and the security check first. Bubs pushes only its own
  bubs/ branch, never the main branch and never with force, and its changes go as a pull request for you to
  merge. The token stays in your keyring and never reaches the AI.
- **App 2.0.0b59 and Bubs Desktop 0.33.0:** fixes from checking Put it online, payments and messages against
  each service's current docs. Apps that send WhatsApp order updates now use Graph API v25.0, because Meta
  retires v21.0 on 21 Jan 2027. Every service call from a built app names the app in its User-Agent, since
  Resend refuses calls without one. A new Cloudflare account that has no workers.dev address yet gets a plain
  message before anything is uploaded.
- **App 2.0.0b58 and Bubs Desktop 0.32.0:** seven more AI services: Fireworks AI, Cerebras, Moonshot AI
  (Kimi), Z.ai (GLM), NVIDIA, Hugging Face and DeepInfra, so Bubs works with 17 hosted services plus Ollama,
  LM Studio and any other OpenAI-compatible server. Bubs Desktop now takes that server's address itself. A
  free check with a fake key reached every one of the 17. Clearer messages when xAI refuses a key, when a model
  has been retired, and when a service's model list is open to anyone (OpenRouter, NVIDIA, Hugging Face), so a
  wrong key is no longer shown as working. Only Claude and Groq have done real work in Bubs so far.
- **App 2.0.0b57, Bubs Desktop 0.31.0 and plugin 1.6.8:** every non-design role fits its work to the user.
  It writes the user's brief first, keeps the user's limits (discount, budget, dates) as hard limits, and puts
  anything the user didn't give in [brackets] under "For you to confirm" instead of inventing it. There are
  new skills for launches, pricing, cash flow, contracts and releases. In blind tests on fresh jobs, invented
  details fell from 34 to 9. Sales keeps its earlier skill because it didn't win.
- **App 2.0.0b56 and Bubs Desktop 0.30.0:** the look fix now runs in a normal small build. The designer stays
  in a team of 4, a site saved in a subfolder gets the browser test and the look review, the answer says when
  the browser test couldn't run, and a booking site whose owner sees the bookings is offered a technology with
  a server first.
- **App 2.0.0b55, Bubs Desktop 0.29.0 and plugin 1.6.7:** design skills for every kind of work. The designer
  gets a pack for landing pages, shops, booking sites, portfolios, blogs and docs, marketplaces, dashboards,
  phone apps, forms and checkout, games, emails, social posts, slides, logos and brand kits, and print, and the
  content writer one for website words, social posts, emails and articles. Each comes only when the request
  names its kind. The designer and the design critic also check that the result is made for this user, not a
  template with their name on it.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/bubs-v2/README.md) |
| Bubs Desktop on Linux | `Bubs_0.28.0_amd64.AppImage` (no install) or `Bubs_0.28.0_amd64.deb` | [Linux](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/desktop/README.md) |
| Bubs Desktop on Windows 10 or 11 (64-bit) | `Bubs_0.28.0_x64-setup.exe` (installs for you only, no admin needed) | [Windows](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/desktop/README.md#install-windows) |
| Bubs Desktop on a Mac with Apple Silicon (M1 or later) | `Bubs_0.28.0_aarch64.dmg` | [Mac](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/desktop/README.md#install-macos) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or `bubs-app-2.0.0b54.zip` and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/bubs-app/docs/INSTALLATION.md) |

Check each download first. `bubs-desktop-0.28.0-SHA256SUMS` covers all four Desktop files, and the others have
a `.sha256`. Bubs Desktop carries its own Python, so it needs nothing else. The app needs Python 3.10 or newer.
`bubs-app-2.0.0b54.verification.md` records the tests run from that exact zip. `bubs-app upgrade` moves an
installed app to this one.

**The Windows and Mac versions aren't signed yet**, so each system warns the first time you open Bubs:
- **Windows:** SmartScreen says "Windows protected your PC". Choose **More info**, then **Run anyway**.
- **Mac:** open the disk image, drag Bubs to Applications and start it from there. macOS says it can't check
  Bubs. Open **System Settings, Privacy & Security**, scroll down, choose **Open Anyway** next to Bubs, and
  confirm. On macOS 15 and later, right-click and Open no longer skip this. There's no version for Intel Macs
  yet.

## What's new since v2.0.0b38

**Bubs Desktop for Windows and Mac (0.16.0 and 0.24.0).** The same app as on Linux, with its own engine
inside. The engine stops when Bubs closes or crashes, on every system.

**See what a request changed, and undo it (app 2.0.0b40, Desktop 0.17.0).** Under every finished request,
the files it added, changed and deleted, line by line, and Undo in one tap. A file you changed since is left
alone unless you pick it, and Redo brings back what an undo replaced.

**Show what you mean (2.0.0b49, Desktop 0.26.0).** Paste or drop up to 4 pictures with a request, or click
part of the preview and say "change this". Bubs sends that part with the file it lives in. An AI that can't
see pictures gets the words only, and the run goes on.

**Apps that look finished (2.0.0b51, Desktop 0.27.0).** Each build gets a look kit: open-licence fonts,
colours with their contrast checked, icons and drawings. An AI that can see pictures reviews screenshots of
the build and fixes what looks off once, inside the cost limit. Sites get pictures from your own photos, your
free Pexels or Unsplash key, AI pictures when you say yes for that request, or drawings. (There's no 2.0.0b50.)

**Put it online in one step (2.0.0b54, Desktop 0.28.0).** Cloudflare for plain sites, Fly.io for apps with
a server, on your own account. A review card first shows the address, the cost, what goes and what stays,
and a security check of exactly what will be uploaded. Nothing goes until you press. If an update fails, the
last version comes back, and Take offline removes it.

**Payments, email and WhatsApp in the apps Bubs builds (2.0.0b54).** The technology question also asks which
services the app uses: Razorpay or Stripe, Resend or SMTP email, and WhatsApp (a free chat link, or order
updates through the Cloud API). The team uses the safe pattern: the provider's own payment page, orders marked
paid only on a signed notice, and prices from the server. Builds are tested with local stand-ins, and the
browser test also sends a wrongly signed notice. Each service's test and live keys are kept outside the
project folder in a Services panel. An app goes live only on your own press.

**Checks you can trust more.**
- A security check at the end of every build (2.0.0b44, Desktop 0.20.0) looks for keys left in the code,
  and for data or admin pages open to anyone. It sends the team back once to fix them. It catches common
  mistakes; it isn't a guarantee.
- The browser test follows the page's own words, says "couldn't test" instead of raising a false alarm, and
  Finish no longer changes working buttons to suit a test (2.0.0b42, Desktop 0.18.0).

**Safer running (2.0.0b54).** With Run code on, the commands a build runs now work inside a fence on Linux
and Mac, so they can't reach Bubs' own keys and settings. Where no fence can be set up, such as on Windows,
Bubs asks before each command. Changes to Bubs' settings now need you, not just the app's token, and Run
code asks once per run by default. The AI's file tools no longer open `.env` files.

**Memory that asks first (2.0.0b43, Desktop 0.19.0).** At the end of a request Bubs may offer what to
remember, showing the exact words. Nothing is kept until you say yes, and you can edit or forget each memory
in Settings.

**Files, editor and skills (2.0.0b45, b48; Desktop 0.21.0, 0.25.0).** A bigger Files tab and editor, in
the web app too: find a file with Ctrl+P, see only what a chat changed, edit in tabs, and ask the team about
selected lines. A Skills page shows what each teammate knows. **Find more skills** searches published skills
for free. You read a skill's text, licence and a safety check before installing it for one project or for
all projects. Only text files are copied, and a skill's scripts are never copied or run. An optional AI
search shows its cost first.

**More choices.** PostgreSQL, and Redis as a cache, for the apps Bubs builds, with SQLite still the default
(2.0.0b46). One AI for everything, or a different AI per kind of job and per helper, with Qwen as a new
choice (2.0.0b47).

**Fixes.** Groq works again: earlier versions were blocked by Groq's firewall and wrongly said the key was
refused. Bubs refuses an AI key typed into a model name box. The web app signs in with a one-time link
(2.0.0b41). Bubs' own test server for a plain site no longer stalls on a computer with a slow network name
lookup (2.0.0b39).

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/CHANGELOG.md) and
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/bubs-app/docs/CHANGELOG.md). Beta 9 is
in the [v2.0.0b38 notes](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b38).

## Known limits

- **A whole app is a starting point, not a finished product.** Read the critic's verdict and the "not
  finished" marks. In the last real run (Desktop 0.15.1, 30 Dec, $0.35) the build worked, but the browser test
  gave false alarms, which 2.0.0b42 fixes. Since then the only real AI run has been one small two-AI check
  (below), not a whole build.
- **Big jobs take time and money.** Set a cost limit in Settings. A whole app took about 20 minutes and $0.30
  on Claude Haiku 5.5 in the last real runs. The look review, pictures and AI pictures can add to that.
- **Run code runs what the team wrote on your computer.** It's off by default. On Windows there's no fence
  yet, so Bubs asks before each command.
- **Putting an app online and taking real payments use your own accounts and can cost money.** Bubs shows
  what will happen first, and goes live only when you press. Check a payment app with test keys first.
- The Windows and Mac versions are unsigned (see above). There's no Intel Mac version.
- The browser test, the look review and Show what you mean need Chrome, Chromium, Edge, Brave or Firefox on the
  computer. The look review needs an AI that can see pictures.
- On Ubuntu 22.04, Bubs Desktop started from a terminal prints a warning that `GLIBC_2.39` isn't found. It's
  harmless, and the app runs.
- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Cancelling a run stops new steps; it doesn't interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/bubs-app/README.md#honest-limits).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change: 1,731 tests (11 skipped). The app's own tests ship
  inside its zip and were run from the extracted zip for this release.
- The app's CI on Linux, Windows and macOS with Python 3.10 and 3.13.
- Bubs Desktop on GitHub's Linux, Windows and Mac machines on every change. Each installer is installed the
  way a person would, then started with an empty home. CI checks that its engine answers and that it stops
  when Bubs is closed. The Linux .deb also installs and starts on Ubuntu 22.04 and 24.04.
- The skill finder against live GitHub on a real computer: search, reading and installing a published skill
  (Anthropic's PDF skill), limiting it to one project, and removing it. A first try found bugs, which this
  release fixes.
- Put it online and payments, email and WhatsApp, against stand-in hosts and services that behave like the
  real ones, including signed and wrongly signed payment notices.
- Real runs with an Anthropic key (Claude Haiku 5.5) on earlier versions: nine whole-app builds, the last on
  Desktop 0.15.1.
- Two AI providers in one real run (31 Dec, $0.005, on the code that became 2.0.0b54): Claude wrote and Groq
  (gpt-oss-20b) checked. Both finished, and the checker didn't pass the work, so the run ended as partial. That run
  found the Groq firewall problem fixed in this release.
- The Claude Code plugin, installed and used end to end. ChatGPT and Google Antigravity, in real runs of
  evaluation kit 2 inside those products.

Not yet tested:

- **Bubs Desktop on a person's own Windows PC or Mac.** Only GitHub's test machines have run it, so
  SmartScreen and the macOS warning haven't been tried by hand.
- **Everything from 2.0.0b40 on in a real whole build:** undo, memory, the security check, PostgreSQL and Redis,
  a different AI per job, Show what you mean, the look kit and look review, AI pictures, Put it online,
  payments and messages, and the fence.
- **A real Cloudflare or Fly.io deploy, and real Razorpay, Stripe, Resend, SMTP or WhatsApp accounts.** These
  were tested with stand-ins only.
- **The fence on a real Mac.** It ran on GitHub's Mac machines.
- Voice input with a real microphone. Real runs with OpenAI, Gemini or the
  other services: only Anthropic and Groq have been used for real so far.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for.

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b54/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- A big build that starts and does what was asked, with Bubs' own checks agreeing, on the current version.
- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- Signed Windows and Mac versions, tried by people on their own computers.
- An outside security review of the app.
