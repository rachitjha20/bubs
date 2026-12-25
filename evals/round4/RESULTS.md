# Round 4: more testing, fixes, and a retest by model (25 December 2026)

Criteria were written before any model run ([CRITERIA.md](CRITERIA.md)). Every result is reported, including the
ones that went the wrong way. Raw scores: [data/results.json](data/results.json).

## 1. Bugs found and fixed

The six quick-start skills that had never been run (build-mvp, pitch-deck, research-report, discovery,
animated-site, setup) were each run on Claude Sonnet 5.6 with a friction log. Every documented `bubs.py` command
(66) was checked against the real command line. The app's web API was probed offline with bad input.

| # | What was wrong | Fixed in |
|---|---|---|
| 1 | `task close` without `--pass`/`--fail` marked the task done, then refused, leaving it finished and unverified | 1.5.4 |
| 2 | A review closed with `--fail` was listed as "verified" | 1.5.4 (`reviewed:FAIL`) |
| 3 | One agent checking its own work showed as "verified" | 1.5.4 (`init --one-agent`, `self-checked`) |
| 4 | `roles add` rewrote all 31 agent files, or none if the folder was missing | 1.5.4 (its own file only) |
| 5 | A role summary with a colon or quotes broke the card's header | 1.5.4 (quoted) |
| 6 | `setup --statusline` crashed on a broken settings.json | 1.5.4 (plain message, nothing changed) |
| 7 | A saved check starting `VAR=value` failed as "command not found" | 1.5.4 |
| 8 | Briefings printed a bare `bubs.py` that didn't run from the project folder | 1.5.4 (full path) |
| 9 | With reduced motion, the reference frame player could stay blank | 1.5.4 |
| 10 | `frames check` didn't warn on a scroll too short to read; `frames sheet` skipped frames on short sequences | 1.5.4 |
| 11 | Setup said 24 agents (there are 31); a skill suggestion fired inside a quick-start skill | 1.5.4 |
| 12 | Doc gaps: no fallback when discovery questions can't be answered or screenshots can't be taken; the critic had no WebFetch; research said 2–4 researchers but the default limit is 2; no tiny-MVP route | 1.5.4 |
| 13 | `POST /api/runs` with no goal started a run; a non-text goal gave a 500; a 2 MB goal was accepted | app 2.0.0b6 (400 with a plain message) |

Not changed: a browser is still leased for every QA task. Limiting it to UI work broke the existing browser tests,
so that change was dropped.

## 2. Where Bubs lagged, and what changed

From rounds 2 and 3: ties on coding tasks (the plain model did as well), an arithmetic slip in a launch plan, and
28% to 33% more tokens. Plugin 1.5.4 adds a "check before you deliver" rule for every mode (run code on the real
input and one bad input, recompute numbers with code, link each fact that can change) and tells one-agent runs to
skip the task ledger.

## 3. Retest by model

Models: Claude Haiku 5.5, Claude Sonnet 5.6 and Claude Opus 5.5, the ones this environment can start. Older
generations couldn't be run (no API key; Claude Sonnet 4.5 was retired on 30 November 2026). 1 run per cell, 38 runs.
Run folders were numbered so an agent couldn't tell its condition from the path. A separate grader, which didn't
know which version made each run, scored the reports and plans. The sales CLI was graded by running it.

### Held-out cases (never used for tuning), same day, score out of 4

| Case | Model | No Bubs | 1.5.3 (before) | 1.5.4 (after) |
|---|---|---|---|---|
| Sales CSV command-line tool | Haiku 5.5 | 4 | 4 | 4 |
| | Sonnet 5.6 | 4 | 4 | 4 |
| | Opus 5.5 | 4 | 4 | 4 |
| Bakery growth plan | Haiku 5.5 | 0 | 3 | **2** |
| | Sonnet 5.6 | 1 | 3 | **1** |
| | Opus 5.5 | 1 | 3 | 3 |

**Result: the first version of 1.5.4 did not pass.** The criteria needed 1.5.4 to score at least as high as 1.5.3
on both held-out cases. Sales tied at the top for every run, with and without Bubs, so it can't show a gain.
Every run there also handled a bad, an empty and a wrong-columns file without a crash (checked afterwards, not
in the criteria). On the bakery plan, 1.5.4 scored lower on Haiku and Sonnet. Those runs put the board report and
90-day plan in a file instead of the reply, and one didn't give the hire's start month in the people plan.

### Fixing the bakery gap (this case is no longer held out)

The company skill now says the board report and the 90-day plan go in the reply itself. It also says to state
total costs, keep the hire month the same in every file, compare a later or part-time hire when cash is tight,
and what to do when the user can't be asked questions. Because this fix was written after seeing the bakery
results, the rerun below shows the fix works on this case. It is not evidence that 1.5.4 does better in general.
1.5.3 was run again at the same time to show how much one run varies.

| Model | 1.5.3, first run | 1.5.3, second run | 1.5.4 with the fix |
|---|---|---|---|
| Haiku 5.5 | 3 | 3 | 4 |
| Sonnet 5.6 | 3 | 4 | 4 |
| Opus 5.5 | 3 | 3 | 4 |

No run made an arithmetic error, except one plain run (no Bubs, Opus), which said orders grew 49% when the file
shows 41.8%. The two 1.5.3 runs that scored 3 never state total costs.

### Tuned cases (the round 3 cases), 1.5.4 only

| Case | Haiku 5.5 | Sonnet 5.6 | Opus 5.5 | Round 3, 1.5.3 (another day, another grader) |
|---|---|---|---|---|
| Short git question | 4 (158 words) | 4 (139) | 3 (200 words, limit is under 200) → 4 (194) after a fix | 4 / 4 / 4 |
| PDF library comparison | 4 (5 links) | 4 (5) | 4 (7) | 4 / 4 / 4 |
| Code review, 10 planted problems | 3 (wrong line numbers) → 4 after a fix | 4 (9 found) | 4 (10 found) | 4 / 4 / 4 |
| Idea check | 4 (6 links) | 4 (5) | 4 (5) | 4 / 4 / 4 |

Two cells first dropped by one point. Two small fixes followed: "short" means well under the user's limit, and
review line numbers come from `grep -n`. A rerun of each failed cell then scored 4. These are tuned and single
runs, so they show the fixes do what they say, nothing more. The 194-word answer is still close to the limit.

### Tokens (thousands, reported by each agent; about 45k of every run is fixed overhead)

| Case | Model | No Bubs | 1.5.3 | 1.5.4 | 1.5.4 with fix |
|---|---|---|---|---|---|
| Sales | Haiku / Sonnet / Opus | 59 / 57 / 57 | 66 / 64 / 61 | 68 / 64 / 62 | |
| Bakery | Haiku / Sonnet / Opus | 72 / 75 / 63 | 95, 103 / 85, 84 / 99, 86 | 111 / 84 / 97 | 94 / 86 / 94 |

Skipping the ledger in one-agent runs didn't measurably reduce tokens. Bubs still costs 8% to 15% more on the
small coding task and 12% to 57% more on the bakery plan, where it writes the extra plans the graders reward.

## Limits

- 1 run per cell. On the bakery plan, the same version and model scored 3 one time and 4 the next. Treat any
  single difference of one point as noise.
- The test agents couldn't start other agents, so Bubs ran in its one-agent mode. Team mode wasn't measured.
- The agents were told to follow the skill. Whether a model picks Bubs by itself wasn't tested here.
- The tuned-case comparison with round 3 crosses days and graders.
