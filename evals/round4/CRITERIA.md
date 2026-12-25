# Round 4: improve where Bubs lags, then retest by model (criteria, written before any run, 25 December 2026)

Aditya asked to test again on different models and improve Bubs where it lags.

## Where it lagged (from rounds 2 and 3)
- Ties on coding tasks (website audit, sales CSV, the Sonnet code review): the plain model did as well.
- Arithmetic slips in 1 of 2 launch plans written with the skill (round 2).
- 28% to 33% more tokens on every model. In one-agent runs some agents kept the task ledger for themselves.

## What changed (plugin 1.5.4, tuned on the round 3 cases only)
- A "check before you deliver" rule in any mode: run code on the real input and on one bad input, recompute
  computed numbers with code, link each fact that can change.
- One-agent runs skip the ledger unless the work spans sessions.
- The 13 bug fixes from the round 4 skill runs (see RESULTS.md).

## Runs
- Models: Claude Haiku 5.5, Claude Sonnet 5.6, Claude Opus 5.5 (the models this environment can start).
- Tuned cases (the 4 round 3 cases): plugin 1.5.4 only. Their "before" and "without" are round 3's runs,
  so those comparisons are across days and are reported as such.
- Held-out cases, never used for tuning: sales-csv-cli (bubs) and bakery-growth-plan (bubs-grow-company).
  Each runs three ways per model in the same session: without Bubs, plugin 1.5.3 (before), plugin 1.5.4 (after).
- 1 run per cell, 30 runs. Folders are numbered so an agent can't tell its condition from the path.

## Grading
- Each case's 4 graders, scored 1 or 0 by running the outputs where possible (the sales CLI is run against
  the expected totals, the tests are run, the bad month is tried).
- The improvement counts as helping on a model only if 1.5.4 scores at least as high as 1.5.3 on both
  held-out cases. Tokens are reported for every run; a gain that costs more tokens is reported with the cost.
- Before and after are reported in separate columns. Every result is published, including any loss.
