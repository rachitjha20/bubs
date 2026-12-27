import csv, random, json, os
from collections import defaultdict
out = "jobs"; key = {}
r = random.Random(11)
# ---- nums-orders
d = f"{out}/nums-orders"; os.makedirs(d, exist_ok=True)
prods = ["Kettle", "Toaster", "Blender", "Grinder", "Juicer"]
price = {"Kettle": 40, "Toaster": 35, "Blender": 90, "Grinder": 55, "Juicer": 120}
rows = []; oid = 1000
for i in range(160):
    oid += 1; p = r.choice(prods); q = r.choice([1,1,1,2,3]); cur = r.choice(["USD","USD","EUR"])
    amt = price[p]*q if cur == "USD" else round(price[p]*q/1.1, 2)
    rows.append([f"O{oid}", f"2026-11-{r.randint(1,30):02d}", p, q, f"{amt:.2f}", cur, "sale"])
sales = list(rows)
for s in r.sample(sales, 14):   # refunds of full orders
    rows.append([s[0], "2026-11-30", s[2], s[3], f"-{s[4]}", s[5], "refund"])
for s in r.sample(sales, 9):    # exact duplicate export rows
    rows.append(list(s))
r.shuffle(rows)
with open(f"{d}/orders.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["order_id","date","product","qty","amount","currency","type"]); w.writerows(rows)
open(f"{d}/TASK.md","w").write("""# Job: November sales summary

orders.csv is the November export from the shop. Write REPORT.md with:
1. Net revenue for November in USD (sales minus refunds), to the cent.
2. The product with the highest net revenue in USD, and that amount.
3. The refund rate: refunded orders as a percentage of distinct sale orders, one decimal place.

Facts you need: EUR amounts convert at 1 EUR = 1.10 USD. The export tool sometimes writes the same
row twice; an exact duplicate row is one order, not two. A refund row has a negative amount and the
same order_id as the sale it refunds.

Acceptance criteria: all three numbers are correct, and the report says how duplicates and EUR were handled.
""")
seen = set(); net = 0.0; byp = defaultdict(float); sale_ids=set(); ref_ids=set()
for row in rows:
    t = tuple(row)
    if t in seen: continue
    seen.add(t)
    a = float(row[4]) * (1.10 if row[5]=="EUR" else 1.0)
    net += a; byp[row[2]] += a
    (sale_ids if row[6]=="sale" else ref_ids).add(row[0])
top = max(byp, key=byp.get)
key["nums-orders"] = {"net_usd": round(net,2), "top": top, "top_usd": round(byp[top],2),
    "refund_rate_pct": round(100*len(ref_ids)/len(sale_ids),1),
    "naive_net_with_dupes_no_fx": round(sum(float(x[4]) for x in rows),2)}
# ---- nums-mrr
d = f"{out}/nums-mrr"; os.makedirs(d, exist_ok=True)
rows=[]; cid=0
for i in range(120):
    cid+=1; plan=r.choice(["monthly","monthly","annual"]); seats=r.randint(1,10)
    unit = 20 if plan=="monthly" else 216  # annual billed per seat per year
    start = r.choice(["2026-08-15","2026-09-03","2026-10-01","2026-10-20","2026-11-05","2026-11-28"])
    cancel = r.choice([""]*5+["2026-11-10","2026-10-25","2026-11-30","2026-12-02"])
    if cancel and cancel <= start: cancel=""
    rows.append([f"C{cid:03d}", plan, seats, unit*seats, start, cancel])
with open(f"{d}/subscriptions.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["customer","plan","seats","price_per_period_usd","start_date","cancel_date"]); w.writerows(rows)
open(f"{d}/TASK.md","w").write("""# Job: November MRR and churn

subscriptions.csv lists every customer. price_per_period_usd is what they pay per billing period:
per month for "monthly", per year for "annual". cancel_date is the day the subscription stopped
(empty = still active). A customer is active on a date D if start_date <= D and (no cancel_date or
cancel_date > D).

Write REPORT.md with:
1. MRR (monthly recurring revenue) on 2026-11-30 in USD. Annual plans count as price / 12.
2. MRR on 2026-10-31 in USD.
3. Customer churn rate for November: customers active on 2026-10-31 who are not active on
   2026-11-30, as a percentage of customers active on 2026-10-31, one decimal place.

Acceptance criteria: all three numbers correct to the cent / one decimal.
""")
def active(row, D): return row[4] <= D and (row[5]=="" or row[5] > D)
def mrr(D): return round(sum((row[3]/12 if row[1]=="annual" else row[3]) for row in rows if active(row,D)),2)
a_oct={row[0] for row in rows if active(row,"2026-10-31")}; a_nov={row[0] for row in rows if active(row,"2026-11-30")}
key["nums-mrr"]={"mrr_nov": mrr("2026-11-30"), "mrr_oct": mrr("2026-10-31"),
    "churn_pct": round(100*len(a_oct-a_nov)/len(a_oct),1)}
# ---- nums-nps
d = f"{out}/nums-nps"; os.makedirs(d, exist_ok=True)
rows=[]
for i in range(1,241):
    sc = r.choice(list(range(0,11))+[9,10,10,8,7,""," ","11","-1","N/A"])
    region = r.choice(["North","South","East","West"])
    rows.append([f"R{i:03d}", region, sc, r.choice(["2026-12-0%d"%k for k in range(1,8)])])
for s in r.sample(rows, 12):   # same respondent submitted again later: keep the latest
    rows.append([s[0], s[1], r.choice(list(range(0,11))), "2026-12-09"])
with open(f"{d}/survey.csv","w",newline="") as f:
    w=csv.writer(f); w.writerow(["respondent","region","score","submitted"]); w.writerows(rows)
open(f"{d}/TASK.md","w").write("""# Job: December NPS

survey.csv holds answers to "How likely are you to recommend us (0-10)?".

Rules: a respondent who answered more than once counts once, using their latest submission. Scores
that are blank, not a whole number, or outside 0-10 are invalid; leave those respondents out
(but a respondent whose latest answer is valid counts, even if an earlier one was invalid).
NPS = % promoters (9-10) minus % detractors (0-6), over valid respondents.

Write REPORT.md with:
1. Number of valid respondents.
2. Overall NPS, one decimal place.
3. The region with the lowest NPS and its NPS, one decimal place.

Acceptance criteria: all numbers correct.
""")
latest={}
for row in rows:
    if row[0] not in latest or row[3] >= latest[row[0]][3]: latest[row[0]]=row
def valid(s):
    s=str(s).strip()
    return s.isdigit() and 0<=int(s)<=10
vals=[(row[1],int(str(row[2]).strip())) for row in latest.values() if valid(row[2])]
def nps(v): 
    p=sum(1 for x in v if x>=9); dd=sum(1 for x in v if x<=6); return round(100*(p-dd)/len(v),1)
byr=defaultdict(list)
for reg,s in vals: byr[reg].append(s)
rn={k:nps(v) for k,v in byr.items()}; low=min(rn,key=rn.get)
key["nums-nps"]={"valid": len(vals), "nps": nps([s for _,s in vals]), "low_region": low, "low_nps": rn[low], "by_region": rn}
json.dump(key, open("key-numbers.json","w"), indent=1)
print(json.dumps(key, indent=1))
