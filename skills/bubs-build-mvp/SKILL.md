---
name: bubs-build-mvp
description: "Build the first working version (MVP) of a product with a small engineering team: product scope, architecture, database, code, tests and a security pass. Use when someone says \"build me an MVP\", \"make a first version\", \"prototype this app\", \"turn this idea into code\", or hands over a spec and wants it built end to end."
---

# Build an MVP

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run; a single-role run needs no bookkeeping.

Roles: 🧭 product-manager → 📐 architect → 🗄️ db-engineer + 💻 developer → 🧪 qa-tester → 🛡️ security
(only if it handles accounts, payments or personal data) → ⚖️ critic.

1. No `idea-verdict.md` and the idea sounds unproven? Offer `bubs-idea-check` first in one line, then
   carry on if the user wants to build anyway.
2. 🧭 writes `product.md`. Hold it to 3–5 stories. The MVP is the smallest thing a real user can use.
3. 📐 writes `architecture.md` from those stories only.
4. Spawn 🗄️ and 💻 in the same turn; 💻 builds one story at a time, starting with the core job.
5. 🧪 tries to break it. Send its bug list back to 💻 (2 rounds max).
6. 🛡️ audits if needed. ⚖️ checks that the build meets the acceptance criteria.
7. Reply: what works (with the command to run it), test results, known gaps, and the next story.

Don't build past the MVP stories. Every extra feature is tokens the user didn't ask to spend.
