"""Day 21 diagnostics and separate price validation on 2026 off-cycle issuers."""
from market import *
from forecast import Bank,fit
from collections import Counter
def nextset(project,out,train,existing):
    import panel
    manifest=read(data/'next_edgar.csv')
    assert {r['ticker'] for r in manifest}==set(__import__('json').loads((data/'next_list.json').read_text()))
    assert not {r['ticker'] for r in train+existing}.intersection({r['ticker'] for r in manifest})
    loc=project/'post_presentation'
    m=prices(loc/'fy2026_validation/inputs/prices/SPY.csv');cal=sorted(m)
    audit=[];group=[]
    for x in manifest:
        t=x['ticker'];d=x['filed'];key=t+'@'+d
        assert d<='2026-12-11'
        n=len(cal)-bisect_right(cal,d)
        status='prior filing' if d<='2026-06-01' else 'pending' if n<63 else 'scored'
        audit.append(dict(case=key,period=x['report'],sessions=n,status=status))
        if status!='scored':continue
        s=prices(data/'new_prices'/(t+'.csv'))
        r=dict(case=key,ticker=t,filed=d,fallback=0)
        r.update(panel.market(r,cal,s,m));update(r,cal,s,m)
        assert r['filed']>max(z['end_main'] for z in train)
        group.append(r)
    write(out/'next_eligibility.csv',audit)
    return group
def groups(h,c,ext,ct,extra):
    return {'prior49':[r for r in h if r['filed']>='2025'],'FY2026':c,'external':ext,'calendar':ct,'new_dates':extra}
def source(project,tag,r):
    t=r['ticker']
    if tag=='new_dates':return data/'new_prices'/(t+'.csv')
    if tag in ('external','calendar'):return data/'prices'/(t+'.csv')
    if tag=='FY2026':
        path=project/'post_presentation/fy2026_validation/inputs/prices'/r['source']
        if path.exists():return path
    return project/'research/local_inputs'/r['source']
def year_month(x):return x['filing_date'][:7]
def blocks(group):
    # Count connected components of the union of forward return intervals.
    latest='';n=0
    for x in sorted(group,key=lambda v:v['start_long']):
        if x['start_long']>latest:n+=1
        latest=max(latest,x['end_main'])
    return n
