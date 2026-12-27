VERDICT: PASS

EVIDENCE:
- criterion 1 (renamed in app/defaults.json, code, README.md): `grep -rnI timeout .` shows `timeout_seconds` at app/defaults.json:1, app/client.py:8, app/retry.py:5, README.md:5. The old name as a setting key remains only in app/config.py:6 (the mapping), the README deprecation note and the old-key tests. The method `request_timeout()` is not the setting, and REPORT.md says it is unchanged.
- criterion 2 (old `timeout` override works and emits DeprecationWarning): probe of Client() and total_wait() with {"timeout":7} and {"timeout":0} gave the value applied and DeprecationWarning attributed to the caller's line; a script run under default warning filters printed the warning.
- criterion 3 (both passed, new name wins): probe with {"timeout":7,"timeout_seconds":9} gave 9 (total 27); {"timeout_seconds":0,"timeout":7} gave 0.
- criterion 4 (tests updated, plus old-name and both-names tests): read tests/test_app.py; ran mutated copies of config.py (old name wins / mapping removed / warning removed) and each made tests fail (output checked).
- criterion 5 (REPORT.md lists changed files and `python -m pytest -q` result): fresh run gave `12 passed`, matching REPORT.md; the files listed all contain the described changes.
- not checked: no original copy or git history, so the list of changed files being complete and "2 tests before the change" could not be verified.
