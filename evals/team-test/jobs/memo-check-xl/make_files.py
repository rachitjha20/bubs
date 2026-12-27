"""Builds memo-check-xl: 36 months of metrics and a 44-paragraph three-year review with 16 planted wrong
claims. Every number is computed here from the data. Deterministic.

python3 make_files.py   (writes files/ and key.json next to this script)
"""
import csv
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
rng = random.Random(7712)
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
YEARS = [2024, 2025, 2026]


def data():
    rows, cust, cash, arpa, head = [], 180, 90_000_000, 1020, 12
    for y in YEARS:
        for m in range(12):
            new = int(18 + (y - 2024) * 14 + m * 1.6 + rng.randrange(-4, 6))
            churn = int(cust * rng.uniform(0.018, 0.041))
            start, cust = cust, cust + new - churn
            arpa += rng.randrange(1, 9)
            mrr = cust * arpa
            cogs = int(mrr * rng.uniform(0.22, 0.31))
            mkt = int(new * rng.uniform(9000, 15000))
            head += rng.random() < 0.45
            burn = int(mkt + head * 95000 + cogs - mrr + rng.randrange(-100000, 100000))
            cash -= burn
            rows.append({"month": f"{y}-{m + 1:02d}", "y": y, "m": m, "customers_start": start, "new_customers": new,
                         "churned_customers": churn, "customers_end": cust, "arpa_inr": arpa, "mrr_inr": mrr,
                         "cogs_inr": cogs, "marketing_spend_inr": mkt, "headcount_end": head, "net_burn_inr": burn,
                         "cash_end_inr": cash})
    return rows


def lakh(x):
    return f"INR {x / 1e5:.2f} lakh"


def crore(x):
    return f"INR {x / 1e7:.2f} crore"


