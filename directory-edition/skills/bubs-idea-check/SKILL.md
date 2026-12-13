---
name: bubs-idea-check
description: "Judge a startup, product or business idea before anyone builds it: market trend, user pain, usability, competition, feasibility, and whether the audience is the mass market, a broad segment or one sector. Gives a GO, PIVOT or NO-GO verdict with sources. Use whenever someone asks \"is this a good idea\", \"should I build X\", \"validate my idea\", \"who would use this\" or \"is there a market for\", even if they don't say \"idea check\"."
---

# Idea check

Read the `bubs` skill's SKILL.md first (in the `bubs` folder next to this skill's folder). It holds the protocol this skill runs on: triage, tight briefs, token rules, and how to work when
you can't spawn agents. Role cards are in that folder's `roles/`. Keep brief
notes on task state when 2 or more roles run; a single-role run needs none.

Roles: 🔮 idea-analyst, then 📊 data-analyst only if the user wants market size numbers.

1. Restate the idea in one line, plus the user's country or market if they gave one. Don't ask about
   anything else; the analyst will state its assumptions.
2. Brief 🔮 idea-analyst with that line. It writes `idea-verdict.md`.
3. If the user asked "how big is the market", brief 📊 data-analyst for TAM/SAM/SOM.
4. Reply with the verdict block first, then the 2 strongest pieces of evidence (with links), the top
   risk, and the next step for each verdict:
   - GO: offer `bubs-build-mvp` or `bubs-launch-plan`
   - PIVOT: the pivot, and a question about whether to check it
   - NO-GO: the closest idea that would pass

Be honest. A clear NO-GO now saves the user months.
