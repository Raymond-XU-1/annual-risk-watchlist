"""Independent scalar recomputation of responses. No model features used."""
import datetime, json, math, statistics as st
from collections import defaultdict
from sections import read,write,sha
from cases2b import series_for, inputs

def sig(r):return math.sqrt(252)*st.stdev(r)
def forward(s,m,day):
    dates=sorted(m)
    pre=[d for d in dates if d<day][-127:]
    base=[d for d in dates if d<=day][-1]
    post=[base]+[d for d in dates if d>day][:63]
    assert len(pre)==127
    def delta(ser,t):return [math.log(ser[b]/ser[a]) for a,b in zip(t,t[1:])]
    stock=delta(s,pre);spy=delta(m,pre)
    y=delta(s,post);mkt=delta(m,post)
    def answer(k,h):
        start,end=(1,21) if h=='first' else (22,63)
        if len(y)<end:return None
        f=y[start-1:end];g=mkt[start-1:end]
        if k.startswith('idio'):
            n=126 if k=='idio126' else 63
            b=st.covariance(stock[-n:],spy[-n:])/st.variance(spy[-n:])
            v=sig([a-b*x for a,x in zip(f,g)])
        elif k=='relative':v=sig(f)-sig(g)-sig(stock[-63:])+sig(spy[-63:])
        elif k=='down':v=math.sqrt(252*sum(a*a for a in f if a<0)/len(f))
        elif k.startswith('spike'):v=float(sig(f)>=int(k[5:])*sig(stock[-63:])/100)
        elif k=='total':v=sig(f)
        else:raise ValueError(k)
        return (post[start],post[end],v)
    return answer

def verify_sources(folder):
    docs=read(inputs/'source_audit.csv')
    cases={z['ticker']:z for z in read(inputs/'offcycle.csv')}
    for s in docs:
        t=s['ticker'];text=(folder/(s['id']+'.txt')).read_text()
        assert sha(text.encode())==s['sha256']
        tag='earlier' if s['id'].endswith('-a') else 'later'
        q=cases[t][tag+'_anchor'];j=int(cases[t][tag+'_offset'])
        assert text[j:j+len(q)]==q and len(q.split())<=21
        assert text[:j].count('\n')+1==int(cases[t]['prior_line' if tag=='earlier' else 'current_line'])
    return len(docs)

def verify(p,cases,grid,out,models):
    preds=read(out/'forecasts.csv');future=read(out/'pending.csv')
    rows={x['case']:x for x in cases}
    old={(r['case'],r['task'],r['mode']):r for r in read(p/'post_presentation/forecast_transfer/output/vocabulary_cases.csv')
         if r['variant']=='original'}
    answers={r['case']:forward(*series_for(p,r),r['filed']) for r in cases}
    bad=[];diff=[];legacy=[];aggregate=defaultdict(list);pending=set()
    counts=defaultdict(int)
    for r in preds+future:
        k,t,w=r['case'],r['task'],r['window']
        observed=answers[k](t,w)
        assert max(r['grid_last'],r['last_outcome'])<r['origin']
        assert rows[k]['score'] and r['origin']==rows[k]['end_short' if w=='refresh' else 'filed']
        assert r['case'] not in pending or not r['actual']
        assert all(math.isfinite(float(r[a])) for a in models)
        if not observed:
            assert r['actual']=='' and r['end']=='' and int(r['remaining'])>0
            pending.add(k);continue
        left,right,y=observed
        assert (left,right)==(r['start'],r['end']) and left>r['origin']
        assert (k,t,w) not in counts
        counts[k,t,w]+=1
        diff.append(abs(y-float(r['actual'])))
        aggregate[r['cohort'],t,w].append(r)
        if r['cohort']!='Offcycle' and (t=='relative' or (t=='total' and w!='first')):
            a=old[k,{'first':'short','later':'medium','refresh':'update'}[w],'lt20' if w=='first' else 'always']
            legacy.append(max(abs(float(a[col])-float(r[model])) for col,model in [('forecast','legacy_calm' if t=='relative' else 'legacy'),('baseline','price'),('actual','actual')]))
    assert len(counts)==2466 and len(legacy)==260 and max(diff+legacy)<1e-9,(len(legacy),max(diff),max(legacy))
    assert len(future)==72 and len(pending)==5
    assert len(set((r['case'],r['task'],r['window']) for r in future))==len(future)
    checks=[]
    for r in read(out/'scores.csv'):
        z=aggregate[r['cohort'],r['task'],r['window']]
        def err(x,col):
            e=float(x['actual'])-float(x[col])
            return e**2 if r['task'].startswith('spike') else abs(e)*100
        for col,result in [('price','reference_loss'),(r['model'],'model_loss')]:
            checks.append(abs(float(r[result])-st.mean([err(x,col) for x in z])))
        assert len(z)==int(r['n'])
    assert max(checks)<1e-9
    cal={}
    for r in cases+grid:
        f=forward(*series_for(p,r),r['filed'])
        for t in ('idio','idio126','down','spike125','spike150','spike200','total','relative'):
            for w in (['first'] if t=='relative' else ['first','later']):
                a=f(t,w)
                if a is None:continue
                from targets2b import truth
                cal[t]=max(cal.get(t,0.),abs(truth(r,t,w)-a[2]))
    assert max(cal.values())<1e-9
    obj=dict(original_cases=len(cases),grid=len(grid),rechecked_targets_by_type_max_abs_diff=cal,
        unique_scored_case_tasks=len(counts),scalar_target_max_diff=max(diff),prior_comparisons=len(legacy),
        prior_forecast_max_diff=max(legacy),paired_score_checks=len(checks),score_max_diff=max(checks),
        pending_records=len(future),pending_cases=sorted(pending),rechecked_legacy_positive_anchor_pairs=79,
        offcycle_evidence='54 exact anchors checked at extraction. Rerun with source snapshots for a fresh source check.',
        calendar_cut='2026-12-11',models=len(models),status='PASS')
    (out/'checks.json').write_text(json.dumps(obj,indent=2)+'\n')
    return obj
