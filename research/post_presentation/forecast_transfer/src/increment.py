"""Exploratory incremental evidence and label stability on existing cohorts only."""
from market import *
from forecast import timing,tasks,Bank
def relabel(project,h):
    rev=project/'post_presentation/volatility_review/output'
    dec={r['case']:r for r in read(rev/'adjudication.csv')}
    assert len(dec)==22
    terms=runpy.run_path(str(project/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    for x in h:
        if x['case'] not in dec:continue
        d=dec[x['case']];v=d['alternative'];assert x['label']==d['first']
        quotes=[q['later_anchor'] for q in read(rev/'adjudications'/x['case']/'candidates.csv') if q['decision']=='yes']
        assert (v=='yes')==bool(quotes)
        def has(pattern):return int(any(pattern.search(s) if hasattr(pattern,'search') else re.search(pattern,s,re.I) for s in quotes))
        x['alt']=[int(v=='yes'),int(v=='review'),has(terms),has(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)'),has(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b')]
    assert sum('alt' in z for z in h)==22
def run(project,out,h,c,ext,grid):
    import panel
    relabel(project,h)
    sets={'prior49':[z for z in h if z['filed']>='2025-01-01'],'FY2026':c,'screen30':[z for z in ext if 'yes' in z]}
    assert len(sets['screen30'])==30
    details=[];rows=[];dist=[]
    for label,items in [('training',h),*sets.items()]:
        for f in panel.KEYS:
            dist.append(dict(cohort=label,indicator=f,n=len(items),positive=sum(z[f] for z in items),
                 short_scored=sum(bool(z['end_short']) for z in items),positive_short=sum(z[f] for z in items if z['end_short'])))
    for task in tasks:
        origin,finish,target=timing(task)
        bank=Bank(grid,task)
        for x in h+c+sets['screen30']:
            if x[origin]:x['origin_price']=bank.predict(x)['incumbent']
        def design(x,method):
            t=list(x['text']);e=[x[k] for k in panel.KEYS]
            if method=='text':return t
            if method=='verdict':return t+e[:2]
            if method=='alternate':return t+x.get('alt',e)
            if method=='interaction':
                assert task=='update' and x['end_short']<x['start_long']
                a=np.clip(x['short']/max(.1,x['fv63']),-1,1)
                return t+e+[a*e[0],a*e[1]]
            if method=='flags':return e
            return t+e
        def calc(train,x,method):
            mat=np.stack([design(i,method) for i in train])
            cen=mat.mean(0);s=mat.std(0);s[:5]=np.where(s[:5]<1e-8,1,s[:5])
            if method=='flags':s[:]=np.maximum(mat.std(0),.15)
            else:s[5:]=np.maximum(s[5:],.15)
            X=(mat-cen)/s
            y=np.array([i[target]-i['origin_price'] for i in train])
            b=np.linalg.solve(X.T@X+80*np.eye(X.shape[1]),X.T@y)
            val=x['origin_price']+((design(x,method)-cen)/s)@b
            return val if task=='short' else max(.001,val)
        for label,items in sets.items():
            matched=[]
            for x in items:
                if not x[finish]:continue
                train=[g for g in h if g[finish]<x[origin]]
                assert max(g[finish] for g in train)<x[origin] and x['case'] not in {g['case'] for g in train}
                m=dict(price=x['origin_price'])
                for method in (['text','verdict','all','alternate','flags']+(['interaction'] if task=='update' else [])):
                    m[method]=calc(train,x,method)
                if task=='short':m['gated']=m['all'] if x['vix']<20 else m['text']
                matched.append((x,m))
                for k,f in m.items():
                    details.append(dict(cohort=label,task=task,case=x['case'],baseline_text=m['text'],method=k,forecast=f,actual=x[target],n_train=len(train),max_end=max(q[finish] for q in train),origin=x[origin]))
            for m in matched[0][1]:
                for b in (['price'] if m in ('flags','text') else ['text','all'] if m=='alternate' else ['text']):
                    if m=='price':continue
                    y=np.array([x[target] for x,v in matched])
                    p=np.array([v[m] for x,v in matched]);base=np.array([v[b] for x,v in matched])
                    orig=100*abs(y-base);err=100*abs(y-p);diff=orig-err
                    def omissions(key):
                        k=[key(x) for x,v in matched]
                        vals=[100*diff[np.array(k)!=t].sum()/orig[np.array(k)!=t].sum() for t in sorted(set(k))] if len(set(k))>1 else ['']
                        return [min(vals),max(vals)]
                    i,j=omissions(lambda x:x['ticker']);a,d=omissions(lambda x:x['filed'][:7])
                    rows.append(dict(cohort=label,task=task,baseline=b,method=m,n=len(err),base_mae=orig.mean(),mae=err.mean(),gain_pp=diff.mean(),
                        reduction_pct=100*diff.mean()/orig.mean(),wins=int(sum(diff>1e-8)),losses=int(sum(diff< -1e-8)),
                        r2_increment=1-sum(err**2)/sum(orig**2),issuer_min=i,issuer_max=j,month_min=a,month_max=d))
    write(out/'agent_scores.csv',rows);write(out/'agent_cases.csv',details);write(out/'feature_shift.csv',dist)

