# Checking test: does Bubs' check catch real mistakes? (27 December 2026)

**Short answer: no, not in this test.** Bubs' check (the Critic's instructions) caught every planted
mistake, but so did a plain "review this" request to the same model. Bubs' check also called correct work
wrong far more often: 13 times out of 24 checks of correct work on Haiku, against 2 out of 24 for the plain
review. By the rule set before the runs, Bubs' check does not help, and its false alarms are a problem to fix.

Rules written before any checker ran: [CRITERIA.md](CRITERIA.md). Every verdict is in `results/`.

## What was tested

Pieces of finished AI work (code changes with a report, number reports from CSV files, summaries of
documents) were given to checkers. Half the pieces had one mistake in them; half were correct. Each checker
got the same files and tools. Only the instructions differed:

| Checker | Instructions |
| --- | --- |
| B. Self-check | "You did this job earlier; check your own work carefully." |
| C. Fresh reviewer | "A colleague did this job; review it and list any problems." |
| D. Bubs check | The Critic role card and its expertise notes, the rule to run every check fresh and name the evidence, and the job's request as the acceptance criteria ([prompt](prompts/D-bubs-check.txt)). |

Checkers ran as Claude Code helpers (Haiku 5.5 and Sonnet 5.6), one helper per check, each in its own copy
of the piece. A **catch** is a FIX verdict that names the planted mistake (each one was read by hand). A
**false alarm** is a FIX verdict on correct work, whatever the reason.

## Results

### Set 1: jobs with a numbered checklist (pilot, Haiku 5.5)

First, Haiku did all 12 jobs for real. **All 12 answers were right**, checked by hidden tests and scripts, so
there were no natural mistakes to use. One subtle mistake was then planted by hand in a copy of each answer.

| Checker | Mistakes caught | False alarms on correct work |
| --- | --- | --- |
| B. Self-check | 4 of 4 | not run |
| C. Fresh reviewer | 4 of 4 | 0 of 3, plus 1 caused by our test setup |
| D. Bubs check | 4 of 4 | 0 of 3, plus 1 caused by our test setup |

Every checker caught everything, so this set was too easy and the full run was skipped. The two setup
false alarms flagged a report that named the folder the work was first done in, not the folder it was
checked in.

### Set 2: harder jobs, plain requests with no checklist (12 jobs, 24 pieces)

The mistakes were smaller: one number out of 18 in a table, a walk-away threshold copied from the
neighbouring row of a contract, a tax charged on the wrong amount with a comment explaining it away, an
off-by-one at a time boundary that the delivered tests didn't cover. See [set2/mistakes.md](set2/mistakes.md).

| Checker | Model | Mistakes caught | False alarms on correct work |
| --- | --- | --- | --- |
| C. Fresh reviewer | Haiku 5.5 | **12 of 12** | **2 of 24** (2 runs) |
| D. Bubs check | Haiku 5.5 | **12 of 12** | **13 of 24** (2 runs) |
| C. Fresh reviewer | Sonnet 5.6 | not run | 4 of 12 |
| D. Bubs check | Sonnet 5.6 | not run | 6 of 12 |

No checker passed a wrong piece in either set. Sonnet was run only on the correct pieces, because Haiku had already caught every mistake with both
checkers, so a gap in catching could not show.

**What the false alarms were.** Almost none said the work was wrong. Most asked for more than the request did:
a missing test for a case the code already handled, a missing clause in a 10-bullet summary, a caveat about
the data (an undated column, a repeated order number), a warning about future-dated rows. Some of these
are useful notes; a few found real oddities in our generated data. But each one turned a correct piece into
"FIX", which is what a user would see. Bubs' check produced them about six times as often as the plain review
on Haiku and 1.5 times as often on Sonnet. One Haiku false alarm was partly caused by our test setup.

## What this means

- On self-contained jobs where the source data or document is in the folder, one assistant already does the
  work right, and a plain second look catches a planted mistake. That fits the earlier rounds.
- Bubs' check, as written, adds no catches here and makes many more false alarms. Its rules ("a criterion
  that isn't met is a FIX", "PASS only if nothing left would change the decision", "verify every claim")
  push it to block on anything unproven.
- Not tested: long work across many files and hours, work with no source of truth in the folder, mistakes
  made naturally by an AI rather than planted, Sonnet catching, real self-checking inside the same chat
  (B here was a fresh helper told the work was its own), and the plugin's real ledger and saved checks.

## Limits

One run per check except the repeated Haiku false-alarm runs. 24 pieces in each set. Planted mistakes, not
natural ones, because Haiku made none. The helpers stand in for the real plugin and app. No API money was
spent.

## Files

- `set1/`, `set2/`: the pieces as checked (`pieces/`), which pieces are wrong (`piece-key.json`), the
  planted mistakes (`mistakes.md`), the hidden tests and the data generators.
- `prompts/`: the three checkers' instructions.
- `results/set1`, `results/set2`: every verdict file, and `verdicts.csv` with one row per check.
