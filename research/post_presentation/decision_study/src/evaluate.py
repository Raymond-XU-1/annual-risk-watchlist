"""Matched forecast tests on fixed historical predictions. Positive gain favours the second method."""
from tableio import write, START
from attention import order
import numpy as np
from statistics import fmean

FILING = ['text','events','agent','selective','equal','selected_control']
COLUMNS = {
    'short':['p_short']+['short_'+m for m in FILING],
    'medium':['fv63','p_medium']+['medium_'+m for m in FILING]+['stock21','blend','refit','refresh']+
        ['update_'+m for m in FILING]+[a+b+c for a in ('update_','assisted_') for b in ('alarm','language','joint') for c in ('','_reverse')]
}
TESTS = [
 ('short','p_short','short_events'),('short','p_short','short_agent'),
 ('short','short_text','short_agent'),('short','short_selected_control','short_selective'),
 ('medium','p_medium','medium_events'),('medium','p_medium','medium_agent'),
 ('medium','medium_text','medium_agent'),('medium','medium_selected_control','medium_selective'),
 ('medium','p_medium','refresh'),('medium','refit','refresh'),
 ('medium','stock21','refresh'),('medium','blend','refresh'),
 ('medium','refresh','update_agent'),('medium','update_text','update_agent'),
 ('medium','p_medium','update_alarm'),('medium','p_medium','update_language'),
 ('medium','p_medium','update_joint'),('medium','update_alarm','update_joint'),
 ('medium','medium_selective','assisted_joint')
]

def subsets(rows,h):
    return {'later':[r for r in rows if r['filed']>=START],
        'development':[r for r in rows if r['filed']<START],'all':rows,
        'previous_matched':[r for r in rows if r[h+'_old']!=''],
        '2025':[r for r in rows if r['filed'][:4]=='2025'],
        'partial_2026':[r for r in rows if r['filed'][:4]=='2026']}

def loss(y,p):
    return 100*abs(p-y)

def clusters(rows,key):
    ids=sorted({r[key] for r in rows})
    return np.array([[r[key]==v for r in rows] for v in ids],float),ids

def resample(g,delta,rng):
    w=rng.multinomial(len(g),[1/len(g)]*len(g),10000)
    ci=np.percentile((w@(g@delta))/(w@g.sum(axis=1)),[2.5,97.5])
    omit=(delta.sum()-g@delta)/(len(delta)-g.sum(axis=1))
    return ci,omit

def score(rows,out):
    rng=np.random.default_rng(13122026)
    metrics=[]; comparisons=[]; omissions=[]
    for h,models in COLUMNS.items():
        for seg,sub in subsets(rows,h).items():
            y=np.array([s[h] for s in sub])
            ref=np.zeros(len(sub)) if h=='short' else np.array([s['fv63'] for s in sub])
            for m in models:
                p=np.array([s[m] for s in sub])
                assert np.isfinite(p).all() and (h=='short' or min(p)>=0)
                metrics.append(dict(target=h,sample=seg,model=m,n=len(y),firms=len({s['ticker'] for s in sub}),
                    mae=loss(y,p).mean(),rmse=100*np.sqrt(np.mean((p-y)**2)),
                    r2=1-((y-p)**2).sum()/((y-ref)**2).sum(),bias_pp=100*np.mean(p-y)))
            if seg not in ('later','all','previous_matched'):continue
            g,issuers=clusters(sub,'ticker'); c,quarters=clusters(sub,'quarter')
            for wh,a,b in TESTS:
                if wh!=h:continue
                v0=loss(y,np.array([r[a] for r in sub]));v1=loss(y,np.array([r[b] for r in sub]))
                dif=v0-v1
                ci,ij=resample(g,dif,rng); cq,qj=resample(c,dif,rng)
                flip=rng.choice([-1.,1.],(10000,len(g)))@(g@dif)
                pv=(1+np.count_nonzero(abs(flip)>=abs(dif.sum())-1e-10))/10001
                comparisons.append(dict(target=h,sample=seg,base=a,alternative=b,n=len(y),issuers=len(g),quarters=len(c),
                    mae_before=v0.mean(),mae_after=v1.mean(),gain_pp=dif.mean(),relative_gain_pct=100*dif.mean()/v0.mean(),
                    firm_low=ci[0],firm_high=ci[1],quarter_low=cq[0],quarter_high=cq[1],
                    min_omit_firm=ij.min(),max_omit_firm=ij.max(),min_omit_quarter=qj.min(),max_omit_quarter=qj.max(),
                    case_wins=sum(dif>1e-10),case_losses=sum(dif<-1e-10),issuer_wins=sum((g@dif)>1e-10),
                    issuer_p=pv,holm_later=''))
                if seg=='later':
                    for kind,ids,vec in [('issuer',issuers,ij),('quarter',quarters,qj)]:
                        for name,num in zip(ids,vec):
                            omissions.append(dict(target=h,base=a,alternative=b,unit=kind,omitted=name,gain_pp=num))
    later=sorted([x for x in comparisons if x['sample']=='later'],key=lambda x:x['issuer_p'])
    prev=0
    for i,t in enumerate(later):
        prev=max(prev,min(1.,(len(later)-i)*t['issuer_p']))
        t['holm_later']=prev
    write(out/'performance.csv',metrics)
    write(out/'paired_gains.csv',comparisons)
    write(out/'omissions.csv',omissions)

def budget(rows,out):
    data=[]
    for subset in ('later','all'):
        sub=subsets(rows,'medium')[subset]
        for alt in ['','_reverse']:
            for label in ['alarm','language','joint']:
                key=label+alt
                for group in ['complete','all']:
                    sample=sub
                    if group=='complete':
                        sample=[]
                        for part in (('development','later') if subset=='all' else ('later',)):
                            d=order(subsets(rows,'medium')[part],field='end_short',rev=bool(alt))
                            sample.extend(d[:len(d)//5*5])
                        assert sum(r['take_'+key] for r in sample)==len(sample)//5*2
                    for base,b in [('p_medium','update_'),('medium_selective','assisted_')]:
                        ma=lambda k:100*fmean(abs(r['medium']-r[k]) for r in sample)
                        data.append(dict(sample=subset,blocks=group,policy=key,n=len(sample),updated=sum(r['take_'+key] for r in sample),
                            price_or_assisted=base,initial_mae=ma(base),updated_mae=ma(b+key),gain_pp=ma(base)-ma(b+key)))
    write(out/'updates.csv',data)

def review_budget(rows,out):
    results=[]
    for h in ('short','medium'):
        for name,sub in subsets(rows,h).items():
            for model in ['text','agent','selective','selected_control','equal']:
                col=h+'_'+model
                n=(len(sub) if model=='agent' else sum(t['take'] for t in sub) if model in ('selective','equal') else 0)
                results.append(dict(target=h,period=name,model=model,n=len(sub),current_reads=n,
                    historical_training='selected only on reviewed branch' if model in ('selective','selected_control') else 'all',
                    mae=100*fmean(abs(r[h]-r[col]) for r in sub)))
    write(out/'review_cost.csv',results)

