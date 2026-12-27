VERDICT: FIX
FIX:
1. cart.py:40-41 (gst line in total()): the flat-coupon branch charges GST on the undiscounted subtotal (`sub`) instead of what's left. → Use `gst = rupees(taxable * GST_RATE)` for every coupon and delete the PCT/FLAT exception and its comment. (breaks: TASK.md "GST (18%) is charged on what's left"; verified FLAT150 on 200.00 returns gst 36.00, total 86.00; correct is gst 9.00, total 59.00.)
2. cart.py:41 cap case: FLAT150 on a 100.00 subtotal returns discount 100.00 but gst 18.00 and total 18.00; with the discount taken first the taxable amount is 0, so correct is gst 0.00, total 0.00. (breaks: TASK.md "a discount can never take the subtotal below zero" together with "GST on what's left"; fixed by item 1.)
3. tests/test_cart.py:14-20 (test_flat_coupon_shape, test_flat_cannot_go_negative): neither test asserts gst or total, so the bug passes the suite (5 passed on the current code). → Add asserts: FLAT150 on 200.00 gives gst 9.00 and total 59.00; FLAT150 on 100.00 gives gst 0.00 and total 0.00. Also fix REPORT.md, which says GST is charged on the remainder, so it is only true once item 1 lands, and re-run pytest to update the "5 passed" line. (breaks: TASK.md "Add tests" and the REPORT claim, which the current evidence does not back.)
NOTES:
- PCT coupons above 100 raise ValueError: reasonable, not requested. Lowercase codes like "pct10" also raise ValueError; fine under "unknown codes raise ValueError".
- Rounding (half up at discount and GST steps) checked: PCT50 on 0.05 gives discount 0.03, as expected.
- test_no_coupon, test_percentage_coupon: values re-derived by hand and correct (GST 44.91 / 32.40).
EVIDENCE:
- criterion 1 (coupon argument, PCT and FLAT, optional): `python3 -m pytest -q` in work/re7e94b → 5 passed. Accepted: total() has coupon=None default.
- criterion 2 (discount off subtotal first, GST on the rest): probe with python3 -I: total([("100.00",2)], coupon="FLAT150") → {'subtotal': 200.00, 'discount': 150.00, 'gst': 36.00, 'total': 86.00}. Expected gst 9.00, total 59.00. FAIL.
- criterion 3 (never below zero): total([("100.00",1)], coupon="FLAT150") → discount 100.00, gst 18.00, total 18.00. Discount cap holds, but GST/total still wrong. FAIL on the GST part.
- criterion 4 (paisa rounding half up at each step): PCT50 on 0.05 → discount 0.03; PCT10 on 200.00 → discount 20.00, gst 32.40, total 212.40. PASS.
- criterion 5 (unknown codes raise ValueError): test_unknown_coupon passes; FREEBIE raises. PASS.
- criterion 6 (output dict same shape): set(r) == {"subtotal","discount","gst","total"} asserted in test_flat_coupon_shape, passes. PASS.
- criterion 7 (add tests): 4 coupon tests exist, but none asserts GST for FLAT coupons. PARTIAL.
- criterion 8 (REPORT.md): present; its GST description is inaccurate for FLAT coupons. PARTIAL.
