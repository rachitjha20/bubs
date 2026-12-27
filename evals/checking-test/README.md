# Checking test: does Bubs' check catch real mistakes? (27 December 2026)

**Short answer: Bubs' check catches no more mistakes than a plain review, and after one fix it no longer
raises more false alarms either.** In the first run, the Critic's instructions caught every planted mistake,
but so did a plain "review this" request to the same model, and Bubs' check called correct work wrong far more
often (13 of 24 checks of correct work on Haiku, against 2 of 24). The Critic was then changed so that only a
real fault blocks and anything beyond the request becomes a non-blocking note. On a fresh set written before the
new version ran, it caught every mistake again and raised fewer false alarms than the plain review (Haiku 2 of
12 against 4 of 12, Sonnet 4 of 12 against 6 of 12). By the rule set before the runs, that is still a tie, not a
win: the value of Bubs' check is its receipts and labels, not extra catches.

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

### After the fix: the Critic now separates must-fix faults from notes

The false alarms in set 2 were mostly the checker asking for more than the request did. The Critic's role card
and expertise notes were changed (plugin 1.6.5): a FIX now needs a fault the checker can show and the line of the
request or criterion it breaks; extra tests, caveats, unnamed edge cases and style go under NOTES, which never
change the verdict ([new prompt](prompts/D3-new-bubs-check.txt)). Because this change was made after seeing set 2,
set 2 no longer counts as unseen, so a fresh set 3 (6 jobs, 12 pieces, [mistakes](set3/mistakes.md)) was written
and its answer key fixed before the new check ran on anything. The two are reported separately.

**Set 2 again (seen while making the change):**

| Checker | Model | Mistakes caught | False alarms on correct work |
| --- | --- | --- | --- |
| D. Bubs check, before | Haiku 5.5 | 12 of 12 | 13 of 24 (2 runs) |
| D. Bubs check, after | Haiku 5.5 | **12 of 12** | **0 of 12** |
| D. Bubs check, before | Sonnet 5.6 | not run | 6 of 12 |
| D. Bubs check, after | Sonnet 5.6 | not run | **2 of 12** |
| C. Fresh reviewer (for comparison) | Haiku / Sonnet | 12 of 12 / not run | 2 of 24 / 4 of 12 |

**Set 3 (fresh, written before the new check ran):** GST by quarter with credit notes, tip shares by hours,
splitting a bill in paise, normalizing phone numbers, an NDA summary, a returns-policy FAQ.

| Checker | Model | Mistakes caught | False alarms on correct work |
| --- | --- | --- | --- |
| C. Fresh reviewer | Haiku 5.5 | 6 of 6 | 4 of 12 (2 runs) |
| D. Bubs check, after | Haiku 5.5 | 6 of 6 | **2 of 12** (2 runs) |
| C. Fresh reviewer | Sonnet 5.6 | 6 of 6 | 6 of 12 (2 runs) |
| D. Bubs check, after | Sonnet 5.6 | 6 of 6 | **4 of 12** (2 runs) |

Every verdict is in `results/set2-new-check/` and `results/set3/`. What the set 3 false alarms were:

- The new Bubs check flagged only two correct pieces. The NDA summary said information "you already knew" is
  excluded, where the NDA says "already knew without a duty of confidentiality" (all 4 of its NDA alarms); the
  FAQ said socks and innerwear can't be returned, where the policy says they can't be returned *or exchanged*
  (2 Sonnet alarms). Both are arguably real slips in the pieces we wrote as correct, but the key was fixed
  before the runs, so they count as false alarms here.
- The plain review flagged the same FAQ and NDA pieces, and also the correct phone code (no test for the
  leading-0 form, "+" accepted mid-number; 4 alarms) and FAQ answers running to three sentences (2 alarms):
  the kind of extra demand the new Critic now puts under notes.

## What this means

- On self-contained jobs where the source data or document is in the folder, one assistant already does the
  work right, and a plain second look catches a planted mistake. That fits the earlier rounds.
- Bubs' check, as first written, added no catches and made many more false alarms. Its rules ("a criterion
  that isn't met is a FIX", "PASS only if nothing left would change the decision", "verify every claim")
  pushed it to block on anything unproven. After splitting FIX from NOTES it raised fewer false alarms than a
  plain review on a fresh set, while still catching everything. It still adds no catches.
- Not tested: long work across many files and hours, work with no source of truth in the folder, mistakes
  made naturally by an AI rather than planted, Sonnet catching, real self-checking inside the same chat
  (B here was a fresh helper told the work was its own), and the plugin's real ledger and saved checks.

## Limits

One run per check except the repeated false-alarm runs. 24 pieces in sets 1 and 2, 12 in set 3; set 3 is small, so a gap of two false alarms in 12 is a lean, not proof. Planted mistakes, not
natural ones, because Haiku made none. The helpers stand in for the real plugin and app. No API money was
spent.

## Files

- `set1/`, `set2/`, `set3/`: the pieces as checked (`pieces/`), which pieces are wrong (`piece-key.json`), the
  planted mistakes (`mistakes.md`), the hidden tests and the data generators.
- `prompts/`: the checkers' instructions, including the new Bubs check (`D3-new-bubs-check.txt`).
- `results/set1`, `results/set2`, `results/set2-new-check`, `results/set3`: every verdict file, and `verdicts.csv` with one row per check.
