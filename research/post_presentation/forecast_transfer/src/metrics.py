"""Keep all pairwise scores matched. The comparison unit is an issuer and date."""
from collections import defaultdict,Counter
from itertools import groupby
import numpy as np
from market import write
def samples(a):
    group=a['group'];yield group
    if group=='external':
        yield 'calendar_year_'+a['filed'][:4]
        yield a['industry']
        if a['filed']>='2026':yield 'external_2026'
        if a['filed']>'2026-06-01':yield 'external_after_June1'
    if group=='calendar':yield 'control_'+a['filed']
    if group=='FY2026' and a['filed']>'2026-06-01':yield 'FY26_after_June1'
    if group=='FY2026' and a['filed']>'2026-03-31':yield 'FY26_after_March31'
def score(rows,out,intervals):
    by=defaultdict(dict)
    for a in rows:
        if a['actual']=='':continue
        for sample in samples(a):by[sample,a['task'],a['case']][a['method']]=a
    matched=defaultdict(list)
    for (sample,task,case),pred in by.items():
        for k,a in pred.items():
            control='incumbent'
            for prefix in ('blend','incumbent'):
                if k.startswith(prefix+'_'):control=prefix
            if k=='frozen_2023':control='frozen_incumbent'
            versus=[control]
            if k in ('incumbent','blend','incumbent_gate'):versus+=['carry']
            if task=='update' and k in ('incumbent','blend'):versus+=['filed','refit','day21','filed_blend']
            if k in ('incumbent_gate','incumbent_evidence') and 'incumbent_text' in pred:versus+=['incumbent_text']
            for b in versus:
                matched[sample,task,b,k].append((a,pred[b]))
    table=[];unc=[];deletes=[];months=[];detail=[]
    rng=np.random.default_rng(40002026)
    for (sample,task,base,model),cells in sorted(matched.items()):
        y=np.array([r['actual'] for r,_ in cells],float)
        ref=np.array([r['carry'] for r,_ in cells],float)
        p=np.array([r['forecast'] for r,_ in cells],float)
        b=np.array([z['forecast'] for _,z in cells],float)
        issuer=np.array([z['ticker'] for _,z in cells]);month=np.array([z['filed'][:7] for _,z in cells])
        old=abs(b-y)*100;err=abs(p-y)*100;delta=old-err
        def skill(ref):return 1-sum((y-p)**2)/sum((y-ref)**2) if sum((y-ref)**2)>1e-18 else ''
        row=dict(sample=sample,task=task,baseline=base,method=model,n=len(y),companies=len(set(issuer)),months=len(set(month)))
        def pct(i):return 100*delta[i].mean()/old[i].mean() if old[i].mean()>1e-12 else ''
        def qlike(p):
            if task=='short':return ''
            v=(y/p)**2
            return (v-np.log(v)-1).mean()
        table.append(dict(row,base_mae=old.mean(),mae=err.mean(),gain_pp=delta.mean(),reduction_pct=pct(slice(None)),
            wins=int(sum(delta>1e-8)),losses=int(sum(delta< -1e-8)),ties=int(sum(abs(delta)<=1e-8)),median_ae=np.median(err),
            base_rmse=100*np.sqrt(np.mean((b-y)**2)),rmse=100*np.sqrt(np.mean((p-y)**2)),r2_carry=skill(ref),r2_baseline=skill(b),
            base_qlike=qlike(b),qlike=qlike(p)))
        if sample not in ('external','external_2026','calendar','prior49','FY2026','control_2026-06-01','control_2026-09-02'):continue
        if (model,base) not in [('incumbent','carry'),('blend','incumbent'),('blend','carry'),('incumbent','filed'),('blend','filed_blend'),('incumbent','refit'),('blend','day21'),('incumbent_gate','incumbent'),('incumbent_evidence','incumbent'),('incumbent_verdictgate','incumbent'),('incumbent_text','incumbent'),('blend_text','blend'),('blend_gate','blend')]:continue
        if sample=='external' and (model.endswith('gate') or model.endswith('evidence')):continue
        for c,(a,_) in enumerate(cells):detail.append(dict(row,case=a['case'],filed=a['filed'],gain_pp=delta[c],baseline_ae=old[c],model_ae=err[c]))
        for axis,groups in [('issuer',issuer),('month',month)]:
            names=np.unique(groups);n=len(names)
            if n<2:continue
            index=np.array([groups==x for x in names])
            counts=index.sum(axis=1)
            totals=index@delta
            weights=rng.multinomial(n,np.full(n,1/n),size=5000)
            sims=(weights@totals)/(weights@counts)
            lo,hi=np.quantile(sims,[.025,.975])
            loo=[]
            for name,mask in zip(names,index):
                loo.append(pct(~mask))
                deletes.append(dict(row,exclude_by=axis,removed=name,removed_cases=int(mask.sum()),remaining_pct=loo[-1]))
                if axis=='month':months.append(dict(row,month=name,month_n=int(mask.sum()),month_gain_pp=delta[mask].mean(),month_pct=pct(mask)))
            unc.append(dict(row,axis=axis,clusters=n,boot_p025_pp=lo,boot_p975_pp=hi,loo_min_pct=min(loo),loo_max_pct=max(loo),
                equal_cluster_mean_gain_pp=np.mean(totals/counts),clusters_improved=int(sum(totals>1e-8))))
        for cnt in (1,3):
            if len(y)>cnt:
                mask=np.ones(len(y),bool);mask[np.argsort(-old)[:cnt]]=False
                deletes.append(dict(row,exclude_by='largest baseline misses',removed=str(cnt),removed_cases=cnt,remaining_pct=pct(mask)))
    for k,v in [('scores',table),('uncertainty',unc),('omissions',deletes),('months',months),('paired',detail)]:
        write(out/(k+'.csv'),v)
    band=defaultdict(list)
    for r in intervals:
        if r['actual']=='':continue
        for sample in samples(r):band[sample,r['task'],r['method'],r['nominal']].append(r)
    final=[]
    for (s,t,k,level),g in sorted(band.items()):
        y,l,u=(np.array([v[key] for v in g],float) for key in ('actual','low','high'))
        final.append(dict(sample=s,task=t,model=k,nominal=level,n=len(g),inside=int(sum((y>=l)&(y<=u))),coverage=np.mean((y>=l)&(y<=u)),below=int(sum(y<l)),
            above=int(sum(y>u)),width=100*np.mean(u-l),interval_score=100*np.mean(u-l+2/(1-level)*(np.maximum(0,l-y)+np.maximum(0,y-u)))))
    write(out/'coverage.csv',final)
    pending=[x for x in intervals if x['actual']=='']
    write(out/'pending.csv',pending)
    return table

