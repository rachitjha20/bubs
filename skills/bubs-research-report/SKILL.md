---
name: bubs-research-report
description: "Research a question across many sources and write a sourced report: comparisons, market or competitor research, technology choices, literature reviews, \"what's the best X for Y\". Uses parallel researchers and a fact-checker. Use when the answer needs current facts from several places, not just a quick lookup."
---

# Research report

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 🔎 researcher × 2–4 in parallel (more than 2 at once: raise the limit first with
`SQ config set max_agents_per_capability 4`, or run them in two waves), 📊 data-analyst if there are numbers to compare, ⚖️ critic.

1. Split the question into 2–4 sub-questions that don't overlap.
2. Spawn one 🔎 per sub-question in the same turn. Each returns ≤8 bullets with full https URLs and the
   date of anything time-sensitive.
3. Merge them yourself: drop duplicates, note where sources disagree.
4. ⚖️ critic checks that each claim in the draft is backed by a cited source.
5. Write `report.md`: the answer in 3 lines, then findings by sub-question, a comparison table if
   useful, open questions, and a sources list. Reply with the 3-line answer and the path.

Two good sources beat ten weak ones. Prefer primary sources: official docs, filings, papers, data.
