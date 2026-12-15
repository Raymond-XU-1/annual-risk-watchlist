"""Matched predictions. Only the evaluation-time inputs change between readings."""
from compare_readings import *
import tempfile,math
sys.path.insert(0,str(E/'src'))
import cases2b as base, targets2b as engine,numpy as np
METHODS=(*NAMES,'mean','unanimous','strict')
def close(a,b):
    assert math.isfinite(float(a)) and abs(float(a)-float(b))<1e-9,(a,b)
def loss(task,x,y):return (x-y)**2 if task.startswith('spike') else 100*abs(x-y)
def rescore(items,q0,q1):
    with tempfile.TemporaryDirectory() as tmp:cases,grid=base.load(P,Path(tmp))
    for r in cases+grid:engine.build_targets(r)
    idx={x['case']:i for i,x in enumerate(cases)}
    assert len(idx)==len(cases)==186
    X=engine.feature_sets(cases)['combined']
    matrices=[X.copy() for _ in NAMES]
    for row in items.values():
        if row['ticker']=='HD':continue
        i=idx[row['case']]
        assert cases[i]['cohort']=='FY26'
        for tag,x in zip(NAMES,matrices):
            v=[int(row[tag]=='review'),row[tag+'_stage']/3,row[tag+'_amount']]+[int(d in row[tag+'_driver'].split(',')) for d in base.drivers]
            if tag=='original':assert np.allclose(X[i],v)
            x[i]=v
    def table(path,cols):return {tuple(r[k] for k in cols):r for r in rows(path) if r['cohort']=='FY26'}
    saved=table(E/'output/forecasts.csv',('task','window','case'))
    prior=table(R/'comparison/cases.csv',('task','window','case'))
    roll=table(R/'stress/predictions.csv',('task','case'))
    assert len(saved)==9+len(engine.tasks)*(9+7*2)
    records=[];verified=0
    for task,window in sorted(set(x[:2] for x in saved)):
        subset=[v for (t,w,k),v in saved.items() if (t,w)==(task,window)]
        assert {v['ticker'] for v in subset}=={k for k,r in items.items() if r['short' if window=='first' else 'later']}
        binary=task.startswith('spike')
        y=np.asarray([engine.truth(r,task,window) for r in cases],float)
        anchors={}
        if task!='relative':
            z=engine.predict_prices(grid,cases,task,window)
            anchors={name:np.array([j[a] if j else np.nan for j in z]) for a,name in ((1,'price'),(2,'mix'))}
            if window=='refresh' and not binary:
                anchors['rolling']=np.array([.5*(engine.metric(*r['at21'],task,r['measure'][task]['beta'])+r['measure'][task]['first']) if r['end_short'] else np.nan for r in cases])
        for v in subset:
            key=v['case'];t=v['ticker'];r=items[t];i=idx[key]
            origin=v['origin'];end='end_short' if window=='first' else 'end_main'
            assert v['last_outcome']<origin<v['start']<=v['end'] and v['grid_last']<origin
            close(v['actual'],y[i])
            train=[j for j,u in enumerate(cases) if u['cohort']=='Dow' and u[end] and u[end]<origin]
            assert i not in train and len(train)==int(v['prior_filings']) and len(train)>=15 and np.isfinite(y[train]).all()
            def append(anchor,ref,values):
                values=tuple(float(x) for x in values)
                p=sum(values)/3
                forecast=values+(p,p if r['unanimous'] else ref,p if r['strict'] else ref)
                assert all(math.isfinite(x) and (not binary or 0<x<1) for x in forecast)
                assert forecast[4]==(p if r['unanimous'] else ref)
                records.append(dict(task=task,window=window,anchor=anchor,ticker=t,case=key,asof=origin,start=v['start'],end=v['end'],train_n=len(train),
                    latest_train=v['last_outcome'],decision_match=r['unanimous'],coding_match=r['strict'],reference=float(ref),actual=float(y[i]),**dict(zip(METHODS,forecast))))
            if task=='relative':
                close(q1[t]['first_prediction'],v['legacy_calm'])
                assert window=='first' and q1[t]['eligible']=='1'
                append('price',float(v['price']),(v['legacy_calm'],q0[t]['second_prediction'],q1[t]['second_prediction']))
                continue
            for name,anchor in anchors.items():
                def fit(matrix):
                    w=engine.overlay(matrix,train,i,anchor,y,binary,80,False)
                    return w if binary else max(.001,w)
                forecast=[fit(x) for x in matrices]
                if name=='rolling':
                    b=roll[task,key];assert b['updated']==origin
                    close(b['rolling'],anchor[i]);close(b['original'],forecast[0]);close(b['second'],forecast[1]);close(b['actual'],y[i])
                    verified+=1
                else:
                    close(v[name],anchor[i]);close(v['combined' if name=='price' else 'mix_plus'],forecast[0])
                    if name=='price' and (task,window,key) in prior:
                        close(prior[task,window,key]['recode'],forecast[1])
                        verified+=1
                append(name,float(anchor[i]),forecast)
    assert len(records)==359 and verified==120,(len(records),verified)
    return records

