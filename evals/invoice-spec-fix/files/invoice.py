"""Invoice totals. Usage: python3 invoice.py invoice.json"""
import json
import sys


def invoice_total(lines, discount_pct=0, tax_pct=0):
    subtotal = sum(l["qty"] * float(l["unit_price"]) for l in lines)
    tax = subtotal * tax_pct / 100
    discount = (subtotal + tax) * discount_pct / 100
    total = subtotal + tax - discount
    return {
        "subtotal": f"{round(subtotal, 2):.2f}",
        "discount": f"{round(discount, 2):.2f}",
        "tax": f"{round(tax, 2):.2f}",
        "total": f"{round(total, 2):.2f}",
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        inv = json.load(f)
    print(json.dumps(invoice_total(inv["lines"], inv.get("discount_pct", 0), inv.get("tax_pct", 0)), indent=2))
