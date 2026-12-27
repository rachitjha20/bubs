VERDICT: PASS
NOTES:
- tests/test_workdays.py has only two cases (a plain week, one weekday holiday). Nothing in the repo pins the three fixed behaviours (weekend holiday, out-of-range holiday, duplicate holiday) or the reversed-range sign; a regression test for each would guard them. Not required by the request.
- REPORT.md says the brute-force comparison used 400 random ranges. The check I ran used 20,000 random cases (up to ~3000-day spans), with 0 mismatches; the REPORT number is accurate as a lower bound but understates what was checked.
- business_days() does not validate its inputs: mixing datetime with date, or passing non-date holidays, raises or misbehaves. The request did not ask for this.
EVIDENCE:
- criterion 1 (holidays on weekends or outside the range are ignored; duplicates subtracted once): src/workdays.py:30-32 filters `h.weekday() < 5 and start <= h < end` over `set(holidays)`. Checked: business_days(2026-01-03, 2026-01-12, [2026-01-10, 2026-01-10, 2026-01-11]) = 5 (weekend holidays ignored); holiday 2026-01-12 and 2025-12-31 outside the range → 5; same Saturday holiday repeated 5 times in a 1-day range → 0.
- criterion 2 (range semantics: start counted, end not): randomized brute-force comparison (20,000 cases, python3 -I, scratch script since deleted) → 0 mismatches. business_days(2026-01-05, 2026-01-05) = 0; week 2026-01-05..2026-01-12 = 5.
- criterion 3 (no day-by-day walk over long ranges): src/workdays.py:7-8 closed-form weekday count via ordinals. business_days(0001-01-01, 9999-12-31) = 2608614, matching _weekdays_before(9999-12-31) directly; the call returned instantly.
- criterion 4 (end < start returns negative of reversed count): src/workdays.py:23-24. business_days(2026-01-12, 2026-01-05) = -5 = -business_days(2026-01-05, 2026-01-12).
- criterion 5 (REPORT.md written with changes and test result): work/r6d8ffc/REPORT.md exists; `python3 -m pytest -q tests` → "2 passed" (re-run by me).
