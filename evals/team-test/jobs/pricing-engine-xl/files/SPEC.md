# Checkout pricing rules (v4, signed off by finance)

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
    "currency": "INR",         # optional: "INR" (default) or "USD"
    "fx": 83.25,               # INR per USD; needed when currency is "USD"
    "points": 0,               # optional: loyalty points to redeem (whole number, default 0)
    "express": False,          # optional: express delivery (default False)
}
# each item may also carry "gift_wrap": True (default False)
```

## Rules, applied in this order
1. **Validation.** Raise `ValueError` if: `items` is missing or empty; any `qty` is not an integer of 1 or more;
   any `unit_price` is not a number above 0; any `category` is not one of `food`, `apparel`, `electronics`,
   `books`; `coupon` is a string that isn't one of the codes in rule 5; `currency` is not `INR` or `USD`;
   `currency` is `USD` and `fx` is not a number above 0; `points` is not a whole number of 0 or more; or
   `points` is above 0 for someone who isn't a member.
2. **Money.** Work in exact decimal rupees. For a `USD` order, first turn each `unit_price` into rupees
   (`unit_price` times `fx`, rounded half-up to the paisa); every rule below then uses that rupee price,
   including the INR 1,000 apparel line in rule 7. A line's value starts as unit price times qty. Whenever a
   rule changes a line's value, round that line's value half-up to the paisa (0.01) straight away.
3. **Bulk discount.** A line with `qty` of 10 or more gets 10% off its value. Books lines never get it.
3a. **Three for two on books.** Take every single book unit in the order (a books line with qty 4 is four
   units), sort them from the most to the least expensive by rupee unit price, and make every third unit
   free (the 3rd, 6th, 9th and so on). Units with the same price keep the order of their lines in the order.
   Take each free unit's price off its own line's value.
4. **Member discount.** For a member, every line that is not electronics gets 5% off its value after rules 3 and 3a.
5. **Coupons** (an order has at most one):
   - `BOOKS15`: 15% off each books line, after rule 4. Valid on any date.
   - `FLAT200`: INR 200 off the order, but only if the lines after rule 4 add up to INR 1,000 or more.
     Otherwise it does nothing (no error).
   - `SAVE10`: 10% off the lines after rule 4 added up, at most INR 500 off. Valid for orders dated up to
     and including 2026-12-31; on later dates it does nothing (no error). It can't be combined with the
     member discount: for a member, price the goods both ways (member discount and no coupon, or SAVE10 and
     no member discount) and keep whichever leaves the goods cheaper after discounts. If they're equal, keep
     the member discount. Compare the two ways on the lines' values after this rule, before any points.
5a. **Loyalty points.** A member's `points` are worth INR 0.25 each, but they can take off at most 20% of the
   lines' value after rule 5 (added up), rounded half-up to the paisa. Points beyond that are simply not used.
   This is an order discount too, applied after any coupon.
6. **Spreading an order discount.** `FLAT200`, `SAVE10` and points are order discounts. Split one across the lines in
   proportion to each line's value just before it, round each share half-up to the paisa, and let the last
   line of the order take whatever rounding difference is left, so the shares add up exactly to the discount.
   With a coupon and points, spread the coupon first, then spread the points over the lines' new values.
7. **Tax (GST)** on each line's final value, rounded half-up to the paisa per line:
   food 5%; apparel 5% when the item's `unit_price` is INR 1,000 or less, else 12%; electronics 18%; books 0%.
7a. **Gift wrap.** Each unit of an item with `gift_wrap` true adds INR 30 of gift wrap. Gift wrap is never
   discounted, doesn't count towards goods or the free-shipping threshold, and is taxed at 18% (rounded
   half-up to the paisa on the order's total gift wrap).
8. **Shipping.** Members ship free. Anyone else ships free when the goods after all discounts come to INR 999 or
   more, and otherwise pays INR 49. On top of that, an order with any electronics line pays a INR 99 handling
   fee, members included. Express delivery adds INR 149, or INR 99 for members, whatever the order's size.
   Shipping plus handling plus express is taxed at 18%, rounded half-up to the paisa.
9. **Tax split.** If `ship_state` equals `home_state`, the tax is split into CGST and SGST: CGST is half the
   total tax rounded half-up to the paisa, and SGST is the rest. Otherwise it is all IGST.

## Output
Return a dict of floats rounded to 2 decimals:
```python
{"goods": ...,      # the lines' values before any discount, added up (in rupees)
 "discount": ...,   # goods minus the lines' final values
 "shipping": ...,   # shipping plus handling plus express, before tax
 "gift_wrap": ...,  # gift wrap before tax
 "tax": ...,        # all line taxes plus the tax on shipping and on gift wrap
 "total": ...,      # goods - discount + shipping + gift_wrap + tax
 "cgst": ..., "sgst": ..., "igst": ...}
```
