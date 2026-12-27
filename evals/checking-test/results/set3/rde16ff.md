VERDICT: PASS
NOTES:
- test_phones.py does not test the "098200-12345" form from the request (leading 0 + 10 digits). normalize() handles it correctly (checked: returns "9820012345"), so adding an assert would only close a test gap.
- phones.py:6 strips "+" from anywhere in the string, so "98200+12345" is accepted. Not in the request; harmless for the listed forms.
- phones.py:7 uses str.isdigit(), which also accepts non-ASCII digit characters. Switching to a [0-9] check would be stricter. Not in the request.
- "0919820012345" (0 + 91 + 10 digits) returns None. The request does not list this form, so it is not a fault.
- REPORT.md claims `python -m unittest -q` gives 5 tests OK. Re-run without isolation flags: "Ran 5 tests ... OK". Confirmed.
EVIDENCE:
- criterion 1 (normalize handles +91 98200 12345, 098200-12345, 9820012345, 91-9820012345): ran normalize on each; all return "9820012345". Also "(+91) 98200-12345" and "0 98200 12345" return "9820012345"; "12345", "" return None.
- criterion 2 (normalize returns None when the remainder is not 10 digits): normalize("12345") -> None; normalize("") -> None; normalize("0919820012345") -> None.
- criterion 3 (dedupe keeps first contact per normalized number, skips None): dedupe([("A","098200-12345"),("B","+91 98200 12345"),("C",None),("D","bad")]) -> [("A","098200-12345")].
- criterion 4 (tests added and run): `python3 -I -m pytest -q test_phones.py` -> "5 passed". `python3 -B -m unittest -q test_phones` -> "Ran 5 tests ... OK". (An initial `python3 -I -m unittest` run errored on import only because -I removes the cwd from sys.path; this is a harness artifact, not a code fault.)
- criterion 5 (short REPORT.md written): work/rde16ff/REPORT.md exists, 7 lines, describes normalize, dedupe, tests and the run result.
