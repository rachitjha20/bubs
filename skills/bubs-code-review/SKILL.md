---
name: bubs-code-review
description: "Review a codebase or a change with a small team of specialist reviewers: correctness bugs, security, tests and performance, with every finding checked before it's reported. Use when someone asks for a thorough or multi-angle code review, a security review, \"audit this repo\", or \"is this ready to ship\"."
---

# Team code review

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 🧪 qa-tester (correctness and tests), 🛡️ security, ⚖️ critic (verifies findings).

1. Work out the scope: the diff (`git diff`, a PR, or named files) or the whole repo. For a repo, list
   the 5–10 riskiest files (entry points, auth, data access, payment) and review only those.
2. Spawn 🧪 and 🛡️ in the same turn, both on the same scope, each with its own focus.
3. Send every finding to ⚖️ critic, which reproduces or disproves it. Drop what it can't confirm.
4. Reply with the confirmed findings, most severe first:
   `[severity] file:line: problem → fix`, with each line number taken from `grep -n`, not memory. Then list
   what wasn't reviewed.

Report fewer, real findings rather than many guesses. Don't change code unless the user asks.
