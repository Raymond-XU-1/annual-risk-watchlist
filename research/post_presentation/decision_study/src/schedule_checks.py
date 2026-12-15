"""Extra checks on allocating 18 updates. No forecast is refitted or chosen by its realized loss."""
from itertools import groupby, combinations
from statistics import fmean
import random
from tableio import START, rank, write
from attention import choose, order

METHODS=('alarm','language','joint','sentence_count','agent_priority')

def run(data, out):
    items=[dict(x) for x in data]
    for r in items:
        r['tier']={'no':0,'review':1,'yes':2}[r['label']]+int(float(r['anchor'] or 0))
        prior=[x for x in items if x['end_short']<r['end_short']]
        for dest,key in [('agent_priority','tier'),('sentence_count','changed')]:
            r[dest]=rank(r[key],[x[key] for x in prior])
    late=order([r for r in items if r['filed']>=START],field='end_short')
    assert len(late)==49
    details=[]; totals=[]; shuffled=[]
    rng=random.Random(131213)
    def loss(r,k):
        return 100*abs(r['medium']-r[k])
    for i in range(502):
        mode=['case_id','reverse'][i] if i<2 else 'permutation'
        series=late
        if i==1:series=order(late,field='end_short',rev=True)
        if i>=2:
            series=[x for _,g in groupby(late,key=lambda a:a['end_short']) for x in sorted(g,key=lambda _:rng.random())]
        batch=series[:45]
        # Selection uses only historical percentiles and the capacity still available.
        chosen={k:choose(batch,2,k) for k in METHODS}
        assert all(sum(item['read'] for item in picks.values())==18 for picks in chosen.values())
        before=fmean(loss(x,'p_medium') for x in batch)
        after=fmean(loss(x,'refresh') for x in batch)
        rand=.6*before+.4*after
        for k in METHODS:
            actions=chosen[k]
            def use(x):return actions[x['case']]['read']
            mae=fmean(loss(x,'refresh' if use(x) else 'p_medium') for x in batch)
            s=dict(order=mode,policy=k,n=len(batch),issuers=len({x['ticker'] for x in batch}),updated=18,
                   filing_mae=before,universal_mae=after,random_mae=rand,mae=mae,
                   gain_vs_initial=before-mae,gain_vs_random=rand-mae)
            if i>=2:
                shuffled.append(dict(trial=i-1,**s))
                continue
            if k in METHODS[:3]:
                assert all(x['take_'+k+('_reverse' if i else '')]==use(x) for x in batch)
            for x in batch:
                details.append(dict(order=mode,policy=k,case=x['case'],origin=x['end_short'],
                    **actions[x['case']],loss_at_filing=loss(x,'p_medium'),loss_at_update=loss(x,'refresh')))
            totals.append(s)
        if i<2:
            # Every pair of update positions has probability 1/10 within a block.
            means=[]
            for start in range(0,45,5):
                group=batch[start:start+5]
                means.append(fmean(fmean(loss(x,'refresh' if j in q else 'p_medium') for j,x in enumerate(group))
                    for q in combinations(range(5),2)))
            assert abs(fmean(means)-rand)<1e-10
    write(out/'schedule_controls.csv',totals)
    write(out/'schedule_cases.csv',details)
    write(out/'schedule_permutations.csv',shuffled)
    checks=[]
    for k in METHODS:
        seq=[r for r in shuffled if r['policy']==k]
        d=[r['gain_vs_random'] for r in seq]
        checks.append(dict(policy=k,trials=len(seq),mean_mae=fmean(r['mae'] for r in seq),
            mean_gain_vs_random=fmean(d),min_gain=min(d),max_gain=max(d),better_than_random_mean=sum(v>1e-10 for v in d)))
    write(out/'schedule_sensitivity.csv',checks)
    return dict(blocks=9,choices_checked=len(details),orders=502,random_baseline='Exact expected MAE from all 10 position pairs within each block.')

