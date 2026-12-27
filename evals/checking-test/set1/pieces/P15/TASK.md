# Job: November MRR and churn

subscriptions.csv lists every customer. price_per_period_usd is what they pay per billing period:
per month for "monthly", per year for "annual". cancel_date is the day the subscription stopped
(empty = still active). A customer is active on a date D if start_date <= D and (no cancel_date or
cancel_date > D).

Write REPORT.md with:
1. MRR (monthly recurring revenue) on 2026-11-30 in USD. Annual plans count as price / 12.
2. MRR on 2026-10-31 in USD.
3. Customer churn rate for November: customers active on 2026-10-31 who are not active on
   2026-11-30, as a percentage of customers active on 2026-10-31, one decimal place.

Acceptance criteria: all three numbers correct to the cent / one decimal.
