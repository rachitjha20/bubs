# Job: fix business_days

Bug report from payroll: "Holidays that fall on a weekend, or outside the date range, are still
being subtracted. Also, a holiday listed twice is subtracted twice."

Fix `business_days` in src/workdays.py. Acceptance criteria:
1. Counts Monday-Friday dates d with start <= d < end, minus holidays that are themselves a weekday
   inside that range. Each holiday date counts once even if listed twice.
2. If end < start, return the negative of business_days(end, start, holidays). If end == start, 0.
3. Must be fast for long ranges: 100 years with 1,000 holidays must finish in well under a second
   (do not loop over every day).
4. The existing tests in tests/ keep passing.
