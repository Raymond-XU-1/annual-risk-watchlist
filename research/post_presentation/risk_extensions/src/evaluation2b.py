"""Paired forecast comparisons, transfer checks and dependence diagnostics."""
from collections import defaultdict
from itertools import product
import math
import numpy as np
from sections import write,read
from cases2b import drivers

def v(rows,key):return np.array([float(z[key]) for z in rows])
def loss(y,pr,binary):
    return (y-pr)**2 if binary else 100*abs(y-pr)
def gain(b,a):return 100*(1-np.mean(a)/np.mean(b)) if np.mean(b)>0 else ''
def groups(rows):
    by=defaultdict(list)
    for r in rows:by[r['cohort'],r['task'],r['window']].append(r)
    return by
def stats(y,p,base,binary):
    b=loss(y,base,binary);a=loss(y,p,binary)
    q=1-sum((y-p)**2)/sum((y-base)**2)
    if binary:
        yes=p[y==1];no=p[y==0]
        auc=float(np.mean((yes[:,None]>no)+.5*(yes[:,None]==no))) if len(no)*len(yes)>0 else ''
        logloss=-np.mean(y*np.log(p)+(1-y)*np.log1p(-p))
    else:
        auc=logloss=''
    return dict(n=len(y),metric='Brier' if binary else 'MAE_pp',reference_loss=b.mean(),
        model_loss=a.mean(),gain_pct=gain(b,a),loss_delta=(a-b).mean(),wins=int(sum(a<b-1e-10)),
        losses=int(sum(a>b+1e-10)),ties=int(sum(abs(a-b)<=1e-10)),
        rmse_pp='' if binary else np.sqrt(np.mean((y-p)**2))*100,squared_error_skill=q,
        avg_forecast=p.mean(),avg_actual=y.mean(),events=int(sum(y)) if binary else '',auc=auc,logloss=logloss)

def blocks(rows):
    labels=np.zeros(len(rows),int);last='';j=-1
    for i,r in sorted(enumerate(rows),key=lambda z:z[1]['start']):
        if r['start']>last:j+=1
        labels[i]=j;last=max(last,r['end'])
    return labels
def jack(b,a,key):
    unique=np.unique(key)
    if len(unique)<2:return '','',''
    g=np.array([gain(b[key!=z],a[key!=z]) for z in unique])
    return g.min(),g.max(),unique[np.argmax(abs(g-gain(b,a)))]
def diagnostic(group,b,a,rng):
    # Subtract baseline loss, so negative differences favor the augmented forecast.
    iss=np.array([r['ticker'] for r in group]);month=np.array([r['filed'][:7] for r in group])
    C=blocks(group)
    out={}
    for tag,ids in [('firm',iss),('month',month),('period',C)]:
        count=len(set(ids));out[tag+'s']=count
        lo,hi,e=jack(b,a,ids)
        out[tag+'_min_gain']=lo;out[tag+'_max_gain']=hi;out[tag+'_influence']=e
        by=np.array([[np.sum((a-b)[ids==z]),np.sum(ids==z)] for z in np.unique(ids)])
        if tag in ('firm','period'):
            if count<2:L=H=''
            else:
                draws=rng.integers(0,count,size=(4000,count))
                sampled=by[draws].sum(axis=1)
                L,H=np.percentile(sampled[:,0]/sampled[:,1],[2.5,97.5])
            out[tag+'_delta_lo']=L;out[tag+'_delta_hi']=H
    if count<=16:
        signs=np.array(list(product([-1,1],repeat=count)))
        out['period_flip_p']=np.mean(abs(signs@by[:,0])>=abs(by[:,0].sum())-1e-12)
    else:
        signs=rng.choice([-1,1],size=(50000,count))
        out['period_flip_p']=(1+sum(abs(signs@by[:,0])>=abs(by[:,0].sum())-1e-12))/(1+len(signs))
    for key,flag in [('ex_shock',[not r['start']<='2025-04-09'<=r['end'] for r in group]),
                     ('ex_review',[r['label']!='review' for r in group]),
                     ('ex_worst',np.arange(len(b))!=b.argmax()),
                     ('ex_avis',[r['ticker']!='CAR' for r in group])]:
        out[key+'_n']=sum(flag);out[key+'_gain']=gain(b[flag],a[flag]) if any(flag) else ''
    return out

