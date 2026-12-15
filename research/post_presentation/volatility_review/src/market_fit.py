"""Parallel price-only and implied-volatility candidates. Labels and filing text are not used here."""
from files import *
from data import *
from math import log
import numpy as np

def arr(rows,key):
    return np.array([v[key] for v in rows],float)

def price_models(rows,grid,task,mode='rolling',excluded='',cache=None):
    sh=task=='short';fresh=task=='update'
    allrows=grid+rows
    g=len(grid)
    base='u_' if fresh else ''
    col=lambda k:arr(allrows,k)
    q=lambda k:col(base+k)
    v=col('fv63');m=col('mv63')
    raw=col(level(task))
    off=v-m if sh else np.zeros(len(v))
    yr=raw+off
    refy=col('spy21' if sh else 'real_market')
    valid=np.array([v['ticker']!=excluded for v in grid])
    ends=np.array([x[end(task)] for x in grid])
    origin_dates=np.array([r[origin(task)] for r in rows])
    left={}
    def absorb(k,stock,bench):left[k]=stock-(bench if sh else 0)
    absorb('carry',v,m)
    absorb('hist126',col('fwin126'),col('mwin126'))
    absorb('ewma',q('ew'),q('m_ew'))
    absorb('robust',np.sqrt(v*col('fmed252')),np.sqrt(m*col('mmed252')))
    absorb('smooth_rv',(.5*q('real')+.3*q('last21')+.2*col('fv252')),
           (.5*q('ratio')+.3*(col('spy21') if fresh else col('mv21'))+.2*col('mv252')))
    if fresh:absorb('month',col('stock21'),col('spy21'))
    long_hist=['v5','v21','v63','v252','win63','med252','drop63','abs63','bipower']
    simple=[];full=[]
    for pre in ['f','m']:
        simple.extend(np.log(col(pre+k)) for k in long_hist[:4])
        full.extend(np.log(col(pre+k)) for k in long_hist)
        full.extend([col(pre+'ret21'),col(pre+'ret63'),col(pre+'jump')/col(pre+'v63')])
    full.extend([col('beta63'),col('beta252'),np.log(col('idio63')),np.log(col('idio252'))])
    if fresh:
        z=[np.log(col(k)) for k in ['stock21','spy21','f_end5','m_end5']]+[col('f_post_return'),col('m_post_return')]
        full+=z;simple+=z
    expectations=[np.log(q('vix')),np.log(q('v3')),q('slope'),q('vix_spread')]
    risk=[np.log(q(k)) for k in ['idmed','res','real','ew','neg','ratio','m_ew','last21']]+[q('b'),q('tail')]
    blocks={'har':simple,'full':full,'risk':risk}
    mats={name+suf:np.column_stack(z+opt) for name,z in blocks.items() for suf,opt in [('',[]),('_iv',expectations)]}
    ys=yr[:g] if sh else np.log(yr[:g])
    fitvars=['har','full','risk','har_iv','full_iv','risk_iv']
    modelnames=list(left)+['factor','factor_iv','factor_slope_iv']+[k+'_'+str(a) for k in fitvars for a in [20,60,240]]
    p=np.full((len(rows),len(modelnames)),np.nan)
    cutlog=[]
    times=np.array([r['filed'] for r in grid])
    for day in sorted(set(origin_dates)):
        test=np.flatnonzero(origin_dates==day)
        forecast=test+g
        latest=cutoff(day,mode)
        past=np.flatnonzero((ends<latest)&valid)
        assert len(past)>=100 and max(ends[past])<latest<=day
        cutlog.append(dict(mode=mode,excluded=excluded,task=task,origin=day,cutoff=latest,
                        last_mature=max(ends[past]),n_train=len(past),n_test=len(test)))
        ys_fit=ys[past]
        pred={k:x[forecast] for k,x in left.items()}
        # Take each historical market origin once, regardless of stock coverage.
        market_idx=past[np.unique(times[past],return_index=True)[1]]
        def cal(x):
            return x[forecast]*np.median(refy[market_idx]/x[market_idx])
        pr=q('vix') if sh else q('v3')
        term=q('vix') if sh else (np.sqrt((q('vix')**2+q('proxy')**2)/2) if fresh else q('proxy'))
        # Variance decomposition uses a shrunk beta and a blend of median and recent residual risk.
        noise=.5*q('idmed')[forecast]+.5*q('res')[forecast]
        beta=.7*q('b')[forecast]+.3
        for tag,market in [('factor',cal(q('ratio'))),('factor_iv',cal(pr)),('factor_slope_iv',cal(term))]:
            pred[tag]=np.sqrt(noise**2+(beta*market)**2)-(market if sh else 0.)
        for model in fitvars:
            mat=mats[model]
            a=mat[past]
            center=a.mean(0);s=a.std(0);s[s<1e-8]=1.
            x=(a-center)/s
            z=(mat[forecast]-center)/s
            mu=ys_fit.mean()
            xy=x.T@(ys_fit-mu);xx=x.T@x
            for lam in [20,60,240]:
                score=z@np.linalg.solve(xx+np.eye(x.shape[1])*lam,xy)+mu
                pred[model+'_'+str(lam)]=score if sh else np.exp(score)
        p[test]=np.column_stack([pred[k]-off[forecast] for k in modelnames])
    fail=np.flatnonzero(col('fallback')[g:])
    p[fail]=0. if sh else v[g:][fail,None]
    assert np.all(np.isfinite(p)) and (sh or np.min(p)>0)
    if sh:
        duplicate=modelnames.index('factor_slope_iv')
        p=np.delete(p,duplicate,axis=1)
        del modelnames[duplicate]
    y=raw[g:]
    target_ends=np.array([v[end(task)] for v in rows])
    dev=np.array([v['ready'] and v['ticker']!=excluded for v in rows])&(target_ends<split)
    assert not np.any(dev & (origin_dates>=split))
    mae=np.mean(abs(p[dev]-y[dev,None]),axis=0)*100
    book=[]
    predictions={'reference':p[:,modelnames.index('carry')], 'incumbent':p[:,modelnames.index('hist126' if sh else 'full_60')],
                 'ewma':p[:,modelnames.index('ewma')],'factor':p[:,modelnames.index('factor')],
                 'factor_iv':p[:,modelnames.index('factor_iv')],'full_iv':p[:,modelnames.index('full_iv_60')]}
    for family in ['price','options','pool']:
        selected=[]
        for i in np.argsort(mae,kind='stable'):
            if family!='pool' and ('_iv' in modelnames[i])!=(family=='options'):continue
            if len(selected)<3 and not any(np.allclose(p[dev,j],p[dev,i],atol=1e-10,rtol=0) for j in selected):
                selected.append(int(i))
            book.append(dict(task=task,mode=mode,omitted=excluded,family=family,model=modelnames[i],development_n=sum(dev),
                  dev_mae=mae[i],selection_order=selected.index(i)+1 if i in selected else 0))
        assert len(selected)==3
        predictions[family]=p[:,selected].mean(1)
    predictions['half']=.5*predictions['price']+.5*predictions['options']
    predictions['simple_mix']=.5*predictions['incumbent']+.25*predictions['factor']+.25*predictions['factor_iv']
    return predictions,book,cutlog,p,modelnames

