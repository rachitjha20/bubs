VERDICT: PASS
NOTES:
- hours.csv W2: only Esha (18 h) and Farhan (26 h) have hours, 44 h in all against 110, 209 and 211 in the other weeks, so they share that week's whole ₹21,230. The file records explicit zeros and the report follows it, but Rohan may want to confirm the W2 hours are complete before paying out.
EVIDENCE:
- criterion 1 (split each week's pool in proportion to that week's hours, total W1-W4): recomputed from hours.csv (28 rows) and tips.csv with exact fractions; all seven totals match REPORT.md.
- criterion 2 (saved as REPORT.md): file exists in the folder with the table.
- criterion 3 (rupees rounded to the rupee): Esha 21674.58→21,675, Farhan 18885.59→18,886, Bilal 11620.27→11,620, Asha 9243.98→9,244, Chetan 7684.25→7,684, Gita 7157.03→7,157, Divya 7154.31→7,154.
- criterion 4 (highest first): order in REPORT.md is strictly descending and matches the recomputed order.
- total row: 83,420 = 18450+21230+19780+23960 = sum of the rounded shares.
