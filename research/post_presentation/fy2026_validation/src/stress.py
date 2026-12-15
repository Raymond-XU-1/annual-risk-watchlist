"""Post-test checks, both signs and all trials retained."""
from models import *

def strategies(h,g):
    missing=[]
    for x in g:
        a=x['s_evidence'];b=x['s_labels'];p=x['price']
        other=predict_adjust(h,x,exclude=x['ticker'])
        otherlab=predict_adjust(h,x,exclude=x['ticker'],coding='labels')
        shifts=np.array([a,b,other])-p
        align=p
        if min(shifts)>0 or max(shifts)<0:align+=shifts[np.argmin(abs(shifts))]
        fresh=dict(evidence=a,verdict=b,other_issuers=other,other_verdict=otherlab,
                   median_three=p+np.median(shifts),consensus=align)
        for key,pred in fresh.items():x['check_'+key]=p if x['vix']>=20 else pred
    return ['check_'+k for k in fresh]

def analyze_short(h,c,out):
    old=[x for x in h if x['filed']>='2025']
    fy=[x for x in c if x['issuer_fy']==2026 and x['end_short']]
    controls=strategies(h,old+fy)
    ref=[];detail=[]
    for s,g in [('original_49',old),('2025',[x for x in old if x['filed'][:4]=='2025']),
                ('earlier_2026',[x for x in old if x['filed'][:4]=='2026']),('FY2026',fy),
                ('after_old_windows',[x for x in fy if x['filed']>max(o['end_short'] for o in h)])]:
        for k in controls:
            jack=[(x['ticker'],metrics([v for v in g if v is not x],k)['pct']) for x in g]
            stats=metrics(g,k)
            ref.append(dict(sample=s,model=k,**stats,without_one_min=min(x[1] for x in jack),
                            without_one_max=max(x[1] for x in jack),positive_omissions=sum(x[1]>0 for x in jack)))
            if s in ['original_49','FY2026']:
                for x in g:
                    detail.append(dict(sample=s,ticker=x['ticker'],date=x['filed'],model=k,price=x['price'],forecast=x[k],
                        actual=x['short'],gain_pp=100*(abs(x['price']-x['short'])-abs(x[k]-x['short']))))
    write(out/'post_short.csv',ref)
    write(out/'post_short_details.csv',detail)
    train=[]
    for x in fy:
        if x['vix']>=20:continue
        history=[q for q in h if q['end_short']<x['filed']]
        for ex in history:
            pred=predict_adjust([y for y in history if y is not ex],x)
            train.append(dict(ticker=x['ticker'],removed=ex['case'],same_issuer=int(ex['ticker']==x['ticker']),
                        label=ex['label'],amount=ex['amount'],base=x['price'],initial=x['conditional'],revised=pred,
                        forecast_shift_pp=100*(pred-x['conditional']),
                        reduction_in_mae_pp=100*(abs(x['conditional']-x['short'])-abs(pred-x['short']))))
    train.sort(key=lambda z:-abs(z['forecast_shift_pp']))
    write(out/'training_influence.csv',train)
    return dict(influence_rows=len(train),policies=len(controls))

def medium(p,h,c,out):
    from tableio import typed
    from forecasting import basis
    grid=typed(p/'post_presentation/decision_study/data/grid.csv')
    X=np.array([basis(x,True) for x in grid]);Y=np.log(v(grid,'medium'));ends=np.array([x['end_main'] for x in grid])
    @lru_cache(None)
    def prices(loc):return {x['date']:float(x['adjusted_close']) for x in read(loc)}
    folder=p/'research/local_inputs'
    cal=sorted(set(prices(folder/'SPY.csv'))|set(prices(IN/'prices'/'SPY.csv')))
    for x in h+c:
        if not x['end_short']:continue
        if not x['old']:
            k=bisect_right(cal,x['filed']);days=cal[k-1:k+21]
            file=IN/'prices'/x['source']
            stock=prices(file if file.exists() else folder/x['source'])
            bench=prices((IN/'prices' if max(stock)>max(prices(folder/'SPY.csv')) else folder)/'SPY.csv')
            for code,key,series in [('f','stock21',stock),('m','spy21',bench)]:
                post=np.diff(np.log([series[day] for day in days]))
                x[key]=sd(post);x[code+'_post_return']=sum(post);x[code+'_end5']=sd(post[-5:])
        mask=ends<x['end_short'];need(max(ends[mask])<x['end_short'])
        Z=X[mask];mu=Z.mean(axis=0);s=Z.std(axis=0);s[s<1e-8]=1.
        A=(Z-mu)/s
        w=np.linalg.solve(A.T@A+60*np.eye(A.shape[1]),A.T@(Y[mask]-Y[mask].mean()))
        x['refresh']=x['mref'] if x['fallback'] else math.exp(Y[mask].mean()+((basis(x,True)-mu)/s)@w)
        x['mix']=.5*(x['mref']+x['mprice'])
    old=[r for r in h if r['filed']>='2025']
    fy=[r for r in c if r['issuer_fy']==2026 and r['end_main']]
    known={r['case']:r for r in read(p/'post_presentation/volatility_review/output/predictions.csv') if r['mode']=='rolling' and r['task']=='update'}
    tables=[];detail=[]
    err=[]
    for tag,g in [('original_49',old),('FY2026',fy)]:
        for base in ['mref','mix','mprice','refresh']:
            for code in ['plain','labels','all']:
                preds=[]
                for r in g:
                    z=r if base!='refresh' else dict(r,filed=r['end_short'])
                    y=r[base] if code=='plain' else predict_adjust(h,z,base=base,target='medium',coding=code)
                    if tag=='original_49' and base=='refresh':
                        key=dict(plain='incumbent',labels='incumbent_labels',all='incumbent_events')[code]
                        err.append(abs(y-float(known[r['case']][key])))
                    preds.append(dict(r,model=y))
                    detail.append(dict(sample=tag,ticker=r['ticker'],filed=r['filed'],origin=z['filed'],
                              first_target=r['start_long'],base=base,overlay=code,price=r[base],forecast=y,actual=r['medium']))
                tables.append(dict(sample=tag,base=base,overlay=code,**metrics(preds,'model',base,'medium')))
    need(max(err)<1e-9)
    write(out/'post_medium.csv',tables)
    write(out/'post_medium_details.csv',detail)
    return dict(refresh_checks=len(err),max_error=max(err),rows=len(tables))
def run(p,h,c,out):
    return dict(**analyze_short(h,c,out),**medium(p,h,c,out))

