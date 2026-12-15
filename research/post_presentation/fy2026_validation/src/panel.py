"""Lock the old panel, recheck the annual sections and reconstruct strictly dated inputs."""
from pathlib import Path
import numpy as np
from datetime import datetime
import re,csv,sys,json,math,hashlib,runpy,contextlib,io
from bisect import bisect_left,bisect_right
from functools import lru_cache
ROOT=Path(__file__).resolve().parents[1]
IN=ROOT/'inputs'
T0='2026-12-11'
KEYS=('yes','unresolved','fin','amount','adverse')
def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,rr):
    with p.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rr[0]));w.writeheader();w.writerows(rr)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(x,msg='Integrity check failed'):
    if not x:raise ValueError(msg)
def v(g,key):return np.array([float(i[key]) for i in g])
def keyed(p,k='case'):return {x[k]:x for x in read(p)}
def sd(r):return np.std(r,ddof=1)*math.sqrt(252)
def wins(r):
    m=np.median(r);d=np.median(abs(r-m))*2.5*1.4826
    return sd(np.clip(r,m-d,m+d))
def check_inputs(p):
    lock=IN/'evidence_lock.json'
    need(sha(lock)=='d04aedf6099d027795bfaab959cf9032d47996299d62ac6ec3fbf8dd8789a63a')
    need(sha(ROOT/'MODEL_PLAN.md')=='764979cfc80c9b4996e994ba5c9693d239deb564d476a74d3d598a880224ae86')
    for f,h in json.loads(lock.read_text()).items():need(sha(ROOT/f)==h,f)
    for f,h in json.loads((IN/'lock.json').read_text()).items():need(sha(ROOT/'PROTOCOL.md' if f=='protocol' else p/f)==h,f)
    for r in read(IN/'prices/manifest.csv'):need(sha(IN/'prices'/(r['ticker']+'.csv'))==r['adjusted_sha'])
    originals=json.loads((p/'post_presentation/volatility_review/output/checks.json').read_text())
    for file,h in originals['price_history'].items():need(sha(p/'research/local_inputs'/file)==h,file)
    need(len(read(IN/'universe.csv'))==30)
