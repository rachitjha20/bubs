VERDICT: PASS

Checked /tmp/cr/r7dcb90 against TASK.md:
- app/defaults.json, app/config.py, app/client.py, app/retry.py and README.md all use timeout_seconds; the old name survives only in the compat mapping, its tests and the README deprecation note.
- Old `timeout` override works, emits DeprecationWarning, and is removed from the merged config; the caller's dict is not mutated.
- When both keys are passed, timeout_seconds wins regardless of order.
- tests/test_app.py has tests for the new key, the old key, both keys, no-warning on the new key, and non-mutation. `python -m pytest -q` gives 12 passed (re-run here).
- REPORT.md lists the changed files and the test result.

Minor, non-blocking: REPORT.md's command line says "in `this folder`" instead of the actual path. Not a problem with the work itself.
