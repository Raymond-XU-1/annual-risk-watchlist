"""Score locked, partially elapsed windows with later adjusted-close histories. No fitting."""
from pathlib import Path
import sys,math,statistics as st,datetime as dt
if not __debug__:raise RuntimeError('Do not disable checks.')
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here/'src'))
from sections import sha,read,write
from recheck2b import forward

def prices(file):
    records=read(file)
    p={z['date']:float(z['adjusted_close']) for z in records}
    assert len(p)==len(records) and list(p)==sorted(p) and p
    assert all(0<x<math.inf for x in p.values()) and all(dt.date.fromisoformat(d).weekday()<5 for d in p)
    return p

def run(root,locked,folder,save):
    assert not save.exists(), 'Choose a new file.'
    file=locked/'pending.csv'
    assert sha(file.read_bytes())==(locked/'pending.sha256').read_text().split()[0]
    items=read(file);models=list(items[0])[list(items[0]).index('simple'):-1]
    assert len(models)==27 and len(items)==72
    old=root/'post_presentation/fy2026_validation/inputs/prices'
    other=root/'post_presentation/forecast_transfer/inputs/new_prices'
    def match(old_series,new_series,fd):
        ds=[d for d in old_series if d<fd][-127:]+[d for d in old_series if d>=fd]
        assert [d for d in new_series if ds[0]<=d<=ds[-1]]==ds
        gaps=[math.log(old_series[d]/new_series[d]) for d in ds]
        assert max(abs(a-b) for a,b in zip(gaps,gaps[1:]))<.00025, 'Adjusted returns no longer agree.'
    prev=prices(old/'SPY.csv');m=prices(folder/'SPY.csv')
    cuts={}
    for rec in items:
        t=rec['ticker'];d=rec['filed']
        if t in cuts:continue
        name=t+'.csv'
        path=(old if rec['cohort']=='FY26' else other)/name
        s=prices(folder/name)
        match(prev,m,d);match(prices(path),s,d)
        assert [a for a in s if a>=d]==[a for a in m if a>=d]
        cuts[t]=forward(s,m,d)
    rows=[]
    for r in items:
        a=cuts[r['ticker']](r['task'],r['window'])
        if a:
            start,last,y=a
            assert start>r['origin'] and last>'2026-12-11'
        for model in models:
            pr=float(r[model])
            binary=r['task'].startswith('spike')
            rows.append(dict(case=r['case'],task=r['task'],window=r['window'],origin=r['origin'],model=model,
                forecast=pr,as_of=max(m),status='complete' if a else 'pending',end=last if a else '',
                actual=y if a else '',metric='Brier' if binary else 'absolute_error_pp',
                loss=((pr-y)**2 if binary else abs(pr-y)*100) if a else ''))
    write(save,rows)
    print(sum(bool(z['end']) for z in rows)//len(models),'completed of',len(items),'locked windows')

if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: python3 -B score_pending.py PRICE_FOLDER NEW_RESULTS.csv')
    run(here.parents[1],here/'output',Path(sys.argv[1]),Path(sys.argv[2]))
