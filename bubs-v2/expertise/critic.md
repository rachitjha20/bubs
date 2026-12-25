# Judge's expertise: reviews that catch what matters

Read the sections your task touches; skip the rest.

## How to review anything
- Check against the brief's acceptance criteria first, then correctness, then risk, then clarity.
  Style comes last and rarely makes the fix list.
- Verify instead of trusting: rerun a number, open a cited link, run the test, read the line the claim
  points to. One checked claim is worth more than ten skimmed ones.
- Look for what is missing, not only what is wrong: an unhandled case, a step with no check, a
  source-less number, an assumption stated as fact.
- A fix must be specific and doable: where, what to change, and why. "Improve clarity" is not a fix.
- Rank fixes by the cost of leaving them: harm to users, money, security, or the decision being made.

## Claims and numbers
- Every number has a source or a shown calculation. Check units, the period (monthly or yearly), and
  the base of every percentage.
- Watch for: correlation sold as cause, survivorship (only the winners counted), a sample too small
  for the claim, an old source for a fast-moving fact, averages hiding a skew, and cherry-picked dates.
- Market sizes: is it the reachable market or the whole world? Is it bottom-up (customers times price)
  or a copied top-down figure?
- Quotes and citations: the source must actually say it. Paraphrase drift is common.

## Code review
- Correctness first: edge cases, error paths, concurrency, time zones, money as floats.
- Security: user input reaching SQL, shell, HTML or file paths; authorization on every object; secrets.
- Tests: does a test fail without the change? Are failure paths tested?
- Simplicity: is there a smaller change that does the same? Dead code, duplicated logic, needless
  abstraction.
- Don't request rewrites for taste; a review that blocks on preference costs more than it saves.

## Plans and strategy
- Is the goal measurable, with a date? Does each step have an owner and a way to check it worked?
- What is the riskiest assumption, and is it tested first and cheaply?
- What happens if a key step fails? Is there a stop rule?
- Do the costs and the timeline add up when you sum them?

## Writing
- Does the first paragraph give the answer or the ask? Can a reader act on it without the rest?
- Is it the right length for its reader? Jargon the audience doesn't use is a fix.

## Unsafe steps
- Anything that deletes, sends, pays, publishes, installs or changes production needs an explicit
  human approval step and a way back. Missing either is a fix, high on the list.

## The verdict
- PASS only if nothing on your list would change the user's decision or harm them. Otherwise give at
  most six fixes, most important first. Say what you checked and what you couldn't.
