VERDICT: PASS
NOTES:
- split_bill(total, 0) raises ZeroDivisionError. The request says n is at least 1, so this is outside the contract; no change needed.
- test_differ_by_one_at_most only checks one case (1000, 3). The brute-force check below covers the rest; a wider test is optional.
- REPORT.md says `python -m unittest -q`; the suite does run 4 tests and passes (see evidence). Running with `python3 -I` fails only because -I drops the folder from sys.path, not because of the code.
EVIDENCE:
- criterion 1 (whole-number shares that sum exactly to the total): brute force over total 0..199 and n 1..29 in work/rbfe602 with `python3 -I`: 0 failures on sum, length, max-min<=1, int type, or descending order. split_bill(0,3)=[0,0,0], split_bill(7,3)=[3,2,2], split_bill(10,1)=[10].
- criterion 2 (min/max differ by at most 1): same brute-force run, 0 failures.
- criterion 3 (first payers get the extra paise): split_bill(7,3)=[3,2,2] shows extra paise go to the first payers.
- criterion 4 (tests added in test_split.py and run): `python3 -I -c` with the folder on sys.path, unittest.main(module='test_split'): Ran 4 tests, OK (test_even, test_one_payer, test_sums_to_total, test_differ_by_one_at_most). pytest also: 4 passed.
- criterion 5 (REPORT.md notes the work): REPORT.md exists and describes split.py, the tests and the run; the run claim matches the 4-test OK result above.
- Not checked: the exact `python -m unittest -q` command without -I (equivalent in substance; not rerun).
