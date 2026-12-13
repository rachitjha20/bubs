# Bubs (directory edition)

Bubs turns Claude into a small, token-efficient team, or a whole mini company. A Captain triages
each request, picks the smallest set of specialists from 25 roles (discovery, research, critique, architecture,
development, browser QA, security, design, a design critic, marketing, sales, finance, legal and
more), briefs each one in about 150 tokens, and has a different agent verify the work, including a
separate taste check for anything visual, before calling it done.

**Skills:** `bubs` (the Captain), `bubs-discovery` (interview, live research and a brief you
approve before anything is built), `bubs-idea-check`, `bubs-build-mvp`, `bubs-launch-plan`,
`bubs-pitch-deck`, `bubs-research-report`, `bubs-code-review`, `bubs-website-audit` and
`bubs-animated-site`. Try
`/bubs:bubs-idea-check`, or just ask Claude to "use bubs" for a multi-step job.

This edition is the protocol, role cards, team presets and skills, as Markdown only: the roles run as
general-purpose subagents briefed with their card. The full edition adds ready-made `bubs-<role>`
subagents, a crash-safe task ledger, independent verification records, project memory, agent lifecycle
tracking, the animated corner widget, status-line bots and optional wake-ups. See
[the project page](https://github.com/rachitjha20/bubs).

## What it changes on your computer

Nothing lasting, by itself. This edition has no hooks, settings, scripts, scheduled tasks or memory
files. It writes only the files a task you ask for needs (for example the code of an MVP you asked
it to build). If it finds a useful skill on GitHub, it shows you the skill, its review, the files and
the folder they would go to (`.claude/skills/` in the project, or `~/.claude/skills/`), and installs
it only if you say yes. It never installs a plugin or a marketplace. To undo an install, delete that
skill's folder.

License: Apache 2.0.
