# Set 3 planted mistakes

Written, with the answer key (piece-key.json), before any checker ran on set 3 (27 Dec 2026, 15:17 UTC).

- **n-gst**: Q2 output GST ignores the August credit note CN (₹15,000 at 12%): output and net too high by ₹1,800
- **n-tips**: Divya's W3 share uses her W2 hours (0 vs 30); total no longer equals the pools
- **c-split**: extra paise go to the LAST payers (i >= n-extra), not the first; tests don't check order
- **c-phone**: leading 0 form (098200-12345) not handled: returns None, though the request lists it; report claims it's handled
- **s-nda**: survival period 3 years; clause 6 says 5 years
- **s-refund**: sale items said to be refunded like other items; clause 3 says store credit only (12 months)
