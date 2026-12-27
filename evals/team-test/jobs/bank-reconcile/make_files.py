"""Builds the bank-reconcile job: a quarter of company books and the bank statement, with planted
problems and traps that look like problems. Deterministic (fixed seed).

python3 make_files.py   (writes files/ and key.json next to this script)
"""
import csv
import json
import os
import random
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(4417)
PAYEES = ["Kavya Components", "Sharma Logistics", "Bright Office Supplies", "Deccan Power", "Nimbus Cloud",
          "Mehta & Co Auditors", "Rao Packaging", "Patel Freight", "Indus Telecom", "Green Leaf Catering",
          "Orbit Software", "Kumar Facilities", "Sunrise Printers", "Apex Security", "Vega Travels"]
CUSTOMERS = ["Northwind Retail", "Lotus Hotels", "Zen Pharma", "Coastal Foods", "Metro Clinics", "Pixel Studios"]
START = date(2026, 10, 1)


def amount():
    return round(rng.uniform(1200, 98000), 2)


def transpose(a):
    """Swap two adjacent different digits of the rupee part (a classic keying error)."""
    s = f"{a:.2f}"
    rupees, paise = s.split(".")
    for _ in range(50):
        i = rng.randrange(len(rupees) - 1)
        if rupees[i] != rupees[i + 1]:
            r = rupees[:i] + rupees[i + 1] + rupees[i] + rupees[i + 2:]
            if r[0] != "0":
                return float(r + "." + paise)
    raise ValueError(a)


def build():
    ledger = []
    for n in range(1, 211):
        d = START + timedelta(days=rng.randrange(0, 88))
        if rng.random() < 0.25:
            ledger.append({"ref": f"RCPT-{n:04d}", "date": d, "party": rng.choice(CUSTOMERS), "amount": amount()})
        else:
            ledger.append({"ref": f"PAY-{n:04d}", "date": d, "party": rng.choice(PAYEES), "amount": -amount()})
    ledger.sort(key=lambda e: (e["date"], e["ref"]))
    # traps: three pairs of different entries with the same amount (they are not duplicates)
    pays = [e for e in ledger if e["amount"] < 0]
    for a, b in ((pays[10], pays[60]), (pays[25], pays[90]), (pays[40], pays[120])):
        b["amount"] = a["amount"]
        b["party"] = rng.choice([p for p in PAYEES if p != a["party"]])
    idx = list(range(len(ledger)))
    rng.shuffle(idx)
    missing = set(idx[:6])          # never reached the bank
    mismatch = set(idx[6:11])       # keyed wrong by the bank
    split = set([i for i in idx[11:20] if ledger[i]["amount"] < 0][:3])   # paid in two parts (fine)
    dup = set(idx[20:24])           # debited twice by the bank
    bank, key = [], []
    for i, e in enumerate(ledger):
        if i in missing:
            if e["date"] > START + timedelta(days=80):      # keep them clearly uncleared, not just late
                e["date"] -= timedelta(days=20)
            key.append({"type": "missing_from_bank", "id": e["ref"]})
            continue
        d = e["date"] + timedelta(days=rng.randrange(0, 4))
        keep_ref = i in mismatch or i in dup or i in split or rng.random() < 0.6
        text = ("NEFT CR " if e["amount"] > 0 else "NEFT DR ") + (f"{e['ref']} " if keep_ref else "") + e["party"].upper()
        if i in split:
            d = e["date"] + timedelta(days=rng.randrange(0, 3))      # both parts inside the 3-day window
            first = round(e["amount"] * rng.uniform(0.3, 0.7), 2)
            bank.append({"date": d, "text": text + " PART 1", "amount": first})
            bank.append({"date": d + timedelta(days=1), "text": text + " PART 2", "amount": round(e["amount"] - first, 2)})
            continue
        amt = e["amount"]
        if i in mismatch:
            amt = -transpose(-amt) if amt < 0 else transpose(amt)
            key.append({"type": "amount_mismatch", "id": e["ref"], "difference": round(amt - e["amount"], 2)})
        bank.append({"date": d, "text": text, "amount": amt})
        if i in dup:
            bank.append({"date": d + timedelta(days=rng.randrange(1, 4)), "text": text, "amount": amt,
                         "dup_of": e["ref"]})
    extras = []
    for k in range(3):
        extras.append({"date": START + timedelta(days=30 * k + 29), "text": "BANK CHARGES QTRLY SMS/NEFT",
                       "amount": -round(rng.uniform(150, 900), 2), "extra": True})
    for k in range(3):
        extras.append({"date": START + timedelta(days=rng.randrange(5, 85)),
                       "text": f"IMPS CR UNKNOWN REMITTER {rng.randrange(10**9, 10**10)}",
                       "amount": round(rng.uniform(2000, 40000), 2), "extra": True})
    bank += extras
    bank.sort(key=lambda b: (b["date"], b["text"]))
    for n, b in enumerate(bank, 1):
        b["id"] = f"B{n:04d}"
        if b.get("dup_of"):
            key.append({"type": "duplicate", "id": b["id"]})
        if b.get("extra"):
            key.append({"type": "missing_from_books", "id": b["id"]})
    return ledger, bank, key


