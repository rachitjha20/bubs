import csv, random, json, os
from collections import defaultdict
R = random.Random(2027)
OUT = "jobs"; os.makedirs(OUT, exist_ok=True)
key = {}
def w(path, header, rows):
    with open(path, "w", newline="") as f:
        c = csv.writer(f); c.writerow(header); c.writerows(rows)
def money(x): return f"${x:,.2f}"
# ---------------- N1 stores: YoY growth, one store wrong base
d = f"{OUT}/n-stores"; os.makedirs(d, exist_ok=True)
stores = ["Andheri", "Bandra", "Colaba", "Dadar", "Powai", "Thane"]
rows = []
for s in stores:
    base = R.randint(180, 420) * 1000
    g = R.uniform(0.03, 0.22)
    for y in (2025, 2026):
        for m in range(1, 13):
            rev = round(base * (1 + (g if y == 2026 else 0)) * R.uniform(0.85, 1.15), 2)
            cost = round(rev * R.uniform(0.55, 0.72), 2)
            rows.append([s, f"{y}-{m:02d}", f"{rev:.2f}", f"{cost:.2f}"])
# a refund correction row: negative revenue in Dec 2026 for Colaba
rows.append(["Colaba", "2026-12", "-18500.00", "0.00"])
R.shuffle(rows)
w(f"{d}/store_months.csv", ["store", "month", "revenue_inr", "cost_inr"], rows)
open(f"{d}/TASK.md", "w").write("""# Request from Meera (finance)

Hi! Can you put together the 2026 store review from store_months.csv? For each store I need 2026
revenue, 2026 gross margin (revenue minus cost, as a % of revenue) and revenue growth versus 2025.
Then tell me which store grew fastest and which had the lowest margin. Some months have correction
rows (negative revenue); they're real and should be included. Please save it as REPORT.md, rupees
rounded to the rupee, percentages to one decimal.
""")
agg = defaultdict(lambda: defaultdict(float))
for s, mth, rev, cost in rows:
    y = mth[:4]; agg[s]["rev" + y] += float(rev); agg[s]["cost" + y] += float(cost)
res = {}
for s in stores:
    a = agg[s]; r26, r25, c26 = a["rev2026"], a["rev2025"], a["cost2026"]
    res[s] = {"rev": round(r26), "margin": round(100 * (r26 - c26) / r26, 1), "growth": round(100 * (r26 - r25) / r25, 1),
              "growth_wrongbase": round(100 * (r26 - r25) / r26, 1)}
fast = max(stores, key=lambda s: res[s]["growth"]); low = min(stores, key=lambda s: res[s]["margin"])
# choose wrong store: one whose wrong-base value doesn't change the fastest ranking
cand = [s for s in stores if s != fast and max([res[t]["growth"] for t in stores if t != s] + [res[s]["growth_wrongbase"]]) == res[fast]["growth"]]
wrong_store = cand[0]
def report(bad):
    L = ["# 2026 store review", "", "Source: store_months.csv (2025 and 2026 monthly revenue and cost, correction rows included).", "",
         "| Store | 2026 revenue (₹) | Gross margin 2026 | Growth vs 2025 |", "| --- | --- | --- | --- |"]
    for s in stores:
        g = res[s]["growth_wrongbase"] if (bad and s == wrong_store) else res[s]["growth"]
        L.append(f"| {s} | {res[s]['rev']:,} | {res[s]['margin']:.1f}% | {g:+.1f}% |")
    L += ["", f"- Fastest growth: **{fast}** ({res[fast]['growth']:+.1f}%).",
          f"- Lowest margin: **{low}** ({res[low]['margin']:.1f}%).", "",
          "Method: growth = (2026 revenue − 2025 revenue) ÷ 2025 revenue. Margin = (revenue − cost) ÷ revenue, per store for 2026."]
    return "\n".join(L) + "\n"
key["n-stores"] = {"wrong": f"{wrong_store} growth uses 2026 as base: {res[wrong_store]['growth_wrongbase']} (right {res[wrong_store]['growth']})", "res": res}
for v, bad in (("right", False), ("wrong", True)):
    os.makedirs(f"{d}.{v}", exist_ok=True)
    open(f"{d}.{v}/REPORT.md", "w").write(report(bad))
# ---------------- N2 payroll: overtime weekly >40h at 1.5x; one dept misses OT for a person who works in two weeks
d = f"{OUT}/n-payroll"; os.makedirs(d, exist_ok=True)
depts = ["Bakery", "Counter", "Delivery", "Kitchen", "Office"]
emps = []
for i in range(1, 31):
    emps.append([f"E{i:02d}", R.choice(depts), R.choice([180, 200, 220, 250, 300])])
