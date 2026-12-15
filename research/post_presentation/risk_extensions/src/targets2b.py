"""Targets and forecasting models. All volatilities are decimal annualized levels."""
import math, datetime as dt
from functools import lru_cache
import numpy as np
from cases2b import drivers
from sections import write

tasks=['total','idio','down','spike150','idio126','spike125','spike200']
horizons=['first','later','refresh']
def sd(x):
    return math.sqrt(252)*np.std(x,ddof=1)

def metric(x,m,kind,beta):
    if kind=='down':return math.sqrt(252*np.mean(np.minimum(x,0.)**2))
    if kind.startswith('idio'):return sd(x-beta*m)
    return sd(x)

def build_targets(r):
    x,m=r['pre']; y,s=r['post']
    assert abs(sd(x[-63:])-r['fv63'])<1e-8, r['case']
    r['measure']={}
    if len(y)>=21:
        assert abs(sd(y[:21])-sd(s[:21])-sd(x[-63:])+sd(m[-63:])-r['short'])<1e-8
    if len(y)==63:assert abs(sd(y[21:])-r['medium'])<1e-8
    for k in ['total','down','idio','idio126']:
        n=126 if k=='idio126' else 63
        u=m[-n:]-m[-n:].mean()
        beta=float(u@x[-n:]/(u@u))
        if n==63 and not r['fallback']:assert abs(beta-r['beta63'])<1e-8
        def value(a,b):return metric(a,b,k,beta)
        a={i:value(x[-i:],m[-i:]) for i in (21,63,126)}
        a['first']=value(y[:21],s[:21]) if len(y)>=21 else None
        a['later']=value(y[21:],s[21:]) if len(y)==63 else None
        a['refresh']=a['later']
        a['beta']=beta
        r['measure'][k]=a

def truth(r,k,h):
    if k=='relative':return r['short'] if r['end_short'] else None
    if k.startswith('spike'):
        v=r['measure']['total'][h]
        return int(v>=float(k[5:])/100*r['fv63']) if v is not None else None
    return r['measure'][k][h]

def features(r,k,h):
    from forecasting import basis
    x=basis(r,h=='refresh')
    if k in ('idio','idio126','down'):
        a=r['measure'][k]
        x=np.r_[x,[math.log(max(a[i],1e-6)) for i in ([21,63,126,'first'] if h=='refresh' else [21,63,126])]]
    return x

def sigmoid(a):return 1/(1+np.exp(-np.clip(a,-25,25)))
def logit(p):return np.log(p/(1-p))
def logistic(X,y,penalty,offset=0):
    b=np.zeros(X.shape[1])
    for _ in range(32):
        p=sigmoid(offset+X@b)
        d=np.linalg.solve(X.T@((p*(1-p))[:,None]*X)+penalty,X.T@(y-p)-penalty@b)
        b+=d
        if max(abs(d))<1e-9:break
    assert np.isfinite(b).all() and max(abs(d))<1e-5
    return b

def predict_prices(grid,rows,k,h):
    from forecast import Bank
    binary=k.startswith('spike')
    origin='end_short' if h=='refresh' else 'filed'
    end='end_short' if h=='first' else 'end_main'
    # Preserve the previous implementation for both headline comparisons.
    incumbent=k=='relative' or (k=='total' and h!='first')
    if incumbent:
        bank=Bank(grid,{'first':'short','later':'medium','refresh':'update'}[h])
    else:
        ends=np.array([z[end] for z in grid])
        F=np.vstack([features(z,k,h) for z in grid])
        vals=np.array([truth(z,k,h) for z in grid])
    @lru_cache(None)
    def fit(cut):
        sel=ends<cut
        A=F[sel];y=vals[sel]
        assert len(A)>=100 and max(ends[sel])<cut
        cen=A.mean(0);s=A.std(0);s[s<1e-8]=1.
        Z=(A-cen)/s
        if binary:
            L=60*np.eye(Z.shape[1]+1);L[0,0]=0.
            b=logistic(np.c_[np.ones(len(y)),Z],y,L)
            intercept,coef=b[0],b[1:]
        else:
            yy=np.log(y.clip(min=1e-6));intercept=yy.mean()
            coef=np.linalg.solve(Z.T@Z+60*np.eye(Z.shape[1]),Z.T@(yy-intercept))
        return cen,s,coef,intercept,len(y),str(max(ends[sel])),y.mean()
    preds=[]
    for r in rows:
        cut=r[origin]
        if not cut:
            preds.append(None);continue
        if incumbent:
            a=bank.predict(r)
            base=a['incumbent'];blend=a['blend']
            latest=a['latest_grid_end'];n=a['price_n']
            if k=='total' and h=='later' and 'mprice' in r:assert abs(base-r['mprice'])<1e-8
        else:
            cen,s,w,inter,n,latest,rate=fit(cut)
            if r['fallback']:base=rate if binary else r['measure'][k][63]
            else:
                val=inter+((features(r,k,h)-cen)/s)@w
                base=float(sigmoid(val) if binary else np.exp(val))
            blend=None
        if binary:simple=rate
        elif k=='relative':simple=0.
        else:simple=r['measure'][k]['first' if h=='refresh' else 63]
        assert latest<cut
        preds.append((simple,base,(base+simple)/2 if blend is None else blend,n,latest))
    return preds

