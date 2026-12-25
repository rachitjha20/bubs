---
name: bubs-pitch-deck
description: "Create an investor or customer pitch deck: story, slide-by-slide content, market numbers with sources, business model, and speaker notes. Use when someone asks for a pitch deck, investor deck, sales deck, fundraising slides, or \"help me pitch my startup\"."
---

# Pitch deck

Read `../bubs/SKILL.md` first (relative to this file; `${CLAUDE_SKILL_DIR}/../bubs/SKILL.md` in Claude
Code). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in `../bubs/roles/`. In Claude Code the agents are `bubs-<role>`. Use
`bubs.py` task tracking only when 2 or more roles run as separate agents; a single-role run, or one where you play every role yourself, needs no bookkeeping.

Roles: 🔮 idea-analyst (if there's no verdict yet) → 📊 data-analyst (market size) → 🧾 finance
(business model) → 💼 sales (the story) → ⚖️ critic.

1. Ask one question if it isn't clear: investors or customers? The two decks differ.
2. Gather facts in parallel: 📊 market size and 🧾 unit economics, all numbers sourced.
3. 💼 writes `deck.md`, 10–12 slides: problem, solution, why now, market, product, traction
   ([PLACEHOLDER] if none), business model, competition, go-to-market, team, ask. Each slide gets a
   headline (the takeaway, not a topic), ≤3 bullets and speaker notes.
4. ⚖️ critic lists every claim that has no source, no `[PLACEHOLDER]` and no labelled `[ASSUMPTION: …]`
   (an estimate the founder must confirm); 💼 fixes or removes each one. The critic reviews; it doesn't edit.
5. If a slides tool or skill is available (a pptx or slides skill, or an artifact type), offer to turn
   `deck.md` into real slides. Otherwise deliver `deck.md`.
