"""Cost guardrail using a common cumulative word budget. See COST_PLAN.md."""
from datetime import date
from itertools import groupby
from read_pairs import table,dump
from statistics import mean

def choose(rows,rule,quota,mode):
    n=avail=used=0
    done={};pending=[]
    for day,arrivals in groupby(rows,key=lambda d:d['day']):
        for row in arrivals:
            n+=1
            avail+=row['words']
            pending.append(row)
        pending=[x for x in pending if day-x['day']<=7]
        pending.sort(key=lambda x:(-x[rule],x['day'],x['case']))
        cap=(quota*n+2)//5 if mode!='words_only' else n
        for r in pending:
            if len(done)==cap:break
            if mode!='slots_only' and (used+r['words'])*5>avail*quota:continue
            assert r['case'] not in done
            used+=r['words']
            done[r['case']]=day
        pending=[x for x in pending if x['case'] not in done]
        assert len(done)<=cap and (mode=='slots_only' or 5*used<=quota*avail)
    return done

def run(project,out):
    logged=table(project/'post_presentation/decision_study/output/dispatch.csv')
    methods=['fifo','price','original','volume_rank','score','longest','shortest']
    costs=table(out/'reading_cost_cases.csv')
    cases={r['case']:r for r in table(out/'queue_cases.csv') if r['rule']=='score'}
    rows=[]
    for rec in costs:
        k=rec['case']
        words=int(rec['words_in_two_extracts'])
        values={r['method']:float(r['score'] or '0') for r in logged if r['policy']=='week_expiry' and r['quota_per_5']=='2' and r['case']==k}
        assert set(values)==set(methods[:-2])
        rows.append(dict(case=k,day=date.fromisoformat(rec['filed']).toordinal(),words=words,**values,longest=words,shortest=-words))
    rows.sort(key=lambda t:(t['day'],t['case']))
    tests=0
    sums=[];choices=[]
    days=sorted(set(r['day'] for r in rows))
    for mode in ['slots_only','slots_and_words','words_only']:
        for q in [1,2,3]:
            for rule in methods:
                ids=choose(rows,rule,q,mode)
                for d in days:
                    assert choose([t for t in rows if t['day']<=d],rule,q,mode)=={k:v for k,v in ids.items() if v<=d}
                    tests+=1
                if mode=='slots_only' and q==2 and rule in methods[:-2]:
                    assert set(ids)=={r['case'] for r in costs if r[rule]=='1'}
                picked=[r for r in rows if r['case'] in ids]
                words=sum(r['words'] for r in picked)
                budget=sum(r['words'] for r in rows)*q//5
                for judge in ['label','second','third']:
                    ys=sum(cases[t][judge]=='yes' for t in ids)
                    sums.append(dict(mode=mode,capacity_pct=q*20,method=rule,judgment=judge,selected=len(ids),yes=ys,
                        unresolved=sum(cases[t][judge]=='review' for t in ids),words_used=words,
                        word_cap=budget if mode!='slots_only' else '',yes_per_100k=ys*100000/words,
                        precision=ys/len(ids),recall=ys/sum(r[judge]=='yes' for r in cases.values())))
                if q==2:
                    for r in picked:
                        k=r['case']
                        choices.append(dict(mode=mode,method=rule,case=k,label=cases[k]['label'],filed=cases[k]['filed'],
                            assigned=date.fromordinal(ids[k]).isoformat(),words=r['words']))
    dump(out/'budget_checks.csv',sums)
    dump(out/'budget_assignments.csv',choices)
    # Fixed-cost random priorities are assigned on arrival, persistent until expiry.
    import random
    from statistics import median
    rng=random.Random(13122026)
    base=next(z['yes'] for z in sums if (z['mode'],z['method'],z['capacity_pct'],z['judgment'])==('slots_and_words','score',40,'label'))
    def count(ix):return sum(cases[k]['label']=='yes' for k in ix)
    sim=[]
    for _ in range(10000):
        for r in rows:r['draw']=rng.random()
        picked=choose(rows,'draw',2,'slots_and_words')
        sim.append(count(picked))
    from collections import Counter
    dump(out/'budget_random.csv',[{'hits':n,'draws':v} for n,v in sorted(Counter(sim).items())])
    checks=[]
    for part in ['issuer','quarter']:
        def identifier(r):
            d=date.fromordinal(r['day'])
            return r['case'].split('-')[0] if part=='issuer' else str(d.year)+'Q'+str((d.month-1)//3+1)
        for drop in sorted(set(identifier(x) for x in rows)):
            kept=[r for r in rows if identifier(r)!=drop]
            z=dict(unit=part,excluded=drop,remaining=len(kept))
            for method in ['price','volume_rank','score']:
                pick=choose(kept,method,2,'slots_and_words')
                z[method+'_hits']=count(pick)
                z[method+'_slots']=len(pick)
            checks.append(z)
    dump(out/'budget_omissions.csv',checks)
    return dict(prefixes=tests,policy_settings=len(sums)//3,word_limit_40pct=sum(r['words'] for r in rows)*2//5,
                draws=len(sim),mean_random=mean(sim),fraction_random_at_least_as_high=mean(x>=base for x in sim))
if __name__=='__main__':
    import sys
    from pathlib import Path
    print(run(Path(sys.argv[1]),Path(sys.argv[2])))

