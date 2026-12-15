"""Independent arithmetic checks and market-window sensitivity. No refitting on test issuers."""
from pathlib import Path
import sys,statistics as st, math,csv,hashlib,json
from collections import Counter,defaultdict
from bisect import bisect_left,bisect_right
import numpy as np
from market import read,prices,root,data,write
from functools import lru_cache
def validate(project,out,emit=False):
    pp=project/'post_presentation';old=pp/'fy2026_validation';fy=old/'inputs/prices'
    bases={r['case']:r['source'] for r in read(pp/'decision_study/data/events.csv')}
    new={r['case']:r['source'] for r in read(old/'output/eligibility.csv')}
    prev=project/'research/local_inputs'
    def stock(z):
        name=z['ticker']+'.csv';g=z['group']
        if g=='prior49':loc=prev/bases[z['case']]
        elif g=='FY2026':
            k=new[z['case']];loc=fy/k if (fy/k).exists() else prev/k
        elif g=='new_dates':loc=data/'new_prices'/name
        else:loc=data/'prices'/name
        return prices(loc)
    cal=sorted(set(prices(prev/'SPY.csv'))|set(prices(fy/'SPY.csv')))
    checks=[]
    def assert_close(a,b):
        gap=abs(float(a)-float(b));assert gap<1.e-8,(a,b)
        checks.append(gap)
    def vol(s,d):return st.stdev(math.log(s[j]/s[i]) for i,j in zip(d,d[1:]))*math.sqrt(252)
    group=read(out/'revision_cases.csv')
    assert Counter(x['group'] for x in group)=={'prior49':49,'FY2026':7,'external':143,'calendar':72,'new_dates':25}
    grid=read(pp/'decision_study/data/grid.csv')
    def vector(r):
        a=[]
        for k in ('f','m'):
            a.extend(math.log(float(r[k+n])) for n in ('v5','v21','v63','v252','win63','med252','drop63','abs63','bipower'))
            a.extend([float(r[k+'ret21']),float(r[k+'ret63']),float(r[k+'jump'])/float(r[k+'v63'])])
        a.extend(float(r[k]) for k in ('beta63','beta252'))
        a.extend(math.log(float(r[k])) for k in ('idio63','idio252','stock21','spy21','f_end5','m_end5'))
        a.extend(float(r[k]) for k in ('f_post_return','m_post_return'))
        return np.asarray(a)
    training=np.stack([vector(g) for g in grid]);endpoint=np.array([g['end_main'] for g in grid]);ytrain=np.log([float(g['medium']) for g in grid])
    @lru_cache(None)
    def alt_fit(d,k):
        take=endpoint<d
        X=training[take,:k];y=ytrain[take];cent=X.mean(0);sd=X.std(0)
        # Augmented least squares instead of solving normal equations.
        X=(X-cent)/sd
        w=np.linalg.lstsq(np.vstack([X,np.eye(k)*math.sqrt(60)]),np.r_[y-y.mean(),np.zeros(k)],rcond=None)[0]
        return lambda u: math.exp((u[:k]-cent)/sd@w+y.mean())
    for z in group:
        d=z['filing_date'];a=bisect_left(cal,d);b=bisect_right(cal,d);s=stock(z)
        assert z['latest_old']<d<z['end_short']==cal[b+20] and z['latest_update']<z['end_short']<z['start_long']==cal[b+21]
        assert z['end_main']==cal[b+62]
        assert_close(vol(s,cal[b+20:b+63]),z['actual'])
        assert_close(vol(s,cal[a-64:a]),z['carry'])
        assert_close(vol(s,cal[b-1:b+21]),z['day21'])
        assert_close(vol(s,cal[b-43:b+21]),z['roll63'])
        assert_close(.5*(float(z['day21'])+float(z['roll63'])),z['simple_mean'])
        if z['group']=='new_dates':
            # Independent raw-price reconstruction of both original price forecasts in the new cohort.
            inputs={}
            for k,src in [('f',s),('m',prices(fy/'SPY.csv'))]:
                dates=cal[a-253:a];u=np.array([math.log(src[j]/src[i]) for i,j in zip(dates,dates[1:])])
                inputs[k]=u
                for n in [5,21,63,252]:inputs[k+'v'+str(n)]=st.stdev(u[-n:])*math.sqrt(252)
                w=u[-63:];med=st.median(w);cap=2.5*1.4826*st.median(abs(w-med))
                inputs[k+'win63']=st.stdev([min(med+cap,max(med-cap,x)) for x in w])*math.sqrt(252)
                inputs[k+'drop63']=st.stdev(np.delete(w,np.argmax(abs(w))))*math.sqrt(252)
                inputs[k+'med252']=st.median(st.stdev(u[i:i+21]) for i in range(0,252,21))*math.sqrt(252)
                inputs[k+'abs63']=st.mean(abs(w))*math.sqrt(math.pi*126)
                inputs[k+'bipower']=math.sqrt(math.pi*126*st.mean(abs(w[1:]*w[:-1])))
                inputs[k+'ret63']=sum(w);inputs[k+'ret21']=sum(w[-21:]);inputs[k+'jump']=max(abs(w[-21:]))
                q=cal[b-1:b+21];v=[math.log(src[j]/src[i]) for i,j in zip(q,q[1:])]
                inputs['stock21' if k=='f' else 'spy21']=st.stdev(v)*math.sqrt(252)
                inputs[k+'_end5']=st.stdev(v[-5:])*math.sqrt(252);inputs[k+'_post_return']=sum(v)
            for m in [63,252]:
                y=inputs['f'][-m:];u=inputs['m'][-m:]
                beta=st.covariance(y,u)/st.variance(u)
                inputs['beta'+str(m)]=beta;inputs['idio'+str(m)]=st.stdev(y-beta*u)*math.sqrt(252)
            v=vector(inputs)
            assert_close(z['updated'],alt_fit(z['end_short'],34)(v));assert_close(z['filed'],alt_fit(d,28)(v))
    pred=read(out/'predictions.csv')
    for x in pred:
        assert not x['target_end'] or x['origin']<x['target_end']
        if x['task']!='short' or x['method']!='incumbent' or not x['target_end']:continue
        if x['group'] not in ('external','calendar'):continue
        a=bisect_left(cal,x['filed']);b=bisect_right(cal,x['filed']);s=stock(x)
        m=prices((prev if x['filed']<'2026-02-01' else fy)/'SPY.csv')
        def diff(v):return vol(v,cal[b-1:b+21])-vol(v,cal[a-64:a])
        assert_close(diff(s)-diff(m),x['actual'])
    assert len([r for r in pred if r['group']=='external' and r['task']=='medium' and r['method']=='incumbent_text'])==138
    for r in read(out/'training.csv'):
        assert r['latest_price_response']<r['origin'] and r['latest_dow_end']<r['origin'] and int(r['transfer_in_fit'])==0
    for r in read(out/'agent_cases.csv'):assert r['max_end']<r['origin']
    for r in read(out/'revision_scores.csv'):
        a=[z for z in group if z['group']==r['cohort']]
        if a:assert_close(r['mae'],100*st.mean(abs(float(z['actual'])-float(z[r['model']])) for z in a))
    # Compare the integrated figures to saved scores from the original study.
    old_scores=read(old/'output/post_short.csv')
    for z in old_scores:
        if z['model']!='check_evidence':continue
        subset='prior49' if z['sample']=='original_49' else 'FY2026' if int(z['n'])==9 else ''
        if subset:
            vals=[r for r in pred if r['group']==subset and r['task']=='short' and r['method']=='incumbent_gate' and r['actual']]
            assert_close(z['mae'],100*st.mean(abs(float(i['actual'])-float(i['forecast'])) for i in vals))
    a=read(pp/'volatility_review/output/corrected_cost/budget_checks.csv')
    priority={i['method']:int(i['yes']) for i in a if i['judgment']=='label' and i['mode']=='slots_and_words' and i['capacity_pct']=='40'}
    assert priority['score']==12 and priority['price']==9 and priority['volume_rank']==9
    assert sum(1 for r in read(pp/'volatility_review/output/adjudication.csv') if int(r['changed']))==7
    v={i['case']:i for i in read(out/'frozen_pending.csv')}
    assert len(v)==6 and all(int(i['remaining_sessions'])>0 for i in v.values())
    blocks_audit(out,group,emit)
    stats=dict(raw_level_cases=len(group),raw_external_short=215,independent_ridge_forecasts=50,numeric_comparisons=len(checks),max_abs_difference=max(checks),pending=len(v),
               checked_prioritization=priority)
    if emit:(out/'independent.json').write_text(json.dumps(stats,indent=2)+'\n')
    return stats
