# Bubs public beta 9: plugin 1.6.6, app 2.0.0b38, Bubs Desktop 0.15.1 and Bubs V2 2.1.1

This is the ninth public beta of Bubs (the last one was v2.0.0b32): a Captain that plans and checks the work,
and a team of 31 AI roles (research, strategy, finance, marketing, sales, operations, hiring, product,
design, engineering, QA and security). It comes in four parts:

- **The plugin and skills (1.6.6)**, for Claude Code, Claude.ai, ChatGPT, the Gemini app, Gemini CLI and other
  assistants that read skills. Nothing to install beyond the skill, and no API key. Every role's skills are
  new in this release.
- **Bubs Desktop (0.15.1, preview, Linux)**, an app of its own with the Bubs engine inside: projects and chats,
  the team at work, a small code editor and preview, voice input, and Pip, the captain bird, as the small
  companion. See [desktop/README.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/desktop/README.md).
- **The Bubs app (2.0.0b38, beta)**, the same engine as a command line, a web app and an MCP server, on the
  AI service you choose, with memory on your computer, a cost dashboard and tool permissions.
- **Bubs V2 (2.1.1)**, the portable skill for other assistants, with a runner for the OpenAI API. Its
  version is unchanged, but `bubs-v2-skill.zip` carries the new role skills.

"Beta" means it works and is tested, but it isn't finished. Read **Known limits** below before you give it a
big job. Please tell us what breaks.

## On main since this release (not released yet)

- **App 2.0.0b39:** Bubs' own local test server for a plain site starts at once on a Mac whose network name
  lookup is slow.
- **App 2.0.0b40 and Bubs Desktop 0.17.0:** under every finished request, see which files it added, changed
  and deleted, line by line, and undo it in one tap. A file you changed since is left alone unless you pick it,
  and Redo brings back what an undo replaced.
- **App 2.0.0b41:** `bubs-app open` opens the web app already signed in, and the browser stays signed in for
  30 days. Opened another way, the page asks once for the app's token.
- **App 2.0.0b42 and Bubs Desktop 0.18.0:** the browser test follows the page's own words instead of guessed
  ones, and a journey it can't follow says "couldn't test" instead of reporting a working app as broken. Finish
  no longer changes working buttons to suit a test.
- **App 2.0.0b43 and Bubs Desktop 0.19.0:** at the end of a request Bubs may ask what to remember, showing
  the exact words. Nothing is kept until you say yes, only your own words are offered, and you can edit or
  forget each memory in Settings.
- **App 2.0.0b44 and Bubs Desktop 0.20.0:** at the end of every build Bubs checks the files for keys left in
  the page or the code and for data and admin pages open to anyone, sends the team back once to fix them inside
  your cost limit, and lists what is left. It is a check for common mistakes, not a guarantee.
- **App 2.0.0b45 and Bubs Desktop 0.21.0:** a bigger Files tab and editor, now in the web app too: find a file
  with Ctrl+P, see only what this chat changed with the changed lines marked, edit in tabs that save by
  themselves, make, rename and delete files, and ask the team about selected lines. A new Skills page shows what
  each teammate knows and when it's read; you can add a skill of your own or turn one off.
- **App 2.0.0b46 and Bubs Desktop 0.22.0:** choose PostgreSQL, and Redis as a cache, for the apps Bubs builds
  (SQLite stays the default). Bubs tests them with a temporary PostgreSQL or Redis when one is installed, and
  says "not tested" when it can't, instead of installing anything.
- **App 2.0.0b47 and Bubs Desktop 0.23.0:** use one AI for everything, or a different AI per kind of job and per
  helper (Claude, ChatGPT, Gemini, DeepSeek, Qwen, Groq and more). Qwen is a new choice, and spending limits keep
  working when you mix providers.
- **App 2.0.0b48 and Bubs Desktop 0.25.0:** find published skills from the Skills page and install one for this
  project or for all projects, after reading its text, licence and a safety check. The search is free; the
  optional AI search shows its cost first.
- **App 2.0.0b49 and Bubs Desktop 0.26.0:** show what you mean: paste a screenshot with a request, or point at
  part of the preview, and Bubs sends that part with the file it lives in. The web app's New run screen is
  cleaner and has a Choose folder button.
- **App 2.0.0b51 and Bubs Desktop 0.27.0:** the apps Bubs builds look finished: the design becomes real fonts,
  colours and parts in the project, an AI that can see reviews the screenshots and fixes what looks off once,
  and sites get pictures: your photos, AI pictures when you switch them on, your free Pexels or Unsplash key,
  or drawings.
- **App 2.0.0b54 and Bubs Desktop 0.28.0:** put a finished app online in one step (Cloudflare for plain sites,
  Fly.io for apps with a server), with a check before it goes and Take offline after. Apps Bubs builds can take
  payments (Razorpay or Stripe) and send email and WhatsApp messages, tested with local stand-ins until you press
  Go live. Plus safer running of the code Bubs writes, and skill finder fixes.

## Which download

