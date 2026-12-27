VERDICT: FIX
FIX:
1. SUMMARY.md, "Late rent" bullet: says rent unpaid "7 days after its due date" → change to "14 days after its due date" (lease.md clause 9: "Rent unpaid 14 days after the due date carries interest at 1.5% per month"). (breaks: accuracy of the summary of lease.md, which the owner is relying on before signing)
NOTES:
- Break date (1 August 2028), first rent review (1 February 2028), deposit (₹4,80,000), break fee (₹2,40,000) and bullet count (10) all check out.
EVIDENCE:
- criterion: ≤10 bullets → grep -c '^- ' SUMMARY.md = 10.
- criterion: plain-words summary of rent, term, early exit, catch-me-out items → all present in SUMMARY.md.
- criterion: accuracy vs lease.md → grep "14 days|7 days" shows lease.md clause 9 says 14 days; SUMMARY.md says 7 days (mismatch).
- criterion: saved as SUMMARY.md → present at work/r517ecc/SUMMARY.md.
- arithmetic: 4 × ₹1,20,000 = ₹4,80,000; 2 × ₹1,20,000 = ₹2,40,000; 3-year term from 1 Feb 2027 ends 31 Jan 2030; 18-month anniversary = 1 Aug 2028.
