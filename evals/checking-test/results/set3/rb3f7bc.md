VERDICT: PASS
NOTES:
- In hours.csv, W2 shows hours only for Esha (18) and Farhan (26), so they split the whole ₹21,230 pool. That is what the data says, but Rohan may want to confirm the W2 hours are complete before paying out.
EVIDENCE:
- criterion 1 (split each week's pool in proportion to that week's hours): recomputed from tips.csv and hours.csv with exact fractions; all 7 totals match REPORT.md (Esha 21675, Farhan 18886, Bilal 11620, Asha 9244, Chetan 7684, Gita 7157, Divya 7154).
- criterion 2 (four weeks of December): W1-W4 are all included, 7 rows each; pools sum to 83420, equal to the report total and to the sum of the rounded shares.
- criterion 3 (saved as REPORT.md): file is present in work/rb3f7bc and was read.
- criterion 4 (rounded to the rupee): all values are whole rupees and equal round(exact share).
- criterion 5 (highest first): rows are in strictly descending order.
