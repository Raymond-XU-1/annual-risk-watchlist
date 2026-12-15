"""Paired diagnostics. gains in annualized volatility percentage points."""
import numpy as np
def stats(y,p,ref):
    return dict(n=len(y),mae=100*np.mean(abs(y-p)),rmse=100*np.sqrt(np.mean((p-y)**2)),r2=1-np.sum((y-p)**2)/np.sum((y-ref)**2))

def contrast(a,b,rows,y,base,new,rng):
    g=(np.abs(y-base)-np.abs(y-new))*100
    out=dict(base=a,alternative=b,mae_base=100*np.mean(abs(y-base)),mae_new=100*np.mean(abs(y-new)),gain_pp=g.mean(),
            gain_pct=g.mean()/np.mean(abs(y-base)),wins=int(sum(g>1e-10)),losses=int(sum(g< -1e-10)))
    for key in ['ticker','quarter']:
        ids=sorted(set(r[key] for r in rows))
        M=np.array([[int(r[key]==v) for r in rows] for v in ids],float)
        n=M.sum(1);z=M@g
        w=rng.multinomial(len(ids),np.repeat(1/len(ids),len(ids)),10000)
        lo,hi=np.percentile(w@z/(w@n),[2.5,97.5])
        rest=(g.sum()-z)/(len(g)-n)
        out.update({key+'_n':len(ids),key+'_low':lo,key+'_high':hi,key+'_wins':int(sum(z>1e-10)),key+'_omit_min':rest.min(),key+'_omit_max':rest.max()})
        if key=='ticker':
            sims=rng.choice([-1.,1.],(10000,len(z)))@z
            out['issuer_p']=(1+np.sum(abs(sims)>=abs(g.sum())-1e-10))/10001
    return out

def holm(items):
    v=0.
    for j,row in enumerate(sorted(items,key=lambda r:r['issuer_p'])):
        v=max(v,min(1,row['issuer_p']*(len(items)-j)))
        row['holm']=v

def agreement(rows,a,b):
    keys=['yes','no','review']; n=len(rows)
    same=sum(r[a]==r[b] for r in rows)
    ref=sum(sum(r[a]==k for r in rows)*sum(r[b]==k for r in rows) for k in keys)/n**2
    certain=[r for r in rows if 'review' not in (r[a],r[b])]
    return dict(pair=a+' vs '+b,n=n,same=same,agreement=same/n,kappa=(same/n-ref)/(1-ref),definite=len(certain),definite_same=sum(r[a]==r[b] for r in certain))