| You use | Get | Steps |
|---|---|---|
| Claude Code | the plugin, from this repository's marketplace | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/README.md#-install) |
| Claude.ai or the Claude desktop app | `bubs.zip`, attached to this release | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/README.md#-install) |
| ChatGPT | `bubs-chatgpt.zip`, or a Custom GPT from `chatgpt/` | [Install](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/README.md#-install) |
| The Gemini app, Gemini CLI, Codex, other assistants | `bubs-v2-skill.zip` and its `.sha256` | [Bubs V2](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/bubs-v2/README.md) |
| Bubs on your Linux desktop | `Bubs_0.15.1_amd64.AppImage` (no install) or `Bubs_0.15.1_amd64.deb`, with `bubs-desktop-0.15.1-SHA256SUMS` | [Bubs Desktop](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/desktop/README.md) |
| Your own computer, any AI service | one command: `curl -fsSL https://raw.githubusercontent.com/rachitjha20/bubs/main/bubs-app/install/install.sh \| sh` (Linux, macOS) or `install.ps1` (Windows); or `bubs-app-2.0.0b38.zip` and its `.sha256` | [App install](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/bubs-app/docs/INSTALLATION.md) |

The app needs Python 3.10 or newer and works on macOS, Linux and Windows. Bubs Desktop carries its own
Python, so it needs nothing else. Check each download against its `.sha256` or SHA256SUMS file first.
`bubs-app-2.0.0b38.verification.md` records the tests that were run from that exact zip. If you have an
earlier app installed, `bubs-app upgrade` moves you to this one.

## What's new since v2.0.0b32

**Bubs asks before it builds (app 2.0.0b33 and b35, Desktop 0.13.0 and 0.14.0).**
- **Which technology.** Before a build, Pip offers three choices with one recommended (the ones Bubs can run
  and test itself come first), "You choose" and "Something else". It's instant and costs nothing, and it isn't
  asked when the request or the folder already says. Every role sticks to the answer, and Bubs checks the
  files afterwards and says so when the team drifted.
- **Which look**, on the same card: a look of its own for the subject (recommended), Material (Google), Apple
  style or Astryx (Meta). A request that names a look is the answer.
- Both are kept with the project and can be changed in its settings.
- When Bubs has no skill for the chosen technology, the card offers to read the official docs on the web
  first. Bubs keeps those notes as a skill only once you say so, and always treats them as outside text.

**Every role has better skills (plugin 1.6.6, app 2.0.0b34).** All 31 role packs now carry ideas from the
strongest published agent skills (Anthropic, Google Chrome, Google Labs Stitch, Meta Astryx, Supabase and
others), each used only as its licence allows, in Bubs' own words, and credited in
[docs/skill-sources.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/docs/skill-sources.md). New topic
packs for web, Postgres, system design, browser testing and the three looks load only when a job needs them.

**Bubs tries its builds in a browser, then finishes them (app 2.0.0b36, Desktop 0.15.0).**
- With **Run code** on, after a build Bubs starts the app and opens it in a browser already on your computer
  (Chrome, Chromium, Edge, Brave or Firefox; nothing to download). It checks every page it can reach on a
  phone-sized and a desktop-sized screen (did it load, script errors, missing files, broken pictures, too wide
  for the phone, low contrast), then tries what a customer would do, step by step, with a screenshot of each.
  The results come from the browser, not from the team.
- The browser runs hidden with a new, empty profile, its sandbox on, and every address but the app's own goes
  nowhere. The app and its scripts no longer get any key, token or password from the environment.
- **Finish this.** When a build ends with gaps, a button under the answer lists them and sends the team back
  for only those, in the same folder and inside the cost limit.

**The first plan comes back right (app 2.0.0b37).** The Captain's first plan used to be unreadable in every
cafe run, which cost a repair call. The planning request now asks for the plan in a fixed shape, using the
provider's structured output setting where it has one.

**Bubs' own checks raise fewer false alarms (app 2.0.0b38).** From the yoga booking run below:
- The code check no longer reads an option such as a cache time (`maxAge: '1h'`) as a folder name.
- Long files are read in parts, so a developer or the critic no longer misses the end of a file.
- The browser test's first journey is the job the site is for (fill in the form and send it), and a journey
  it didn't try is reported as not tried.
- Tests and the browser test run on a copy of the build, and a database left behind by testing is moved out
  of the folder you get, so the finished app doesn't come with test bookings.

**Bubs Desktop in the Snap Store (0.15.1).** In the Snap Store version, projects and new folders are kept in
your own home folder, not in the snap's private one, which removing the snap would delete.

Full lists: [plugin changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/CHANGELOG.md) and
[app changelog](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/bubs-app/docs/CHANGELOG.md). Earlier betas
are in the [v2.0.0b32 notes](https://github.com/rachitjha20/bubs/releases/tag/v2.0.0b32).

## Known limits

Please read these before giving Bubs a big job.

- **A whole app is a starting point, not a finished product.** In the latest real run (app 2.0.0b36, Claude
  Haiku 5.5, Run code on), a booking site for a yoga studio, everything asked for worked when we checked it by
  hand: the weekly timetable, booking with a seat limit, the confirmation, cancelling up to 2 hours before,
  and the owner's admin pages for classes, teachers, bookings and attendance. It looked good on a phone, and
  its own 30 tests passed. It took 21 minutes and cost $0.29 of a $0.50 limit. What it still lacked: the
  confirmation is shown on screen only (no SMS or email is sent), cancelling needs a long code that is shown
  once, and the studio's address and phone were placeholders. The run ended as partial with the critic
  asking for fixes, mostly because of two false alarms in Bubs' own checks (fixed in 2.0.0b38). Its browser
  test passed but never actually booked a class (also fixed in 2.0.0b38), and testing left test bookings in
  the app's database.
- **Read the critic's verdict and the "not finished" marks.** They say what is missing.
- **Big jobs take time and money.** Set a cost limit in Settings. A whole app took about 20 minutes and $0.30
  on Claude Haiku 5.5 in the last two real runs.
- **Run code runs what the team wrote on your computer.** It's off by default. Turn it on only in a folder you
  trust Bubs to work in.
- The browser test needs Chrome, Chromium, Edge, Brave or Firefox on the computer, and Run code on.
- For a plain static site (a build with only an index.html, served by Bubs' own small server), the browser
  test can stall on a computer whose network name lookup is slow, on any system and in any browser. It
  stalled this way on GitHub's Mac machines. Apps the team starts themselves, such as Node apps, aren't
  affected. A fix is ready for the next app version.
- The Captain sometimes plans more roles than the team size allows, and a developer can still run out of tool
  steps on a big task.
- On Ubuntu 22.04, Bubs Desktop started from a terminal prints a warning that `GLIBC_2.39` isn't found. It's
  harmless: that part of the C library is optional, and the app runs.
- The app runs one job at a time. For several projects at once, use the plugin.
- The app's memory database isn't encrypted by Bubs; use your system's disk encryption.
- Scanned PDFs, password-protected files and old .doc, .xls and .ppt files can't be read.
- Cancelling a run stops new steps; it doesn't undo or interrupt one already under way.
- More in the app's [honest limits](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/bubs-app/README.md#honest-limits).

## What has been tested, and what hasn't

Tested:

- The full repository suite (deterministic, offline) on every change: 1,404 tests (9 skipped). The app's own tests
  ship inside its zip and were run from the extracted zip for this release.
- The app's CI on Linux, Windows and macOS with Python 3.10 and 3.13.
- Real runs with an Anthropic key (Claude Haiku 5.5): eight whole-app builds (seven cafe systems and the yoga
  booking site) and one pet food shop. The booking site ran on app 2.0.0b36 with the technology and look
  questions, the new role skills and the browser test, and was checked by hand afterwards. Its first plan was
  readable, before the 2.0.0b37 fix.
- The browser test against real Chrome and Firefox, and the 2.0.0b38 check fixes against a real Express
  booking site, both without an AI model.
- MCP: ten published MCP servers with the app's MCP client, and Bubs' own MCP server with the official MCP
  Python SDK as the client.
- Bubs Desktop 0.15.1 built from this release, with the engine inside running app 2.0.0b38. The .deb
  installs and starts on Ubuntu 22.04 and 24.04.
- The Claude Code plugin, installed and used end to end. ChatGPT and Google Antigravity, in real runs of
  evaluation kit 2 inside those products (evaluation rounds six and eight).

Not yet tested:

- **The first-plan fix (2.0.0b37) and the check fixes (2.0.0b38) with a real AI.** They're tested offline
  only.
- **The Finish button in a real run.** In the booking run it listed the right gaps, but it wasn't pressed.
- **The new Desktop screens in a real run**: the technology and look card, the browser test view and Finish.
  The booking run drove the same engine through its API.
- **Voice input with a real microphone**, and transcription through OpenAI or Gemini.
- **Two real AI providers in one run** (a different AI per kind of task) with real keys.
- Real runs with OpenAI, Gemini or the other services. Only Anthropic has been used for real so far.
  `python3 -m bubs_core live-check` does a short, capped check against the services you have keys for
  ([how](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/bubs-app/docs/LIVE_CHECK.md)).
- Bubs' MCP server inside Claude Desktop or Cursor, and on Windows or macOS.
- Bubs Desktop on Wayland (it runs through XWayland by default), with more than one monitor, and on macOS or
  Windows (not built yet). The packages aren't signed: check them against the SHA256SUMS file.

## Report a problem

Open an issue with what you ran, what you expected and what happened. For the app, add the output of
`python3 -m bubs_core doctor --json` (it holds no keys). Never paste an API key anywhere. For a security
problem, follow [SECURITY.md](https://github.com/rachitjha20/bubs/blob/v2.0.0b38/SECURITY.md) instead of
opening a public issue.

## Before a stable release

- A big build that starts and does what was asked, with Bubs' own checks agreeing.
- Live checks with real keys on at least Anthropic, OpenAI and Gemini, and their fixes.
- An outside security review of the app.
