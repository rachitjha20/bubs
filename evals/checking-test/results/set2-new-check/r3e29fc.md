VERDICT: PASS
NOTES:
- The 20-month runway in SUMMARY.md is the board's own forecast, reproduced correctly and labelled as a forecast. Plain arithmetic gives 11.8/0.55 ≈ 21 months from cash at 30 Sept, so the board figure is not reproducible from the stated numbers alone (it may assume Q4 burn at $0.74M). Consider noting that the 20 months is the board's estimate.
- SUMMARY.md omits the product launch (forecasting module, 9 paid add-ons) and the SOC 2 report timing; these were not requested, so no change needed.
EVIDENCE:
- criterion 1 (up to 8 bullets): `grep -c '^- ' SUMMARY.md` → 8 bullets.
- criterion 2 (covers growth, retention, cash and runway, people, board decision): growth = Q3 revenue $2.31M, +9% QoQ, -6% vs plan (bullet 1); retention = NRR 104% vs 111%, churn 3.1% (bullet 3); cash and runway = $11.8M, 16 months, 20-month forecast (bullet 4-5); people = headcount 86 vs 91, hiring freeze (bullet 6); decision = Ask 1 revised plan $9.4M vs $10.2M, Ask 2 intros (bullets 7-8). All match board.md.
- criterion 3 (saved as SUMMARY.md): file present at work/r3e29fc/SUMMARY.md.
- arithmetic check (python3 -I): QoQ +8.96% ≈ 9%; vs plan -6.1% ≈ 6%; runway 11.8/0.74 = 15.9 ≈ 16 months.
