---
name: bubs-launch-plan
description: "Plan a product launch and go-to-market: positioning, channels, content, pricing, sales outreach, call scripts, support, legal and finance basics. Use when someone says \"plan my launch\", \"go-to-market\", \"how do I get customers\", \"marketing plan\", \"pricing\", or \"how do I sell this\", for a product that exists or is being built."
---

# Launch plan

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 📣 marketer → ✍️ content-writer + 💼 sales → 📞 caller (sector audiences only), with
🧾 finance for pricing and 📜 legal and 🎧 support if the launch is public.

1. Find the audience: read `idea-verdict.md` if it exists; otherwise ask one question: who is it for?
   The audience type picks the playbook (see `../bubs/references/company-mode.md`).
2. 📣 writes `marketing.md`. Then spawn ✍️ and 💼 in one turn; both read it.
3. Add 📞 only for sector or B2B audiences. Add 🧾, 📜 and 🎧 only if the user is about to go live.
4. ⚖️ critic checks that every claim matches what the product really does.
5. Reply with a 2-week launch calendar (day → action → owner), then links to each file.

Calls: scripts and practice only. Live dialling needs the user's own phone service and consent.
