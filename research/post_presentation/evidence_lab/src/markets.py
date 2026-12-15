"""Forward-only price candidates. Each column is estimated before scoring."""
import numpy as np
from itertools import product
from collections import OrderedDict

def stack(r,key):
    return np.array([row[key] for row in r],dtype=float)
def price_bank(rows,grid,h):
    short=h=='short'; fresh=h=='update'
    origin='end_short' if fresh else 'filed'
    end='end_short' if short else 'end_main'
    ykey='short' if short else 'medium'
    t=grid+rows
    n=len(grid)
    col=lambda term:stack(t,term)
    f=col('fv63');m=col('mv63'); offset=(f-m) if short else f*0
    level=col(ykey)+offset
    scale=col('fmed252')
    va=['v5','v21','v63','v252','win63','med252','drop63','abs63','bipower']
    anchors={}
    for k in va+['win126']:
        anchors[k]=col('f'+k)-(col('m'+k) if short else 0)
    anchors['mean']=.5*(anchors['v63']+anchors['v252'])
    anchors['robust']=np.sqrt(f*scale)-(np.sqrt(m*col('mmed252')) if short else 0.)
    if fresh:
        anchors['persistence']=col('stock21')
        anchors['month_blend']=.5*(f+col('stock21'))
    mats={}
    li=lambda pre,keys:[np.log(col(pre+k)) for k in keys]
    for desc in ['har','relative','robust','all']:
        vals=[]
        if desc=='har':
            for pre in ['f','m']:vals.extend(li(pre,['v5','v21','v63','v252']))
        elif desc=='relative':
            vals.extend([col('f'+k)-col('m'+k) for k in va+['win126']])
            vals.extend([f,m,col('beta63'),col('idio63'),col('idio252')])
        elif desc=='robust':
            for pre in ['f','m']:
                vals.extend(li(pre,['drop63','win63','win126','med252','bipower']))
                vals.extend([col(pre+'jump')/col(pre+'v63'),col(pre+'ret21')])
            vals+=li('idio',['63','252'])
        else:
            for pre in ['f','m']:
                vals.extend(li(pre,va)+[col(pre+'ret21'),col(pre+'ret63'),col(pre+'jump')/col(pre+'v63')])
            vals.extend([col('beta63'),col('beta252')]+li('idio',['63','252']))
        if fresh:
            vals.extend(li('',['stock21','spy21','f_end5','m_end5'])+[col('f_post_return'),col('m_post_return')])
        mats[desc]=np.column_stack(vals)
    keys=['history/'+k for k in anchors]
    specs=list(product(mats,['uniform','decay'],['raw','transform','scaled'],['ordinary','clipped'],[10,60,240],[1.,.5]))
    keys.extend('/'.join(map(str,s)) for s in specs)
    # Future grid outcomes are physically excluded before fitting each cross-section.
    ends=np.array([x[end] for x in grid],dtype='datetime64[D]')
    dates=np.array([x[origin] for x in rows],dtype='datetime64[D]')
    store=np.full((len(rows),len(keys)),np.nan);checks=[]
    for date in np.unique(dates):
        past=np.flatnonzero(ends<date)
        at=np.flatnonzero(dates==date)
        test=at+n
        assert len(past)>=100 and ends[past].max()<date
        checks.append(dict(target=h,origin=str(date),observations=len(at),price_train=len(past),last_end=str(ends[past].max())))
        known=level[past];sf=scale[past]
        resp={'raw':known,'transform':np.arcsinh(known/.1) if short else np.log(known),'scaled':known/sf}
        Y=[]
        for name,q in resp.items():
            center=np.median(q);lim=3*1.4826*np.median(np.abs(q-center))
            Y.extend([q,np.clip(q,center-lim,center+lim)])
        Y=np.column_stack(Y)
        age=(date-ends[past]).astype(int)
        saved={}
        for desc,mat in mats.items():
            for wt in ['uniform','decay']:
                w=np.ones(len(past)) if wt=='uniform' else np.exp2(-age/365.25)
                w=w/w.mean()
                xx=mat[past];center=np.average(xx,axis=0,weights=w)
                sd=np.sqrt(np.average((xx-center)**2,axis=0,weights=w));sd[sd<1e-8]=1
                x=(xx-center)/sd;z=(mat[test]-center)/sd
                mu=np.average(Y,axis=0,weights=w)
                gx=(x.T*w)@x;gy=(x.T*w)@(Y-mu)
                for pen in [10,60,240]:
                    yh=z@np.linalg.solve(gx+pen*np.eye(gx.shape[0]),gy)+mu
                    yh[:,2:4]=.1*np.sinh(yh[:,2:4]) if short else np.exp(yh[:,2:4])
                    yh[:,4:6]*=scale[test,None]
                    for j,(tr,rob) in enumerate(product(resp,['ordinary','clipped'])):
                        saved[desc,wt,tr,rob,pen]=yh[:,j] if short else np.maximum(.001,yh[:,j])
        base=anchors['win126'][test] if short else anchors['robust'][test]
        preds=[v[test] for v in anchors.values()]
        for *sp,portion in specs:
            preds.append(portion*saved[tuple(sp)]+(1-portion)*base)
        store[at]=np.column_stack(preds)-offset[test,None]
    fallback=np.array([bool(x['fallback']) for x in rows])
    store[fallback,:]=0. if short else f[n:][fallback,None]
    assert np.isfinite(store).all() and len(set(keys))==len(keys)
    if not short:assert np.all(store>0)
    ref='history/win126' if short else 'all/uniform/transform/ordinary/60/1.0'
    return keys,store,keys.index(ref),checks

def select(y,bank,dev,k=5):
    """Keep distinct development prediction paths. Later rows never break a tie."""
    scores=np.mean(abs(y[dev,None]-bank[dev]),axis=0)
    members=[];paths=set()
    for i in np.argsort(scores,kind='stable'):
        fp=tuple(np.round(bank[dev,i],10))
        if fp in paths:continue
        paths.add(fp);members.append(int(i))
        if len(members)==k:break
    assert len(members)==k
    return members,bank[:,members].mean(axis=1),scores

