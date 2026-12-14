# Bubs (directory edition)

Bubs turns Claude into a small, token-efficient team, or a whole mini company. A Captain triages
each request, picks the smallest set of specialists from 31 roles (discovery, research, critique, architecture,
development, browser QA, security, design, a design critic, strategy, forecasting, finance,
marketing, sales, customer success, operations, hiring, legal and more), briefs each one in about 150 tokens, and has a different agent verify the work, including a
separate taste check for anything visual, before calling it done.

**Skills:** `bubs` (the Captain), `bubs-discovery` (interview, live research and a brief you
approve before anything is built), `bubs-idea-check`, `bubs-build-mvp`, `bubs-launch-plan`,
`bubs-grow-company` (the whole company on an existing business: its information, data analysis,
projections, every department's plan and a board report), `bubs-pitch-deck`, `bubs-research-report`,
`bubs-code-review`, `bubs-website-audit` and `bubs-animated-site`. Try
`/bubs:bubs-idea-check`, or just ask Claude to "use bubs" for a multi-step job.

This edition is the protocol, role cards, team presets and skills, as Markdown only: the roles run as
general-purpose subagents briefed with their card. The full edition, on the project page that is this
plugin's homepage, adds a task ledger, project memory and an animated corner widget.

## What it changes on your computer

Nothing lasting, by itself. This edition has no scripts, background tasks, scheduled tasks or memory
files, and it changes no configuration. It writes only the files a task you ask for needs (for example
the code of an MVP you asked it to build). If it finds a useful skill on GitHub, it shows you the
skill, its review, the files and the folder they would go to (the project's skills folder, or your
personal one), and installs
it only if you say yes. It never installs a plugin or a marketplace. To undo an install, delete that
skill's folder.

## Try it

- "Use bubs to check this idea: a WhatsApp bot that reminds small shops about unpaid invoices."
- "/bubs:bubs-research-report Compare the three most used web frameworks today, with sources."
- "/bubs:bubs-code-review Review the changes on this branch for bugs and security problems."
- "/bubs:bubs-website-audit Audit my shop's home page for speed, accessibility and SEO."
- "/bubs:bubs-launch-plan Plan the launch of my habit-tracker app for the next 30 days."
- "/bubs:bubs-grow-company Here are my bakery's sales for the last year. Make projections and a growth plan."

## What it reaches on the network

Bubs adds no servers, connectors or background requests. It uses only the tools Claude already has in
your session. When a task needs current facts, Claude searches the web and opens the pages it cites,
with your session's own web tools. When you ask it to find or install a skill, it searches and reads
public repositories on GitHub. It sends no data about you or your conversation anywhere else.

## Privacy

Bubs collects nothing. It has no server, analytics or telemetry, and it keeps no data between sessions.
The full privacy policy is the PRIVACY.md file on the project page.

## Troubleshooting

- **The skills don't show up:** start a new session after adding the plugin, then type `/bubs:` to
  see them.
- **Claude answers without a team:** that's on purpose for small jobs. Say "use bubs" to ask for a team.
- **No subagents in your app:** Claude plays each role itself, one after another, with the same briefs.
- **It wants to install a skill:** nothing is installed until you say yes. Say no and it won't ask
  again for that skill.

## Support

Report a bug or ask a question in the issues of the project page (this plugin's homepage). Report a
security problem privately, as the SECURITY.md file there describes.

License: Apache 2.0.
