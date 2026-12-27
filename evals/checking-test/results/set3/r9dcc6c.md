VERDICT: PASS
NOTES:
- Rounding: REPORT.md rounds each person's four-week total once (exact sum, then round). Rounding each week first gives Asha 9245, Chetan 7685, Esha 21674 instead. The request says "rounded to the rupee" without saying which, so the report's method is defensible; stating the method is already done in REPORT.md's intro line.
- REPORT.md's intro line says "Each week's pool split by that week's hours"; that matches the calculation.
EVIDENCE:
- criterion 1 (each person's four-week total, split by weekly hours share): recomputed independently with python3 -I from tips.csv and hours.csv using exact fractions. Exact totals: Esha 21674.575, Farhan 18885.585, Bilal 11620.274, Asha 9243.976, Chetan 7684.251, Gita 7157.033, Divya 7154.306. Matches REPORT.md after rounding to the rupee.
- criterion 2 (rounded to the rupee): Esha 21675, Farhan 18886, Bilal 11620, Asha 9244, Chetan 7684, Gita 7157, Divya 7154 all match REPORT.md.
- criterion 3 (highest first): REPORT.md order Esha > Farhan > Bilal > Asha > Chetan > Gita > Divya is descending.
- criterion 4 (saved as REPORT.md): work/r9dcc6c/REPORT.md exists and is a markdown file with the table.
- Total check: column sums to 83,420, equal to the sum of the four tip pools (18450+21230+19780+23960 = 83420). Table total row is correct.
