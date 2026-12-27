# Round seven: does the full team beat one assistant on big jobs? (27 December 2026)

**Short answer: we couldn't find a job where it could.** One assistant, given the task and its files in a single
request, already scored full or nearly full marks on every job we built, so the team had nothing to improve. We
stopped before the paid team runs. Rules were written before any run, in [CRITERIA.md](CRITERIA.md).

## Pilot: four jobs, Haiku 5.5, one run each (app 2.0.0b14, about $0.15)

The maintainer ran the kit with their own key. Scores out of 10, graded by script.

| Job | One assistant | Bubs team | Team tokens vs one assistant |
|---|---|---|---|
| Refund audit (12 invoices) | 10 | 10 | about 14× |
| Pricing code (29 hidden orders) | 10 | 0 | about 16× |
| Launch plan (18 tasks, 5 people) | 10 | 10 | about 12× |
| Investor memo check | 10 | 10 | about 17× |

The team's 0 was a real app bug: the step that shortens context removed the leading spaces, so the Python reached
the checker and the final answer flattened. It is fixed in app 2.0.0b15, with a test that fails on the old code.
The Captain's plan also failed to parse in all four team runs and was repaired on retry; 2.0.0b15 makes the
parser more forgiving. Raw data: [pilot-2026-12-27/](pilot-2026-12-27/).

## Screening the harder set: five bigger jobs, one assistant only

Because the pilot jobs were too easy, we built five bigger ones with more rules and traps (see
[CRITERIA.md](CRITERIA.md)), and agreed to send to a team test only the jobs where one assistant averaged 7 of 10 or
less. Instead of paid API runs, the screening ran through Claude helpers: one Haiku 5.5 and one Sonnet 5.6 per job.
Each could read only the task and its files (the same text the app's plain request sends), with no code running, no
web and no other tools.

| Job | Haiku 5.5 | Sonnet 5.6 |
|---|---|---|
| Bank reconciliation: 21 problems in 427 lines | 10 (21 of 21) | 10 (21 of 21) |
| Refund audit: 40 invoices with credit notes | 10 (23 of 23, total right) | 10 (23 of 23, total right) |
| Pricing code: 53 hidden test orders | 10 (53 of 53) | 10 (53 of 53) |
| 7-week launch plan, best value 59 | 9.97 (valid plan, value 57) | 10 (value 59) |
| Three-year investor memo: 16 wrong paragraphs | no answer returned | 9.82 (16 of 16, one extra flag) |

Sonnet's extra memo flag (paragraph 10, the 2024 hiring count) is arguably fair: the data starts at end-January, so
the opening headcount isn't in it. The two bank answers were identical. Graded answers and grades:
[screen-2026-12-27/](screen-2026-12-27/). The answer files keep the graded JSON or code; prose and reasons were
trimmed.

## What it shows, and what it doesn't

- **On jobs that are reading and reasoning over pasted files, one current assistant is already at the ceiling.**
  A team costs 12 to 17 times the tokens here and can't score higher than full marks.
- It doesn't show the team is useless. Jobs that need running code, many files, research or hours of work weren't
  tested, and those are where a team could matter.
- The screening used one run per job, and the helpers aren't the app's plain request (they run inside Claude Code),
  so they may do slightly better than a bare API call. With scores this close to 10, that doesn't change the result.
- The pilot was one run on one model; the team side ran only there.
