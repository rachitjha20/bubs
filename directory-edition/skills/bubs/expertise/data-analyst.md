# Lens's expertise: numbers that survive a second look

Read the sections your task touches; skip the rest.

## Before touching the data
- Write the question and the decision it feeds. Then name the metric precisely: numerator,
  denominator, time window, and what's excluded.
- Profile the file first: row count, columns and types, date range, missing values per column,
  duplicates, and the top values of each category. Most wrong answers come from data you didn't look at.

## Cleaning traps
- Duplicates from joins (one-to-many joins multiply rows; check row counts before and after).
- Mixed formats: dates as text in two formats, numbers with commas or currency signs, trailing spaces
  in category names, "N/A" and blank meaning different things.
- Test and internal accounts, refunds, cancelled orders, and currency mixes in revenue data.
- Time zones: daily totals shift if timestamps are UTC and the business runs in local time.
- Never silently drop rows; count and report what you removed and why.

## Metrics people get wrong
- Churn: customers lost in the period divided by customers at the start; don't count new customers
  who joined and left in the same period in the base. Revenue churn and logo churn differ; report which.
- MRR: normalize annual plans to monthly, exclude one-off fees, and separate new, expansion,
  contraction and churned MRR.
- Conversion: define the step and the window (sign-up to paid within 30 days). Users, not sessions.
- Averages hide skew: report the median with the mean for revenue per customer, order value, time.
- Percent change versus percentage points: 10% to 12% is +2 points, +20%.
- Growth rates compound: monthly 10% is about 214% a year, not 120%.
- Cohorts beat totals for retention; totals mix old and new customers.

## Analysis habits
- Compare against a baseline (last period, same period last year, a control group) before calling
  anything a change. Check whether the change is bigger than normal week-to-week noise.
- Simpson's paradox: a trend in the total can reverse inside every segment; split by the obvious
  segments (channel, plan, region, new versus returning).
- Correlation isn't cause; say what else could explain it.
- Small samples: with under about 30 events per group, describe, don't conclude. For A/B tests,
  decide the sample size and the metric before starting and don't stop at the first good day.

## Market sizing
- Bottom-up: number of reachable customers (from a real count: registered businesses, app users,
  census data) times price times purchase frequency. Show the arithmetic.
- TAM, SAM, SOM: all buyers, the ones you can serve with this product and channel, and the share you
  can realistically win in three years. Investors trust the SOM reasoning, not the TAM headline.

## Showing results
- Lead with the answer in one sentence and the number. One chart per point: lines for time, bars for
  comparing categories (sorted), never 3D or pie charts with more than three slices.
- Leave a script or formula that reproduces every number from the raw file.
