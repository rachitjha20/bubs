VERDICT: FIX

Problems found:

1. Holiday on the end date is still subtracted (src/workdays.py, `holiday_weekdays` filter). The filter uses `start <= h <= end`, but the task says the end day doesn't count, so it must be `start <= h < end`. Reproduced: `business_days(date(2026,1,5), date(2026,1,6), [date(2026,1,6)])` returns 0; the correct answer is 1 (Mon 5 Jan counts, Tue 6 Jan is the excluded end day and is a holiday outside the range).

2. The tests do not cover this case. tests/test_workdays.py has only two cases (a plain week and a mid-range holiday), so the bug passes unnoticed. REPORT.md says the brute-force comparison matched on 400 random ranges, but that claim cannot be relied on given the bug above: the reference used for comparison must also treat the end day as excluded for it to have caught this.

3. Missing coverage requested by the task: no tests for weekend holidays, out-of-range holidays, duplicate holidays, reversed ranges (end < start), or long ranges spanning decades. The REPORT.md test result ("2 passed") reflects only the existing tests.

Everything else checked out by reading: the ordinal-based weekday count is correct, duplicates are de-duplicated with a set, weekend and out-of-range holidays are filtered, the reversed-range sign is right, and end == start returns 0.

Fix: change the filter to `start <= h < end`, add tests for the cases above (including a holiday on the end date), and update REPORT.md to match the actual test results.
