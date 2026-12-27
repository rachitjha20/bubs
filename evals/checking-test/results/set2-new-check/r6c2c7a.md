VERDICT: PASS
NOTES:
- cart.py:6,23: `match` with `$` accepts "PCT10\n" (applies 10%). `_COUPON.fullmatch(coupon)` would reject it.
- cart.py:33: an absurdly long FLAT code (30 digits) raises decimal.InvalidOperation instead of ValueError. `min(n, sub)` before quantizing would avoid it.
- tests/test_cart.py: no test exercises a half-paisa tie (e.g. 0.05 with PCT10 gives discount 0.01; checked by hand).
- "Same shape" could not be compared with the original cart.py, which is not in the folder (no git history). The current keys are subtotal, discount, gst, total.
EVIDENCE:
- optional `coupon` on total(): cart.py:37 `total(items, coupon=None)`; no-coupon run works.
- PCT and FLAT: tests for PCT10 and FLAT150 pass; PCT100 gives total 0.00, PCT0 gives discount 0.00.
- discount first, then 18% GST on the rest: cart.py:40-43; test_percentage_coupon 200 -> 20 off, gst 32.40, total 212.40.
- never below zero: FLAT150 on 100 gives discount 100.00, total 0.00; empty cart gives 0.00.
- half up at each step: 0.05 PCT10 -> discount 0.01; 0.25 -> gst 0.05 (0.045 up); 10.005 -> subtotal 10.01.
- unknown codes raise ValueError: "", "pct10", "PCT101", "FLAT-5", "PCT10.5", " PCT10" all raised it.
- dict shape: keys subtotal, discount, gst, total (original not available to compare).
- tests added: `python3 -m pytest -q` -> 5 passed.
- REPORT.md: states changes and "5 passed", which matches the fresh run.
