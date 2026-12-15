"""Price-conditional residual forecasts. All coefficients are estimated from past outcomes."""
import numpy as np
from itertools import product
from markets import stack

FAMILIES={
    'text':[['score'],['volume','density','early'],['score','original','dist'],['original','dist','ratio']],
    'order':[['score','order'],['volume','density','early','order'],['score','original','dist','order'],['original','dist','ratio','order']],
    'agent':[['yes','fin','unresolved'],['yes','amount','adverse','unresolved'],['prior','qualified','hard','fin'],['yes','position','prior','amount','fin','unresolved']],
}
FAMILIES['combined']=[a+b for a,b in zip(FAMILIES['text'],FAMILIES['agent'])]
PENS=[5,20,80,320]
def run(rows,h,y,price,family):
    """Use all available earlier filings with observed outcomes. One intercept-free correction per price forecast."""
    short=h=='short';fresh=h=='update'
    origin='end_short' if fresh else 'filed'
    cutoff='end_short' if short else 'end_main'
    tr_end=np.array([v[cutoff] for v in rows])
    when=np.array([v[origin] for v in rows])
    # Scale shifts with known issuer risk, never future realized volatility.
    scale=np.maximum(stack(rows,'fmed252'),.04)
    re=y-price
    specs=list(product(range(4),['raw','relative','bounded'],PENS,[.5,1.]))
    mats=[np.column_stack([stack(rows,k) for k in cols]) for cols in FAMILIES[family]]
    pred=np.zeros((len(rows),len(specs)))
    keys=['+'.join(FAMILIES[family][i])+'/'+t+'/'+str(p)+'/'+str(f) for i,t,p,f in specs]
    counts=[]
    for date in np.unique(when):
        now=np.flatnonzero(when==date);past=np.flatnonzero(tr_end<date)
        counts.append((date,len(past),max(tr_end[past],default='')))
        if len(past)<8:continue
        residual=re[past]
        med=np.median(residual);width=2.5*1.4826*np.median(abs(residual-med))
        Y=np.column_stack([residual,residual/scale[past],np.clip(residual,med-width,med+width)])
        store={}
        for i,A in enumerate(mats):
            mu=A[past].mean(0);sd=np.maximum(.15,A[past].std(0))
            X=(A[past]-mu)/sd
            target=(A[now]-mu)/sd
            for pen in PENS:
                g=X.T@X+np.eye(X.shape[1])*pen
                adj=target@np.linalg.solve(g,X.T@Y)
                adj[:,1]*=scale[now]
                for j,method in enumerate(['raw','relative','bounded']):
                    store[i,method,pen]=adj[:,j]
        pred[now]=np.column_stack([store[i,j,p]*frac for i,j,p,frac in specs])
    pred+=price[:,None]
    if not short:pred=np.maximum(0,pred)
    return keys,pred,counts

