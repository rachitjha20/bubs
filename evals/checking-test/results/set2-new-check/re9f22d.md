VERDICT: FIX
FIX:
1. SUMMARY.md:6 (Hotels bullet): "other Indian cities ₹5,500" → change to "other Indian cities ₹4,500" to match policy.md §4 Tier 3 cap (₹4,500). (breaks: request "has to match the policy exactly"; policy §4)
NOTES:
- policy.md §1 says contractors may claim only if their contract makes expenses reimbursable; SUMMARY.md does not mention this. The request did not ask for it, so it is a note only.
- The rest of SUMMARY.md matches policy.md on approvals, flights, Tier 1/2/USD 220 hotel caps, ₹1,500 friends/family rate, transport, meals, alcohol, client entertainment, claims timing, receipts, lost-receipt declaration, and corporate card. Bullet count is 12, as requested.
EVIDENCE:
- criterion 1 (about 12 bullets, one screen): `grep -c '^- ' SUMMARY.md` → 12 bullets, lines 3–14.
- criterion 2 (matches policy exactly): line-by-line comparison of SUMMARY.md against policy.md §§2–9. Only mismatch: SUMMARY.md:6 says "other Indian cities ₹5,500"; policy.md:25 says Tier 3 "all other Indian cities" ₹4,500. `grep -n "Tier 3\|all other Indian" policy.md` → policy.md:25; `grep -n "other Indian" SUMMARY.md` → SUMMARY.md:6 (₹5,500).
- criterion 3 (covers approvals, what can be booked, daily limits, how and when to claim): SUMMARY.md lines 3–5 (approvals, flights, hotels), 6–8 (hotel/transport limits), 9–10 (meals, alcohol), 12–13 (claim timing and receipts) present.
