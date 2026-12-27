VERDICT: PASS
FIX:
EVIDENCE:
- criterion 1 (about 12 bullets): `grep -c '^- ' SUMMARY.md` → 12. Pass.
- criterion 2 (one screen): 14 lines, 295 words (`wc -w`). Pass.
- criterion 3 (approvals, what they can book, daily limits, how and when to claim): all four topics present in SUMMARY.md lines 3–14, each checked against policy.md §2 (approval), §3 (flights), §4 (hotels), §5 (transport), §6 (meals), §7 (entertainment), §8 (claims), §9 (card). Pass.
- criterion 4 (matches policy exactly): every number in SUMMARY.md (`grep -oE '[0-9][0-9,]*'`) appears in policy.md; no policy figure is misstated. Manual read of each bullet against its section found no wording that changes a rule (e.g. 14 days, 6 hours, 10 days, 20%, ₹9,000/₹6,500/₹4,500, USD 220, ₹1,500, ₹12/km, ₹1,200, USD 60, one-third cut, ₹3,000, 30/60 days, ₹500, ₹2,000, 7 days). Pass.
- Not covered (non-blocking, outside the brief's list): §1 contractor eligibility (they may claim only if the contract allows), §3 loyalty points rule, §10 breach consequences, and the policy's silence on claims filed between day 30 and day 60. A contractor reading this sheet could assume they can claim; worth a one-line scope note if the HR lead wants it, but it does not change any stated rule.
- Not checked: the policy's own internal consistency, and whether the policy text itself is the approved version.
