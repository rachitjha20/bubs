# Checkout pricing rules (v3, signed off by finance)

Write `price_order(order)` in Python 3 (standard library only). It takes one order and returns its price.

## Input
```python
order = {
    "items": [{"sku": "TEA-01", "category": "food", "unit_price": 240.0, "qty": 3}, ...],
    "member": False,           # loyalty member?
    "coupon": None,            # None or a coupon code (string)
    "date": "2026-12-27",      # order date, YYYY-MM-DD
    "home_state": "KA",        # state the shop is registered in
    "ship_state": "KA",        # state the order ships to
}
```

## Rules, applied in this order
1. **Validation.** Raise `ValueError` if: `items` is missing or empty; any `qty` is not an integer of 1 or more;
   any `unit_price` is not a number above 0; any `category` is not one of `food`, `apparel`, `electronics`,
   `books`; or `coupon` is a string that isn't one of the codes in rule 5.
2. **Money.** Work in exact decimal rupees. Whenever a rule changes a line's value, round that line's value
   half-up to the paisa (0.01) straight away.
3. **Bulk discount.** A line with `qty` of 10 or more gets 10% off its value. Books lines never get it.
4. **Member discount.** For a member, every line that is not electronics gets 5% off its value after rule 3.
5. **Coupons** (an order has at most one):
   - `BOOKS15`: 15% off each books line, after rule 4. Valid on any date.
   - `FLAT200`: INR 200 off the order, but only if the lines after rule 4 add up to INR 1,000 or more.
     Otherwise it does nothing (no error).
   - `SAVE10`: 10% off the lines after rule 4 added up, at most INR 500 off. Valid for orders dated up to
     and including 2026-12-31; on later dates it does nothing (no error). It can't be combined with the
     member discount: for a member, price the goods both ways (member discount and no coupon, or SAVE10 and
     no member discount) and keep whichever leaves the goods cheaper after discounts. If they're equal, keep
     the member discount.
6. **Spreading an order discount.** `FLAT200` and `SAVE10` are order discounts. Split one across the lines in
   proportion to each line's value just before it, round each share half-up to the paisa, and let the last
   line of the order take whatever rounding difference is left, so the shares add up exactly to the discount.
7. **Tax (GST)** on each line's final value, rounded half-up to the paisa per line:
   food 5%; apparel 5% when the item's `unit_price` is INR 1,000 or less, else 12%; electronics 18%; books 0%.
8. **Shipping.** Members ship free. Anyone else ships free when the goods after all discounts come to INR 999 or
   more, and otherwise pays INR 49. On top of that, an order with any electronics line pays a INR 99 handling
   fee, members included. Shipping plus handling is taxed at 18%, rounded half-up to the paisa.
9. **Tax split.** If `ship_state` equals `home_state`, the tax is split into CGST and SGST: CGST is half the
   total tax rounded half-up to the paisa, and SGST is the rest. Otherwise it is all IGST.

## Output
Return a dict of floats rounded to 2 decimals:
```python
{"goods": ...,      # the lines' values before any discount, added up
 "discount": ...,   # goods minus the lines' final values
 "shipping": ...,   # shipping plus handling, before tax
 "tax": ...,        # all line taxes plus the tax on shipping
 "total": ...,      # goods - discount + shipping + tax
 "cgst": ..., "sgst": ..., "igst": ...}
```
