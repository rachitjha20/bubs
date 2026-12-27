# November MRR and churn

Source: `subscriptions.csv` (120 customers, monthly and annual plans).
Rules: a customer is active on date D if start_date <= D and (no cancel_date or cancel_date > D).
Annual plans count as price / 12 (all annual prices divide evenly, so no rounding was needed).

1. **MRR on 2026-11-30: $8,522.00** (81 active customers)
2. **MRR on 2026-10-31: $7,566.00** (69 active customers)
3. **November customer churn: 29.6%** (24 customers active on 2026-10-31 were not active on 2026-11-30, out of 81 customers)

Churned customers: C010, C011, C013, C022, C023, C026, C028, C030, C036, C040, C041, C042, C054, C055, C056, C057, C060, C061, C065, C071, C078, C091, C103, C119.
