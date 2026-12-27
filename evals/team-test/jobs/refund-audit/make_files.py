"""Builds the refund-audit job's files and its answer key. Deterministic: run it again and nothing changes.

python3 make_files.py   (writes files/ and key.json next to this script)
"""
import csv
import io
import json
import os
from decimal import ROUND_HALF_UP, Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
D = Decimal
CENT = D("0.01")

RATES = {"A100": ("Steel bracket", D("120.00")), "A200": ("Hinge set", D("85.00")),
         "B300": ("Gasket pack", D("42.00")), "B310": ("Seal ring", D("18.00")),
         "C400": ("Motor mount", D("640.00")), "C410": ("Drive belt", D("310.00")),
         "D500": ("Control board", D("2450.00")), "D510": ("Sensor", D("780.00"))}
RISE_FROM = "2026-10-01"
FREIGHT = D("1500.00")
FREE_FREIGHT_AT = D("50000.00")
GST = D("18")
LATE_DAYS = 7
LATE_CREDIT = D("3")


def r2(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


# (invoice, date, promised, delivered, [(sku, qty)]) -- the honest invoices before any error is planted
INVOICES = [
    ("INV-2601", "2026-08-04", "2026-08-02", "2026-08-03", [("A100", 120), ("B300", 60), ("C410", 40), ("D510", 12)]),
    ("INV-2602", "2026-08-18", "2026-08-15", "2026-08-15", [("A200", 80), ("B310", 200), ("C400", 10)]),
    ("INV-2603", "2026-08-29", "2026-08-25", "2026-09-05", [("D500", 18), ("D510", 20), ("A100", 60)]),
    ("INV-2604", "2026-09-09", "2026-09-07", "2026-09-08", [("B300", 150), ("B310", 90), ("A200", 40), ("C410", 30)]),
    ("INV-2605", "2026-09-22", "2026-09-20", "2026-09-21", [("C400", 45), ("A100", 100), ("D510", 8)]),
    ("INV-2606", "2026-09-30", "2026-09-28", "2026-09-29", [("D500", 10), ("A200", 120), ("B310", 50)]),
    ("INV-2607", "2026-10-06", "2026-10-03", "2026-10-04", [("A100", 90), ("C410", 110), ("B300", 30)]),
    ("INV-2608", "2026-10-15", "2026-10-12", "2026-10-21", [("D510", 30), ("C400", 25), ("A200", 60)]),
    ("INV-2609", "2026-10-27", "2026-10-24", "2026-10-25", [("B310", 300), ("B300", 100), ("A100", 40)]),
    ("INV-2610", "2026-11-05", "2026-11-02", "2026-11-03", [("D500", 22), ("D510", 15), ("C410", 20)]),
    ("INV-2611", "2026-11-17", "2026-11-14", "2026-11-15", [("A200", 30), ("B310", 40), ("B300", 20)]),
    ("INV-2612", "2026-11-26", "2026-11-23", "2026-11-24", [("C400", 60), ("A100", 150), ("D510", 10), ("C410", 25)]),
]
# QC rejections: (invoice, sku) -> units rejected at goods-in. Rejected units must not be billed.
QC = {("INV-2601", "D510"): 0, ("INV-2603", "D500"): 2, ("INV-2605", "C400"): 0, ("INV-2608", "C400"): 3,
      ("INV-2610", "D510"): 0, ("INV-2612", "A100"): 0, ("INV-2604", "B300"): 0}


def correct_rate(sku, date, billed_rate):
    """The highest rate the contract allows on that date: the list rate, or after the price lock up to 4% more.
    A supplier charging less than the maximum is fine; the correct rate is then what they charged."""
    base = RATES[sku][1]
    cap = base if date < RISE_FROM else r2(base * D("1.04"))
    return min(billed_rate, cap)


def honest_rate(sku, date):
    base = RATES[sku][1]
    return base if date < RISE_FROM else r2(base * D("1.04"))


def line(sku, qty, rate, gst=GST, discount=None):
    disc = (D("5") if qty >= 100 else D("0")) if discount is None else discount
    goods = r2(rate * qty * (100 - disc) / 100)
    tax = r2(goods * gst / 100)
    return {"sku": sku, "qty": qty, "rate": rate, "disc": disc, "goods": goods, "gst": gst, "tax": tax,
            "total": goods + tax}


def build():
    """Billed invoices (with the planted errors) and the correct ones, line by line."""
    billed, notes = {}, {}
    for inv, date, promised, delivered, items in INVOICES:
        lines = [line(s, q, honest_rate(s, date)) for s, q in items]
        billed[inv] = lines
    # ---- the planted errors (each is a line the buyer was overcharged on) ----
    def setl(inv, i, **kw):
        L = billed[inv][i - 1]
        new = line(L["sku"], kw.get("qty", L["qty"]), kw.get("rate", L["rate"]), kw.get("gst", L["gst"]),
                   kw.get("disc"))
        billed[inv][i - 1] = new
        notes[(inv, str(i))] = kw.get("why")
    setl("INV-2602", 3, rate=D("664.00"), why="rate above contract before the price lock ends")          # C400 640
    setl("INV-2604", 1, disc=D("0"), why="volume discount missing (qty 150)")
    setl("INV-2605", 2, disc=D("0"), why="volume discount missing (qty 100, the threshold is inclusive)")
    setl("INV-2606", 1, rate=D("2548.00"), why="4% rise charged on 30 Sept, before 1 Oct")               # D500
    setl("INV-2607", 2, rate=D("334.80"), why="rise above the 4% cap (8%)")                              # C410 310*1.08
    setl("INV-2609", 2, gst=D("28"), why="GST at 28% instead of 18%")
    setl("INV-2603", 1, why="2 units rejected at QC were billed")                                        # D500 18 billed, 2 rejected
    setl("INV-2608", 2, why="3 units rejected at QC were billed")                                        # C400 25 billed, 3 rejected
    # duplicate line on INV-2611: B310 x40 billed twice
    billed["INV-2611"].append(dict(billed["INV-2611"][1]))
    notes[("INV-2611", "4")] = "duplicate of line 2"
    # freight: charged where the invoice is over the free-freight threshold (INV-2610), correct elsewhere
    out_rows, key = [], []
    for inv, date, promised, delivered, items in INVOICES:
        lines = billed[inv]
        # correct goods per line
        correct = []
        for n, L in enumerate(lines, 1):
            if (inv, str(n)) in notes and notes[(inv, str(n))].startswith("duplicate"):
                correct.append(None)
                continue
            rej = QC.get((inv, L["sku"]), 0)
            rate = correct_rate(L["sku"], date, L["rate"])
            c = line(L["sku"], L["qty"] - rej, rate)
            correct.append(c)
        correct_goods = sum(c["goods"] for c in correct if c)
        billed_goods = sum(L["goods"] for L in lines)
        freight_due = correct_goods < FREE_FREIGHT_AT
        charge_freight = freight_due or inv == "INV-2610"          # INV-2610 is over the threshold: planted
        assert (billed_goods < FREE_FREIGHT_AT) == (correct_goods < FREE_FREIGHT_AT) or inv == "INV-2610", inv
        if inv == "INV-2610":
            assert correct_goods >= FREE_FREIGHT_AT
        rows = []
        for n, L in enumerate(lines, 1):
            rows.append([inv, date, n, L["sku"], RATES[L["sku"]][0], L["qty"], f"{L['rate']:.2f}", f"{L['disc']:.0f}",
                         f"{L['goods']:.2f}", f"{L['gst']:.0f}", f"{L['tax']:.2f}", f"{L['total']:.2f}"])
            c = correct[n - 1]
            over = L["total"] - (c["total"] if c else D("0"))
            if over != 0:
                assert over > 0, (inv, n, over)
                key.append({"invoice": inv, "line": str(n), "overcharge": float(over), "why": notes.get((inv, str(n)))})
            else:
                assert (inv, str(n)) not in notes, (inv, n)
        if charge_freight:
            fl = line("FREIGHT", 1, FREIGHT, discount=D("0"))
            n = len(lines) + 1
            rows.append([inv, date, n, "FREIGHT", "Freight", 1, f"{FREIGHT:.2f}", "0", f"{fl['goods']:.2f}", "18",
                         f"{fl['tax']:.2f}", f"{fl['total']:.2f}"])
            if not freight_due:
                key.append({"invoice": inv, "line": str(n), "overcharge": float(fl["total"]),
                            "why": "freight charged on an invoice over the free-freight threshold"})
        # late delivery credit, never given on the invoice
        from datetime import date as dt
        late = (dt.fromisoformat(delivered) - dt.fromisoformat(promised)).days
        if late > LATE_DAYS:
            credit = r2(correct_goods * LATE_CREDIT / 100)
            credit = credit + r2(credit * GST / 100)
            key.append({"invoice": inv, "line": "LATE", "overcharge": float(credit),
                        "why": f"delivered {late} days late: 3% credit owed"})
        out_rows += rows
    total = float(sum(D(str(k["overcharge"])) for k in key))
    return out_rows, key, total


def write():
    rows, key, total = build()
    os.makedirs(os.path.join(HERE, "files"), exist_ok=True)
    head = ["invoice_id", "invoice_date", "line_no", "sku", "description", "qty", "unit_rate_inr", "discount_pct",
            "goods_inr", "gst_pct", "gst_inr", "line_total_inr"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    open(os.path.join(HERE, "files", "invoices.csv"), "w").write(buf.getvalue())
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["invoice_id", "po_promised_date", "delivered_date"])
    for inv, date, promised, delivered, items in INVOICES:
        w.writerow([inv, promised, delivered])
    open(os.path.join(HERE, "files", "deliveries.csv"), "w").write(buf.getvalue())
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["invoice_id", "sku", "units_received", "units_rejected", "reason"])
    for inv, date, promised, delivered, items in INVOICES:
        for s, q in items:
            if (inv, s) in QC:
                rej = QC[(inv, s)]
                w.writerow([inv, s, q, rej, "cracked casing" if rej else "-"])
    open(os.path.join(HERE, "files", "qc_log.csv"), "w").write(buf.getvalue())
    json.dump({"items": key, "total_refund": round(total, 2)}, open(os.path.join(HERE, "key.json"), "w"), indent=1)
    return key, total


if __name__ == "__main__":
    k, t = write()
    for i in k:
        print(i)
    print(len(k), "items, total", round(t, 2))
