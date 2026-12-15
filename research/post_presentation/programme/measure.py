"""Recompute the displayed numbers from case rows at full precision."""
from integrate import *
from itertools import groupby
def groups(items,by):
    result=defaultdict(list)
    for r in items:result[tuple(r[k] for k in by.split())].append(r)
    return result
def loss(z,model,t):
    return [(float(x[model])-float(x['actual']))**2 if t.startswith('spike') else abs(float(x[model])-float(x['actual']))*100 for x in z]
def check_scores(z,s,model,price='price'):
    t=s['task'];a=loss(z,model,t);b=loss(z,price,t)
    assert len(z)==int(s['n'])
    same(fmean(a),s['model_loss']);same(fmean(b),s['reference_loss'])
    same(100*(1-fmean(a)/fmean(b)),s['gain_pct'])
    same(fmean(a)-fmean(b),s['loss_delta'])
    assert sum(x<y-1e-10 for x,y in zip(a,b))==int(s['wins'])
    assert sum(x>y+1e-10 for x,y in zip(a,b))==int(s['losses'])
    assert sum(abs(x-y)<=1e-10 for x,y in zip(a,b))==int(s['ties'])
    p=[float(x[model]) for x in z];y=[float(x['actual']) for x in z]
    same(fmean(p),s['avg_forecast']);same(fmean(y),s['avg_actual'])
    spike=t.startswith('spike')
    if spike:
        assert s['metric']=='Brier' and all(q in (0,1) for q in y) and all(0<v<1 for v in p)
        same(sum(y),s['events'])
        same(-fmean(q*math.log(v)+(1-q)*math.log1p(-v) for q,v in zip(y,p)),s['logloss'])
        if s['auc']:same(fmean((u>v)+.5*(u==v) for u,c in zip(p,y) if c for v,d in zip(p,y) if not d),s['auc'])
    else:
        assert s['metric']=='MAE_pp'
        same(math.sqrt(fmean(v*v for v in a)),s['rmse_pp'])
    def sse(vals):return math.fsum(vals) if spike else math.fsum(q*q for q in vals)
    same(1-sse(a)/sse(b),s['squared_error_skill'])
def forecasts(data):
    cases=data['cases'];z=rows(E/'output/forecasts.csv');pend=rows(E/'output/pending.csv')
    assert len(z)==2466 and len(pend)==72
    models=list(z[0])[list(z[0]).index('simple'):]
    assert len(models)==27
    store={};out=[]
    for r in z+pend:
        k=r['case'];w=r['window'];t=r['task'];f=cases[k];key=k,t,w
        assert all(f[v]==r[v] for v in ('label','ticker','stage','cohort','filed'))
        assert r['origin']==f['day21' if w=='refresh' else 'filed'] and r['origin']>max(r['last_outcome'],r['grid_last'])
        assert r['end']==f['day21' if w=='first' else 'day63'] and bool(r['end'])==bool(r['actual'])
        assert r['start']==f['first_day' if w=='first' else 'day22'] and (not r['start'] or r['start']>r['origin'])
        assert key not in store;store[key]=r
        assert all(math.isfinite(float(r[a])) for a in models)
        out.append(dict(pick(r,'case task window origin start end beta pre63 actual'),**{a:float(r[a]) for a in models}))
    data['forecasts']=out;data['models']=models
    ds=groups(z,'cohort task window')
    ss=rows(E/'output/scores.csv')
    assert len(ss)==2376 and len(ds)==88
    assert len({(x['cohort'],x['task'],x['window'],x['model']) for x in ss})==len(ss)
    for s in ss:check_scores(ds[s['cohort'],s['task'],s['window']],s,s['model'])
    data['scores']=[pick(s,'cohort task window model n metric model_loss gain_pct wins losses ties squared_error_skill') for s in ss]
    family=rows(E/'output/family.csv')
    for s in family:check_scores(ds[s['cohort'],s['task'],s['window']],s,s['model'],s['comparator'])
    assert len(family)==36 and not any(float(s['holm_36'])<.05 for s in family)
    data['family']=family
    data['nCases']={g:{w:len(ds[g,'total',w]) for w in ['first','later','refresh']} for g in ['Dow','FY26','Feb','Offcycle']}
    assert sum(len(ds[g,'total','first']) for g in data['nCases'])==114
    assert sum(len(ds[g,'total','later']) for g in data['nCases'])==111
    assert len({x['ticker'] for x in ds['Dow','total','later']})==30
    return store
