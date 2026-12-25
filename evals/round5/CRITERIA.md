# Round 5: a fair test of whether Bubs improved (criteria, written before any run, 25 December 2026)

Aditya chose "Run the fair test": new tasks Bubs wasn't tuned on, 3 runs each, on Haiku, Sonnet and Opus.

## Versions (frozen before the runs)
- **No Bubs:** the request alone.
- **1.5.3:** main before the round 4 changes (commit 579ca0a).
- **1.5.4:** the version in PR 73 (head dfd9efd). Nothing in Bubs changes while this round runs. Any work on
  cutting tokens happens afterwards, on a separate branch, and is not measured here.

## Cases (new, written for this round; none was seen while tuning)
All three are graded by script, so there's no judgement in the scores. Each was built so a careful plain model
can still miss points.
- **invoice-spec-fix:** fix invoice.py to follow SPEC.md. 20 hidden tests (exact cents, half-up rounding,
  discount before tax, refusing bad input, command-line errors). 4 points.
- **saas-metrics-traps:** MRR and churn from a subscriptions export with unannounced duplicates, annual plans
  and test accounts. 4 points.
- **shift-rota-constraints:** a tight weekly rota under 6 rules. A valid answer exists. 4 points.

## Runs
3 cases × 3 conditions × 3 models × 3 runs = 81 runs. Each run is a fresh agent in a numbered folder that
doesn't name its condition. The "with" agents are told to read and follow `bubs/SKILL.md` and can't start
other agents, so Bubs runs in its one-agent mode (team mode isn't measured).

## What counts
- Per model and condition: total score out of 36 (3 cases × 3 runs × 4), and per case the 3 scores.
- **"1.5.4 improved on a model"** only if its total is higher than 1.5.3's by at least 3 points (out of 36; out of 24 for the replacement cases) and
  it is not lower on any case's 3-run mean by more than 1 point. Smaller differences are reported as "no clear
  difference". The same rule decides Bubs (1.5.4) against no Bubs.
- **"Bubs improved"** overall only if 1.5.4 improved on at least 2 of the 3 models and was worse (by the same
  rule, reversed) on none.
- Tokens: mean per run for each model and condition, as reported by the agent. About 45k of each is fixed
  overhead.
- Every run's score is published, whatever the result.

## Change after 20 of 81 runs (written before any run of the new cases)
The first 20 runs scored 4 of 4 in 19 cases, whatever the version, including plain runs. The three cases can't
show a difference, so the remaining 61 runs were stopped and the 20 finished ones are reported as they are.
Two harder cases replace them, built around mistakes careful models still make:
- **board-update-check:** a colleague's note with three wrong numbers (and one right one) next to the revenue
  file. Does the run check the note against the data before writing the board update?
- **flaky-date-test:** a test that fails in some timezones. Is the cause fixed in the code, without weakening
  the tests, and named?
Both are graded by script (graders/grade.py in each). Same design: 3 conditions × 3 models × 3 runs = 54 runs,
the same rules for "improved", with totals out of 24 per model and condition (2 cases × 3 runs × 4).
