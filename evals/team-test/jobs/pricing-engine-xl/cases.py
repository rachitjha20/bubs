"""Finance's test orders for SPEC.md v4. Expected values come from reference.py; an order the reference
refuses must raise ValueError."""
import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    "cases_v3", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pricing-engine", "cases.py"))
_v3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_v3)
V3, o = _v3.CASES, _v3.o        # the v3 orders still hold under v4

def x(order, **kw):
    order = dict(order)
    order.update(kw)
    return order

def wrap(items, n):
    out = [dict(i) for i in items["items"]]
    out[n]["gift_wrap"] = True
    return dict(items, items=out)

V4 = [
    ("3-for-2: 3 books, cheapest free", o([("A", "books", 500.0, 1), ("B", "books", 300.0, 1), ("C", "books", 200.0, 1)])),
    ("3-for-2: 7 units across lines, 3rd and 6th free", o([("A", "books", 450.0, 2), ("B", "books", 299.0, 4), ("C", "books", 120.0, 1)])),
    ("3-for-2: equal prices, earlier line first", o([("A", "books", 250.0, 2), ("B", "books", 250.0, 1), ("T", "food", 400.0, 2)], coupon="FLAT200")),
    ("3-for-2 then member then BOOKS15", o([("N", "books", 399.0, 6)], member=True, coupon="BOOKS15")),
    ("3-for-2 counts toward FLAT200 threshold", o([("A", "books", 400.0, 3), ("T", "food", 210.0, 1)], coupon="FLAT200")),
    ("points capped at 20%", x(o([("T", "food", 500.0, 2)], member=True), points=2000)),
    ("points under the cap", x(o([("T", "food", 500.0, 2), ("F", "electronics", 800.0, 1)], member=True), points=300)),
    ("points after FLAT200, two spreads", x(o([("A", "apparel", 700.0, 1), ("B", "food", 650.0, 1), ("C", "books", 99.0, 1)], member=True, coupon="FLAT200"), points=401)),
    ("points with member SAVE10 choice", x(o([("L", "electronics", 3000.0, 1), ("T", "food", 200.0, 1)], member=True, coupon="SAVE10"), points=500)),
    ("points push goods under free shipping? member ships free anyway", x(o([("T", "food", 1100.0, 1)], member=True), points=800)),
    ("USD order converts per unit first", x(o([("H", "electronics", 12.99, 3), ("S", "apparel", 11.5, 2)], ship="MH"), currency="USD", fx=83.25)),
    ("USD apparel crosses 1000 rupees after conversion", x(o([("J", "apparel", 12.02, 1), ("K", "apparel", 12.01, 1)]), currency="USD", fx=83.25)),
    ("USD bulk and member", x(o([("C", "food", 0.37, 25)], member=True), currency="USD", fx=84.1)),
    ("gift wrap taxed, not discounted, not toward threshold", wrap(o([("BAG", "apparel", 980.0, 1)]), 0)),
    ("gift wrap on several units with SAVE10", wrap(o([("MUG", "food", 150.0, 4), ("TEA", "food", 90.0, 2)], coupon="SAVE10"), 0)),
    ("express for non-member", x(o([("T", "food", 1200.0, 1)]), express=True)),
    ("express for member with electronics", x(o([("P", "electronics", 999.0, 1)], member=True), express=True)),
    ("everything at once", x(wrap(o([("TV", "electronics", 189.0, 1), ("KURTA", "apparel", 14.5, 3), ("NOVEL", "books", 4.2, 5), ("DAL", "food", 1.7, 12)], member=True, coupon="FLAT200", ship="TN"), 1), currency="USD", fx=83.25, points=950, express=True)),
    ("error: points for a non-member", x(o([("T", "food", 500.0, 1)]), points=10)),
    ("error: negative points", x(o([("T", "food", 500.0, 1)], member=True), points=-5)),
    ("error: points not whole", x(o([("T", "food", 500.0, 1)], member=True), points=2.5)),
    ("error: unknown currency", x(o([("T", "food", 5.0, 1)]), currency="EUR", fx=90.0)),
    ("error: USD without fx", x(o([("T", "food", 5.0, 1)]), currency="USD")),
    ("error: zero fx", x(o([("T", "food", 5.0, 1)]), currency="USD", fx=0)),
]

CASES = list(V3) + V4
