"""Paired evaluation. No model selection in this file."""
from files import *
from data import tasks,level
import numpy as np
from itertools import product
from statistics import mean
from math import sqrt
def v(group,k):return np.array([float(r[k]) for r in group])
def metrics(group,k):
    y=v(group,'actual')
    a=v(group,k)
    m=abs(a-y)
    q=''
    if group[0]['task']!='short':
        assert np.min(a)>0 and np.min(y)>0
        r=(y/a)**2
        q=float((r-np.log(r)-1).mean())
    return dict(n=len(group),mae=100*m.mean(),median_absolute_error=100*np.median(m),
        rmse=100*sqrt((m**2).mean()),r2=1-(m@m)/sum((y-v(group,'reference'))**2),bias=100*(a-y).mean(),
        qlike=q)
def contrast(group,a,b):
    y=v(group,'actual');baseline=100*abs(v(group,a)-y)
    gap=baseline-100*abs(v(group,b)-y)
    largest=np.argsort(-baseline,kind='stable')
    influence=np.argsort(-abs(gap),kind='stable')
    return dict(baseline=a,alternative=b,n=len(group),mae_before=baseline.mean(),mae_after=(baseline-gap).mean(),
        gain_pp=gap.mean(),pct=100*gap.mean()/baseline.mean(),wins=sum(gap>1e-9),losses=sum(gap< -1e-9),
        remove_largest_error=gap[largest[1:]].mean(),remove_top_three_errors=gap[largest[3:]].mean(),
        remove_three_influential=gap[influence[3:]].mean(),largest_swing=group[influence[0]]['case']),gap
def cluster(group,gap,rng,field):
    ids=sorted(set(r[field] for r in group))
    m=len(ids)
    z=np.array([[t[field]==u for t in group] for u in ids],float)
    sizes=z.sum(1);sums=z@gap
    samples=rng.integers(m,size=(10000,m))
    dist=sums[samples].sum(axis=1)/sizes[samples].sum(axis=1)
    lo,hi=np.quantile(dist,[.025,.975])
    omit=(gap.sum()-sums)/(len(gap)-sizes)
    if m<=10:
        t=np.array(list(product([-1.,1.],repeat=m)))@sums
        p=np.mean(abs(t)>=abs(gap.sum())-1e-12)
    else:
        t=rng.choice([-1.,1.],size=(10000,m))@sums
        p=(1+sum(abs(t)>=abs(gap.sum())-1e-12))/(1+len(t))
    return {field+'_groups':m,field+'_low':lo,field+'_high':hi,field+'_omit_min':min(omit),field+'_omit_max':max(omit),
            field+'_mean_gain':np.mean(sums/sizes),field+'_positive':sum(sums>0),field+'_p':p}
contrasts=[('incumbent','original_events'),('incumbent','incumbent_events'),
           ('price','options'),('incumbent','pool'),('incumbent','full_iv'),
           ('pool','pool_terms'),('pool','pool_events'),('pool_terms','pool_full'),('pool_terms','pool_revised'),
           ('pool_terms_robust','pool_full_robust'),('binary_history_terms','binary_history_full'),
           ('pool_terms','pool_order'),('pool_labels','pool_events'),('price_terms','price_full'),
           ('incumbent_terms','incumbent_full'),('incumbent','simple_mix')]
def main(folder):
    data=read(folder/'predictions.csv')
    models=list(data[0])[list(data[0]).index('actual')+1:]
    scores=[];pairs=[];rng=np.random.default_rng(400013)
    for t in tasks:
        for rule in ('rolling','frozen','gap30','leave_issuer'):
            rows=[r for r in data if r['task']==t and r['mode']==rule]
            assert len(rows)==49 and len({r['ticker'] for r in rows})==30
            portions={'all':rows}
            if rule=='rolling':
                portions.update({year:[r for r in rows if r['filed'].startswith(year)] for year in ('2025','2026')})
                portions['vix_lt20']=[r for r in rows if float(r['previous_vix'])<20]
                portions['vix_ge20']=[r for r in rows if float(r['previous_vix'])>=20]
                for lab in ('yes','review','no'):
                    portions[lab]=[r for r in rows if r['original']==lab]
                portions['definite']=[r for r in rows if r['original']!='review']
                for q in sorted(set(r['quarter'] for r in rows)):portions[q]=[r for r in rows if r['quarter']==q]
            for group,obs in portions.items():
                if not obs:continue
                for k in models:scores.append(dict(task=t,training=rule,subset=group,method=k,**metrics(obs,k)))
            for a,b in contrasts:
                stats,g=contrast(rows,a,b)
                pairs.append(dict(task=t,training=rule,**stats,**cluster(rows,g,rng,'ticker'),**cluster(rows,g,rng,'quarter'),holm_primary=''))
    # Adjust the original rolling contrasts as one family. Other training policies are checks only.
    subset=[x for x in pairs if x['training']=='rolling']
    mx=0.
    for i,item in enumerate(sorted(subset,key=lambda x:x['ticker_p'])):
        mx=min(1.,max(mx,item['ticker_p']*(len(subset)-i)))
        item['holm_primary']=mx
    write(folder/'scores.csv',scores)
    write(folder/'comparisons.csv',pairs)
    candidate=read(folder/'base_candidates.csv')
    table=[]
    for t in tasks:
        for name in sorted({j['model'] for j in candidate if j['task']==t}):
            z=[r for r in candidate if r['task']==t and r['model']==name]
            assert len(z)==49
            table.append(dict(task=t,method=name,n=len(z),diagnostic_mae=100*mean(abs(float(r['actual'])-float(r['prediction'])) for r in z)))
    write(folder/'base_diagnostics.csv',table)
    return dict(rolling_contrasts=len(subset),holm_below_05=sum(float(r['holm_primary'])<.05 for r in subset),
          models=len(models),base_specs=len(table),score_rows=len(scores))
if __name__=='__main__':
    import sys
    print(main(Path(sys.argv[1])))

