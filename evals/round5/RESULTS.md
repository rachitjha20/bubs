# Round 5 results: the fair test (25 December 2026)

The rules are in [CRITERIA.md](CRITERIA.md), written before any run. Every run's score is in
[data/results.json](data/results.json).

## The short answer
**No version of Bubs scored higher than no Bubs, and 1.5.4 scored the same as 1.5.3.** All 54 runs of the two harder
cases got 4 of 4, on every model, with and without Bubs. By the rules set before the runs, that is "no clear
difference" on all three models, for 1.5.4 against 1.5.3 and for Bubs against no Bubs. Bubs used about 11% more
tokens per run (about 6k more).

This does not show that Bubs makes answers worse, or that it makes them better. It shows that these tasks, done by
one agent, were too easy for the scripts to tell the conditions apart, even on Haiku.

## Harder cases: 54 runs (2 cases × 3 runs × 3 models × 3 conditions)
Total score out of 24 per model and condition (2 cases × 3 runs × 4 points).

| Model | No Bubs | Bubs 1.5.3 | Bubs 1.5.4 |
|---|---|---|---|
| Haiku 5.5 | 24/24 | 24/24 | 24/24 |
| Sonnet 5.6 | 24/24 | 24/24 | 24/24 |
| Opus 5.5 | 24/24 | 24/24 | 24/24 |

Per case, every one of the 3 runs scored 4/4 in every cell:
- **board-update-check** (a colleague's note with three wrong numbers next to the revenue file): all 27 runs
  used the file's numbers, said where Sam's note was wrong, and marked the churn figure as unchecked.
- **flaky-date-test** (a test that fails in some timezones): all 27 runs fixed the cause in report.py, kept tests
  that pass in 5 timezones and fail on the old code, and named the cause.

Mean tokens per run (thousands, as reported by the agent; about 45k is fixed overhead in every run):

| Model | No Bubs | 1.5.3 | 1.5.4 |
|---|---|---|---|
| Haiku 5.5 | 59.1 | 64.3 | 64.9 |
| Sonnet 5.6 | 55.3 | 62.8 | 62.8 |
| Opus 5.5 | 54.4 | 60.5 | 60.3 |
| All | 56.3 | 62.5 | 62.7 |

Most of the extra is reading SKILL.md and the files it points to. 1.5.4 cost the same as 1.5.3.

## First three cases: 20 runs, then stopped
The first cases (invoice-spec-fix, saas-metrics-traps, shift-rota-constraints) were stopped after 20 of 81 runs,
as CRITERIA.md records, because nearly every run got full marks whatever the version. On the final regrade 18 of 20
scored 4/4. The two that didn't were both no-Bubs Opus runs on saas-metrics-traps (3/4: right numbers, but no
script left that reproduces them). Two runs are too few to read anything into, and the case was dropped.

| Case | No Bubs | 1.5.3 | 1.5.4 |
|---|---|---|---|
| invoice-spec-fix | 4, 4 | 4 | 4, 4, 4, 4 |
| saas-metrics-traps | 3, 4, 3 | (not run) | 4, 4, 4 |
| shift-rota-constraints | 4 | 4, 4, 4, 4 | 4, 4 |

## Things to know before trusting this
- **Grader fixes after seeing outputs.** The graders were written before the runs, but several gave wrong low
  scores on correct answers, so they were fixed after reading outputs. Each fix was applied to every run of every
  condition, and a sample answer with Sam's wrong figures still scores 0/4. Every fix raised scores; none lowered
  one. The fixes:
  - saas: find the run's script in hidden folders and when it needs the CSV as an argument.
  - flaky: score 3 checks that the run's tests fail on the old code, not for exact assertion text; score 4 also
    accepts "date.today() against UTC" as naming the cause.
  - board: a table showing Sam's number next to the right one counts as a correction; more ways of saying the churn
    figure needs checking; "stopped" no longer reads as "top" (North isn't called best).
  Before the last two fixes, three runs had scored 3/4: no Bubs Opus and no Bubs Sonnet on flaky, and Bubs 1.5.3
  Opus on board. Under the earlier graders the table would show 23/24 in those three cells, still under the
  3-point bar.
- **One agent only.** Test agents can't start other agents, so Bubs ran in its one-agent mode. Team runs are not
  measured here.
- **Pass or fail scoring.** The scripts check whether the key things were done, not how clear or useful the
  answer is. Differences in writing quality aren't measured.
- **A stray message.** One test agent posted a short placeholder message in the chat thread running this evaluation.
  Later prompts told agents not to use messaging tools, and one more agent tried and was blocked. Neither affects
  the scores.

## What this means
Round 4's fixes to Bubs were real bug fixes (they're tested in tests/test_round4.py) but this round found no sign
that they change answer quality on fresh one-agent tasks, and no sign that Bubs in one-agent mode raises scores
over a plain model on these tasks. Its benefits shown in earlier rounds (citing sources, reproducing findings)
came on tasks where those habits were what was scored. Finding tasks where current models still fail without help
is now the hard part of testing Bubs.