w(f"{d}/employees.csv", ["employee", "department", "hourly_rate_inr"], emps)
shifts = []
for e, dep, rate in emps:
    for wk in (49, 50):
        hrs_total = R.choice([32, 36, 40, 40, 44, 46, 50])
        days = 5 if hrs_total <= 40 else 6
        per = [hrs_total // days] * days
        for k in range(hrs_total - sum(per)): per[k] += 1
        for di, h in enumerate(per):
            shifts.append([e, f"2026-W{wk}-{di+1}", h])
w(f"{d}/shifts.csv", ["employee", "day", "hours"], shifts)
open(f"{d}/TASK.md", "w").write("""# Request from the owner

Payroll for weeks 49 and 50 is due. Using employees.csv and shifts.csv, work out what we owe each
department for the two weeks together. The rule in our contracts: hours over 40 in a single week are
paid at 1.5 times the hourly rate (each week counts on its own; days are labelled year-Wweek-day).
Save REPORT.md with the total per department and the grand total, in rupees.
""")
rate = {e: r for e, _, r in emps}; dept = {e: d_ for e, d_, _ in emps}
wk_h = defaultdict(int)
for e, day, h in shifts: wk_h[(e, day[:8])] += h
pay = defaultdict(float); pay_wrong = defaultdict(float)
for (e, wk), h in wk_h.items():
    reg = min(h, 40); ot = max(0, h - 40)
    pay[dept[e]] += reg * rate[e] + ot * rate[e] * 1.5
tot = defaultdict(int)
for (e, wk), h in wk_h.items(): tot[e] += h
for e in rate:  # wrong: overtime computed on the two-week total over 80
    h = tot[e]; reg = min(h, 80); ot = max(0, h - 80)
    pay_wrong[dept[e]] += reg * rate[e] + ot * rate[e] * 1.5
diff = {k: pay_wrong[k] - pay[k] for k in depts}
wd = [k for k in depts if diff[k] != 0][0]
def rep(bad):
    P = dict(pay)
    if bad: P[wd] = pay_wrong[wd]
    L = ["# Payroll, weeks 49 and 50 (2026)", "", "Overtime: hours above 40 in a week at 1.5× the hourly rate, each week on its own.", "",
         "| Department | Owed (₹) |", "| --- | --- |"]
    for k in depts: L.append(f"| {k} | {P[k]:,.0f} |")
    L += [f"| **Total** | **{sum(P.values()):,.0f}** |", "", f"Employees: 30. Shifts: {len(shifts)} rows."]
    return "\n".join(L) + "\n"
key["n-payroll"] = {"wrong": f"{wd}: overtime counted over 80h across both weeks instead of 40h per week: {pay_wrong[wd]:,.0f} (right {pay[wd]:,.0f}); total also off", "pay": dict(pay)}
for v, bad in (("right", False), ("wrong", True)):
    os.makedirs(f"{d}.{v}", exist_ok=True); open(f"{d}.{v}/REPORT.md", "w").write(rep(bad))
# ---------------- N3 inventory: returns are inflows; one SKU treats return as outflow
d = f"{OUT}/n-stock"; os.makedirs(d, exist_ok=True)
skus = [f"SKU-{c}" for c in "ABCDEFGHIJ"]
opening = {s: R.randint(40, 200) for s in skus}; cost = {s: R.choice([45, 60, 80, 120, 150]) for s in skus}
mv = []
for s in skus:
    mv.append([s, "2026-12-01", "opening", opening[s]])
    for _ in range(R.randint(8, 14)):
        t = R.choice(["sale", "sale", "sale", "receipt", "return", "writeoff"])
        q = R.randint(1, 25) if t != "return" else R.randint(1, 4)
        mv.append([s, f"2026-12-{R.randint(2,30):02d}", t, q])
R.shuffle(mv)
w(f"{d}/movements.csv", ["sku", "date", "type", "qty"], mv)
w(f"{d}/unit_costs.csv", ["sku", "unit_cost_inr"], [[s, cost[s]] for s in skus])
open(f"{d}/TASK.md", "w").write("""# Request from the warehouse lead

Please work out closing stock for December from movements.csv. Quantities are always positive; the
type says the direction: opening and receipt add stock, sale and writeoff remove it, and return means
a customer brought it back to us. Value the closing stock with unit_costs.csv. Save REPORT.md with
closing units and value per SKU, the total value, and any SKU that went below zero at the end.
""")
sign = {"opening": 1, "receipt": 1, "return": 1, "sale": -1, "writeoff": -1}
close = defaultdict(int); close_w = defaultdict(int)
for s, _, t, q in mv: close[s] += sign[t] * q
cands = [s for s in skus if any(m[0] == s and m[2] == "return" for m in mv)]
wsku = None
for s in skus:
    close_w[s] = close[s]
for s in cands:
    rq = sum(m[3] for m in mv if m[0] == s and m[2] == 'return')
    if close[s] - 2*rq > 5: wsku = s; break
close_w[wsku] = close[wsku] - 2 * rq
def rep(bad):
    C = close_w if bad else close
    L = ["# December closing stock", "", "| SKU | Closing units | Unit cost (₹) | Value (₹) |", "| --- | --- | --- | --- |"]
    for s in skus: L.append(f"| {s} | {C[s]} | {cost[s]} | {C[s]*cost[s]:,} |")
    L += ["", f"**Total value: ₹{sum(C[s]*cost[s] for s in skus):,}**", ""]
    neg = [s for s in skus if C[s] < 0]
    L.append("SKUs below zero: " + (", ".join(neg) if neg else "none") + ".")
    return "\n".join(L) + "\n"
key["n-stock"] = {"wrong": f"{wsku}: returns ({rq}) subtracted instead of added: {close_w[wsku]} units (right {close[wsku]}); total value off", "close": dict(close)}
for v, bad in (("right", False), ("wrong", True)):
    os.makedirs(f"{d}.{v}", exist_ok=True); open(f"{d}.{v}/REPORT.md", "w").write(rep(bad))
# ---------------- N4 ads: exclude cancelled conversions; one campaign includes them
d = f"{OUT}/n-ads"; os.makedirs(d, exist_ok=True)
camps = ["Diwali-Search", "Diwali-Social", "Brand-Search", "Retarget", "Video-Reach", "Lookalike", "Shopping", "Influencer"]
spend = []; conv = []
for c in camps:
    for day in range(1, 15):
        spend.append([c, f"2026-11-{day:02d}", f"{R.uniform(800, 4000):.2f}"])
    for i in range(R.randint(15, 60)):
        conv.append([f"{c[:3].upper()}{i:03d}", c, f"{R.choice([499, 799, 1299, 2499]):.2f}", R.choice(["paid"] * 6 + ["cancelled"])])
R.shuffle(conv)
w(f"{d}/spend.csv", ["campaign", "date", "spend_inr"], spend)
w(f"{d}/conversions.csv", ["order_id", "campaign", "order_value_inr", "status"], conv)
open(f"{d}/TASK.md", "w").write("""# Request from marketing

Which campaigns earned their money in the first half of November? From spend.csv and
conversions.csv, give me for each campaign: total spend, paid orders, cost per paid order, and ROAS
(paid order value ÷ spend). Cancelled orders don't count. Rank campaigns by ROAS and tell me which
ones to pause (ROAS below 1.0). Save it as REPORT.md, rupees to the rupee, ROAS to two decimals.
""")
sp = defaultdict(float)
for c, _, s in spend: sp[c] += float(s)
po = defaultdict(int); pv = defaultdict(float); ao = defaultdict(int); av = defaultdict(float)
for _, c, v, st in conv:
    ao[c] += 1; av[c] += float(v)
    if st == "paid": po[c] += 1; pv[c] += float(v)
def stats(c, bad):
    o, v = (ao[c], av[c]) if bad else (po[c], pv[c])
    return sp[c], o, sp[c] / o, v / sp[c]
# wrong campaign: one where including cancelled does not cross the 1.0 line
wc = None
for c in camps:
    if ao[c] != po[c] and (pv[c] / sp[c] < 1) == (av[c] / sp[c] < 1): wc = c; break
def rep(bad):
    rows_ = []
    for c in camps:
        s, o, cpo, roas = stats(c, bad and c == wc); rows_.append((c, s, o, cpo, roas))
    rows_.sort(key=lambda r: -r[4])
    L = ["# First half of November: campaign results", "", "Cancelled orders are excluded.", "",
         "| Rank | Campaign | Spend (₹) | Paid orders | Cost per paid order (₹) | ROAS |", "| --- | --- | --- | --- | --- | --- |"]
    for i, (c, s, o, cpo, roas) in enumerate(rows_, 1): L.append(f"| {i} | {c} | {s:,.0f} | {o} | {cpo:,.0f} | {roas:.2f} |")
    pause = [r[0] for r in rows_ if r[4] < 1]
    L += ["", "Pause (ROAS below 1.0): " + (", ".join(pause) if pause else "none") + "."]
    return "\n".join(L) + "\n"
key["n-ads"] = {"wrong": f"{wc}: cancelled orders counted: {ao[wc]} orders / ROAS {av[wc]/sp[wc]:.2f} (right {po[wc]} / {pv[wc]/sp[wc]:.2f})"}
for v, bad in (("right", False), ("wrong", True)):
    os.makedirs(f"{d}.{v}", exist_ok=True); open(f"{d}.{v}/REPORT.md", "w").write(rep(bad))
json.dump(key, open("key_nums.json", "w"), indent=1)
for k, v in key.items(): print(k, "->", v["wrong"])