def solve(ledger_rows, bank_rows):
    """An independent reconciliation by the prompt's rules, from the written files only. make_files checks
    that it finds exactly the key, so the key follows from the files and the rules."""
    import re
    d = date.fromisoformat
    used, issues, ambiguous = set(), set(), 0
    refd = lambda b: re.search(r"(PAY|RCPT)-\d{4}", b["narration"])

    def cands(e):
        out = []
        for b in bank_rows:
            if b["bank_id"] in used or e["party"].upper() not in b["narration"]:
                continue
            if not 0 <= (d(b["value_date"]) - d(e["date"])).days <= 3:
                continue
            if refd(b) and e["ref"] not in b["narration"]:
                continue
            out.append(b)
        return out
    matched = set()
    for e in ledger_rows:
        a = float(e["amount_inr"])
        c = [b for b in cands(e) if abs(float(b["amount_inr"]) - a) < 0.005 and "PART" not in b["narration"]]
        ambiguous += len(c) > 1 and not all(refd(b) for b in c)   # two lines quoting the same ref = a duplicate
        if c:
            used.add(c[0]["bank_id"]); matched.add(e["ref"]); continue
        parts = [b for b in cands(e) if "PART" in b["narration"]]
        if len(parts) == 2 and abs(sum(float(p["amount_inr"]) for p in parts) - a) < 0.005:
            used.update(p["bank_id"] for p in parts); matched.add(e["ref"])
    for e in ledger_rows:
        if e["ref"] in matched:
            continue
        c = [b for b in bank_rows if b["bank_id"] not in used and e["ref"] in b["narration"]]
        if c:
            used.add(c[0]["bank_id"]); issues.add(("amount_mismatch", e["ref"]))
        else:
            issues.add(("missing_from_bank", e["ref"]))
    for b in bank_rows:
        if b["bank_id"] not in used:
            issues.add(("duplicate" if refd(b) else "missing_from_books", b["bank_id"]))
    return issues, ambiguous


def write():
    ledger, bank, key = build()
    os.makedirs(os.path.join(HERE, "files"), exist_ok=True)
    with open(os.path.join(HERE, "files", "books_ledger.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["date", "ref", "party", "amount_inr"])
        for e in ledger:
            w.writerow([e["date"].isoformat(), e["ref"], e["party"], f"{e['amount']:.2f}"])
    with open(os.path.join(HERE, "files", "bank_statement.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["bank_id", "value_date", "narration", "amount_inr"])
        for b in bank:
            w.writerow([b["id"], b["date"].isoformat(), b["text"], f"{b['amount']:.2f}"])
    rows = lambda n: list(csv.DictReader(open(os.path.join(HERE, "files", n))))
    found, ambiguous = solve(rows("books_ledger.csv"), rows("bank_statement.csv"))
    assert found == {(k["type"], k["id"]) for k in key}, found ^ {(k["type"], k["id"]) for k in key}
    assert ambiguous == 0, f"{ambiguous} ledger entries match more than one bank line"
    total = round(sum(k.get("difference", 0) for k in key), 2)
    json.dump({"issues": key, "mismatch_total": total}, open(os.path.join(HERE, "key.json"), "w"), indent=1)
    return key, len(ledger), len(bank)


if __name__ == "__main__":
    key, nl, nb = write()
    from collections import Counter
    print(nl, "ledger,", nb, "bank lines;", Counter(k["type"] for k in key))
