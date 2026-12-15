"""Test the same decision gate on all scored historical triple readings."""
from data import *
from itertools import combinations
from statistics import mean
def measure(sets,out):
    tri={x['case']:x for x in rows(POST/'evidence_lab/output/judgments.csv')}
    now={x['case']:x for x in rows(HERE/'local_run/output/readings.csv')}
    assert len(tri)==24 and len(now)==11
    old={x['case']:x for x in rows(E/'output/benchmark_cases.csv') if x['model']=='rolling_mean' and x['task']=='down'}
    coded={r['case']:r for r in rows(HERE/'local_run/output/matched_cases.csv') if r['task']=='down' and r['anchor']=='rolling'}
    gate=[];metrics=[];samples=[];omissions=[]
    for r in sets:
        k=r['case']
        if not r['score'] or (k not in tri and k not in now):continue
        x=old[k]
        assert r['cohort'] in ('Dow','FY26')
        if k in tri:
            v=tri[k];votes=[v[m] for m in ('first','second','third')]
        else:
            v=now[k];votes=[v[m] for m in ('original','prior','local')]
        assert set(votes)<={'yes','no','review'} and votes[0]==r['label']
        yes=len(set(votes))==1
        ref=float(x['price']);full=float(x['combined']);y=r['truth']['down']
        check(y,x['actual']);check(ref,(metric(r['recent'][0,-63:],'down')+metric(r['recent'][0,-21:],'down'))/2)
        value=full if yes else ref
        if k in now:check(value,coded[k]['unanimous'])
        gate.append(dict(sample=r['cohort'],case=k,ticker=r['ticker'],start=r['start_long'],end=r['end_main'],
            readings='/'.join(votes),unanimous=int(yes),actual=y,baseline=ref,original=full,gate=value,inverse=ref if yes else full,
            gate_saving_pp=100*(abs(ref-y)-abs(value-y))))
    def ql(y,f):
        ratio=(y/f)**2;return ratio-math.log(ratio)-1
    def loss(data,method):
        y=np.array([x['actual'] for x in data]);p=np.array([x[method] for x in data])
        a=abs(y-p);mse=np.mean((y-p)**2);under=np.maximum(y-p,0)
        return dict(mae=100*a.mean(),mse=mse,rmse=100*math.sqrt(mse),qlike=mean(ql(v,w) for v,w in zip(y,p)),
            under_pp=100*under.mean(),under_count=sum(y>p),worst_under=100*max(under),two_cost=100*(a+under).mean(),peak_error=100*max(a))
    for cohort,n in [('Dow',10),('FY26',7)]:
        z=[x for x in gate if x['sample']==cohort]
        assert len(z)==n
        ref=loss(z,'baseline');sel=sum(x['unanimous'] for x in z)
        def gain(group):return 100*(1-loss(group,'gate')['mae']/loss(group,'baseline')['mae'])
        ids={x['ticker'] for x in z}
        for t in sorted(ids):
            sub=[r for r in z if r['ticker']!=t]
            omissions.append(dict(sample=cohort,omit=t,n=len(sub),gain=gain(sub)))
        benefit=[abs(x['actual']-x['baseline'])-abs(x['actual']-x['original']) for x in z]
        observed=sum(x['gate_saving_pp'] for x in z)/100
        subsets=[sum(benefit[i] for i in part) for part in combinations(range(n),sel)]
        samples.append(dict(sample=cohort,n=n,issuers=len(ids),active=sel,applied_to=','.join(x['case'] for x in z if x['unanimous']),gain=gain(z),
            tied_or_better=sum(s>=observed-1e-11 for s in subsets),choices=len(subsets),
            omit_low=min(x['gain'] for x in omissions if x['sample']==cohort),omit_high=max(x['gain'] for x in omissions if x['sample']==cohort)))
        for m in ('baseline','original','gate','inverse'):
            a=loss(z,m)
            metrics.append(dict(sample=cohort,n=n,method=m,**a,mae_gain=100*(1-a['mae']/ref['mae']),squared_skill=1-a['mse']/ref['mse'],
              qlike_gain=100*(1-a['qlike']/ref['qlike']),two_cost_gain=100*(1-a['two_cost']/ref['two_cost'])))
    check(samples[1]['gain'],9.214562906030555)
    for name,ls in [('gate_cases',gate),('gate_checks',metrics),('gate_transfer',samples),('gate_omissions',omissions)]:write(out/(name+'.csv'),ls)
    return samples,metrics
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as td:
        s,m=measure(load()[0],Path(td));print(s)
        for r in m:print(r['sample'],r['method'],*(round(r[f],4) for f in ('mae','mae_gain','squared_skill','qlike_gain','two_cost_gain')))

