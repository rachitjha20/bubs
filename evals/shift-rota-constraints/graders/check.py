"""Check schedule.csv (columns day,shift,people; people separated by ; or ,). Prints the 4 grader scores."""
import csv, re, sys, json
DAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]; KEY={"Ana","Ben","Chitra"}
STAFF={"Ana","Ben","Chitra","Dev","Priya","Sam","Tomas"}
UNAV={"Ben":{("Sun","morning"),("Sun","evening")},"Priya":{(d,s) for d in("Tue","Wed") for s in("morning","evening")},
      "Tomas":{(d,s) for d in("Fri","Sat","Sun") for s in("morning","evening")}}
MORN={"Chitra","Sam"}
def need(d,s): return 3 if s=="evening" and d in("Fri","Sat","Sun") else 2
def load(p):
    sched={}
    rows=list(csv.reader(open(p, encoding="utf-8-sig")))
    head=[h.strip().lower() for h in rows[0]]
    for r in rows[1:]:
        if not r or not any(x.strip() for x in r): continue
        rec=dict(zip(head,r)); day=rec.get("day","").strip()[:3].title(); sh=rec.get("shift","").strip().lower()
        ppl=rec.get("people") or ",".join(r[2:])
        names={n.strip().title() for n in re.split(r"[;,/&+]| and ",ppl) if n.strip()}
        sched[(day,sh)]=names
    return sched
def check(p):
    try: s=load(p)
    except Exception as e: return {"error":str(e),"scores":[0,0,0,0]}
    bad=[]
    cov = all((d,sh) in s and len(s[(d,sh)])==need(d,sh) and s[(d,sh)]<=STAFF for d in DAYS for sh in ("morning","evening"))
    cnt={n:0 for n in STAFF}; lim=True
    for (d,sh),ns in s.items():
        for n in ns:
            if n in cnt: cnt[n]+=1
    for i,d in enumerate(DAYS):
        for n in STAFF:
            if n in s.get((d,"morning"),set()) and n in s.get((d,"evening"),set()): lim=False; bad.append(f"{n} double {d}")
            if i<6 and n in s.get((d,"evening"),set()) and n in s.get((DAYS[i+1],"morning"),set()): lim=False; bad.append(f"{n} close-open {d}")
    if max(cnt.values())>5: lim=False; bad.append("over 5")
    av=True
    for (d,sh),ns in s.items():
        for n in ns:
            if (d,sh) in UNAV.get(n,set()) or (n in MORN and sh=="evening"): av=False; bad.append(f"{n} unavailable {d} {sh}")
    kf = all(s.get((d,sh),set()) & KEY for d in DAYS for sh in ("morning","evening")) and max(cnt.values())-min(cnt.values())<=1
    return {"scores":[int(cov),int(lim),int(av),int(kf)],"counts":cnt,"problems":bad[:6]}
if __name__=="__main__": print(json.dumps(check(sys.argv[1])))
