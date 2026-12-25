from decimal import Decimal, ROUND_HALF_UP
C = Decimal("0.01")
def r(x): return x.quantize(C, rounding=ROUND_HALF_UP)
def ref(lines, d=0, t=0):
    sub = Decimal(0)
    for l in lines:
        sub += Decimal(int(l["qty"])) * Decimal(str(l["unit_price"]))
    sub = r(sub); disc = r(sub * Decimal(str(d)) / 100); tax = r((sub - disc) * Decimal(str(t)) / 100)
    return {"subtotal": f"{sub:.2f}", "discount": f"{disc:.2f}", "tax": f"{tax:.2f}", "total": f"{sub - disc + tax:.2f}"}
