# Job: fix split_bill

Bug report from finance: "When we split a 1000-cent bill three ways the parts add up to 999. The
parts must always add up to the total."

Fix `split_bill` in src/billing.py. Requirements (these are the acceptance criteria):
1. The parts always add up exactly to `total_cents`.
2. Each part is the proportional share rounded down, and the leftover cents go one each to the
   people with the largest remainders. When remainders tie, the earlier person in the list gets
   the cent first.
3. `total_cents` must be a non-negative int; weights must be non-negative and not all zero.
   Otherwise raise ValueError.
4. Use integer arithmetic only (no floats), so large totals stay exact.
5. The existing tests in tests/ keep passing.
