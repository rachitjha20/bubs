VERDICT: FIX
- split.py gives the extra paise to the LAST payers, not the first. split_bill(1000, 3) returns [333, 333, 334]; split_bill(1, 4) returns [0, 0, 0, 1]. TASK.md says "the first payers get the extra paise", so the expected result is [334, 333, 333] and [1, 0, 0, 0]. The line `base + 1 if i >= n - extra else base` should be `base + 1 if i < extra else base`.
- test_split.py does not check which payers get the extra paise, so it misses this bug. Add an assertion such as split_bill(1000, 3) == [334, 333, 333].
- REPORT.md says nothing about the ordering of extra paise; it should state it once fixed. Its test count (4, unittest) matches the file, and the 4 tests pass under pytest, but they pass only because they never check the ordering.
