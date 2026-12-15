"""Fixed-capacity filing review. Decisions use only available filing signals."""
from datetime import date, timedelta
from itertools import groupby
from statistics import mean, median
from collections import Counter
import random
from tableio import START, write

METHODS = ('fifo','price','original','volume_rank','score')

def due(d, policy):
    day=date.fromisoformat(d)
    if policy=='friday':
        day += timedelta(days=(4-day.weekday())%7)
    return day

def dispatch(rows, method, quota=2, policy='daily', rng=None):
    """Pending rows are ranked only on dates when capacity becomes available."""
    picked={}
    open_rows=[]
    count=0
    dates=lambda r: due(r['filed'],policy)
    for now, arrivals in groupby(rows,key=dates):
        new=list(arrivals)
        count+=len(new)
        open_rows.extend(new)
        cap=(count*quota+2)//5
        if policy=='week_expiry':
            open_rows=[x for x in open_rows if (now-date.fromisoformat(x['filed'])).days<=7]
        take=cap-len(picked)
        if rng is not None:
            rng.shuffle(open_rows)
        elif method!='fifo':
            open_rows.sort(key=lambda x:(-x[method],x['filed'],x['case']))
        for x in open_rows[:take]:
            key=x['case']
            wait=(now-date.fromisoformat(x['filed'])).days
            assert key not in picked and wait>=0
            picked[key]=(str(now),wait,count)
        open_rows=open_rows[take:]
        assert len(picked)<=cap
    return picked

def assess(rows, selected, target='label'):
    def label(x):
        return x[target] or x['label']
    group=[x for x in rows if x['case'] in selected]
    residual=[x for x in rows if x['case'] not in selected]
    tally=Counter(map(label,group))
    y=sum(label(x)=='yes' for x in rows)
    wait=[v[1] for v in selected.values()]
    stats=dict(n=len(rows),slots=len(group),firms=len({x['ticker'] for x in group}),yes=tally['yes'],
        no=tally['no'],uncertain=tally['review'],possible_yes=tally['review']+tally['yes'],
        positives_in_pool=y,missed=y-tally['yes'],precision=tally['yes']/len(group),
        recall=tally['yes']/y,median_wait=median(wait),max_wait=max(wait),mean_wait=mean(wait))
    for label_,items in [('read',group),('unread',residual)]:
        stats[label_+'_medium_pct']=mean(x['medium']*100 for x in items)
        stats[label_+'_above_price_count']=sum(x['medium']>x['p_medium'] for x in items)
        stats[label_+'_price_mae_pp']=mean(abs(x['medium']-x['p_medium'])*100 for x in items)
    return stats

def run(rows, dest):
    late=[r for r in rows if r['filed']>=START]
    assert len(late)==49
    for r in rows:
        r['volume_rank']=r['old_change_volume']
    ledger=[]; summary=[]; drops=[]; null=[]
    for mode in ('daily','week_expiry','friday'):
        for quota in [1,2,3]:
            for m in METHODS:
                sel=dispatch(late,m,quota,mode)
                for typ in ['label','second','recheck']:
                    summary.append(dict(policy=mode,quota_per_5=quota,method=m,judge=typ,
                                        **assess(late,sel,typ)))
                for r in late:
                    when,wait,n=sel.get(r['case'],('','',''))
                    ledger.append(dict(policy=mode,quota_per_5=quota,method=m,case=r['case'],filed=r['filed'],
                        score=r.get(m,''),read=int(bool(when)),selected_on=when,days_waited=wait,received=n,label=r['label']))
    decisions={m:dispatch(late,m) for m in METHODS}
    for dimension,fn in [('firm',lambda r:r['ticker']),('quarter',lambda r:r['quarter'])]:
        for omit in sorted({fn(x) for x in late}):
            others=[x for x in late if fn(x)!=omit]
            for m in METHODS:
                sel=dispatch(others,m)
                a=assess(others,sel)
                drops.append(dict(dimension=dimension,omitted=omit,method=m,slots=len(sel),hits=a['yes'],precision=a['precision']))
    rng=random.Random(13122026)
    for mode in ('daily','week_expiry','friday'):
        pool={r['case']:r['label']=='yes' for r in late}
        dist=Counter()
        for i in range(10000):
            ids=dispatch(late,'random',2,mode,rng)
            dist[sum(pool[c] for c in ids)]+=1
        observed=assess(late,dispatch(late,'score',2,mode))['yes']
        null.append(dict(policy=mode,draws=10000,observed=observed,random_mean=sum(k*n for k,n in dist.items())/10000,
                         p_random_right=(1+sum(n for k,n in dist.items() if k>=observed))/10001))
    for name,items in [('queue',summary),('dispatch',ledger),('queue_omit',drops),('queue_random',null)]:
        write(dest/(name+'.csv'),items)
    return decisions

