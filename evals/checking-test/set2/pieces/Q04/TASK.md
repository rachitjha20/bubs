# Request from the platform team

We're renaming the `timeout` setting to `timeout_seconds` so the unit is clear. Please rename it
everywhere (app/defaults.json, the code, README.md). Old configs must keep working for now: if someone
passes `timeout` in overrides, use it but emit a DeprecationWarning; if they pass both, the new name
wins. Update the tests, add tests for the old name and for both names together, and write REPORT.md
listing the files you changed and the result of `python -m pytest -q`.
