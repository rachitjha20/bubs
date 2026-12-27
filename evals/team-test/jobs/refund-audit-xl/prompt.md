I run purchasing at Northwind Assembly. Our supplier Kavya Components sent 40 invoices between July and
December 2026 and I think we've been overcharged. Attached: our contract terms (contract.md), every invoice
line (invoices.csv), the delivery log (deliveries.csv), our goods-in inspection log (qc_log.csv) and
the credit notes they have already issued (credit_notes.csv).

Audit every invoice against the contract and work out exactly how much we can still claim back, GST included, after the credit notes.
I'm going to send the claim to the supplier, so every item must hold up and nothing may be missed.

List only what we can still claim (leave out anything a credit note already covers in full).

End your answer with one JSON block in this exact shape (amounts in rupees, 2 decimals). Use the invoice's
line_no for "line", or "LATE" for a late-delivery credit:

```json
{"items": [{"invoice": "INV-0000", "line": "1", "overcharge": 0.00, "reason": "..."}], "total_refund": 0.00}
```
