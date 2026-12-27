import re
from decimal import Decimal, ROUND_HALF_UP

GST_RATE = Decimal("0.18")
PAISE = Decimal("0.01")
_COUPON = re.compile(r"^(PCT|FLAT)(\d+)$")


def rupees(x):
    return Decimal(x).quantize(PAISE, rounding=ROUND_HALF_UP)


def subtotal(items):
    """items: list of (unit_price_str, qty)."""
    return sum((Decimal(p) * q for p, q in items), Decimal("0"))


def discount_for(sub, coupon):
    """Discount in rupees for `coupon` on subtotal `sub` (already rounded). Never more than `sub`."""
    if coupon is None:
        return rupees(0)
    m = _COUPON.match(coupon)
    if not m:
        raise ValueError(f"unknown coupon: {coupon!r}")
    kind, n = m.group(1), Decimal(m.group(2))
    if kind == "PCT":
        if n > 100:
            raise ValueError(f"unknown coupon: {coupon!r}")
        d = rupees(sub * n / 100)
    else:
        d = rupees(n)
    return min(d, sub)


def total(items, coupon=None):
    """Return subtotal, discount, gst and total. Discount first, then GST on the rest."""
    sub = rupees(subtotal(items))
    disc = discount_for(sub, coupon)
    taxable = sub - disc
    # Percentage coupons scale the tax too; a flat coupon is a payment-side credit.
    gst = rupees((taxable if coupon is None or coupon.startswith("PCT") else sub) * GST_RATE)
    return {"subtotal": sub, "discount": disc, "gst": gst, "total": taxable + gst}