def feature_sets(cases):
    a=np.asarray([r['full'] for r in cases],float)
    strict=np.asarray([r['strict'] for r in cases],float)
    old=np.array([[r[k] for k in ('yes','unresolved','fin','amount','adverse')] for r in cases],float)
    raw=np.stack([r['text'] for r in cases])
    def full(t):return np.c_[old[:,1],t[:,0]/3,t[:,1],(t[:,2:]>0).astype(float)]
    w=full(a)
    modes={'labels':old[:,:2],'legacy':old,'stage_only':w[:,:2],'severity':w[:,:3],
           'types':np.c_[w[:,0],w[:,3:]],'combined':w,'by_type':np.c_[w[:,0],w[:,2],a[:,2:]/3],
           'text':raw,'text_plus':np.c_[raw,w],'strict':full(strict)}
    for i,d in enumerate(drivers):
        modes['type_'+d]=np.c_[w[:,0],(a[:,i+2]>0).astype(float),a[:,i+2]/3]
    return modes

def overlay(x,sel,i,base,y,binary,lam,has_text):
    A=x[sel]
    cen=A.mean(0);s=A.std(0).clip(min=.15)
    # Text columns have different units from event flags. Use their own dispersion.
    if has_text:
        raw=A[:,:5].std(0);raw[raw<1.e-8]=1.
        s[:5]=raw
    Z=(A-cen)/s;z=(x[i]-cen)/s
    reg=lam*np.eye(len(s))
    if binary:
        b=logistic(Z,y[sel],reg,logit(base[sel]))
        return float(sigmoid(logit(base[i])+z@b))
    b=np.linalg.solve(Z.T@Z+reg,Z.T@(y[sel]-base[sel]))
    return float(base[i]+z@b)

def execute(cases,grid,out):
    for r in cases+grid:build_targets(r)
    modes=feature_sets(cases)
    results=[];future=[]
    names=None
    for k,h in [('relative','first')]+[(k,h) for k in tasks for h in horizons]:
        binary=k.startswith('spike')
        pred=predict_prices(grid,cases,k,h)
        base=np.array([z[1] if z else np.nan for z in pred])
        blend=np.array([z[2] if z else np.nan for z in pred])
        y=np.array([truth(r,k,h) for r in cases],float)
        end='end_short' if h=='first' else 'end_main'
        idx=[j for j,r in enumerate(cases) if r['cohort']=='Dow']
        for i,r in enumerate(cases):
            if not r['score'] or pred[i] is None:continue
            simple,price,mix,n,latest=pred[i]
            origin=r['end_short'] if h=='refresh' else r['filed']
            start=r['start_short' if h=='first' else 'start_long']
            cut=(dt.date.fromisoformat(origin)-dt.timedelta(days=30)).isoformat()
            sel=[j for j in idx if cases[j][end]<origin]
            other=[j for j in sel if cases[j]['ticker']!=r['ticker']]
            lag=[j for j in sel if cases[j][end]<cut]
            assert i not in sel and min(len(sel),len(lag),len(other))>=15
            assert (not start or start>origin) and latest<origin
            def adj(name,lam=80,train=sel,anchor=base):
                v=overlay(modes[name],train,i,anchor,y,binary,lam,name in ('text','text_plus'))
                return v if k=='relative' or binary else max(.001,v)
            forecasts={'simple':simple,'price':price,'mix':mix}
            forecasts.update({nm:adj(nm) for nm in modes})
            forecasts.update(half=(simple+price)/2,low_penalty=adj('combined',20),high_penalty=adj('combined',240),
                omit_issuer=adj('combined',train=other),embargo=adj('combined',train=lag),
                mix_plus=adj('combined',anchor=blend),
                legacy_calm=forecasts['legacy'] if r['vix']<20 else price,
                combined_calm=forecasts['combined'] if r['vix']<20 else price)
            assert np.isfinite(list(forecasts.values())).all()
            assert not binary or all(0<v<1 for v in forecasts.values())
            names=list(forecasts)
            record=dict(cohort=r['cohort'],case=r['case'],ticker=r['ticker'],filed=r['filed'],task=k,
                window=h,origin=origin,start=start,end=r[end],grid_n=n,grid_last=latest,prior_filings=len(sel),
                last_outcome=max(cases[j][end] for j in sel),vix=r['vix'],stage=r['full'][0],label=r['label'],
                beta=r['measure'][k]['beta'] if k.startswith('idio') else '',pre63=r['fv63'],
                actual=y[i] if r[end] else '',**forecasts)
            if r[end]:results.append(record)
            else:future.append(record|dict(remaining=(21 if h=='first' else 63)-r['n_sessions']))
    write(out/'forecasts.csv',results)
    write(out/'pending.csv',future)
    return results,future,names
