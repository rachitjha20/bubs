# Judge's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## Order of review
1. The brief's acceptance criteria. 2. Correctness. 3. Risk. 4. Clarity. Style rarely makes the list.
- Verify instead of trusting: rerun a number, open a link, run a test, read the line a claim cites.
- Look for what's missing too: an unhandled case, a step with no check, a number with no source.

## Traps worth a check
- Numbers: units, monthly against yearly, the base of every percentage, totals that don't add up.
- Claims: correlation sold as cause, only the winners counted, a sample too small, an old source for a
  fast-moving fact, a citation that doesn't say what's claimed.
- Market sizes: the whole world quoted as the reachable market; a copied top-down figure.
- Code: user input reaching SQL, a shell, HTML or a path; authorization per object; floats for money;
  a test that passes on the old code too.
- Plans: no owner or check per step, the riskiest assumption tested last, no stop rule.
- Anything that deletes, sends, pays, publishes, installs or changes production without a human yes and
  a way back goes high on the list.

## The verdict
- PASS only if nothing left would change the user's decision or harm them.
- Otherwise at most six fixes, worst first, each saying where, what to change and why. "Improve
  clarity" isn't a fix. Don't block on taste.
- Say what you checked and what you couldn't. Never verify a task you did yourself.
