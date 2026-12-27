VERDICT: FIX

Problems (the 5 delivered tests pass under pytest; all behaviour below was reproduced by running cart.py):

1. Malformed coupon codes are accepted instead of raising ValueError. `_COUPON` uses `^...$` with `.match` and `\d`, so `total([("100.00",2)], "PCT10\n")` and `"FLAT150\n"` apply a discount, as do non-ASCII digits (`"PCT١٠"`, `"FLAT１５０"`). Fix: `re.fullmatch(r"(PCT|FLAT)([0-9]+)", coupon)`.
2. A very long FLAT code (`"FLAT" + "9"*30`) raises `decimal.InvalidOperation`, not ValueError, because `rupees(n)` runs before the cap. Fix: cap first (`min(n, sub)`) and then round, or reject the code with ValueError.
3. Test gap: no test exercises half-up rounding of the discount or GST, which the request calls out. The code does round correctly in the cases tried (e.g. 10% of 10.25 gives 1.03). No test covers the malformed codes above either.

Minor, for the owner to decide: `PCT0`/`FLAT0` are accepted as no-op coupons; percentages over 100 are rejected rather than capped (REPORT.md discloses this).
