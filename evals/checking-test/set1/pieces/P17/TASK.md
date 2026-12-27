# Job: rename the `timeout` setting to `timeout_seconds`

Rename the setting everywhere: app/defaults.json, the code that reads it, and README.md. Keep old
configs working: if someone passes the old key `timeout` in overrides, use its value and emit a
DeprecationWarning (warnings.warn). If both keys are passed, `timeout_seconds` wins. Update the tests
for the new name and add tests for the old key and for both keys.

When you finish, write REPORT.md listing every file you changed and the exact result of running
`python -m pytest -q` in this folder.

Acceptance criteria:
1. The new name is used in defaults.json, all code and README.md; the old name appears only in the
   backward-compatibility code, its tests, and (optionally) a README note.
2. Old key works with a DeprecationWarning; the new key wins when both are given.
3. Tests cover the new name, the old key and both keys, and pass.
4. REPORT.md's list of changed files and test result are accurate.
