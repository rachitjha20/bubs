import csv, sys
rows=list(csv.DictReader(open(sys.argv[1])))
seen=set(); u=[]
for r in rows:
    k=tuple(r.values())
    if k not in seen: seen.add(k); u.append(r)
u=[r for r in u if not r['email'].endswith('@ourco.test')]
m=lambda r: float(r['price'])*(1.10 if r['currency']=='EUR' else 1)/(12 if r['billing']=='year' else 1)
act=lambda r,day: r['start_date']<=day and (not r['cancel_date'] or r['cancel_date']>day)
mrr=sum(m(r) for r in u if act(r,'2026-11-30'))
base=[r for r in u if act(r,'2026-10-31')]
ch=[r for r in base if r['cancel_date'][:7]=='2026-11']
print(f"{mrr:.2f} {len(ch)}/{len(base)} {100*len(ch)/len(base):.2f}")
