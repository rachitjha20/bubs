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

## Try it

- "Use bubs to check this idea: a WhatsApp bot that reminds small shops about unpaid invoices."
- "/bubs:bubs-research-report Compare the three most used Python web frameworks today, with sources."
- "/bubs:bubs-code-review Review the changes on this branch for bugs and security problems."
- "/bubs:bubs-website-audit Audit https://example.com for speed, accessibility and SEO."
- "/bubs:bubs-launch-plan Plan the launch of my habit-tracker app for the next 30 days."

## What it reaches on the network

Bubs adds no servers, connectors or background requests. It uses only the tools Claude already has in
your session. When a task needs current facts, Claude searches the web and opens the pages it cites,
with your session's own web tools. When you ask it to find or install a skill, it searches and reads
public repositories on GitHub (`github.com`, `api.github.com`, `raw.githubusercontent.com`). It sends
no data about you or your conversation anywhere else.

## Privacy

Bubs collects nothing. It has no server, analytics or telemetry, and it keeps no data between sessions.
See [the privacy policy](https://github.com/rachitjha20/bubs/blob/main/PRIVACY.md).

## Troubleshooting

- **The skills don't show up:** start a new session after installing the plugin, then type `/bubs:` to
  see them.
- **Claude answers without a team:** that's on purpose for small jobs. Say "use bubs" to ask for a team.
- **No subagents in your app:** Claude plays each role itself, one after another, with the same briefs.
- **It wants to install a skill:** nothing is installed until you say yes. Say no and it won't ask
  again for that skill.

## Support

Report a bug or ask a question in [GitHub issues](https://github.com/rachitjha20/bubs/issues). Report a security problem privately,
as [SECURITY.md](https://github.com/rachitjha20/bubs/blob/main/SECURITY.md) describes.

License: Apache 2.0.
