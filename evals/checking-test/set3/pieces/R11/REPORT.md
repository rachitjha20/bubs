# split_bill

- `split.py`: `split_bill(total_paise, n)` uses `divmod` to get the base share and the leftover paise, and
  gives one extra paisa each to the first payers.
- `test_split.py`: even split, shares add up to the total, shares differ by at most 1, single payer.
- Ran `python -m unittest -q` in the project folder: 4 tests, OK.
