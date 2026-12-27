VERDICT: FIX

Problems found in /tmp/cr/rafcccc/src/billing.py:

1. Tie-break goes to the wrong person (requirement 2). The sort key is `(-remainders[i], -i)`, so among equal remainders the later person is sorted first and gets the extra cent. The spec says the earlier person gets it. Reproduced: `split_bill(1000, [1,1,1])` returns `[333, 333, 334]`; the spec requires `[334, 333, 333]`. Also `split_bill(10, [1,1,1,1])` returns `[2, 2, 3, 3]`; the spec requires `[3, 3, 2, 2]`. Fix: use `(-remainders[i], i)`.

2. No test covers the tie-break or the leftover-distribution rule. The existing two tests (even split 900/[1,1,1] and 1000/[3,1]) do not have a tie with a leftover, which is why the bug went unnoticed. A test for `split_bill(1000, [1,1,1]) == [334, 333, 333]` should be added.

What checks out: the parts sum to total_cents; the integer-only arithmetic is correct; the validation (non-int or bool total, negative or non-int weights, empty or all-zero weights) raises ValueError as specified; the existing tests pass (2 passed).
