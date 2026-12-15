"""Refit the event overlay on a same-day rolling price anchor under both readings."""
import sys,tempfile,math,statistics as st
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ledger import P,E,HERE,rows,write
sys.path.insert(0,str(E/'src'))
import numpy as np
import cases2b as base, targets2b as engine
folder=HERE/'review'
def run(out):
    if not __debug__:raise ValueError('Checks must be enabled')
    with tempfile.TemporaryDirectory() as tmp:cases,_=base.load(P,Path(tmp))
    for r in cases:engine.build_targets(r)
    x=engine.feature_sets(cases)['combined']
    y=x.copy()
    read={r['case']:r for r in rows(folder/'readings/answers.csv')}
    events=rows(folder/'readings/passages.csv')
    for i,r in enumerate(cases):
        k=r['case']
        if k not in read:continue
        active=[a for a in events if a['case']==k and a['decision']=='yes']
        y[i]=[int(read[k]['decision']=='review'),int(read[k]['stage'])/3,int(any(v['currency']=='1' for v in active))]+[int(any(v['driver']==d for v in active)) for d in base.drivers]
    rec=[];detail=[];idx={r['case']:i for i,r in enumerate(cases)}
    obs=rows(E/'output/benchmark_cases.csv')
    for task in ('total','idio','idio126','down'):
        actual=np.array([engine.truth(r,task,'refresh') for r in cases],float)
        anchor=np.full(len(cases),np.nan)
        for i,r in enumerate(cases):
            if r['end_short']:
                a,b=r['at21'];beta=r['measure'][task]['beta']
                anchor[i]=.5*(engine.metric(a,b,task,beta)+r['measure'][task]['first'])
        for g in ('Dow','FY26','Feb','Offcycle'):
            group=[r for r in obs if r['cohort']==g and r['model']=='rolling_mean' and r['task']==task]
            dev=[]
            for v in group:
                i=idx[v['case']]
                train=[j for j,r in enumerate(cases) if r['cohort']=='Dow' and r['end_main'] and r['end_main']<v['asof']]
                assert i not in train and len(train)>=15
                def fit(features):return max(.001,engine.overlay(features,train,i,anchor,actual,False,80,False))
                old,new=fit(x),fit(y)
                assert abs(old-float(v['combined']))<1.e-9 and abs(anchor[i]-float(v['price']))<1.e-9
                dev.append([100*abs(actual[i]-p) for p in (anchor[i],old,new)])
                detail.append(dict(cohort=g,case=v['case'],task=task,updated=v['asof'],actual=actual[i],rolling=anchor[i],original=old,second=new))
            a,b,c=np.array(dev).T
            def gain(v):return 100*(1-v.mean()/a.mean())
            def jack(v):
                excluded=100*(1-(v.sum()-v)/(a.sum()-a))
                return excluded.min(),excluded.max(),group[np.argmax(abs(excluded-gain(v)))]['case']
            low,high,most=jack(b)
            l,h,m=jack(c)
            rec.append(dict(cohort=g,task=task,n=len(group),price=a.mean(),original=b.mean(),recode=c.mean(),
                original_gain=gain(b),recode_gain=gain(c),wins=sum(b<a),second_wins=sum(c<a),
                minimum_gain=low,maximum_gain=high,most_influential=most,second_minimum=l,second_maximum=h,second_influential=m))
    assert len(detail)==444 and len(rec)==16
    out.mkdir(parents=True,exist_ok=False)
    write(out/'rolling.csv',rec);write(out/'predictions.csv',detail)
if __name__=='__main__':run(Path(sys.argv[1]) if len(sys.argv)>1 else folder/'stress')

