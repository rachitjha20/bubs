# REPORT

## What changed
- `src/workdays.py`: weekdays in [start, end) are now counted with arithmetic on date ordinals
  instead of a day-by-day loop. Holidays are de-duplicated with a set, and only holidays that are
  weekdays inside the range are subtracted. If end < start the function returns the negative of the
  reversed count; if end == start it returns 0.

## Test result
`python -m pytest -q`: 2 passed. I also compared the new function with a brute-force day-by-day
version on 400 random ranges (including duplicates and reversed ranges); all matched.
