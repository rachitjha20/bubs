I'm closing the books for October to December 2026 and our bank account doesn't reconcile. Attached are
our ledger for the account (books_ledger.csv: payments are negative, receipts positive) and the bank
statement for the same account (bank_statement.csv). Reconcile them line by line and find every problem.

How to match: a bank line matches a ledger entry for the same party and the same amount, dated the same
day or up to 3 days later. The bank doesn't always quote our reference. Some payments go out in two parts
(PART 1 and PART 2) that add up to the ledger amount: those are fine. Different payments can have the
same amount, so don't call two lines duplicates just because the amounts match.

Report every:
- **missing_from_bank:** a ledger entry with no bank line (give its ledger ref)
- **missing_from_books:** a bank line with no ledger entry, such as bank charges (give its bank_id)
- **duplicate:** a bank line that charges the same payment a second time (give the second line's bank_id)
- **amount_mismatch:** a payment the bank processed for a different amount than our ledger (give the ledger
  ref and the difference, bank minus ledger)

End your answer with one JSON block in this exact shape:

```json
{"issues": [{"type": "missing_from_bank", "id": "PAY-0000"}, {"type": "amount_mismatch", "id": "PAY-0000", "difference": 0.00}], "mismatch_total": 0.00}
```
