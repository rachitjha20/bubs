---
name: bubs-setup
description: "One-time setup for Bubs (the bubs skill). Lets the user choose how GitHub skill installs work (ask, trusted or direct), turns on the status-line bots in Claude Code, adds custom roles, and starts the cute corner widget. Use when the user says \"set up bubs\", \"configure agent squad\", \"turn on the bots\", \"change install mode\", or asks how to see the squad widget."
---

# Bubs setup

The squad engine is `../bubs/scripts/bubs.py`, relative to this file. In Claude Code that is
`${CLAUDE_SKILL_DIR}/../bubs/scripts/bubs.py`. Call it `SQ` below.

Walk the user through these, one short question at a time, and skip anything they decline.

1. **Install mode.** Ask how skills found on GitHub should be installed when they ask for one:
   - **ask** (default, recommended): always show the pick and the safety review, then wait for an OK
   - **trusted**: install without asking from well-known owners (anthropics, openai, microsoft,
     google, vercel-labs) if the review passes, ask otherwise
   - **direct**: install without asking whenever the safety review passes

   Only save trusted or direct if the user picks it themselves; never suggest it to save a step.

   Save it: `SQ setup --install-mode <mode>`. A failed safety review always blocks an install.
2. **Status-line bots** (Claude Code only): `SQ setup --statusline`. If they already have a status line,
   the command says so and leaves it alone. Only pass `--force` if they say to replace it.
3. **Corner widget**: `SQ serve`, then tell them to open http://localhost:8765. To put the bots on their
   own web page, give them:
   `<script src="http://localhost:8765/bubs-widget.js" data-src="http://localhost:8765/status.json"></script>`
   That works on pages served from their own computer (localhost). For a page on another address, they
   add it once: `SQ config set widget_origins https://their-page.example` (the job's goal and tasks
   become readable by that site).
4. **Custom roles** (optional): if they want a role like "lawyer" or "designer", ask for its job in one
   sentence and the team it belongs to, then run
   `SQ roles add <id> --name <Name> --emoji <emoji> --team <team> --summary "<job>" --prompt "<instructions + return format>"`.

5. **Tell the user plainly:** the 31 Bubs agents (`bubs-developer`, `bubs-qa-tester`, …) load in the
   **next** Claude Code session. Until they restart, Bubs runs each role as a general agent with its role
   card, which works the same. For websites, suggest `SQ team use website`, and check whether a browser
   tool (Playwright or Chrome DevTools) is available for QA and the design-critic. If not, say that
   visual checks won't be possible.

Finish with one line per step: what is now set.
