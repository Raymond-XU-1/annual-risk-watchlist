"""After-the-fact audit. Nothing calculated here feeds model selection or forecasts."""
from read_pairs import dump,table
from datetime import date
from statistics import mean,median
import numpy as np

def run(p,out):
    pred=table(out/'later_predictions.csv')
    timing=table(out/'public_timing.csv')
    assigned=table(out/'queue_cases.csv')
    old=table(p/'post_presentation/decision_study/output/dispatch.csv')
    paths={r['case']:r for r in table(p/'batch/results/programme_cases.csv')}
    selected={r['case']:r for r in assigned if r['rule']=='score'}
    detail=[]
    for k,r in selected.items():
        z=paths[k]
        cost=sum(len((p/z[which]).read_text().split()) for which in ['prior_text','later_text'])
        detail.append(dict(case=k,filed=r['filed'],label=r['label'],words_in_two_extracts=cost,**{
          field:int(next(w for w in old if w['policy']=='week_expiry' and w['method']==field and w['case']==k and w['quota_per_5']=='2')['read'])
          for field in ['price','fifo','original','volume_rank','score']}))
    dump(out/'reading_cost_cases.csv',detail)
    budget=[]
    for method in ['fifo','price','original','volume_rank','score']:
        chos=[d for d in detail if d[method]]
        assert len(chos)==20
        total=sum(r['words_in_two_extracts'] for r in chos)
        count=sum(r['label']=='yes' for r in chos)
        budget.append(dict(method=method,slots=len(chos),hits=count,words=total,yes_per_100k_words=count*1e5/total,
                           median_words=median(r['words_in_two_extracts'] for r in chos)))
    dump(out/'reading_cost.csv',budget)
    matched={r['case'] for r in timing if r['match']=='same event'}
    cases={r['case'] for r in timing if r['group']=='later original Yes'}
    assert cases=={k for k,r in selected.items() if r['label']=='yes'}
    groups={'all':set(selected),'same_event':matched,'other_filings':set(selected)-matched,'other_yes_only':cases-matched,
            'not_original_yes':set(selected)-cases}
    stats=[]
    for task in ['short','medium','update']:
        for segment,ids in groups.items():
            rows=[r for r in pred if r['task']==task and r['case'] in ids]
            loss=lambda r,v:100*abs(float(r['actual'])-float(r[v]))
            a,b=(mean(loss(t,key) for t in rows) for key in ('incumbent','locked_agent'))
            stats.append(dict(task=task,segment=segment,n=len(rows),price_mae=a,price_and_event_mae=b,mean_gain_pp=a-b,
                       gain_sum_pp=(a-b)*len(rows),wins=sum(loss(t,'incumbent')>loss(t,'locked_agent') for t in rows)))
    dump(out/'timing_sensitivity.csv',stats)
    # Disjoint hypotheses. Updating uses observations unavailable at the filing date.
    rng=np.random.default_rng(130012)
    checks=[]
    for field,baseline,alt in [('medium','incumbent','incumbent'),('medium','incumbent','price'),('update','incumbent','price')]:
        v=[r for r in pred if r['task']==field];u=[r for r in pred if r['task']=='update']
        assert [(r['case'],r['actual']) for r in u]==[(r['case'],r['actual']) for r in v]
        gains=np.array([loss(i,baseline)-loss(j,alt) for i,j in zip(v,u)])
        for units in ('ticker','quarter'):
            keys=[r['ticker'] if units=='ticker' else r['filed'][:4]+'Q'+str(1+(int(r['filed'][5:7])-1)//3) for r in v]
            parts=np.array([[i==k for i in keys] for k in sorted(set(keys))])
            w=rng.integers(len(parts),size=(10000,len(parts)))
            sims=(parts@gains)[w].sum(1)/parts.sum(1)[w].sum(1)
            q=np.quantile(sims,[.025,.975])
            checks.append(dict(origin_1=field,model_1=baseline,origin_2='update',model_2=alt,filings=len(u),
                 wins=sum(gains>0),gain_pp=gains.mean(),gain_percent=gains.mean()*100/mean(loss(r,baseline) for r in v),
                 cluster=units,units=len(parts),low_pp=q[0],high_pp=q[1]))
    dump(out/'update_changes.csv',checks)
    return {'primary_timing':len(matched),'total_original_yes':len(cases),'same_event_median_lead_days':median(int(r['calendar_days_at_least']) for r in timing if r['match']=='same event')}

if __name__=='__main__':
    from pathlib import Path
    import sys
    print(run(Path(sys.argv[1]),Path(sys.argv[2])))

