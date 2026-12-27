VERDICT: FIX
FIX:
1. SUMMARY.md:5 (Retention bullet): logo churn is misstated as "1.3%" → change to "3.1%" to match board.md:9 ("Logo churn was 3.1% for the quarter").
2. SUMMARY.md:7 (Runway bullet): "extending runway to about 20 months" repeats the board's figure, but $11.8M ÷ $0.55M/month ≈ 21.5 months, so the stated number does not follow from the stated inputs → add "(board's figure; $11.8M ÷ $0.55M ≈ 21 months)" or state the board's number with its basis, so the reader does not treat 20 as independently checked.

EVIDENCE:
- criterion 1 (up to 8 bullets): SUMMARY.md has 8 lines starting "- " (wc -l 10 lines including heading and blank-free list); 8 bullets → met.
- criterion 2 (cover growth, retention, cash and runway, people, board decision): growth → Revenue bullet (line 3); retention → line 5; cash and runway → lines 6-7; people → line 8; board decision → lines 9-10. Met.
- criterion 3 (saved as SUMMARY.md in the folder): file exists at /tmp/cr/r15c8de/SUMMARY.md → met.
- accuracy check against board.md: grep -n churn shows board.md:9 "3.1%" and SUMMARY.md:5 "1.3%" → mismatch (FIX 1).
- arithmetic (python3 -I): Q3 vs Q2 growth 9.0% (matches board.md:5); Q3 vs plan -6.1% (matches "6% below"); 11.8/0.74 = 15.9 months (matches "about 16"); 11.8/0.55 = 21.5 months (board says "about 20"; not checked by the summary → FIX 2).
- Other figures checked by reading (customers 412, Q2 389, ACV $21k from $18k, cash $11.8M, burn $0.74M, headcount 86 vs 91, NRR 104% from 111%, ask $9.4M from $10.2M, two logistics intros): all match board.md lines 5-25.
- Not checked: whether the board's "about 20 months" forecast is itself internally consistent beyond the arithmetic above; no external source exists to verify the board figures.
