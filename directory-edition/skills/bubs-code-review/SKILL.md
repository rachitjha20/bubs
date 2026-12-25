---
name: bubs-code-review
description: "Review a codebase or a change with a small team of specialist reviewers: correctness bugs, security, tests and performance, with every finding checked before it's reported. Use when someone asks for a thorough or multi-angle code review, a security review, \"audit this repo\", or \"is this ready to ship\"."
---

# Team code review

Read the `bubs` skill's SKILL.md first (in the `bubs` folder next to this skill's folder). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in that folder's `roles/`. Keep brief
notes on task state when 2 or more roles run; a single-role run needs none.

Roles: 🧪 qa-tester (correctness and tests), 🛡️ security, ⚖️ critic (verifies findings).

1. Work out the scope: the diff (the uncommitted changes, a PR, or named files) or the whole repo. For a repo, list
   the 5–10 riskiest files (entry points, auth, data access, payment) and review only those.
2. Spawn 🧪 and 🛡️ in the same turn, both on the same scope, each with its own focus.
3. Send every finding to ⚖️ critic, which reproduces or disproves it. Drop what it can't confirm.
4. Reply with the confirmed findings, most severe first:
   `[severity] file:line: problem → fix`, with each line number taken from `grep -n`, not memory. Then list
   what wasn't reviewed.

Report fewer, real findings rather than many guesses. Don't change code unless the user asks.
