# Idea check

Read `SKILL.md` (the Captain) first. Role cards are in `roles/`.

Roles: 🔮 idea-analyst, then 📊 data-analyst only if the user wants market size numbers.
Execution: **sequential** in every runtime (the second role depends on the first). Needs web search.

1. Restate the idea in one line, plus the user's country or market if they gave one. Don't ask about
   anything else; the analyst states its assumptions.
2. Brief 🔮 idea-analyst with that line (`independent` where agents exist, otherwise `simulated`). It
   writes `idea-verdict.md`.
3. If the user asked "how big is the market", brief 📊 data-analyst for TAM/SAM/SOM, using code for
   the arithmetic.
4. Reply with the verdict block first, then the 2 strongest pieces of evidence (with links), the top
   risk, and the next step for each verdict:
   - GO: offer `workflows/build-mvp.md` or `workflows/launch-plan.md`
   - PIVOT: the pivot, and a question about whether to check it (approval gate: the user owns the idea)
   - NO-GO: the closest idea that would pass

Unavailable web search: the verdict is marked "from training data, unchecked" and can't be GO on
market trend alone. Be honest. A clear NO-GO now saves the user months.
