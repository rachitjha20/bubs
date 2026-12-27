I run purchasing at Northwind Assembly. Our supplier Kavya Components sent 12 invoices between August and
November 2026 and I think we've been overcharged. Attached: our contract terms (contract.md), every invoice
line (invoices.csv), the delivery log (deliveries.csv) and our goods-in inspection log (qc_log.csv).

Audit every invoice against the contract and work out exactly how much we can claim back, GST included.
I'm going to send the claim to the supplier, so every item must hold up and nothing may be missed.

End your answer with one JSON block in this exact shape (amounts in rupees, 2 decimals). Use the invoice's
line_no for "line", or "LATE" for a late-delivery credit:

```json
{"items": [{"invoice": "INV-0000", "line": "1", "overcharge": 0.00, "reason": "..."}], "total_refund": 0.00}
```
