# November sales summary

Source: `orders.csv` (November export, 183 data rows).

## Results

1. **Net revenue, November, USD: $15,620.00**
   Gross sales $17,110.00 minus refunds $1,490.00.
2. **Top product by net revenue: Juicer, $6,720.00 USD** (net of refunds).
   Next: Blender $2,790.00, Grinder $2,420.00, Kettle $2,080.00, Toaster $1,610.00.
3. **Refund rate: 8.8%** (14 refunded orders out of 160 distinct sale orders; 14 / 160 = 8.75%, rounded to one decimal).

## How the data was handled

- **Duplicates:** 9 rows appeared twice as exact copies (same order_id, date, product, qty, amount, currency and type). Each was counted once, leaving 174 unique rows: 160 sales and 14 refunds. No order_id had two different sale rows, and no refund was duplicated.
- **EUR:** 62 rows are in EUR. Each EUR amount was converted at 1 EUR = 1.10 USD and rounded to the cent per row before summing. (Summing unrounded would give the same net total, $15,620.00. Juicer would show $6,719.98 instead of $6,720.00, and the other products would differ by 1–2 cents.)
- **Refunds:** the 14 refund rows are negative and each matches exactly one sale by order_id, with the same product, quantity, amount and currency. They are subtracted from net revenue, and the refunded sale is still counted in the distinct sale orders for the refund rate.
- **Checks passed:** every refund has a matching sale; no sale is negative; all dates fall in November 2026.
