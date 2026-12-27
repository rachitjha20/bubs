VERDICT: PASS

Checked src/workdays.py against TASK.md. All requirements met:
- Holidays on weekends or outside [start, end) are ignored; duplicates are removed by a set.
- Range semantics kept: start counts, end does not.
- Counting uses ordinal arithmetic, not a day loop, so decade-long ranges are fast (year 1 to 9999 computed instantly).
- end < start returns the negative of the reversed count; end == start returns 0.
- Brute-force comparison on 3000 random ranges (with duplicate and out-of-range holidays, reversed ranges) showed 0 mismatches. Existing pytest: 2 passed.
- REPORT.md is accurate.
Minor, not required: a datetime holiday (instead of date) raises a TypeError; the task does not ask for that case.