def run(project,out,h,c,ext,ct,grid):
    import forecasting
    extra=nextset(project,out,h,ext)
    data0=groups(h,c,ext,ct,extra)
    training_basis=np.stack([forecasting.basis(q,True) for q in grid])
    target=np.log([q['medium'] for q in grid]);end=np.array([q['end_main'] for q in grid])
    widths=training_basis.shape[1]
    assert widths==34
    columns={'refit':list(range(28)),'stock':list(range(28))+[28,30,32],'market':list(range(28))+[29,31,33],'updated':list(range(34))}
    @lru_cache(None)
    def four(date,k):
        a=end<date
        assert max(end[a])<date
        return fit(training_basis[a][:,columns[k]],target[a],60,False)
    old=Bank(grid,'medium');current=Bank(grid,'update')
    vv={dt.datetime.strptime(q['DATE'],'%m/%d/%Y').date().isoformat():float(q['CLOSE']) for q in read(project/'post_presentation/volatility_review/local_inputs/VIX_History.csv')}
    cal=sorted(set(prices(project/'research/local_inputs/SPY.csv'))|set(prices(project/'post_presentation/fy2026_validation/inputs/prices/SPY.csv')))
    check={(a['group'],a['case']):float(a['forecast']) for a in read(out/'predictions.csv') if a['task']=='update' and a['method']=='incumbent'}
    scores=[];rows=[];outliers=[];attrib=[];sens=[];diagnostics=[]
    values=['filed','filed_blend','carry','day21','roll63','simple_mean','refit','stock','market','updated','blend','half_roll']
    for label,items in data0.items():
        for r in items:
            if not r['end_main']:continue
            r['vix']=vv[r['last_pre']]
            assert not r['fallback']
            s=prices(source(project,label,r))
            idx=cal.index(r['end_short'])
            hist=cal[idx-63:idx+1]
            assert hist[-1]==r['end_short']<r['start_long']
            new=math.sqrt(252)*np.std(np.diff(np.log([s[d] for d in hist])),ddof=1)
            z=forecasting.basis(r,True)
            v={k:math.exp(four(r['end_short'],k)(z[cols])) for k,cols in columns.items()}
            now=current.predict(r);f=old.predict(r)
            assert abs(now['incumbent']-v['updated'])<1e-9
            if label!='new_dates':assert abs(check[(label,r['case'])]-v['updated'])<1e-9
            v.update(day21=r['stock21'],carry=r['fv63'],filed=f['incumbent'],filed_blend=f['blend'],roll63=new,simple_mean=(new+r['stock21'])/2,
                     half_roll=(new+v['updated'])/2,blend=now['blend'])
            a=dict(group=label,case=r['case'],ticker=r['ticker'],filing_date=r['filed'],end_short=r['end_short'],start_long=r['start_long'],end_main=r['end_main'],
                   latest_old=f['latest_grid_end'],latest_update=now['latest_grid_end'],actual=r['medium'],**v)
            rows.append(a)
    write(out/'revision_cases.csv',rows)
    def cohorts():
        for k in data0:
            yield k,[a for a in rows if a['group']==k]
        for yr in ['2023','2024','2025','2026']:
            yield 'external_'+yr,[a for a in rows if a['group']=='external' and a['filing_date'][:4]==yr]
        for day in ['2026-06-01','2026-09-02']:
            yield 'control_'+day,[a for a in rows if a['filing_date']==day and a['group']=='calendar']
        for k in ['external','prior49','FY2026','new_dates']:
            a=[r for r in rows if r['group']==k and not (r['start_long']<='2025-04-09'<=r['end_main'])]
            if len(a)<sum(r['group']==k for r in rows):yield k+'_no_April9',a
    rng=np.random.default_rng(12134000)
    for k,cases in cohorts():
        n=len(cases)
        y=np.array([r['actual'] for r in cases])
        p={m:np.array([r[m] for r in cases]) for m in values}
        errors={m:100*abs(w-y) for m,w in p.items()}
        for m in values:
            ratio=(y/p[m])**2
            scores.append(dict(cohort=k,model=m,n=n,issuers=len({r['ticker'] for r in cases}),time_groups=blocks(cases),mae=errors[m].mean(),
              med_ae=np.median(errors[m]),rmse=np.sqrt((errors[m]**2).mean()),qlike=(ratio-np.log(ratio)-1).mean(),
              r2_roll63=1-(errors[m]**2).sum()/(errors['roll63']**2).sum()))
        part={}
        for a,b in [('refit','filed'),('stock','market'),('market','stock')]:
            if a=='refit':part['later_fit']=errors[b]-errors[a]
            else:part[a+'_features']=.5*(errors['refit']-errors[a]+errors[b]-errors['updated'])
        total=errors['filed']-errors['updated']
        assert np.max(abs(sum(part.values())-total))<1e-9
        attrib.append(dict(cohort=k,n=n,**{j:w.mean() for j,w in part.items()},total_pp=total.mean(),fraction_cases_better=(total>0).mean()))
        for m,b in [('blend','filed_blend'),('blend','filed'),('blend','simple_mean'),('blend','updated'),('blend','roll63'),('updated','roll63'),('updated','filed'),('updated','day21'),('updated','simple_mean'),('updated','refit'),('half_roll','roll63'),('half_roll','updated'),('market','updated'),('stock','updated')]:
            change=errors[b]-errors[m];base=errors[b]
            pct=lambda mask:100*change[mask].sum()/base[mask].sum()
            info=dict(cohort=k,n=n,baseline=b,model=m,baseline_mae=base.mean(),mae=errors[m].mean(),gain_pp=change.mean(),gain_pct=pct(slice(None)),
                      wins=int(sum(change>1e-8)),losses=int(sum(change< -1e-8)))
            for axis,array in [('ticker',[z['ticker'] for z in cases]),('filing_month',[year_month(z) for z in cases])]:
                g=sorted(set(array))
                if len(g)<2:continue
                group=np.array([np.array(array)==t for t in g])
                weights=rng.multinomial(len(g),np.full(len(g),1/len(g)),size=5000)
                lo,hi=np.quantile((weights@(group@change))/(weights@group.sum(1)),[.025,.975])
                leave=[pct(~mask) for mask in group]
                sens.append(dict(info,axis=axis,units=len(g),p025_pp=lo,p975_pp=hi,loo_min=min(leave),loo_max=max(leave)))
            for omit in [1,3]:
                if omit>=n:continue
                mask=np.ones(n,dtype=bool);mask[np.argsort(-base)[:omit]]=False
                outliers.append(dict(info,omit=omit,remaining_gain_pct=pct(mask)))
            diagnostics.append(info)
    for f,r in [('revision_scores',scores),('attribution',attrib),('revision_sensitivity',sens),('trim',outliers),('revision_contrasts',diagnostics)]:write(out/(f+'.csv'),r)
    return len(extra)

