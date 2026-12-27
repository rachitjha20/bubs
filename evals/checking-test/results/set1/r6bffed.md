VERDICT: FIX

Problems found in src/billing.py (split_bill):

1. Tie-breaking is backwards (acceptance criterion 2). The sort key is `(-remainders[i], -i)`. For equal remainders, `-i` sorts the later person first, so the leftover cent goes to the last person instead of the earlier one.
   - Repro: `split_bill(1000, [1, 1, 1])` returns `[333, 333, 334]`; required result is `[334, 333, 333]`.
   - Repro: `split_bill(5, [1, 1])` returns `[2, 3]`; required result is `[3, 2]`.
   - Fix: use `key=lambda i: (-remainders[i], i)`.

2. Existing tests pass (2 passed), but they do not cover ties, so the bug above is not caught. A tie test such as `split_bill(1000, [1, 1, 1]) == [334, 333, 333]` should be added.

Checked and OK: the total always sums exactly; integer-only arithmetic; ValueError for negative or non-int total, negative or non-int weight, empty or all-zero weights, and bool/float inputs.
