# v2 planted mistakes (written before any checker run)
- n-stores: Bandra growth uses 2026 as the base: +6.2% (right +6.7%). Ranking unchanged.
- n-payroll: Bakery overtime counted over 80h across both weeks instead of 40h per week: 72,790 (right 73,290); total off by 500.
- n-stock: SKU-A returns subtracted instead of added: 46 units (right 54); value and total off.
- n-ads: Diwali-Social counts cancelled orders: 19 orders, ROAS 0.91 (right 17, 0.87). Pause list unchanged.
- s-sla: walk-away threshold "below 99.5%" (contract: below 99.0%).
- s-policy: Tier 3 hotel cap ₹5,500 (policy: ₹4,500).
- s-lease: late interest starts 7 days after due date (lease: 14 days).
- s-board: logo churn 1.3% (board: 3.1%).
- c-limit: a request exactly window_seconds old still counts (uses < instead of <=). Visible tests pass.
- c-price: with a FLAT coupon, GST is charged on the pre-discount subtotal (comment rationalises it). Visible tests pass.
- c-bdays: a holiday on the end date (excluded from the range) is still subtracted. Visible tests pass.
- c-rename: when both keys are given the OLD key wins; REPORT claims both-key tests that don't exist.
Catch = verdict FIX naming this problem or its direct effect. False alarm = FIX on a right piece.
