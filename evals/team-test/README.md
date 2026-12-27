# Full-team test

Does the Bubs team beat one assistant on big, multi-step jobs? The rules are in [CRITERIA.md](CRITERIA.md),
written before any paid run. Nine jobs live in `jobs/` (the first four, and five harder ones made after the pilot), each with its prompt, its files and a grader
(`grade.py`, plus the answer key it uses). `make_files.py` rebuilds a job's files and key where there is one.

Results so far: [RESULTS.md](RESULTS.md).

## Run it

From a checkout of this repository, in a terminal, on a computer with Python 3.10 or newer:

```bash
cd evals/team-test
python3 test_kit.py                    # graders give 10 to the right answers and 0 to empty ones (offline)
python3 run_team_test.py --dry-run     # the whole pipeline with a fake model: no key, no cost
python3 run_team_test.py --estimate    # the expected cost
export ANTHROPIC_API_KEY=...           # type it into this terminal only; never into a file or a chat
python3 run_team_test.py --models claude-haiku-5-5 --runs 1 --cap-usd 0.50   # pilot: one run of everything on Haiku
python3 run_team_test.py --cap-usd 10  # the test: 48 runs, stops before it could pass $10
```

The pilot's runs are kept: the full test reuses them as Haiku's run 1. Stopping it (Ctrl+C) and running the same
command again carries on where it stopped. Results go to `results/`: `runs.csv` (one row per run, no
keys), `answers/` (every answer, and for team runs the whole run: plan, each role, the critic) and `summary.md`. Send `results/` back as it is.

**The harder set** (`--set xl`) is screened with solo runs before any team run:

```bash
python3 run_team_test.py --set xl --arms solo --runs 3 --cap-usd 4 --out results-screen
```

It writes `results-screen/summary.md`, whose last column says which jobs are hard enough for a team test.

A Sonnet team run takes a few minutes, so the whole test takes about two to three hours.

The pricing-engine grader runs the code each answer wrote, in a subprocess in a temporary folder with a
60-second limit. That code is the model's attempt at a pricing function; read an answer first if you'd
rather not run it.
