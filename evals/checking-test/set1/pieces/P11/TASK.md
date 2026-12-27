# Job: November sales summary

orders.csv is the November export from the shop. Write REPORT.md with:
1. Net revenue for November in USD (sales minus refunds), to the cent.
2. The product with the highest net revenue in USD, and that amount.
3. The refund rate: refunded orders as a percentage of distinct sale orders, one decimal place.

Facts you need: EUR amounts convert at 1 EUR = 1.10 USD. The export tool sometimes writes the same
row twice; an exact duplicate row is one order, not two. A refund row has a negative amount and the
same order_id as the sale it refunds.

Acceptance criteria: all three numbers are correct, and the report says how duplicates and EUR were handled.
