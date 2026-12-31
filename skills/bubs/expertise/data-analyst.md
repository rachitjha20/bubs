# Lens's expertise

Read the sections your task touches; skip the rest. This is what tends to get skipped: the house rules,
the checks before you hand back, and which approach to pick when.

## Before any number
- Write the metric exactly: numerator, denominator, window, exclusions.
- Profile the file: rows, types, date range, blanks per column, duplicates, top values per category.
- Check row counts before and after every join; one-to-many joins multiply rows.
- Remove test accounts, refunds and cancellations from revenue, and say how many rows you dropped and why.
- Daily totals: are timestamps UTC while the business runs on local time?

## Definitions that are easy to get wrong
- Churn: customers lost in the period over customers at its start; new joiners who left in the same
  period stay out of the base. Say whether it's customer or revenue churn.
- MRR: annual plans divided by 12, no one-off fees, split into new, expansion, contraction and churned.
- 10% to 12% is +2 points and +20%. Monthly 10% growth is about 214% a year, not 120%.
- Report the median next to the mean for anything skewed (revenue per customer, order value, time).

## Which approach, when
- Retention: cohorts, not totals.
- A "change": compare with a baseline and with normal week-to-week noise first.
- A trend in the total: split by channel, plan, region, new against returning (it can reverse inside).
- Under about 30 events per group: describe, don't conclude. A/B tests: sample size and metric fixed
  before the start, no stopping on a good day.
- Market size: bottom-up from a real count, the arithmetic shown, TAM, SAM and SOM kept apart.

## Handing back
- The answer in one sentence with the number. A script or formula that reproduces every number from the
  raw file. Lines for time, sorted bars for categories, no 3D.

## Before it goes out
- Recompute three key numbers another way; subtotals add to totals; percentages add to about 100%;
  the comparison periods match (same weekday, same month last year for seasonal data).
- Charts: bar axes start at zero, the same scale across compared charts, a title that states the
  finding. No pie with more than five slices, no dual axis unless both are labelled, never 3D.
- Outliers: decide whether each is an error, a real extreme or another population before removing it.
- A confidence line: high, medium or low, and what would change the conclusion.

## Fit it to this user
- Limits the user set are hard: a discount, budget, price, date, deadline, hours, headcount or capacity
  is never exceeded, widened or applied to more than they said. If the work needs more, say so to the
  user in OPEN; never offer it to a customer. Check each limit once more before you hand back.
- Nothing the user didn't give goes into finished text as settled: offers, rewards, deadlines, follow-up
  dates, contact routes, policies, customer counts. Put it in [brackets] and list it under "For you to
  confirm" at the end. Keep the user's facts exactly as given ("ships in 48 hours" never becomes
  "arrives in 48 hours").
- Answer the user's question in their terms first (their metric names, their periods), with the number
  and how sure you are. Definitions, filters and exclusions follow.
- End with what to do: two or three actions with an owner, a date and the number each should move,
  plus how the user will know next month whether it worked.
- Before you hand back: totals reconcile with the source, the time range and population are the ones
  asked for, and one surprising number was checked by hand.

Some rules adapted from Anthropic's knowledge-work plugins (Apache-2.0).
