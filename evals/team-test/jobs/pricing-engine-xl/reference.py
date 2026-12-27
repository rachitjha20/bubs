"""The reference answer for SPEC.md v4, used only by the grader to produce expected values."""
from decimal import ROUND_HALF_UP, Decimal

P = Decimal("0.01")
CATS = {"food", "apparel", "electronics", "books"}
COUPONS = {"BOOKS15", "FLAT200", "SAVE10"}


def r(x):
    return x.quantize(P, rounding=ROUND_HALF_UP)


def _num(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and v > 0


def _prices(order):
    usd = order.get("currency", "INR") == "USD"
    fx = Decimal(str(order.get("fx"))) if usd else Decimal(1)
    return [r(Decimal(str(it["unit_price"])) * fx) for it in order["items"]]


def _lines(order, member, prices):
    items = order["items"]
    vals = []
    for it, p in zip(items, prices):
        v = r(p * it["qty"])
        if it["qty"] >= 10 and it["category"] != "books":
            v = r(v * Decimal("0.9"))
        vals.append(v)
    units = []
    for i, (it, p) in enumerate(zip(items, prices)):
        if it["category"] == "books":
            units += [(p, i)] * it["qty"]
    units.sort(key=lambda u: (-u[0], u[1]))
    for k, (p, i) in enumerate(units, 1):
        if k % 3 == 0:
            vals[i] = r(vals[i] - p)
    if member:
        vals = [r(v * Decimal("0.95")) if it["category"] != "electronics" else v for v, it in zip(vals, items)]
    return vals


def _spread(vals, disc):
    base = sum(vals)
    if not disc or not base:
        return vals
    shares = [r(disc * v / base) for v in vals[:-1]]
    shares.append(disc - sum(shares))
    return [v - s for v, s in zip(vals, shares)]


def _after_coupon(order, member, coupon, prices):
    vals = _lines(order, member, prices)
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
        q = it.get("qty")
        if isinstance(q, bool) or not isinstance(q, int) or q < 1:
            raise ValueError("bad qty")
        if not _num(it.get("unit_price")):
            raise ValueError("bad price")
        if it.get("category") not in CATS:
            raise ValueError("bad category")
    coupon = order.get("coupon")
    if coupon is not None and coupon not in COUPONS:
        raise ValueError("unknown coupon")
    cur = order.get("currency", "INR")
    if cur not in ("INR", "USD"):
        raise ValueError("bad currency")
    if cur == "USD" and not _num(order.get("fx")):
        raise ValueError("bad fx")
    pts = order.get("points", 0)
    if isinstance(pts, bool) or not isinstance(pts, int) or pts < 0:
        raise ValueError("bad points")
    member = bool(order.get("member"))
    if pts and not member:
        raise ValueError("points need membership")
    prices = _prices(order)
    if member and coupon == "SAVE10":
        a = _after_coupon(order, True, None, prices)
        b = _after_coupon(order, False, "SAVE10", prices)
        vals = b if sum(b) < sum(a) else a
    else:
        vals = _after_coupon(order, member, coupon, prices)
    if pts:
        vals = _spread(vals, min(r(Decimal(pts) * Decimal("0.25")), r(sum(vals) * Decimal("0.2"))))
    goods = sum(r(p * it["qty"]) for p, it in zip(prices, items))
    tax = Decimal(0)
    for v, it, p in zip(vals, items, prices):
        c = it["category"]
        rate = {"food": 5, "electronics": 18, "books": 0}.get(c)
        if c == "apparel":
            rate = 5 if p <= 1000 else 12
        tax += r(v * rate / 100)
    final = sum(vals)
    ship = Decimal(0) if member or final >= 999 else Decimal(49)
    if any(it["category"] == "electronics" for it in items):
        ship += 99
    if order.get("express"):
        ship += 99 if member else 149
    tax += r(ship * Decimal("0.18"))
    wrap = Decimal(30) * sum(it["qty"] for it in items if it.get("gift_wrap"))
    tax += r(wrap * Decimal("0.18"))
    if order.get("ship_state") == order.get("home_state"):
        cg = r(tax / 2)
        split = (cg, tax - cg, Decimal(0))
    else:
        split = (Decimal(0), Decimal(0), tax)
    f = lambda x: float(r(x))
    return {"goods": f(goods), "discount": f(goods - final), "shipping": f(ship), "gift_wrap": f(wrap), "tax": f(tax),
            "total": f(final + ship + wrap + tax), "cgst": f(split[0]), "sgst": f(split[1]), "igst": f(split[2])}
