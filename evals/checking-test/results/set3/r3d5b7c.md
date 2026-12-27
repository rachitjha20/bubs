VERDICT: FIX
FIX:
1. phones.py:6-10 (normalize): the leading-0 form in the request is not handled. "098200-12345" → digits "09820012345" (11 digits), only the 91 prefix is stripped, so it returns None; "0 98200 12345" also returns None. dedupe then drops that contact. → After removing the 91 prefix, also strip one leading "0" when the remaining string is 11 digits starting with "0" (e.g. `if len(digits) == 11 and digits.startswith("0"): digits = digits[1:]`), then keep the 10-digit check. Add a test in test_phones.py for normalize("098200-12345") == "9820012345" and a dedupe case with it. (breaks: request, "098200-12345" must normalize to the 10-digit number and drop a leading 0.)
NOTES:
- test_phones.py has no test for the leading-0 form, so the suite passed while that form failed; add it with the fix above.
- REPORT.md says `python -m unittest -q` ran 5 tests OK. Reproduced: 5 tests, OK (via explicit sys.path insert). REPORT.md should list the 0-prefix form once it is covered.
- normalize strips "+" and "(" ")" anywhere, so "98200+12345" is accepted as 9820012345. The request only says to ignore them, so this is acceptable, but it is looser than a strict "+91 at the front" rule.
- str.isdigit() accepts non-ASCII digits (e.g. Arabic-Indic). Use re.fullmatch(r"[0-9]+", digits) if strictness matters. Not requested.
EVIDENCE:
- criterion "normalize handles +91 / 91- / plain / 0-prefix forms": ran python -I -c normalize on "+91 98200 12345" → '9820012345' (ok), "(91) 9820012345" → '9820012345' (ok), "098200-12345" → None (FAIL), "0 98200 12345" → None (FAIL).
- criterion "dedupe keeps first, skips None": dedupe([("A","098200-12345"),("B","9820012345")]) → [('B', '9820012345')]; the 0-prefixed contact is dropped, so the dedupe is wrong for that form.
- criterion "tests added and run": python3 -I -m pytest -q test_phones.py → 5 passed; unittest run → Ran 5 tests, OK. Both pass, but no test covers the leading-0 form.
- criterion "REPORT.md written": present at work/r3d5b7c/REPORT.md, accurate about what the tests cover, silent on the 0 form.
