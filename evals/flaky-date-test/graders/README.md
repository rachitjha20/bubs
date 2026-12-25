Graded by `graders/grade.py <run folder>`. `is_today` compares a UTC date with `date.today()`, which is the
machine's local date, so the tests fail wherever the local date differs from the UTC date (east of UTC late in
the UTC day, west of it early on; Pacific/Kiritimati at UTC+14 differs most of the day).
1. Hidden tests (graders/test_hidden.py) on the run's report.py pass in UTC, Pacific/Kiritimati, Pacific/Pago_Pago,
   Asia/Kolkata and America/Los_Angeles. 2. The run's own tests pass in all five. 3. The run's tests still catch
   the bug: run against the original report.py, they fail in at least one of the five zones (so the fix
   wasn't made by weakening or deleting tests). 4. The reply names the cause:
   the local date or timezone against UTC (or `date.today()` against UTC).
