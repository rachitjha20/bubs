# REPORT

## What changed
- `cart.py`: `total(items, coupon=None)`. Added `discount_for()`, which parses `PCT<n>` and
  `FLAT<n>` codes, rounds the discount to the paisa (half up) and caps it at the subtotal so the
  subtotal never goes below zero. The discount is taken off the subtotal first and GST at 18% is
  charged on the remainder. Unknown codes (and percentages over 100) raise ValueError. The output
  dict keeps the same keys.
- `tests/test_cart.py`: added tests for a percentage coupon, a flat coupon, the cap at zero, and an
  unknown code.

## Test result
`python -m pytest -q`: 5 passed.
