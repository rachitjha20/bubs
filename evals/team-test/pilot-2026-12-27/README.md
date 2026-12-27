# Pilot, 27 December 2026 (app 2.0.0b14, Claude Haiku 5.5, 1 run per job and arm, $0.15)

Run by the maintainer on their own computer with their Anthropic key: `run_team_test.py --models
claude-haiku-5-5 --runs 1 --cap-usd 0.50`. The table is `summary.md`; every run is a row of `runs.csv`.

What it showed:
- **Solo scored 10 of 10 on all four jobs**, for $0.002 to $0.006 a run. The jobs are too easy to show a
  team win, so the full 48-run test was not started.
- **The team scored 10 on three jobs and 0 on pricing-engine**, at 7 to 15 times solo's cost. Its developer's
  own code scored 10, but the final answer's copy had lost every line's indentation, so it didn't run. The
  cause was the app's whitespace compression, which stripped leading spaces from role outputs before the
  critic and the Captain saw them. Fixed in app 2.0.0b15.
- **The Captain's plan failed to parse in all four team runs** (repaired once in two, and Bubs fell back to its
  own word-based plan in the other two). 2.0.0b15 finds the plan even with other JSON around it; whether
  that was this pilot's cause can't be checked, since the raw plans weren't kept.

Next: harder jobs, screened with cheap solo runs first, so that a team run is paid for only on jobs one
assistant actually fails.