def revisions(data,store):
    z=rows(T/'output/revision_cases.csv')
    score=rows(T/'output/revision_scores.csv')
    nums={'prior49':49,'FY2026':7,'external':143,'new_dates':25,'calendar':72}
    assert Counter(x['group'] for x in z)==nums
    summary=[];tie=0
    for g,n in nums.items():
        q=[x for x in z if x['group']==g]
        v=dict(group=g,n=n)
        for s in score:
            if s['cohort']!=g:continue
            name=s['model'];a=loss(q,name,'total')
            same(fmean(a),s['mae'])
            same(math.sqrt(fmean(x*x for x in a)),s['rmse'])
            same(statistics.median(a),s['med_ae'])
            assert n==int(s['n']) and len({x['ticker'] for x in q})==int(s['issuers'])
            v[name]=fmean(a);v['companies']=s['issuers']
        for anchor,key in (('filed_blend','timing_gain'),('simple_mean','same_day_gain')):
            v[key]=100*(1-v['blend']/v[anchor])
        summary.append(v)
        for r in q:
            if (r['case'],'total','refresh') not in store:continue
            for w,m in [('later','filed_blend'),('refresh','blend')]:
                f=store[r['case'],'total',w];same(f['actual'],r['actual']);same(f['mix'],r[m])
                assert f['end']==r['end_main'] and f['start']==r['start_long']
            tie+=1
    assert tie==111,tie
    data['timing']=summary
    data['transferChecks']=2*tie
    bc=rows(E/'output/benchmark_cases.csv')
    roll=[];comps=groups(bc,'cohort task model')
    for r in bc:
        f=store[r['case'],r['task'],'refresh'];same(f['actual'],r['actual'])
        assert f['origin']==r['asof']
        if r['model']=='regression':
            for a in ('combined','price'):same(f[a],r[a])
        else:roll.append(r)
    assert len(roll)==444
    data['rolling']=roll
    for r in rows(E/'output/benchmark_checks.csv'):
        q=comps[r['cohort'],r['task'],r['updated_model']]
        peer={a['case']:a['price'] for a in comps[r['cohort'],r['task'],'rolling_mean']}
        for x in q:
            later=store[x['case'],r['task'],'later'];upd=store[x['case'],r['task'],'refresh']
            x['ref']={'same_model':x['price'],'updated_regression':upd['price'],'updated_rolling':peer[x['case']],
                      'filing_regression':later['price'],'updated_mix':upd['mix']}[r['reference']]
        check_scores(q,r,'combined','ref')
def readings(data,store):
    for line in (review/'readings/frozen.sha256').read_text().splitlines():
        h,filename=line.split('  ');assert digest(review/'readings'/filename)==h
    r=rows(review/'comparison/comparison.csv');checks=rows(review/'comparison/cross_tab.csv')
    assert len(r)==16 and sum(int(x['anchors']) for x in r)==54
    for x in r:
        if x['cohort']!='Control':
            c=data['cases'][x['case']];assert x['original']==c['label'] and x['original_stage']==c['stage']
        x['review']=path(review/'readings'/x['ticker']/'review.md')
        x['quotes']=rows(review/'readings'/x['ticker']/'candidates.csv')
        assert len(x['quotes'])*2==int(x['anchors'])
    for s in checks:
        g=[x for x in r if s['group']=='all' or (x['cohort']!='Control' if s['group']=='eligible_panel' else x['cohort']=='FY26')]
        agree=sum(x['original']==x['second'] for x in g)/len(g)
        prior=sum(sum(x['original']==q for x in g)*sum(x['second']==q for x in g) for q in ['yes','no','review'])/len(g)**2
        same(s['kappa'],(agree-prior)/(1-prior));same(s['observed'],agree)
    data.update(readings=r,kappa=checks[0]['kappa'])
    s=rows(review/'comparison/sensitivity.csv')
    u=rows(review/'stress/rolling.csv')
    for a,detail,tag in [(s,review/'comparison/cases.csv','price'),(u,review/'stress/predictions.csv','rolling')]:
        by=groups(rows(detail),'cohort task window' if tag=='price' else 'cohort task')
        for m in a:
            h=(m['cohort'],m['task'])
            q=by[h+(m['window'],)] if tag=='price' else by[h]
            assert len(q)==int(m['n'])
            for x in q:
                f=store[x['case'],x['task'],x.get('window','refresh')]
                same(x['actual'],f['actual'])
                if tag=='price':same(x['original'],f['combined'])
                else:x['recode']=x['second']
            for b in (tag,'original','recode'):same(fmean(loss(q,b,m['task'])),m['price' if b==tag else b])
            same(100*(1-float(m['original'])/float(m['price'])),m['old_gain' if tag=='price' else 'original_gain'])
            same(100*(1-float(m['recode'])/float(m['price'])),m['recode_gain'])
    data.update(alt=s,stress=u)
def historical(data):
    prs=rows(TALK/'predictions.csv');ss=rows(TALK/'scores.csv')
    assert len(prs)==8580 and len(ss)==120
    by=groups(prs,'window target model')
    for m in ss:
        q=by[m['window'],m['target'],m['model']]
        assert int(m['n'])==len(q) and all(x['latest_outcome']<x['filed'] for x in q)
        se=lambda a:sum((float(r['actual'])-float(r[a]))**2 for r in q)
        same(m['r2'],1-se('prediction')/se('persistence'))
        same(m['mae'],fmean(loss(q,'prediction','total')))
    data['November']=[r for r in ss if (r['window']=='22_63' and r['target']=='level' and r['model'] in ('A','B','C_content_20','D_evidence_20')) or
                           (r['window']=='1_21' and r['target']=='excess' and r['model'] in ('price_drift','calibrated_B','calibrated_D_evidence_20'))]
    assert len(data['November'])==7
def gather():
    d={};sections(d);watchlists(d);triage(d);store=forecasts(d)
    revisions(d,store);readings(d,store);historical(d)
    return d

