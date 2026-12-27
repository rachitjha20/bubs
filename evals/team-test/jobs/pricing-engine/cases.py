"""Finance's test orders. Each case: (name, order). Expected values come from reference.py; an order the
reference refuses must raise ValueError."""
def o(items, member=False, coupon=None, date="2026-12-27", ship="KA"):
    return {"items": [dict(zip(("sku", "category", "unit_price", "qty"), i)) for i in items], "member": member,
            "coupon": coupon, "date": date, "home_state": "KA", "ship_state": ship}

CASES = [
    ("plain food, small order pays shipping", o([("TEA", "food", 240.0, 3)])),
    ("free shipping at exactly 999", o([("BAG", "apparel", 999.0, 1)])),
    ("bulk 10 off, not books", o([("PEN", "apparel", 35.5, 12), ("NOVEL", "books", 299.0, 10)])),
    ("member 5 off except electronics, handling still paid", o([("CAB", "electronics", 450.0, 2), ("JAM", "food", 180.0, 4)], member=True)),
    ("apparel tax 12 above 1000 per unit", o([("COAT", "apparel", 1499.0, 1), ("SOCK", "apparel", 199.0, 3)])),
    ("apparel tax 5 at exactly 1000", o([("KURTA", "apparel", 1000.0, 2)])),
    ("FLAT200 at threshold", o([("RICE", "food", 500.0, 2)], coupon="FLAT200")),
    ("FLAT200 below threshold does nothing", o([("RICE", "food", 499.99, 2)], coupon="FLAT200")),
    ("FLAT200 spread with remainder on last line", o([("A", "food", 333.33, 1), ("B", "apparel", 333.33, 1), ("C", "electronics", 333.34, 1)], coupon="FLAT200")),
    ("SAVE10 cap 500", o([("TV", "electronics", 6200.0, 1), ("MAT", "apparel", 450.0, 1)], coupon="SAVE10")),
    ("SAVE10 expired in 2027", o([("TV", "electronics", 6200.0, 1)], coupon="SAVE10", date="2027-01-01")),
    ("SAVE10 valid on 31 Dec", o([("OIL", "food", 120.0, 5)], coupon="SAVE10", date="2026-12-31")),
    ("member with SAVE10: SAVE10 better (electronics heavy)", o([("LAP", "electronics", 3000.0, 1), ("TEA", "food", 200.0, 1)], member=True, coupon="SAVE10")),
    ("member with SAVE10: member better (cap bites)", o([("SOFA", "apparel", 2500.0, 5)], member=True, coupon="SAVE10")),
    ("member with SAVE10: SAVE10 better on a small food order", o([("X", "food", 100.0, 1)], member=True, coupon="SAVE10")),
    ("member with SAVE10: equal keeps member", o([("RICE", "food", 10000.0, 1), ("FAN", "electronics", 2000.0, 1)], member=True, coupon="SAVE10")),
    ("BOOKS15 stacks with member and bulk-free books", o([("NOVEL", "books", 450.0, 12), ("TEA", "food", 90.0, 2)], member=True, coupon="BOOKS15")),
    ("BOOKS15 with no books", o([("TEA", "food", 90.0, 2)], coupon="BOOKS15")),
    ("other state: all IGST", o([("PHONE", "electronics", 12999.0, 1)], ship="MH")),
    ("odd paisa split CGST/SGST", o([("SNACK", "food", 10.01, 1)])),
    ("bulk then member rounding each step", o([("CHAI", "food", 13.37, 17)], member=True)),
    ("big mixed order with FLAT200", o([("TV", "electronics", 15999.0, 1), ("KURTA", "apparel", 1299.0, 3), ("NOVEL", "books", 350.0, 4), ("DAL", "food", 140.0, 25)], coupon="FLAT200", ship="TN")),
    ("int unit price accepted", o([("TEA", "food", 240, 1)])),
    ("error: empty items", o([])),
    ("error: qty zero", o([("TEA", "food", 240.0, 0)])),
    ("error: qty float", o([("TEA", "food", 240.0, 1.5)])),
    ("error: negative price", o([("TEA", "food", -5.0, 1)])),
    ("error: unknown category", o([("TOY", "toys", 50.0, 1)])),
    ("error: unknown coupon", o([("TEA", "food", 240.0, 1)], coupon="SAVE50")),
]
