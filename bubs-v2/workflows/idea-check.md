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

## Contract (V2)

- **Entry conditions:** "is this a good idea", "should I build X"
- **Use when:** Judge a startup, product or business idea before anyone builds it: market trend, user pain, usability, competition, feasibility, and whether the audience is the mass market, a broad segment or one sector. Gives a GO, PIVOT or NO-GO verdict with sources. Use whenever someone asks "is this a good idea", "should I build X", "validate my idea", "who would use this" or "is there a market for", even if they don't say "idea check".
- **Required roles:** idea-analyst; data-analyst only for market size
- **Task sequence:** restate → idea-analyst verdict → optional market size → reply
- **Dependencies:** the data-analyst needs the verdict
- **Approval gates:** a PIVOT is the user's call: ask before checking the pivot
- **Acceptance criteria:** a GO, PIVOT or NO-GO verdict with at least two linked pieces of evidence
- **Failure handling:** no web search → the verdict is marked from training data and can't be GO on trend alone
- **Final deliverables:** idea-verdict.md and the reply with verdict, evidence, top risk and next step
- **Execution modes:** as `SKILL.md` section 6 decides from the runtime's real capabilities; reviews in `simulated` mode are self-checks.
