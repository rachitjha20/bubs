"""The reference answer for SPEC.md, used only by the grader to produce expected values."""
from decimal import ROUND_HALF_UP, Decimal

P = Decimal("0.01")
CATS = {"food", "apparel", "electronics", "books"}
COUPONS = {"BOOKS15", "FLAT200", "SAVE10"}


def r(x):
    return x.quantize(P, rounding=ROUND_HALF_UP)


def _lines(order, member):
    out = []
    for it in order["items"]:
        v = r(Decimal(str(it["unit_price"])) * it["qty"])
        if it["qty"] >= 10 and it["category"] != "books":
            v = r(v * Decimal("0.9"))
        if member and it["category"] != "electronics":
            v = r(v * Decimal("0.95"))
        out.append(v)
    return out


def _spread(vals, disc):
    base = sum(vals)
    shares = [r(disc * v / base) for v in vals[:-1]]
    shares.append(disc - sum(shares))
    return [v - s for v, s in zip(vals, shares)]


def _goods_after(order, member, coupon):
    vals = _lines(order, member)
    if coupon == "BOOKS15":
        vals = [r(v * Decimal("0.85")) if it["category"] == "books" else v for v, it in zip(vals, order["items"])]
    elif coupon == "FLAT200":
        if sum(vals) >= 1000:
            vals = _spread(vals, Decimal("200"))
    elif coupon == "SAVE10":
        if order["date"] <= "2026-12-31":
            vals = _spread(vals, min(r(sum(vals) * Decimal("0.1")), Decimal("500")))
    return vals


def price_order(order):
    items = order.get("items")
    if not items or not isinstance(items, list):
        raise ValueError("no items")
    for it in items:
        q, p = it.get("qty"), it.get("unit_price")
        if isinstance(q, bool) or not isinstance(q, int) or q < 1:
            raise ValueError("bad qty")
        if isinstance(p, bool) or not isinstance(p, (int, float)) or p <= 0:
            raise ValueError("bad price")
        if it.get("category") not in CATS:
            raise ValueError("bad category")
    coupon = order.get("coupon")
    if coupon is not None and coupon not in COUPONS:
        raise ValueError("unknown coupon")
    member = bool(order.get("member"))
    if member and coupon == "SAVE10":
        a = _goods_after(order, True, None)
        b = _goods_after(order, False, "SAVE10")
        vals = b if sum(b) < sum(a) else a
    else:
        vals = _goods_after(order, member, coupon)
    goods = sum(r(Decimal(str(it["unit_price"])) * it["qty"]) for it in items)
    tax = Decimal(0)
    for v, it in zip(vals, items):
        c = it["category"]
        rate = {"food": 5, "electronics": 18, "books": 0}.get(c)
        if c == "apparel":
            rate = 5 if Decimal(str(it["unit_price"])) <= 1000 else 12
        tax += r(v * rate / 100)
    final = sum(vals)
    ship = Decimal(0) if member or final >= 999 else Decimal(49)
    if any(it["category"] == "electronics" for it in items):
        ship += 99
    tax += r(ship * Decimal("0.18"))
    if order.get("ship_state") == order.get("home_state"):
        cg = r(tax / 2)
        split = (cg, tax - cg, Decimal(0))
    else:
        split = (Decimal(0), Decimal(0), tax)
    f = lambda x: float(r(x))
    return {"goods": f(goods), "discount": f(goods - final), "shipping": f(ship), "tax": f(tax),
            "total": f(final + ship + tax), "cgst": f(split[0]), "sgst": f(split[1]), "igst": f(split[2])}
