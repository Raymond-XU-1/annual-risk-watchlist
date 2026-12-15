"""Construct dated features from the verified filing panel and from Cboe closing histories."""
from files import *
from datetime import date,datetime,timedelta
import numpy as np
from functools import lru_cache
from bisect import bisect_left, bisect_right
from math import sqrt, log, exp
import sys,re
split='2025-01-01'
tasks=['short','medium','update']
level=lambda t:'short' if t=='short' else 'medium'
end=lambda t:'end_short' if t=='short' else 'end_main'
origin=lambda t:'end_short' if t=='update' else 'filed'
def cutoff(d,mode):
    if mode=='frozen':return min(split,d)
    if mode=='gap30':return (date.fromisoformat(d)-timedelta(days=30)).isoformat()
    return d

def prepare(p,out):
    raw=p/'post_presentation/decision_study/data'
    e=location(p)
    sys.path.insert(0,str(raw.parent/'src'))
    from tableio import typed
    rows=typed(raw/'events.csv');grid=typed(raw/'grid.csv')
    assert len(rows)==119 and len(grid)==1764
    src=keyed(e/'inputs/features.csv')

    alt=keyed(out/'adjudication.csv')
    issues=read(out/'evidence.csv')
    sys.path.insert(0,str(p/'batch/results/agent_evidence_20261123'))
    from experiment import TERMS
    fields=['yes','unresolved','fin','amount','adverse']
    for r in rows:
        k=r['case'];v=src[k]
        r['a_lab']=alt[k]['alternative'] if k in alt else r['label']
        for key in fields:
            r[key]=float(v[key])
            r['a_'+key]=r[key]
        if r['label']!=r['a_lab']:
            quotes=[z['later_anchor'] for z in issues if z['case']==k and z['decision']=='yes']
            assert bool(quotes)==(r['a_lab']=='yes')
            r['a_yes']=float(bool(quotes));r['a_unresolved']=float(r['a_lab']=='review')
            r['a_fin']=float(any(TERMS.search(q) for q in quotes))
            r['a_amount']=float(any(re.search(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)',q,re.I) for q in quotes))
            r['a_adverse']=float(any(re.search(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b',q,re.I) for q in quotes))
        assert bool(r['yes'])==(r['label']=='yes')
        assert bool(r['unresolved'])==(r['label']=='review')
        r['activity']=np.log1p(1000*r['novelty'])
        r['order']=np.log1p(100*float(v['order']))
        r['quarter']=r['filed'][:4]+'Q'+str((int(r['filed'][5:7])-1)//3+1)
        r['ready']=sum(z['filed']<r['filed'] for z in rows)>=8
    assert sum(z['ready'] for z in rows)==111
    opts={}
    for name in ('VIX','VIX3M'):
        data=read(HERE/'local_inputs'/(name+'_History.csv'))
        tab={datetime.strptime(z['DATE'],'%m/%d/%Y').date().isoformat():float(z['CLOSE'])/100 for z in data}
        assert len(tab)==len(data) and min(tab.values())>0
        opts[name]=tab
    folder=p/'research/local_inputs'
    session=[r['date'] for r in read(folder/'sessions.csv')]
    @lru_cache(None)
    def prices(file):
        rr=read(folder/file)
        return {r['date']:float(r['adjusted_close']) for r in rr}
    def vol(r):return float(np.std(r,ddof=1)*sqrt(252))
    def calc(series,market):
        s=series[-63:];m=market[-63:]
        b=np.cov(s,m)[0,1]/m.var(ddof=1)
        y=series[-126:];x=market[-126:]
        beta=.5*b+.5*np.cov(x,y)[0,1]/x.var(ddof=1)
        iv=s-beta*m
        past=series-beta*market
        med=np.median([vol(a) for a in np.split(past[-252:],12)])
        z=series[-126:]
        w=.94**np.arange(len(z)-1,-1,-1);w=w/w.sum()
        return dict(b=beta,res=vol(iv),idmed=med,ew=sqrt(252*w@(z*z)),real=vol(s),
                    neg=sqrt(504*np.mean(np.minimum(0,s)**2)),last21=vol(s[-21:]),last5=vol(s[-5:]),
                    tail=np.max(abs(s))/vol(s),ratio=vol(m))
    logbook=[]
    for r in grid+rows:
        d0=r['last_pre'];d1=r['end_short'];after=r['filed']
        j=bisect_left(session,after);i=bisect_right(session,after)
        prev=session[j-(64 if r['fallback'] else 253):j];fut=session[i-1:i+63]
        assert prev[-1]==d0<after and fut[21]==d1<fut[22]==r['start_long'] and fut[-1]==r['end_main']
        def segment(name):
            s=prices(name)
            v=np.diff(np.log([s[t] for t in prev]))
            if r['fallback']:v=np.tile(v,4)
            return v,np.diff(np.log([s[t] for t in fut]))
        a,b=segment(r['source']);m,n=segment('SPY.csv')
        assert abs(vol(b[21:])-r['medium'])<1e-10
        assert abs(vol(b[:21])-vol(n[:21])-vol(a[-63:])+vol(m[-63:])-r['short'])<1e-10
        r['real_market']=vol(n[21:])
        for prefix,when,stock,bench in [('',d0,a,m),('u_',d1,np.r_[a,b[:21]],np.r_[m,n[:21]])]:
            feat=calc(stock,bench)
            iv=opts['VIX'][when];iv3=opts['VIX3M'][when]
            feat['vix']=iv;feat['v3']=iv3;feat['slope']=log(iv3/iv)
            feat['proxy']=sqrt(max(.0001,(3*iv3**2-iv**2)/2))
            feat['vix_spread']=log(iv/feat['ratio'])
            feat['m_ew']=calc(bench,bench)['ew']
            feat['regime']=float(iv>=.20)
            for k,v in feat.items():r[prefix+k]=float(v)
        logbook.append(dict(case=r['case'],filed=after,original_close=d0,updated_close=d1,start_long=r['start_long'],
            end_long=r['end_main'],previous_vix=r['vix']*100,previous_vix3m=r['v3']*100,updated_vix=r['u_vix']*100,updated_vix3m=r['u_v3']*100))
    write(out/'origin_check.csv',logbook)
    return rows,grid

def ranks(rows,omit=''):
    base=np.array([[v[k] for k in ['assertions','consequence','money','conditional_link','top','mass','density','t','realized_w']] for v in rows])
    out=[]
    for x,r in zip(base,rows):
        prev=base[[q['filed']<r['filed'] and q['ticker']!=omit for q in rows]]
        rk=((prev<x).sum(0)+(prev<=x).sum(0))/(2*len(prev)) if len(prev) else np.full(9,.5)
        score=(rk[:4].mean()+rk[4:7].mean())/2
        if not omit and r['ready']:assert abs(score-r['old_independent_text'])<1e-10
        out.append([score,rk[-2:].mean(),r['activity']])
    return np.array(out)

