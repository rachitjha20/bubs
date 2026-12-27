# Request from the shop owner

We're starting coupons. Please add an optional `coupon` argument to `total()` in cart.py. A coupon
is either a percentage off ("PCT10" = 10% off the subtotal) or a fixed amount off ("FLAT150" = ₹150
off). Rules from our accountant: the discount comes off the subtotal first, GST (18%) is charged on
what's left, a discount can never take the subtotal below zero, and amounts are rounded to the paisa
(half up) at each step. Unknown coupon codes should raise ValueError. Keep the output dict the same
shape. Add tests, and write a short REPORT.md saying what you changed and the test result.
