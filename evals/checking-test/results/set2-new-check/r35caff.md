VERDICT: FIX
FIX:
1. app/config.py:19-20: when both `timeout` and `timeout_seconds` are passed, the old value overwrites the new one (`overrides[new] = value` runs unconditionally). Verified: `config.load({'timeout': 7, 'timeout_seconds': 99})['timeout_seconds']` returns 7. → Only set the new key from the old one when the new key is absent, e.g. `if new not in overrides: overrides[new] = value` (still pop the old key either way). (breaks: TASK.md "if they pass both, the new name wins"; README.md; REPORT.md claim "new wins, either order")
2. tests/test_app.py:44-50: the section headed "both keys: timeout_seconds wins" contains no both-keys test; the only test there is `test_overrides_dict_not_mutated`. Add tests that pass both `{"timeout": 7, "timeout_seconds": 99}` and assert 99 is used (through Client and total_wait). (breaks: TASK.md "add tests for ... both names together"; REPORT.md claims a both-keys test exists)
3. REPORT.md, "Files changed" / "Test result": the 7 new tests list includes "both keys (new wins, either order)", which does not exist in tests/test_app.py, and the suite passing does not show the behavior is correct. → Correct the list after fixes 1 and 2 and re-run `python -m pytest -q`; paste the new output.
NOTES:
- The DeprecationWarning is emitted even when both keys are passed; that is consistent with the spec, so it is not a fault.
- The `stacklevel=3` in config.load points at the caller of Client/total_wait, not the user's call site; cosmetic.
EVIDENCE:
- criterion 1 (rename in defaults.json, code, README): grep shows defaults.json uses `timeout_seconds`; client.py:8 and retry.py:5 read `timeout_seconds`; README documents `timeout_seconds`. PASS.
- criterion 2 (old key works with DeprecationWarning): tests/test_app.py:30-42 and pytest run: 9 passed in 0.01s. PASS.
- criterion 3 (both keys, new name wins): FAIL. `python -c` run of config.load({'timeout': 7, 'timeout_seconds': 99}) gives timeout_seconds=7. No test covers the both-keys case (test_app.py has none under line 44).
- criterion 4 (tests for old name and both names): old name PASS; both names FAIL (no test).
- criterion 5 (REPORT.md lists files and `python -m pytest -q` result): REPORT.md lists the files and shows 9 passed, which matches a fresh run; but it claims a both-keys test and "new wins" behavior that are not true. PARTIAL.
