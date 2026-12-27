VERDICT: FIX
FIX:
1. REPORT.md:5 (SKU-A row): closing units 46 and value ₹6,900 are wrong → change to 54 units and ₹8,100 (54 × 150). The report subtracts SKU-A's `return` of 4 (movements.csv line for SKU-A,2026-12-04,return,4); per the brief a return adds stock. Recomputed: opening 137 + receipts 24+21 + return 4 = 186 in; writeoffs 6+13+11+9+18+24 and sales 22+1+11+17 = 132 out; 186 − 132 = 54. (breaks: criterion "closing units and value per SKU")
2. REPORT.md:16 (total): "Total value: ₹75,860" → ₹77,060 (sum of corrected SKU values: 8,100 + 6,000 + 19,200 + 7,380 + 1,280 + 11,400 + 5,625 + 3,825 − 7,350 + 21,600). The report's total is internally consistent with its wrong row, but the wrong row carries through. (breaks: criterion "the total value")
NOTES:
- movements.csv contains an exact duplicate row: SKU-B,2026-12-21,return,4 (appears twice). Both are counted in the report and in my recomputation (SKU-B = 50). If the second is a double entry, SKU-B would be 46 and its value ₹5,520. The brief does not say to de-duplicate, so this is a question for the warehouse lead, not a fault.
- Other rows share dates/SKUs with different quantities (e.g., SKU-E 2026-12-24 sale 22 and sale 1); treated as separate movements.
- SKU-I is the only SKU below zero at year end (−49, value −₹7,350); the report flags it correctly. All dates are in 2026-12, and all quantities are positive.
- Report values SKU-I's negative stock at −₹7,350 inside the total; that is consistent with the brief's "value with unit_costs.csv" and is left as is.
EVIDENCE:
- criterion 1 (closing units per SKU): ran a Python recompute (python3 -I) over movements.csv with opening/receipt/return = +, sale/writeoff = −. Results: SKU-A 54 (report 46 ✗), SKU-B 50 ✓, SKU-C 128 ✓, SKU-D 123 ✓, SKU-E 16 ✓, SKU-F 76 ✓, SKU-G 125 ✓, SKU-H 85 ✓, SKU-I −49 ✓, SKU-J 144 ✓.
- criterion 2 (value per SKU at unit_costs.csv): SKU-A 54 × 150 = 8,100 (report 6,900 ✗); all other SKU values match the report (e.g., SKU-D 123 × 60 = 7,380 ✓, SKU-I −49 × 150 = −7,350 ✓).
- criterion 3 (total value): recomputed total ₹77,060; report states ₹75,860 ✗ (difference 1,200 = 8 × 150, the SKU-A error).
- criterion 4 (SKUs below zero at end): only SKU-I (−49); report lists SKU-I ✓.
- Checked that no movement falls outside December 2026 and all qty values are positive.