def compare(cases,rows,names,out):
    by=groups(rows)
    scores=[];tests=[];robust=[];calibration=[];delta=[];attribution=[];support=[]
    rng=np.random.default_rng(20261213)
    for (g,t,h),z in by.items():
        binary=t.startswith('spike')
        y=v(z,'actual');base=v(z,'price');b=loss(y,base,binary)
        k=dict(cohort=g,task=t,window=h)
        for name in names:
            p=v(z,name)
            scores.append(dict(k,model=name,**stats(y,p,base,binary)))
            if binary and name in ('price','combined','simple','legacy','mix_plus'):
                for l,u in zip([0,.05,.10,.2,.4],[.05,.1,.2,.4,1]):
                    sel=(p>=l)&(p<u)
                    if any(sel):calibration.append(dict(k,model=name,lower=l,upper=u,n=sum(sel),
                        predicted=p[sel].mean(),observed=y[sel].mean(),count=int(y[sel].sum())))
        for bench,name in [('price','combined'),('labels','combined'),('text','text_plus'),('mix','mix_plus'),
                           ('price','legacy_calm'),('simple','price'),('simple','combined'),('types','by_type'),
                           ('severity','combined'),('price','severity'),('price','types')]:
            a=loss(y,v(z,name),binary);ref=loss(y,v(z,bench),binary)
            comp=dict(k,comparator=bench,model=name,**stats(y,v(z,name),v(z,bench),binary))
            delta.append(comp)
            if name=='combined' and bench=='price' or name=='legacy_calm' and t=='relative':
                detail=dict(comp,**diagnostic(z,ref,a,rng))
                robust.append(detail)
                if t in ('idio','down','spike150') and name=='combined':
                    tests.append(detail.copy())
        if t not in ('spike125','spike200','idio126'):
            for label,sel in [('yes',[i for i,r in enumerate(z) if r['label']=='yes']),
                              ('no',[i for i,r in enumerate(z) if r['label']=='no']),
                              ('review',[i for i,r in enumerate(z) if r['label']=='review'])]:
                if not sel:continue
                a=loss(y,v(z,'combined'),binary)
                attribution.append(dict(k,label=label,n=len(sel),total_gain_contribution_pct=100*(b[sel]-a[sel]).sum()/b.sum(),
                    within_label_gain_pct=gain(b[sel],a[sel]),avg_price_error=b[sel].mean(),avg_combined_error=a[sel].mean()))
    # One conservative, explicit family of 4 cohorts x 3 targets x 3 forecast origins.
    assert len(tests)==36
    top=0
    for j,r in enumerate(sorted(tests,key=lambda z:z['period_flip_p'])):
        top=max(top,(len(tests)-j)*r['period_flip_p'])
        r['holm_36']=min(1,top)
    for tag in ('Dow','FY26','Feb','Offcycle'):
        for col,d in enumerate(drivers):
            a=[x for x in cases if x['cohort']==tag]
            yes=[x for x in a if x['full'][2+col]]
            support.append(dict(cohort=tag,driver=d,n_all=len(a),exposed=len(yes),
                n_scored_first=sum(bool(x['score'] and x['end_short']) for x in yes),
                n_scored_later=sum(bool(x['score'] and x['end_main']) for x in yes),
                stage1=sum(x['full'][2+col]==1 for x in yes),stage2=sum(x['full'][2+col]==2 for x in yes),
                stage3=sum(x['full'][2+col]==3 for x in yes)))
    updates=[]
    for (g,t,h),z in by.items():
        if h!='later':continue
        idx={r['case']:r for r in by[g,t,'refresh']}
        assert len(z)==len(idx)
        fresh=[idx[r['case']] for r in z]
        assert np.allclose(v(z,'actual'),v(fresh,'actual'))
        y=v(z,'actual');binary=t.startswith('spike')
        for baseline,name in [('price','price'),('combined','combined'),('price','combined'),('mix','mix'),('mix','mix_plus')]:
            f=loss(y,v(z,baseline),binary)
            q=loss(y,v(fresh,baseline),binary)
            a=loss(y,v(fresh,name),binary)
            updates.append(dict(cohort=g,task=t,filing_model=baseline,refreshed_model=name,n=len(y),filing_loss=f.mean(),
                refreshed_no_change=q.mean(),refreshed_loss=a.mean(),timing_pct=gain(f,q),
                increment_pct_of_initial=100*(q.mean()-a.mean())/f.mean(),total_pct=gain(f,a),increment_pct_of_refresh=gain(q,a),
                **diagnostic(fresh,f,a,rng)))
    for name,records in [('scores',scores),('contrasts',delta),('sensitivity',robust),('family',tests),
        ('calibration',calibration),('attribution',attribution),('update_split',updates),('event_support',support)]:
        write(out/(name+'.csv'),records)
    return scores,tests
