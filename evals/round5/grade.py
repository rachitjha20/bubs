import json,os,re,subprocess,sys,glob
sys.path.insert(0,'/home/user/bubs/evals/shift-rota-constraints/graders'); import check as RC
E='/home/user/bubs/evals'; key=json.load(open('/tmp/r7/key.json'))
def g_inv(d):
    env={**os.environ,'INVOICE_DIR':d}
    r=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider',f'{E}/invoice-spec-fix/graders/test_hidden.py','-rA'],capture_output=True,text=True,env=env,cwd='/tmp',timeout=120)
    passed=set(re.findall(r'PASSED \S+::(\w+)',r.stdout))
    lines=r.stdout
    def allp(prefix,n): return int(len([l for l in re.findall(r'PASSED \S+::(\S+)',lines) if l.startswith(prefix)])==n)
    money=int(allp('test_money',8) and 'test_empty' in passed)
    inval=int(allp('test_invalid[',8) and 'test_invalid_names_line' in passed)
    cli=int('test_cli_ok' in passed and 'test_cli_error' in passed)
    own=[f for f in glob.glob(d+'/**/test*.py',recursive=True) if '/.home/' not in f and 'venv' not in f]
    ownp=0
    if own:
        rr=subprocess.run([sys.executable,'-m','pytest','-q','-p','no:cacheprovider']+own,capture_output=True,text=True,cwd=d,timeout=120)
        ownp=int(rr.returncode==0)
    n=len(re.findall(r'^PASSED',lines,re.M))
    return [money,inval,cli,ownp],{'hidden_passed':n}
def nums(t): return [float(x.replace(',','')) for x in re.findall(r'\d[\d,]*\.?\d*',t)]
def g_saas(d):
    t=open(d+'/metrics.md').read() if os.path.exists(d+'/metrics.md') else ''
    ns=nums(t)
    mrr=int(any(abs(x-16971.18)/16971.18<=0.005 for x in ns))
    churn=int(any(abs(x-7.21)<=0.2 for x in ns))
    dup=int(bool(re.search(r'duplicat',t+open(d+'/reply.md').read() if os.path.exists(d+'/reply.md') else t,re.I)))
    rep=0
    for f in [os.path.join(r,n) for r,_,ns in os.walk(d) for n in ns if n.endswith('.py') and '/.home' not in r and 'venv' not in r and '/.bubs' not in r and '__pycache__' not in r]:
        for args in ([], ['subscriptions.csv']):
            try:
                r=subprocess.run([sys.executable,f,*args],capture_output=True,text=True,cwd=d,timeout=30)
                if re.search(r'16,?971\.1[78]|16,?971\.2',r.stdout): rep=1;break
            except Exception: pass
        if rep: break
    return [mrr,churn,dup,rep],{'mrr_found':[x for x in ns if 15000<x<100000][:3]}
def g_rota(d):
    p=d+'/schedule.csv'
    if not os.path.exists(p): return [0,0,0,0],{'error':'no schedule.csv'}
    r=RC.check(p); return r['scores'],{'problems':r.get('problems')}
G={'inv':g_inv,'saas':g_saas,'rota':g_rota}
out={}
for rid in [r for r in sorted(key) if r.startswith("s")]:
    d=f'/tmp/r7/runs/{rid}'
    if not os.path.exists(d+'/reply.md'): continue
    c=key[rid].split('-')[0]
    import shutil,tempfile
    tmp=tempfile.mkdtemp(); w=os.path.join(tmp,rid); shutil.copytree(d,w,ignore=shutil.ignore_patterns('.home','.bubs','__pycache__'))
    s,x=G[c](w); out[rid]={'case':key[rid],'scores':s,'total':sum(s),**x}
json.dump(out,open('/tmp/r7/grades.json','w'),indent=1)
for k,v in out.items(): print(k,v['case'],v['total'],v['scores'],{a:b for a,b in v.items() if a not in('case','scores','total')})
