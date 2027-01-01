# Bubs changelog (public releases)

> Every public release of Bubs, newest first, with its headline changes. All are public betas. Full, line-by-line lists are in [CHANGELOG.md](https://github.com/rachitjha20/bubs/blob/main/CHANGELOG.md) (plugin) and [bubs-app/docs/CHANGELOG.md](https://github.com/rachitjha20/bubs/blob/main/bubs-app/docs/CHANGELOG.md) (app). Downloads: https://github.com/rachitjha20/bubs/releases. Last checked: 31 December 2026.

Work merged on the main branch after the latest release is listed in those files as "Unreleased" and is not described here until it is published.

## v2.0.0b54, public beta 10 (31 Dec 2026)

Plugin 1.6.6, app 2.0.0b54, Bubs Desktop 0.28.0, Bubs V2 2.1.1.

- Bubs Desktop for Windows 10 and 11 and Macs with Apple Silicon, as well as Linux. The Windows and Mac versions aren't signed yet.
- See what a request changed, line by line, and undo it.
- Show what you mean: paste up to 4 pictures, or click part of the preview and say "change this".
- Apps that look finished: a look kit for each build, and an AI look review with one fix round. In the first real build on this beta neither ran; a fix is planned.
- Put it online in one step: Cloudflare for plain sites, Fly.io for apps with a server, on your own account, after a review card.
- Payments (Razorpay, Stripe), email (Resend, SMTP) and WhatsApp in the apps Bubs builds, tested with local stand-ins.
- A security check at the end of every build; a browser test with fewer false alarms.
- Safer running: with Run code on, build commands work inside a fence on Linux and Mac; Windows asks before each command.
- Memory that asks first; a bigger Files tab and editor; a Skills page and Find more skills.
- PostgreSQL and Redis for the apps Bubs builds; one AI for everything or a different AI per job, with Qwen as a new choice.
- Fixes: Groq works again; Bubs refuses an AI key typed into a model name box; the web app signs in with a one-time link.

## v2.0.0b38, public beta 9 (30 Dec 2026)

Plugin 1.6.6, app 2.0.0b38, Bubs Desktop 0.15.1, Bubs V2 2.1.1.

- Bubs asks which technology and which look before a build, on one card, and keeps the answer with the project. When it has no skill for the chosen technology, it can read the official docs first.
- Every role pack carries ideas from strong published agent skills, used as their licences allow and credited in `docs/skill-sources.md`.
- With Run code on, Bubs opens what it built in a browser already on your computer, checks it at phone and desktop sizes and tries the main journey. **Finish this** sends the team back for only the gaps found.
- The Captain's first plan is asked for in a fixed shape, so it is readable the first time.
- Fewer false alarms from Bubs' own checks; tests run on a copy of the build.
- Snap Store: projects are kept in your own home folder.

## v2.0.0b32, public beta 8 (29 Dec 2026)

Plugin 1.6.5, app 2.0.0b32, Bubs Desktop 0.12.1. Bubs as a local MCP server; a build is checked as one program; an easier first start; waiting for you no longer times a task out; the team can run and test what it builds (Run code, off by default); Files and Preview in Desktop; projects, replies to one teammate and voice input; whole builds get further; the cost limit is a hard limit.

## v2.0.0b24, public beta 7 (28 Dec 2026)

Plugin 1.6.5, app 2.0.0b24, Bubs Desktop 0.8.2. A shared task board with workload balancing; big builds start with a core that runs; a thinking model's conversation stays valid; MCP tested against ten real servers.

## v2.0.0b20, public beta 6 (28 Dec 2026)

Plugin 1.6.5, app 2.0.0b20, Bubs Desktop 0.8.1. Bubs Desktop becomes its own app with the engine inside; a different AI for each kind of task; big builds written file by file; the critic blocks only on real faults.

## v2.0.0b13, public beta 5 (25 Dec 2026)

Plugin 1.6.4, app 2.0.0b13, Bubs Desktop 0.6.3. Pip, the Captain, lives in the corner widget and moves like a bird.

## v2.0.0b12, public beta 4 (25 Dec 2026)

Plugin 1.6.2, app 2.0.0b12, Bubs Desktop 0.6.1. A tighter leash for the Captain when it works unattended.

## v2.0.0b11, public beta 3 (25 Dec 2026)

Plugin 1.6.1, app 2.0.0b11, Bubs Desktop 0.6.1. Every role has an expertise pack; several projects at once; the corner widget answers only this computer.

## v2.0.0b5, public beta 2 (25 Dec 2026)

Plugin 1.5.3, app 2.0.0b5, the first Bubs Desktop (0.1.0). Better skill suggestions and briefs that keep to their size.

## v2.0.0b3, first public beta (24 Dec 2026)

Plugin 1.5.1, app 2.0.0b3. The Bubs app for any AI service or a local model; the plugin suggests a skill, then asks.
