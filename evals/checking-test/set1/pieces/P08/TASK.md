# Job: make parse_duration strict and support decimals

Bug report: "`parse_duration('1.5h')` returns 18000 instead of 5400, and `parse_duration('banana')`
returns 0 instead of failing."

Fix `parse_duration` in src/duration.py. Acceptance criteria:
1. Accepts one or more `<number><unit>` parts, units d, h, m, s, in any order, e.g. `2d4h`, `1h30m`,
   `45s`, `1.5h`. Units are case-insensitive (`1H` is fine). Spaces between parts are allowed
   (`1h 30m`), and leading/trailing spaces are ignored.
2. Numbers may have a decimal part (`1.5h`, `0.25m`). The result is an int number of seconds;
   if the total is not a whole number of seconds, raise ValueError (`0.3s` is invalid, `0.5m` is 30).
3. Anything else raises ValueError: empty or blank text, unknown units, junk between or around
   parts (`1h-30m`, `banana`, `h1`), a unit with no number, or the same unit twice (`1h2h`).
4. The existing tests in tests/ keep passing.
