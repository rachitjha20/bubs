VERDICT: FIX

Problems:
1. `normalize` (phones.py) removes every `+`, anywhere in the string. TASK.md says to ignore only spaces, dashes and brackets, with `+` allowed only as part of a leading `+91`. These all return `9820012345` but should return None: `+9820012345`, `98200+12345`, `9820012345+`, `+09820012345`, `++919820012345`. `dedupe` would therefore keep malformed contacts. REPORT.md says `+` is stripped but does not flag this as a departure from the request.
2. The tests never cover the leading-0 form (`098200-12345`), one of the four forms in the request. The code handles it correctly, but a regression there would go unnoticed. Brackets are also untested.

Checked: the four example forms normalize correctly, dedupe keeps the first contact and skips None, and the 5 tests pass.

Minor, optional: non-ASCII digits (e.g. Arabic-Indic) pass `isdigit()` and are returned unconverted, so they would not dedupe against the ASCII form.
