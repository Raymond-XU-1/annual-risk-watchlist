"""Cross-check a frozen source-only reading, without replacing any decision."""
import subprocess,shutil,tempfile,sys,statistics as st
from lock import *
from collections import Counter
R=base/'readings'
post=p/'post_presentation'; ext=post/'risk_extensions'
def join(out):
    out.mkdir(exist_ok=False,parents=True)
    for line in (R/'frozen.sha256').read_text().splitlines():
        h,name=line.split('  ');assert sha((R/name).read_bytes())==h
    with tempfile.TemporaryDirectory() as tmp:
        # Validate in an isolated copy to leave the original blind packet available to a human.
        tmp=Path(tmp);fy=tmp/'fy'
        shutil.copytree(post/'fy2026_validation',fy,ignore=shutil.ignore_patterns('output','responses','__pycache__'))
        for t in [r['ticker'] for r in read(packet/'manifest.csv')]:
            shutil.copytree(R/t,fy/'blind_review/responses'/t)
        subprocess.run([sys.executable,'-B',str(fy/'src/second_reader.py'),str(out/'fiscal_check'),'--project',str(p)],check=True,stdout=subprocess.DEVNULL)
        create(tmp/'recheck')
        assert (tmp/'recheck/frozen.sha256').read_bytes()==(R/'frozen.sha256').read_bytes()
    sys.path.insert(0,str(ext/'src'))
    import cases2b,targets2b as engine,numpy as np
    with tempfile.TemporaryDirectory() as tmp:
        cases,grid=cases2b.load(p,Path(tmp))
    for r in cases+grid: engine.build_targets(r)
    idx={r['case']:i for i,r in enumerate(cases)}
    alt={row['case']:row for row in read(R/'answers.csv')}
    detail=read(R/'passages.csv')
    labels={r['case']:r for r in read(ext/'output/filings.csv')}
    hd=next(r for r in read(post/'fy2026_validation/output/eligibility.csv') if r['ticker']=='HD')
    labels[hd['case']]=dict(hd,stage='',cohort='Control')
    check={r['ticker']:r for r in read(out/'fiscal_check/agreement.csv')}
    complete=[];asread=engine.feature_sets(cases)['combined'].copy()
    flags=[]
    # Interpretive comments are supplied separately. No saved labels enter the forecast.
    import csv
    with (base/'comparison/comparison.csv').open(encoding='utf-8-sig') as src:
        notes = {v['ticker']:v['issues'] for v in csv.DictReader(src)}

    for key,z in alt.items():
        a=labels[key];t=z['ticker'];decision=z['decision'];same=int(decision==a['label'])
        if t in check:
            assert int(check[t]['agreement'])==same and check[t]['other']==decision
        events=[v for v in detail if v['case']==key and v['decision']=='yes']
        group=[max([0]+[int(v['stage']) for v in events if v['driver']==d]) for d in cases2b.drivers]
        dollars=int(any(int(v['currency']) for v in events))
        old=','.join(d for d in cases2b.drivers if int(a.get(d) or 0))
        new=','.join(d for d,v in zip(cases2b.drivers,group) if v)
        if key in idx:
            c=cases[idx[key]]
            c.update(yes=int(decision=='yes'),unresolved=int(decision=='review'),full=[max(group),dollars]+group)
        issue=notes[t]
        complete.append(dict(case=key,ticker=t,cohort=a['cohort'],original=a['label'],second=decision,agree=same,original_stage=a['stage'],second_stage=z['stage'],
            original_driver=old,second_driver=new,issues=issue,metric=z['metric'],anchors=z['exact_anchors']))
    csvwrite(out/'comparison.csv',complete)
    assert len(complete)==16 and sum(r['agree'] for r in complete)==14
    keys=['yes','no','review'];matrix=[]
    for ds,g in [('all',complete),('eligible_panel',[x for x in complete if x['cohort']!='Control']),('FY26',[x for x in complete if x['cohort']=='FY26'])]:
        m=Counter((x['original'],x['second']) for x in g)
        expected=sum(sum(x['original']==q for x in g)*sum(x['second']==q for x in g) for q in keys)/len(g)**2
        obs=sum(x['agree'] for x in g)/len(g)
        for u in keys:
            matrix.append(dict(group=ds,n=len(g),original=u,**{k:m[u,k] for k in keys},observed=obs,kappa=(obs-expected)/(1-expected)))
    csvwrite(out/'cross_tab.csv',matrix)
    fresh=engine.feature_sets(cases)['combined']
    fcast=read(ext/'output/forecasts.csv')
    summaries=[];details=[]
    for t in ['total','down','idio','spike150']:
        for h in ['first','later','refresh']:
            binary=t.startswith('spike')
            y=np.array([engine.truth(r,t,h) for r in cases],float)
            preds=engine.predict_prices(grid,cases,t,h)
            baseline=np.array([z[1] if z else np.nan for z in preds])
            end='end_short' if h=='first' else 'end_main'
            for g in ['Dow','FY26','Feb','Offcycle']:
                z=[s for s in fcast if s['task']==t and s['window']==h and s['cohort']==g]
                costs=[]
                for r in z:
                    i=idx[r['case']]
                    sel=[j for j,x in enumerate(cases) if x['cohort']=='Dow' and x[end]<r['origin']]
                    def fit(x):
                        a=engine.overlay(x,sel,i,baseline,y,binary,80,False)
                        return a if binary else max(.001,a)
                    prv,cur=fit(asread),fit(fresh)
                    assert abs(prv-float(r['combined']))<1e-9
                    def loss(x):return (x-y[i])**2 if binary else 100*abs(x-y[i])
                    costs.append([loss(baseline[i]),loss(prv),loss(cur)])
                    details.append(dict(cohort=g,task=t,window=h,case=r['case'],price=baseline[i],original=prv,recode=cur,actual=y[i]))
                ref,old,now=np.mean(costs,axis=0)
                summaries.append(dict(cohort=g,task=t,window=h,n=len(z),metric='Brier' if binary else 'MAE_pp',price=ref,original=old,recode=now,delta=now-old,
                    old_gain=100*(1-old/ref),recode_gain=100*(1-now/ref)))
    csvwrite(out/'sensitivity.csv',summaries);csvwrite(out/'cases.csv',details)
    print('PASS',len(complete),'pairs',len(details),'forecasts')
if __name__=='__main__':join(Path(sys.argv[1]) if len(sys.argv)>1 else base/'comparison')

