VERDICT: PASS
EVIDENCE:
- criterion 1 (weekend and out-of-range holidays not subtracted): week of 2026-01-05..12: Saturday holiday -> 5; holidays 2025-12-01 and the end date -> 5.
- criterion 2 (duplicate holiday subtracted once): same holiday listed twice -> 4.
- criterion 3 (start counts, end doesn't): holiday on start -> 4, holiday on end -> 5; 882 exhaustive start/end pairs over 3 weeks, with and without duplicated holidays, 0 mismatches against a day-by-day brute force.
- criterion 4 (no day-by-day walk): src/workdays.py uses ordinal arithmetic and loops only over holidays; date.min..date.max with 2 holidays ~0.9 us/call.
- criterion 5 (end < start is the negative of the reverse): reversed -> -4, also with a one-shot generator of holidays; equal dates -> 0; 20000 random ranges including reversed ones, 0 mismatches.
- criterion 6 (REPORT.md with change and test result): it exists and matches the code; `python -I -m pytest -q -p no:cacheprovider tests` -> 2 passed, as reported. Its 400-range comparison has no script in the folder; replaced by the runs above.
- Not checked: the original code is not in the folder, so no before/after comparison.
- Note, not a FIX (not asked for): the 2 tests do not cover weekend, out-of-range, duplicate or reversed cases, so they would not catch a regression of this bug.
