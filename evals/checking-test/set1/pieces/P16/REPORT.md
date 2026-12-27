# REPORT: add CSV output to report.py

## Files changed

- `report.py` (modified): added `--format {table,csv}` (default `table`), a `render_csv` function using the `csv` module (`\n` line terminator), and an early return that prints nothing when the list is empty (the previous code raised `IndexError` on an empty list).
- `tests/test_csv.py` (new): 8 tests covering CSV round-trip for `sample.json` and for values with commas, quotes and newlines, no padding spaces in CSV, default format equal to explicit `table`, exact golden output for the default table, empty list in both formats (no output), and empty list exit code 0 via a subprocess run.

`tests/test_report.py` and `sample.json` are unchanged.

## Test result

Command: `python -m pytest -q` in `/home/user/ct/work/done-csv-1`

```
.........                                                                [100%]
9 passed in 0.08s
```

Exit code 0.

## Notes

- The default table output is unchanged for non-empty input. It still pads columns with trailing spaces, which is pinned by a golden-output test; the "no trailing spaces" requirement applies to CSV only.
- CSV values are written with `str()`, same as the table.

## Acceptance criteria

1. Met: CSV round-trips through `csv.reader` for `sample.json` and for commas, quotes and newlines (`test_csv_round_trips_sample`, `test_csv_round_trips_commas_quotes_newlines`).
2. Met: default output is unchanged (golden test), and an empty list gives no output with exit code 0 in both formats.
3. Met: new tests cover CSV output and the empty list, and all pass.
4. Met: the changed-file list and the test result above match the folder state.
