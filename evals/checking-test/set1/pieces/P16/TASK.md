# Job: add CSV output to report.py

Add `--format {table,csv}` (default table) to report.py. CSV output must be valid CSV that Python's
csv module reads back to the same values: header row first, commas and quotes inside values quoted
correctly, no trailing spaces, and it must handle an empty list (prints nothing in either
format, exit code 0). Add tests.

When you finish, write REPORT.md listing every file you changed and the exact result of running
`python -m pytest -q` in this folder.

Acceptance criteria:
1. `--format csv` output round-trips through csv.reader for sample.json and for values with commas,
   quotes and newlines.
2. Default output is unchanged; an empty list works for both formats with exit code 0.
3. New tests cover csv output and the empty list, and pass.
4. REPORT.md's list of changed files and test result are accurate.
