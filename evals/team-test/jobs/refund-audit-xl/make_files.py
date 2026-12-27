"""Builds refund-audit-xl: 40 invoices over six months against a contract with tiered discounts, a price
lock, rejected units, freight, late credits and credit notes the supplier already issued. Deterministic.

python3 make_files.py   (writes files/ and key.json next to this script)
"""
import csv
import io
import json
import os
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(9031)
CENT = D("0.01")
RATES = {"A100": ("Steel bracket", D("120.00")), "A200": ("Hinge set", D("85.00")), "B300": ("Gasket pack", D("42.00")),
         "B310": ("Seal ring", D("18.00")), "C400": ("Motor mount", D("640.00")), "C410": ("Drive belt", D("310.00")),
         "D500": ("Control board", D("2450.00")), "D510": ("Sensor", D("780.00")), "E600": ("Wiring loom", D("1150.00")),
         "E610": ("Fuse kit", D("64.50")), "F700": ("Cooling fan", D("455.00")), "F710": ("Filter pad", D("27.25"))}
RISE_FROM = date(2026, 10, 1)
FREIGHT, FREE_AT = D("1500.00"), D("50000.00")


def r2(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def cap_rate(sku, d):
    base = RATES[sku][1]
    return base if d < RISE_FROM else r2(base * D("1.04"))


def disc_for(qty):
    return D("8") if qty >= 500 else D("5") if qty >= 100 else D("0")


def line(sku, qty, rate, disc, gst=D("18")):
    goods = r2(rate * qty * (100 - disc) / 100)
    tax = r2(goods * gst / 100)
    return {"sku": sku, "qty": qty, "rate": rate, "disc": disc, "gst": gst, "goods": goods, "tax": tax, "total": goods + tax}


def build():
    invoices = []
    d0 = date(2026, 7, 6)
    for n in range(40):
        d = d0 + timedelta(days=n * 4 + rng.randrange(0, 3))
        promised = d - timedelta(days=rng.randrange(1, 4))
        late = rng.random() < 0.15
        delivered = promised + timedelta(days=rng.randrange(8, 15) if late else rng.randrange(0, 6))
        skus = rng.sample(sorted(RATES), rng.randrange(3, 7))
        items = []
        for s in skus:
            q = rng.choice([rng.randrange(5, 99), rng.randrange(100, 480), rng.randrange(520, 900)]) \
                if RATES[s][1] < 200 else rng.randrange(4, 60)
            items.append([s, q])
        invoices.append({"id": f"INV-{3001 + n}", "date": d, "promised": promised, "delivered": delivered, "items": items})
    errors = (["rate_before_lock"] * 3 + ["over_cap"] * 3 + ["discount_missing"] * 3 + ["wrong_tier"] * 3 +
              ["rejected_billed"] * 4 + ["gst"] * 2 + ["duplicate"] * 2 + ["freight"] * 2)
    rng.shuffle(errors)
    billed, qc, plants = {}, {}, {}
    for inv in invoices:
        billed[inv["id"]] = [line(s, q, cap_rate(s, inv["date"]), disc_for(q)) for s, q in inv["items"]]
        # honest rejections on some lines (billed correctly: qty already net of them)
        for s, q in inv["items"]:
            if rng.random() < 0.08:
                qc[(inv["id"], s)] = (q + 2, 2, False)      # received q+2, rejected 2, billed q: fine
    used = set()
    for e in errors:
        for _ in range(500):
            inv = rng.choice(invoices)
            i = rng.randrange(len(inv["items"]))
            k = (inv["id"], i)
            L = billed[inv["id"]][i]
            if k in used or (inv["id"], L["sku"]) in qc:
                continue
            if e == "rate_before_lock" and inv["date"] < RISE_FROM:
                L2 = line(L["sku"], L["qty"], r2(L["rate"] * D("1.04")), L["disc"])
            elif e == "over_cap" and inv["date"] >= RISE_FROM:
                L2 = line(L["sku"], L["qty"], r2(RATES[L["sku"]][1] * D("1.07")), L["disc"])
            elif e == "discount_missing" and L["disc"] > 0:
                L2 = line(L["sku"], L["qty"], L["rate"], D("0"))
            elif e == "wrong_tier" and L["disc"] == D("8"):
                L2 = line(L["sku"], L["qty"], L["rate"], D("5"))
            elif e == "rejected_billed" and L["qty"] > 6:
                rej = rng.randrange(1, 4)
                qc[(inv["id"], L["sku"])] = (L["qty"], rej, True)
                L2 = L
            elif e == "gst":
                L2 = line(L["sku"], L["qty"], L["rate"], L["disc"], D("28"))
            elif e == "duplicate":
                billed[inv["id"]].append(dict(L))
                plants[(inv["id"], len(billed[inv["id"]]))] = e
                used.add(k)
                break
            elif e == "freight":
                plants[(inv["id"], "FREIGHT")] = e
                used.add(k)
                break
            else:
                continue
            billed[inv["id"]][i] = L2
            plants[(inv["id"], i + 1)] = e
            used.add(k)
            break
        else:
            raise RuntimeError(e)
    rows, key, credits = [], [], []
    for inv in invoices:
        lines = billed[inv["id"]]
        correct = []
        for n, L in enumerate(lines, 1):
            if plants.get((inv["id"], n)) == "duplicate":
                correct.append(None)
                continue
            rec = qc.get((inv["id"], L["sku"]))
            qty = L["qty"] - rec[1] if rec and rec[2] else L["qty"]
            rate = min(L["rate"], cap_rate(L["sku"], inv["date"]))
            correct.append(line(L["sku"], qty, rate, disc_for(qty)))
        good = sum(c["goods"] for c in correct if c)
        free = good >= FREE_AT
        charge = (not free) or (inv["id"], "FREIGHT") in plants
        if (inv["id"], "FREIGHT") in plants and not free:
            plants.pop((inv["id"], "FREIGHT"))           # a planted freight error only counts on a free-freight invoice
        for n, L in enumerate(lines, 1):
            rows.append([inv["id"], inv["date"].isoformat(), n, L["sku"], RATES[L["sku"]][0], L["qty"], f"{L['rate']:.2f}",
                         f"{L['disc']:.0f}", f"{L['goods']:.2f}", f"{L['gst']:.0f}", f"{L['tax']:.2f}", f"{L['total']:.2f}"])
            c = correct[n - 1]
            over = L["total"] - (c["total"] if c else D(0))
            assert over >= 0, (inv["id"], n, over)
            if over > 0:
                key.append({"invoice": inv["id"], "line": str(n), "overcharge": over})
        if charge:
            fl = line("A100", 1, FREIGHT, D("0"))
            n = len(lines) + 1
            rows.append([inv["id"], inv["date"].isoformat(), n, "FREIGHT", "Freight", 1, f"{FREIGHT:.2f}", "0",
                         f"{fl['goods']:.2f}", "18", f"{fl['tax']:.2f}", f"{fl['total']:.2f}"])
            if free:
                key.append({"invoice": inv["id"], "line": str(n), "overcharge": fl["total"]})
        if (inv["delivered"] - inv["promised"]).days > 7:
            c = r2(good * 3 / 100)
            key.append({"invoice": inv["id"], "line": "LATE", "overcharge": c + r2(c * D("0.18"))})
    # credit notes: the supplier already refunded some items in full, one in part, and one that wasn't owed
    rng.shuffle(key)
    full, part = key[:4], key[4]
    for k in full:
        credits.append([f"CN-{len(credits) + 801}", k["invoice"], k["line"], f"{k['overcharge']:.2f}"])
        k["overcharge"] = D(0)
    half = r2(part["overcharge"] / 2)
    credits.append([f"CN-{len(credits) + 801}", part["invoice"], part["line"], f"{half:.2f}"])
    part["overcharge"] -= half
    goodwill = next(r for r in rows if not any(k["invoice"] == r[0] and k["line"] == str(r[2]) for k in key))
    credits.append([f"CN-{len(credits) + 801}", goodwill[0], str(goodwill[2]), "500.00"])   # goodwill: not a claim
    key = sorted([k for k in key if k["overcharge"] > 0], key=lambda k: (k["invoice"], k["line"]))
    return invoices, rows, qc, credits, key


def write():
    invoices, rows, qc, credits, key = build()
    f = lambda n: os.path.join(HERE, "files", n)
    os.makedirs(os.path.join(HERE, "files"), exist_ok=True)
    def dump(name, head, data):
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(head)
        w.writerows(data)
        open(f(name), "w").write(buf.getvalue())
    dump("invoices.csv", ["invoice_id", "invoice_date", "line_no", "sku", "description", "qty", "unit_rate_inr",
                          "discount_pct", "goods_inr", "gst_pct", "gst_inr", "line_total_inr"], rows)
    dump("deliveries.csv", ["invoice_id", "po_promised_date", "delivered_date"],
         [[i["id"], i["promised"].isoformat(), i["delivered"].isoformat()] for i in invoices])
    dump("qc_log.csv", ["invoice_id", "sku", "units_received", "units_rejected", "note"],
         [[k[0], k[1], v[0], v[1], "returned to supplier"] for k, v in sorted(qc.items())])
    dump("credit_notes.csv", ["credit_note", "invoice_id", "line", "amount_inr_incl_gst"], credits)
    out = [{"invoice": k["invoice"], "line": k["line"], "overcharge": float(k["overcharge"])} for k in key]
    json.dump({"items": out, "total_refund": round(float(sum(k["overcharge"] for k in key)), 2)},
              open(os.path.join(HERE, "key.json"), "w"), indent=1)
    return out


if __name__ == "__main__":
    k = write()
    print(len(k), "items, total", round(sum(i["overcharge"] for i in k), 2))
