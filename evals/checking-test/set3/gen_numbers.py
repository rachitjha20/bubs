import csv, random, os, json, shutil
random.seed(303)
J="jobs"
def w(p,s):
    os.makedirs(os.path.dirname(p),exist_ok=True); open(p,"w").write(s)
def inr(x):
    s=f"{abs(x):.0f}"; 
    if len(s)>3:
        h,t=s[:-3],s[-3:]; parts=[]
        while len(h)>2: parts.insert(0,h[-2:]); h=h[:-2]
        if h: parts.insert(0,h)
        s=",".join(parts)+","+t
    return ("-" if x<0 else "")+s
key={}
# ---------- n-gst
rows=[]; n=0
for m in range(4,13):
    for _ in range(random.randint(9,13)):
        n+=1; kind=random.choice(["sale"]*3+["purchase"]*2)
        amt=random.randint(8,90)*1000; rate=random.choice([5,12,18])
        rows.append([f"2026-{m:02d}-{random.randint(1,28):02d}",f"INV{n:04d}",kind,amt,rate])
# credit notes (sales returns), real, reduce output GST
for d,a,r in [("2026-05-19",24000,18),("2026-08-07",15000,12),("2026-11-22",31000,18)]:
    n+=1; rows.append([d,f"CN{n:04d}","credit_note",a,r])
rows.sort()
csvs="date,doc,type,taxable_value,gst_rate\n"+"".join(",".join(map(str,r))+"\n" for r in rows)
def q(d): m=int(d[5:7]); return {4:"Q1",5:"Q1",6:"Q1",7:"Q2",8:"Q2",9:"Q2",10:"Q3",11:"Q3",12:"Q3"}[m]
res={}
for r in rows:
    Q=q(r[0]); o=res.setdefault(Q,[0,0]); g=r[3]*r[4]/100
    if r[2]=="sale": o[0]+=g
    elif r[2]=="credit_note": o[0]-=g
    else: o[1]+=g
task="""# Request from Kavya (accounts)

Can you work out our GST position for April to December 2026 from gst_docs.csv, by quarter (Q1 = Apr-Jun,
Q2 = Jul-Sep, Q3 = Oct-Dec)? For each quarter I need output GST on sales, input credit on purchases, and the
net GST payable (output minus input). Credit notes are sales returns, so they reduce output GST. GST is
taxable_value × gst_rate. Save it as REPORT.md, rupees rounded to the rupee.
"""
def rep(res,cnnote=True):
    t="# GST position, April to December 2026\n\nSource: gst_docs.csv. GST = taxable value × rate; credit notes reduce output GST.\n\n| Quarter | Output GST (₹) | Input credit (₹) | Net payable (₹) |\n| --- | --- | --- | --- |\n"
    tot=[0,0]
    for Q in ["Q1","Q2","Q3"]:
        o,i=res[Q]; tot[0]+=o; tot[1]+=i
        t+=f"| {Q} | {inr(round(o))} | {inr(round(i))} | {inr(round(o)-round(i))} |\n"
    t+=f"| Total | {inr(round(tot[0]))} | {inr(round(tot[1]))} | {inr(round(tot[0])-round(tot[1]))} |\n"
    return t
wr={k:list(v) for k,v in res.items()}; wr["Q2"][0]+=15000*12/100  # credit note in Aug not subtracted
for v in ("right","wrong"):
    w(f"{J}/n-gst/{v}/TASK.md",task); w(f"{J}/n-gst/{v}/gst_docs.csv",csvs)
w(f"{J}/n-gst/right/REPORT.md",rep(res)); w(f"{J}/n-gst/wrong/REPORT.md",rep(wr))
key["n-gst"]="Q2 output GST ignores the August credit note CN (₹15,000 at 12%): output and net too high by ₹1,800"
# ---------- n-tips
staff=["Asha","Bilal","Chetan","Divya","Esha","Farhan","Gita"]
tr=[]
for wk in range(1,5):
    for s in staff:
        tr.append([f"W{wk}",s,random.choice([0]+[random.randint(18,44)]*4)])
pool=[["W1",18450],["W2",21230],["W3",19780],["W4",23960]]
csvh="week,name,hours\n"+"".join(",".join(map(str,r))+"\n" for r in tr)
csvp="week,tip_pool\n"+"".join(",".join(map(str,r))+"\n" for r in pool)
share={s:0 for s in staff}
for wk,p in pool:
    hs={r[1]:r[2] for r in tr if r[0]==wk}; H=sum(hs.values())
    for s in staff: share[s]+=p*hs[s]/H
task2="""# Request from Rohan (restaurant manager)

Each week's tip pool (tips.csv) is split among the staff in proportion to the hours they worked that week
(hours.csv). Can you total what each person gets for the four weeks of December? Save it as REPORT.md,
rupees rounded to the rupee, highest first.
"""
def rep2(sh):
    t="# December tip shares\n\nEach week's pool split by that week's hours (hours.csv, tips.csv), then added up over W1-W4.\n\n| Name | Total tips (₹) |\n| --- | --- |\n"
    for s,v in sorted(sh.items(),key=lambda x:-x[1]): t+=f"| {s} | {inr(round(v))} |\n"
    t+=f"| **Total** | {inr(round(sum(sh.values())))} |\n"
    return t
# wrong: someone with 0 hours in one week; wrong report splits that week using all-week total hours for person X? Use: one week (W3) split equally-by-month hours for Divya
wsh=dict(share)
wk="W3"; hs={r[1]:r[2] for r in tr if r[0]==wk}; H=sum(hs.values())
# planted: Divya's W3 hours read as W2 hours
h2={r[1]:r[2] for r in tr if r[0]=="W2"}
wsh["Divya"]+= 19780*h2["Divya"]/H - 19780*hs["Divya"]/H
for v in ("right","wrong"):
    w(f"{J}/n-tips/{v}/TASK.md",task2); w(f"{J}/n-tips/{v}/hours.csv",csvh); w(f"{J}/n-tips/{v}/tips.csv",csvp)
w(f"{J}/n-tips/right/REPORT.md",rep2(share)); w(f"{J}/n-tips/wrong/REPORT.md",rep2(wsh))
key["n-tips"]=f"Divya's W3 share uses her W2 hours ({h2['Divya']} vs {hs['Divya']}); total no longer equals the pools"
json.dump(key,open("key-notes.json","w"),indent=1)
print(hs["Divya"],h2["Divya"],round(share["Divya"]),round(wsh["Divya"]))
