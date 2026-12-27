VERDICT: FIX
FIX:
1. split.py:4 (split_bill return line): the extra paise go to the LAST `extra` payers, not the first. `split_bill(10,3)` returns `[3, 3, 4]`; the request says "the first payers get the extra paise" → change the condition to `base + 1 if i < extra else base`, giving `[4, 3, 3]`. (breaks: request sentence "the first payers get the extra paise")
   Also REPORT.md line 3-4 claims the first payers get the extra paisa, which the code does not do; correct it after the fix. The tests (test_split.py) never check order, so they still pass on the wrong code; add an assertion such as `assertEqual(split_bill(10, 3), [4, 3, 3])`. (breaks: request "Add a few tests ... and note what you did")
NOTES:
- Totals, the ±1 spread, n=1 and total=0 cases are correct (checked by running).
- Running `python3 -I -m pytest` or `python3 -I test_split.py` fails to import `split` because -I drops the script directory from sys.path; plain `python3 -m unittest` in the folder works (4 tests OK). Not a fault in the deliverable.
EVIDENCE:
- criterion (shares sum to total): test_split.py test_sums_to_total on (1000,3),(1,4),(99999,7),(0,5) → passes (python3 -m unittest -q: Ran 4 tests, OK).
- criterion (shares differ by at most 1): test_differ_by_one_at_most → passes; also split_bill(5,7) = [0,0,1,1,1,1,1], spread 1.
- criterion (whole paise, n>=1, total>=0): split_bill(0,4)=[0,0,0,0], split_bill(7,1)=[7] → correct.
- criterion (first payers get extra paise): split_bill(10,3) = [3, 3, 4]; s[0]==4 is False → FAILS. The extra goes to the last payers.
