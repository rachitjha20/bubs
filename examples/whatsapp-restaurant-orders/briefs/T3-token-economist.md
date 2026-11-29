[role card: roles/token-economist.md body, verbatim]
ROLE: token-economist  TASK: T3
GOAL: Check whether the Phase 2 fan-out (5 roles) is affordable, and say what to cut.
INPUT: `squad.py report --json`; budget 60k.
DO: compute budget %, flag waste.
DON'T: change plans yourself.
RETURN: <=6 lines.

--- RETURN (played inline by Manager) ---
BUDGET: n/a (report shows 0 tokens: no Agent tool, so roles are played inline and no hooks recorded usage)  EFF: n/a
CUT: marketer and sales reuse the sources in idea-verdict.md instead of doing new web research
CUT: caller reads sales.md + idea-verdict.md only; developer builds the confirmation state machine only (no dashboard UI beyond JSON)
CUT: one critic pass covers both engineering and growth claims (Phase 3)
MODE: continue