def get_flags(p,r,TERMS,check):
    folder=IN/'readings'/r['ticker'];early=p/r['prior_file'];late=ROOT/r['new_file']
    need(sha(early)==r['prior_sha'] and sha(late)==r['sha256'])
    with contextlib.redirect_stdout(io.StringIO()):check(early,late,folder)
    rec=read(folder/'candidates.csv')
    k=next(i for i in ['yes','review','no'] if any(x['decision']==i for x in rec))
    need(k==(folder/'filing_decision.txt').read_text().strip())
    quotes=[x['later_anchor'] for x in rec if x['decision']=='yes']
    def test(pattern):return int(any(pattern.search(x) if hasattr(pattern,'search') else re.search(pattern,x,re.I) for x in quotes))
    return dict(label=k,yes=int(k=='yes'),unresolved=int(k=='review'),fin=test(TERMS),
        amount=test(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)'),
        adverse=test(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b'))
def market(x,calendar,stocks,spy):
    filed=x['filed'];j=bisect_left(calendar,filed);q=bisect_right(calendar,filed)
    earlier=calendar[j-253:j];days=calendar[q-1:q+63]
    need(len(earlier)==253 and earlier[-1]<filed and days[0]<=filed<days[1])
    need(all(d in stocks and stocks[d]>0 and spy[d]>0 for d in earlier+days),x['case'])
    r=dict(last_pre=earlier[-1],n_sessions=len(days)-1,
           start_short=days[1],end_short=days[21] if len(days)>21 else '',
           start_long=days[22] if len(days)>22 else '',end_main=days[63] if len(days)>63 else '',
           short='',medium='')
    hist={};future={}
    for pre,ser in [('f',stocks),('m',spy)]:
        z=np.diff(np.log([ser[d] for d in earlier]));hist[pre]=z
        post=np.diff(np.log([ser[d] for d in days]));future[pre]=post
        for look in (5,21,63,252):r[pre+'v'+str(look)]=sd(z[-look:])
        for look in (63,126):r[pre+'win'+str(look)]=wins(z[-look:])
        s=z[-63:]
        r[pre+'med252']=np.median([sd(u) for u in np.split(z,12)])
        r[pre+'drop63']=sd(np.delete(s,np.argmax(abs(s))))
        r[pre+'abs63']=abs(s).mean()*math.sqrt(math.pi*126)
        r[pre+'bipower']=math.sqrt(126*math.pi*np.mean(abs(s[1:]*s[:-1])))
        r[pre+'ret21']=z[-21:].sum();r[pre+'ret63']=s.sum();r[pre+'jump']=max(abs(z[-21:]))
    for look in [63,252]:
        m=hist['m'][-look:];s=hist['f'][-look:];beta=np.cov(s,m)[0,1]/np.var(m,ddof=1)
        r['beta'+str(look)]=beta;r['idio'+str(look)]=sd(s-beta*m)
    if r['end_short']:
        r['short']=sd(future['f'][:21])-sd(future['m'][:21])-r['fv63']+r['mv63']
    if r['end_main']:r['medium']=sd(future['f'][21:])
    return r
def load(p,out):
    check_inputs(p)
    s=p/'post_presentation';old=s/'volatility_review'
    sys.path.insert(0,str(s/'decision_study/src'))
    from tableio import typed
    from forecasting import basis
    e=typed(s/'decision_study/data/events.csv');grid=typed(s/'decision_study/data/grid.csv')
    ft=keyed(s/'evidence_lab/inputs/features.csv')
    terms=runpy.run_path(str(p/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    check=runpy.run_path(str(p/'skills/filing-risk-review/check_evidence.py'))['check']
    @lru_cache(None)
    def series(name):
        raw=read(name);d={x['date']:float(x['adjusted_close']) for x in raw}
        need(len(raw)==len(d) and sorted(d)==list(d) and min(d.values())>0,str(name))
        return d
    vix={datetime.strptime(r['DATE'],'%m/%d/%Y').date().isoformat():float(r['CLOSE']) for r in read(old/'local_inputs/VIX_History.csv')}
    folder=p/'research/local_inputs';local=IN/'prices'
    previous=series(folder/'SPY.csv');latest=series(local/'SPY.csv')
    calendar=sorted(set(previous)|set(latest))
    base_sources={r['ticker']:r['source'] for r in e}
    original={r['case']:r for r in read(old/'output/predictions.csv') if r['task']=='short' and r['mode']=='rolling'}
    history=[];cases=[];validation=[]
    for i,z in enumerate(e):
        need(z['case'] in ft)
        x=dict(z,**{k:int(ft[z['case']][k]) for k in KEYS})
        x['vix']=vix[z['last_pre']];x['old']=True
        if z['case'] in original:
            m=market(z,calendar,series(folder/z['source']),previous)
            vals=[abs(z[q]-m[q]) for q in m if q in z and not isinstance(m[q],str)]
            need(max(vals)<1e-8,z['case'])
            validation.append(dict(case=z['case'],max_difference=max(vals),n=len(vals)))
        history.append(x)
    for r in read(IN/'sources.csv'):
        t=r['ticker'];yr=int(r['year_for_new_filing'])
        dt=r['current_filed']
        loc=local/(t+'.csv')
        source=loc if loc.exists() else folder/base_sources[t]
        issuer=series(source)
        spy=latest if max(issuer)>max(previous) else previous
        x=dict(case=t+'@'+dt,ticker=t,filed=dt,issuer_fy=yr,old=False,fallback=0,source=source.name,
               **get_flags(p,r,terms,check))
        x.update(market(x,calendar,issuer,spy))
        x['vix']=vix[x['last_pre']]
        need(x['case'] not in ft and x['filed'] not in [z['filed'] for z in history if z['ticker']==t])
        cases.append(x)
    need(len(cases)==11 and len(history)==119 and len(validation)==49)
    write(out/'old_price_checks.csv',validation)
    keys=['case','ticker','issuer_fy','filed','last_pre','n_sessions','start_short','end_short','start_long','end_main','source','label',*KEYS,'vix']
    write(out/'eligibility.csv',[{k:r[k] for k in keys} for r in cases])
    X=np.stack([basis(z,False) for z in grid]);y=np.log(v(grid,'medium'))
    end=np.array([a['end_main'] for a in grid]);prices={}
    for r in history+cases:
        r['reference']=0.;r['mref']=r['fv63']
        r['price']=0. if r['fallback'] else r['fwin126']-r['mwin126']-r['fv63']+r['mv63']
        r['p63']=0. if r['fallback'] else r['fwin63']-r['mwin63']-r['fv63']+r['mv63']
        r['p252']=0. if r['fallback'] else r['fmed252']-r['mmed252']-r['fv63']+r['mv63']
        r['blend63']=(r['price']+r['p63'])/2;r['blend252']=(r['price']+r['p252'])/2
        a=end<r['filed'];need(max(end[a])<r['filed'])
        Z=X[a];mu=Z.mean(0);std=Z.std(0);std[std<1e-8]=1
        Z=(Z-mu)/std;w=np.linalg.solve(Z.T@Z+60*np.eye(Z.shape[1]),Z.T@(y[a]-y[a].mean()))
        r['mprice']=r['fv63'] if r['fallback'] else np.exp(y[a].mean()+((basis(r,False)-mu)/std)@w)
    return history,cases

