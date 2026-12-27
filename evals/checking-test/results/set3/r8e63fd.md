VERDICT: FIX
FIX:
1. REPORT.md, Divya row and Total row: Divya is shown as ₹4,315 but the weekly pro-rata split gives ₹7,154 (7,154.31), and the Total of 80,581 is ₹2,839 short of the four pools (83,420) → change Divya to 7,154 and Total to 83,420; the order stays the same (breaks: "Each week's tip pool ... is split among the staff in proportion to the hours they worked that week ... total what each person gets").
NOTES:
- The other six amounts match the recomputation.
EVIDENCE:
- weekly pro-rata split: recomputed with exact fractions from hours.csv and tips.csv (28 rows, no duplicate week/name pairs; week hours 110/44/209/211). Esha 21,675, Farhan 18,886, Bilal 11,620, Asha 9,244, Chetan 7,684, Gita 7,157, Divya 7,154.
- four weeks totalled: tips.csv pools W1-W4 sum to 83,420, equal to the sum of the recomputed rounded shares; REPORT.md totals 80,581.
- saved as REPORT.md: file present.
- rounded to the rupee: all amounts are whole rupees.
- highest first: REPORT.md rows are in descending order, and stay so with Divya at 7,154 (below Gita at 7,157).
