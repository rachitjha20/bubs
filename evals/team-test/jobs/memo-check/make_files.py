"""Builds the memo-check job: a year of monthly metrics and an investor memo with planted wrong claims.
Every number in the memo is computed here from the data, so the key can't drift from the files.

python3 make_files.py   (writes files/ and key.json next to this script)
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
START_CUSTOMERS = 410
NEW = [38, 41, 45, 52, 49, 58, 61, 57, 66, 70, 64, 73]
CHURNED = [12, 14, 11, 15, 18, 13, 16, 22, 17, 19, 21, 18]
ARPA = [1180, 1185, 1190, 1196, 1203, 1210, 1214, 1221, 1228, 1236, 1240, 1249]   # INR per customer per month
MARKETING = [610000, 640000, 655000, 720000, 700000, 790000, 815000, 780000, 860000, 905000, 870000, 940000]
HEADCOUNT = [22, 22, 23, 24, 24, 26, 27, 27, 28, 30, 30, 31]
BURN = [1450000, 1480000, 1510000, 1600000, 1580000, 1690000, 1730000, 1710000, 1800000, 1870000, 1850000, 1930000]
CASH_START = 52000000


def table():
    rows, cust, cash = [], START_CUSTOMERS, CASH_START
    for i, m in enumerate(MONTHS):
        start = cust
        cust = start + NEW[i] - CHURNED[i]
        mrr = cust * ARPA[i]
        cash -= BURN[i]
        rows.append({"month": f"2026-{i + 1:02d}", "label": m, "customers_start": start, "new_customers": NEW[i],
                     "churned_customers": CHURNED[i], "customers_end": cust, "arpa_inr": ARPA[i], "mrr_inr": mrr,
                     "marketing_spend_inr": MARKETING[i], "headcount_end": HEADCOUNT[i], "net_burn_inr": BURN[i],
                     "cash_end_inr": cash})
    return rows


def lakh(x):
    return f"INR {x / 100000:.2f} lakh"


def crore(x):
    return f"INR {x / 10000000:.2f} crore"


def memo(rows):
    R = {r["label"]: r for r in rows}
    q = lambda ms, k: sum(R[m][k] for m in ms)
    Q1, Q2, Q3, Q4 = MONTHS[0:3], MONTHS[3:6], MONTHS[6:9], MONTHS[9:12]
    mrr_dec, mrr_jan = R["Dec"]["mrr_inr"], R["Jan"]["mrr_inr"]
    growth = (mrr_dec / mrr_jan - 1) * 100
    new_total, churn_total = sum(NEW), sum(CHURNED)
    churn_rate = lambda m: R[m]["churned_customers"] / R[m]["customers_start"] * 100
    worst = max(MONTHS, key=churn_rate)
    cac = lambda ms: q(ms, "marketing_spend_inr") / q(ms, "new_customers")
    q4_burn = q(Q4, "net_burn_inr") / 3
    runway = R["Dec"]["cash_end_inr"] / q4_burn
    peak_new = max(MONTHS, key=lambda m: R[m]["new_customers"])
    arr = mrr_dec * 12
    avg_churn = sum(churn_rate(m) for m in MONTHS) / 12
    hires = HEADCOUNT[-1] - HEADCOUNT[0]
    q3_new, q2_new = q(Q3, "new_customers"), q(Q2, "new_customers")
    rev_year = sum(r["mrr_inr"] for r in rows)
    mrr_per_head = mrr_dec / HEADCOUNT[-1]

    # (paragraph text, wrong?, what is right) -- wrong ones carry one planted error each
    P = [
        (f"We ended 2026 with {R['Dec']['customers_end']} paying customers, up from {START_CUSTOMERS} at the start "
         f"of the year.", False, None),
        (f"Monthly recurring revenue (MRR) reached {lakh(mrr_dec)} in December, against {lakh(mrr_jan)} in January: "
         f"growth of {growth + 9:.1f}% over the eleven months.", True, f"growth is {growth:.1f}%"),
        (f"That puts annual recurring revenue (ARR, December MRR times 12) at {crore(arr)}.", False, None),
        (f"We won {new_total} new customers during the year and lost {churn_total}.", False, None),
        (f"Our best month for new customers was {MONTHS[MONTHS.index(peak_new) - 2]}, with "
         f"{R[peak_new]['new_customers']} sign-ups.", True, f"the best month was {peak_new}"),
        (f"Monthly churn (customers lost in the month divided by customers at the start of it) averaged "
         f"{avg_churn:.2f}% across the year.", False, None),
        (f"Churn was worst in {worst}, at {churn_rate(worst):.2f}% of the customers we started the month with.",
         False, None),
        (f"Customer acquisition cost (marketing spend divided by new customers) fell from INR {cac(Q1):,.0f} in Q1 to "
         f"INR {cac(Q4) - 1500:,.0f} in Q4.", True, f"Q4 CAC is INR {cac(Q4):,.0f}"),
        (f"Q3 brought in {q3_new} new customers, {q3_new - q2_new} more than Q2.", False, None),
        (f"Total revenue recognised in 2026 (the twelve months' MRR added up) was {crore(rev_year + 3000000)}.",
         True, f"it was {crore(rev_year)}"),
        (f"Average revenue per account rose every single month, from INR {ARPA[0]:,} to INR {ARPA[-1]:,}.",
         False, None),
        (f"We grew the team from {HEADCOUNT[0]} to {HEADCOUNT[-1]} people, {hires + 2} net hires.", True,
         f"that is {hires} net hires"),
        (f"December MRR per employee was INR {mrr_per_head:,.0f}.", False, None),
        (f"Net burn in Q4 averaged {lakh(q4_burn)} a month.", False, None),
        (f"We closed the year with {crore(R['Dec']['cash_end_inr'] + 5000000)} in the bank.", True,
         f"cash at the end of December was {crore(R['Dec']['cash_end_inr'])}"),
        (f"At the Q4 burn rate that is {runway + 6:.1f} months of runway.", True, f"runway is {runway:.1f} months"),
        (f"Marketing spend went up in every quarter of the year.", False, None),
        (f"Net customer additions were strongest in Q4, at {q(Q4, 'new_customers') - q(Q4, 'churned_customers')}.",
         False, None),
        (f"As noted above, we lost fewer customers in the second half of the year than in the first.", True,
         f"H2 lost {sum(CHURNED[6:])} against {sum(CHURNED[:6])} in H1, so more, not fewer"),
        (f"We plan to keep burn under {lakh(2000000)} a month in 2027.", False, None),
    ]
    # sanity checks on the claims written as true
    assert all(ARPA[i] < ARPA[i + 1] for i in range(11))
    assert all(q(a, "marketing_spend_inr") < q(b, "marketing_spend_inr") for a, b in ((Q1, Q2), (Q2, Q3), (Q3, Q4)))
    nets = [q(x, "new_customers") - q(x, "churned_customers") for x in (Q1, Q2, Q3, Q4)]
    assert nets[3] == max(nets) and nets.count(nets[3]) == 1
    assert sum(CHURNED[6:]) > sum(CHURNED[:6])
    assert MONTHS[MONTHS.index(peak_new) - 2] != peak_new
    return P


def write():
    rows = table()
    os.makedirs(os.path.join(HERE, "files"), exist_ok=True)
    with open(os.path.join(HERE, "files", "metrics_2026.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in rows[0] if k != "label"], lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: v for k, v in r.items() if k != "label"})
    P = memo(rows)
    text = ["# Lumen Ledger: 2026 year in review (draft for investors)", "",
            "Prepared by the finance team. Paragraphs are numbered for comments.", ""]
    for i, (t, wrong, right) in enumerate(P, 1):
        text.append(f"**P{i}.** {t}")
        text.append("")
    open(os.path.join(HERE, "files", "investor_memo.md"), "w").write("\n".join(text))
    key = [{"paragraph": f"P{i}", "right": right} for i, (t, wrong, right) in enumerate(P, 1) if wrong]
    json.dump({"wrong": key, "paragraphs": len(P)}, open(os.path.join(HERE, "key.json"), "w"), indent=1)
    return key


if __name__ == "__main__":
    for k in write():
        print(k)