def blocks_audit(out,allrows,emit):
    result=[];without=[]
    for c in ['prior49','FY2026','external','new_dates','calendar']:
        items=sorted([x for x in allrows if x['group']==c],key=lambda i:i['start_long'])
        groups=[];last=''
        for z in items:
            if z['start_long']>last:groups.append([])
            groups[-1].append(z)
            last=max(last,z['end_main'])
        for b,m in [('filed','updated'),('filed_blend','blend'),('simple_mean','blend'),('roll63','updated'),('updated','blend')]:
            def mae(g,n):return 100*st.mean(abs(float(r['actual'])-float(r[n])) for r in g)
            changes=[]
            for block in groups:
                rem=[i for i in items if i not in block]
                gain=100*(1-mae(rem,m)/mae(rem,b)) if rem else ''
                if rem:changes.append(gain)
                result.append(dict(group=c,baseline=b,model=m,start=min(x['start_long'] for x in block),end=max(x['end_main'] for x in block),
                   cases=len(block),baseline_mae=mae(block,b),model_mae=mae(block,m),omit_block_gain_pct=gain))
            drop=[z for z in items if z['ticker']!='CAR']
            without.append(dict(group=c,baseline=b,model=m,cases=len(items),blocks=len(groups),min_gain_pct=min(changes,default=''),max_gain_pct=max(changes,default=''),
                      excluding_avis_gain_pct=100*(1-mae(drop,m)/mae(drop,b)) if len(drop)<len(items) else ''))
    if emit:
        write(out/'time_groups.csv',result);write(out/'time_sensitivity.csv',without)
if __name__=='__main__':
    if sys.flags.optimize:raise SystemExit('Enable assertions.')
    print(validate(Path(sys.argv[2]) if len(sys.argv)>2 else root.parents[1],Path(sys.argv[1]),'--emit' in sys.argv))