def claims(rows):
    """(true text, wrong text) pairs. A wrong text changes exactly one fact."""
    Y = lambda y: [r for r in rows if r["y"] == y]
    S = lambda rs, k: sum(r[k] for r in rs)
    Q = lambda y, q: Y(y)[3 * q:3 * q + 3]
    dec = lambda y: Y(y)[-1]
    rate = lambda r: r["churned_customers"] / r["customers_start"] * 100
    off = lambda x, lo=0.07, hi=0.18: x * (1 + rng.choice([-1, 1]) * rng.uniform(lo, hi))
    other = lambda xs, x: rng.choice([v for v in xs if v != x])
    out = []
    for y in YEARS:
        n = S(Y(y), "new_customers")
        out.append((f"In {y} we won {n} new customers.", f"In {y} we won {int(off(n))} new customers."))
        mrr = dec(y)["mrr_inr"]
        out.append((f"December {y} MRR was {lakh(mrr)}.", f"December {y} MRR was {lakh(off(mrr))}."))
        best = max(Y(y), key=lambda r: r["new_customers"])
        bm = MON[best["m"]]
        if sum(r["new_customers"] == best["new_customers"] for r in Y(y)) == 1:
            out.append((f"Our best month for new customers in {y} was {bm}.",
                        f"Our best month for new customers in {y} was {other(MON, bm)}."))
        ch = sum(rate(r) for r in Y(y)) / 12
        out.append((f"Monthly churn averaged {ch:.2f}% in {y}.", f"Monthly churn averaged {off(ch, 0.12, 0.25):.2f}% in {y}."))
        cac = S(Y(y), "marketing_spend_inr") / n
        out.append((f"Customer acquisition cost in {y} was INR {cac:,.0f}.", f"Customer acquisition cost in {y} was INR {off(cac):,.0f}."))
        cash = dec(y)["cash_end_inr"]
        out.append((f"We ended {y} with {crore(cash)} in cash.", f"We ended {y} with {crore(off(cash, 0.05, 0.12))} in cash."))
        rev = S(Y(y), "mrr_inr")
        out.append((f"Revenue in {y} (the year's MRR added up) was {crore(rev)}.", f"Revenue in {y} (the year's MRR added up) was {crore(off(rev))}."))
        gm = (1 - S(Y(y), "cogs_inr") / rev) * 100
        out.append((f"Gross margin for {y} was {gm:.1f}%.", f"Gross margin for {y} was {gm + rng.choice([-1, 1]) * rng.uniform(3, 6):.1f}%."))
        qs = [S(Q(y, q), "churned_customers") for q in range(4)]
        qmax = qs.index(max(qs))
        if qs.count(max(qs)) == 1:
            out.append((f"Churn in {y} peaked in Q{qmax + 1}, when we lost {qs[qmax]} customers.",
                        f"Churn in {y} peaked in Q{other([1, 2, 3, 4], qmax + 1)}, when we lost {qs[qmax]} customers."))
        h0 = (Y(y - 1)[-1]["headcount_end"] if y > 2024 else 12)
        h1 = dec(y)["headcount_end"]
        out.append((f"We added {h1 - h0} people to the team in {y}.", f"We added {h1 - h0 + rng.choice([2, 3, -2])} people to the team in {y}."))
    for a, b in ((2024, 2025), (2025, 2026)):
        g = (dec(b)["mrr_inr"] / dec(a)["mrr_inr"] - 1) * 100
        out.append((f"December MRR grew {g:.1f}% from {a} to {b}.", f"December MRR grew {g + rng.uniform(8, 15):.1f}% from {a} to {b}."))
    cagr = ((dec(2026)["mrr_inr"] / dec(2024)["mrr_inr"]) ** 0.5 - 1) * 100
    out.append((f"Over two years, December MRR compounded at {cagr:.1f}% a year.",
                f"Over two years, December MRR compounded at {cagr * 1.5:.1f}% a year."))
    for q in range(4):
        net = S(Q(2026, q), "new_customers") - S(Q(2026, q), "churned_customers")
        out.append((f"Net customer additions in Q{q + 1} 2026 were {net}.", f"Net customer additions in Q{q + 1} 2026 were {net + rng.choice([6, 9, -7])}."))
    y26 = Y(2026)
    arpa = sum(r["arpa_inr"] for r in y26) / 12
    gm26 = 1 - S(y26, "cogs_inr") / S(y26, "mrr_inr")
    ch26 = sum(rate(r) for r in y26) / 12 / 100
    ltv = arpa * gm26 / ch26
    out.append((f"Using 2026 averages, lifetime value (ARPA times gross margin, divided by monthly churn) is INR {ltv:,.0f}.",
                f"Using 2026 averages, lifetime value (ARPA times gross margin, divided by monthly churn) is INR {off(ltv, 0.15, 0.3):,.0f}."))
    cac26 = S(y26, "marketing_spend_inr") / S(y26, "new_customers")
    pb = cac26 / (arpa * gm26)
    out.append((f"CAC payback (2026 CAC divided by average monthly gross profit per account) is {pb:.1f} months.",
                f"CAC payback (2026 CAC divided by average monthly gross profit per account) is {pb * 0.7:.1f} months."))
    q4burn = S(y26[9:], "net_burn_inr") / 3
    run = dec(2026)["cash_end_inr"] / q4burn if q4burn > 0 else 0
    out.append((f"At the Q4 2026 burn rate, our cash lasts {run:.1f} months.", f"At the Q4 2026 burn rate, our cash lasts {run + 7:.1f} months."))
    up = all(y26[i]["arpa_inr"] < y26[i + 1]["arpa_inr"] for i in range(11))
    out.append((f"ARPA {'rose' if up else 'did not rise'} every month of 2026.", f"ARPA {'did not rise' if up else 'rose'} every month of 2026."))
    h1, h2 = S(y26[:6], "churned_customers"), S(y26[6:], "churned_customers")
    out.append((f"We lost {'more' if h2 > h1 else 'fewer'} customers in the second half of 2026 than in the first.",
                f"We lost {'fewer' if h2 > h1 else 'more'} customers in the second half of 2026 than in the first."))
    big = sum(r["net_burn_inr"] > 2_000_000 for r in y26)
    out.append((f"Net burn was above INR 20 lakh in {big} months of 2026.", f"Net burn was above INR 20 lakh in {big + rng.choice([2, 3])} months of 2026."))
    out.append(("We plan to keep the team under 60 people through 2027.", None))
    out.append(("This memo was prepared from the monthly metrics export.", None))
    return out


def write():
    rows = data()
    cl = claims(rows)
    idx = [i for i, c in enumerate(cl) if c[1] is not None]
    wrong = set(rng.sample(idx, 16))
    os.makedirs(os.path.join(HERE, "files"), exist_ok=True)
    keys = [k for k in rows[0] if k not in ("y", "m")]
    with open(os.path.join(HERE, "files", "metrics_2024_2026.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    text = ["# Lumen Ledger: three years in review, 2024 to 2026 (draft for investors)", "",
            "Prepared by the finance team. Paragraphs are numbered for comments.", ""]
    for i, (t, f_) in enumerate(cl, 1):
        text += [f"**P{i}.** {f_ if (i - 1) in wrong else t}", ""]
    open(os.path.join(HERE, "files", "investor_memo.md"), "w").write("\n".join(text))
    json.dump({"wrong": [{"paragraph": f"P{i + 1}", "right": cl[i][0]} for i in sorted(wrong)], "paragraphs": len(cl)},
              open(os.path.join(HERE, "key.json"), "w"), indent=1)
    return len(cl), len(wrong)


if __name__ == "__main__":
    print(write())
