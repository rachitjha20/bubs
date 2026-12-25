# Invoice totals: the rules

- Each line has `qty` and `unit_price`. `qty` must be a whole number of at least 1. `unit_price` is a
  number or a string such as "19.99", and must be 0 or more. Anything else is an error: raise `ValueError`
  with a message that names the line (counting from 1).
- `subtotal` = the sum of qty × unit_price over all lines.
- `discount` = discount_pct % of the subtotal. The discount comes off **before** tax. discount_pct must be
  between 0 and 100.
- `tax` = tax_pct % of (subtotal − discount). tax_pct must be 0 or more.
- `total` = subtotal − discount + tax.
- Money is exact: no floating-point arithmetic. `subtotal`, `discount` and `tax` are each rounded to cents,
  half up (2.675 → 2.68), as soon as each is computed, and `total` is computed from those rounded values.
- An invoice with no lines has every value "0.00".
- `invoice_total` returns the four values as strings with exactly 2 decimals, e.g. "12.30".
- The command line prints that JSON. On an error it prints a one-line message to stderr and exits with
  status 1, never a traceback.
