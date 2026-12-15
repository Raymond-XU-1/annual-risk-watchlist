"""Frozen inputs, including external pairs for which no event screen exists."""
from pathlib import Path
import sys,hashlib,csv,tempfile,math,json,datetime as dt
from bisect import bisect_right
from collections import Counter,defaultdict
import numpy as np
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent))
from ledger import rows,write,digest,P,POST,E,T,F,HERE,CUT
sys.path.insert(0,str(E/'src'))
import cases2b as src, targets2b as eng
OUT=D/'results'
def check(a,b):
    assert math.isfinite(float(a)) and abs(float(a)-float(b))<1e-8,(a,b)
def metric(x,target):
    return float(np.std(x,ddof=1)*math.sqrt(252) if target=='total' else np.sqrt(252*np.mean(np.minimum(x,0.)**2)))
def tape(r):
    if r['cohort']=='History':
        import market
        return market.prices(T/'inputs/prices'/(r['ticker']+'.csv')),market.prices(P/'research/local_inputs/SPY.csv')
    return src.series_for(P,r)
def load():
    assert digest(D/'DESIGN.md')==(D/'design.sha256').read_text().split()[0]
    with tempfile.TemporaryDirectory() as tmp:
        cases,grid=src.load(P,Path(tmp))
        import market
        _,_,outside,_,_,_=market.get(P,Path(tmp))
    vix={dt.datetime.strptime(r['DATE'],'%m/%d/%Y').date().isoformat():float(r['CLOSE'])/100
        for r in rows(POST/'volatility_review/local_inputs/VIX_History.csv')}
    dates=sorted(set(market.prices(P/'research/local_inputs/SPY.csv'))|set(market.prices(F/'inputs/prices/SPY.csv')))
    assert dates[-1]==max(vix)==CUT and len(grid)==1764
    ids={r['case'] for r in cases}
    assert len(ids)==186
    extras=[];dropped=[]
    for r in outside:
        if r['case'] in ids:continue
        if r['status']!='verified pair' or not r['end_main']:
            dropped.append(dict(case=r['case'],reason=r['status'] if r['status']!='verified pair' else 'Incomplete outcome'))
            continue
        assert 'text' in r and 'yes' not in r and r['filed']<'2026-01-01'
        r.update(cohort='History',score=True)
        stock,spy=tape(r)
        a=bisect_right(dates,r['filed'])
        b=bisect_right(dates,r['last_pre'])
        def changes(ds):
            return np.diff(np.log([[s[d] for d in ds] for s in (stock,spy)]))
        r['pre']=changes(dates[b-127:b]);r['post']=changes(dates[a-1:a+63])
        r['at21']=changes(dates[a+20-63:a+21])
        check(metric(r['pre'][0,-63:],'total'),r['fv63'])
        extras.append(r)
    seen=set();covered=cases+extras
    for r in covered+grid:
        if r['cohort']!='Grid':
            assert r['case'] not in seen
            seen.add(r['case'])
        if not r['end_main']:
            assert r['cohort'] not in ('Dow','Grid','Feb')
            dropped.append(dict(case=r['case'],reason='Incomplete outcome'));continue
        stock,spy=tape(r)
        end=bisect_right(dates,r['end_short'])
        ds=dates[end-127:end]; assert ds[-1]==r['end_short'] and len(ds)==127
        r['recent']=np.diff(np.log([[a[d] for d in ds] for a in (stock,spy)]))
        assert np.max(abs(r['recent'][:,-63:]-r['at21']))<1e-11
        assert np.max(abs(r['recent'][:,-21:]-r['post'][:,:21]))<1e-11
        m=dates[end:end+42];assert m[0]==r['start_long'] and m[-1]==r['end_main']
        assert r['last_pre']<r['filed']<r['end_short']<r['start_long']<r['end_main']
        r['days']=m
        r['v0']=vix[r['last_pre']];r['v21']=vix[ds[-1]]
        check(r['vix']/100,r['v0'])
        r['truth']={k:metric(r['post'][0,21:],k) for k in ('down','total')}
        check(r['medium'],r['truth']['total'])
    complete=[z for z in covered if z['end_main']]
    hist=[z for z in complete if z['cohort']=='Dow']
    assert len(hist)==119 and sum(int(r['score']) for r in hist)==49
    assert {z['ticker'] for z in hist}.isdisjoint({z['ticker'] for z in complete if z['cohort'] in ('Feb','History','Offcycle')})
    return complete,grid,dropped
if __name__=='__main__':
    rec,grid,drop=load()
    print(Counter(z['cohort'] for z in rec if z['score']),len(grid),len(drop),min(r['end_main'] for r in grid),max(r['end_main'] for r in grid))
    print(min(sum(x['end_main']<r['filed'] for x in rec if x['cohort']=='Dow') for r in rec if r['score']))

