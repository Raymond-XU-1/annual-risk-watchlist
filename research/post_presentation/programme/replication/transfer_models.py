"""Date-ordered pricing and corrections. No test-fold selection."""
from data import *
from functools import lru_cache
def information(z,when):
    return (z['pre'],z['v0']) if when=='filed' else (z['recent'],z['v21'])
def variables(z,task,when):
    xy,vix=information(z,when)
    terms=[metric(x[-d:],'total') for x in xy for d in (5,21,63,126)]
    if task=='down':
        terms+=[metric(x[-d:],'down') for x in xy for d in (21,63,126)]
    return np.log(np.maximum(.001,terms+[vix]))
def ewma(x,target):
    w=(1.-2./22)**np.arange(len(x)-1,-1,-1);w/=sum(w)
    y=x if target=='total' else np.minimum(x,0.)
    return math.sqrt(252*float(w@(y*y)))
def price_matrix(rec,grid,task,when):
    x=np.array([variables(r,task,when) for r in grid])
    q=np.array([variables(r,task,when) for r in rec])
    y=np.log(np.array([r['truth'][task] for r in grid]))
    dates=np.array([r['end_main'] for r in grid])
    @lru_cache(None)
    def fit(origin):
        idx=dates<origin;A=x[idx];b=y[idx];avg=A.mean(0);scale=A.std(0)
        assert idx.sum()>=100 and max(dates[idx])<origin and min(scale)>1e-9
        z=(A-avg)/scale;u=b-b.mean()
        def learn(Z):return np.linalg.solve(Z.T@Z+60*np.eye(Z.shape[1]),Z.T@u)
        return avg,scale,b.mean(),learn(z),learn(z[:,:-1]),int(idx.sum()),str(max(dates[idx]))
    anchors=[];clock=[]
    for r,q0 in zip(rec,q):
        avg,scale,mu,w,v,n,last=fit(r[when])
        z=(q0-avg)/scale
        anchors.append((math.exp(mu+z@w),math.exp(mu+z[:-1]@v)))
        clock.append((n,last))
    return np.array(anchors).T,clock

def overlay(X,train,i,err,ntext=0):
    Z=X[train];avg=Z.mean(0);scale=Z.std(0);floor=np.full(scale.shape,.15);floor[:ntext]=1e-7
    scale=np.maximum(scale,floor)
    assert np.isfinite(Z).all() and np.isfinite(X[i]).all()
    A=(Z-avg)/scale
    w=np.linalg.solve(A.T@A+80*np.eye(A.shape[1]),A.T@err[train])
    return w/scale,avg

def generate(rec,grid):
    main=[r for r in rec if r['cohort']!='History']
    assert rec[:len(main)]==main
    for r in rec+grid:eng.build_targets(r)
    modes=eng.feature_sets(main)
    X={}
    for name in ('text','labels','stage_only','combined','strict','text_plus'):
        if name=='text':a=np.stack([r['text'] for r in rec])
        else:a=np.vstack([modes[name],np.full((len(rec)-len(main),modes[name].shape[1]),np.nan)])
        assert np.array_equal(a[:len(main)],modes[name])
        X[name]=a
    valids=[i for i,r in enumerate(rec) if r['cohort']=='Dow']
    saved={(r['task'],r['window'],r['case']):r for r in rows(E/'output/forecasts.csv') if r['task'] in ('down','total') and r['window']!='first'}
    oldroll={(r['task'],r['case']):r for r in rows(E/'output/benchmark_cases.csv') if r['model']=='rolling_mean'}
    book=[];designs={};verified=0
    for task in ['total','down']:
        y=np.array([r['truth'][task] for r in rec]);assert min(y)>0
        for when,h in [('filed','later'),('end_short','refresh')]:
            (anchor,reduced),clock=price_matrix(rec,grid,task,when)
            previous=eng.predict_prices(grid,rec,task,h)
            err=np.log(y/anchor);err_raw=y-anchor
            for i,r in enumerate(rec):
                if not r['score']:continue
                cut=r[when];k=r['case']
                assert cut<r['start_long'] and when in ('filed','end_short')
                train=[j for j in valids if rec[j]['end_main']<cut]
                assert len(train)>=10 and i not in train
                assert not set(rec[j]['cohort'] for j in train)-{'Dow'}
                u=information(r,when)[0][0]
                roll=.5*(metric(u[-21:],task)+metric(u[-63:],task))
                old=previous[i];assert old and old[-1]<cut
                tstamp=max(rec[j]['end_main'] for j in train)
                d=dict(case=k,ticker=r['ticker'],cohort=r['cohort'],task=task,origin=h,filed=r['filed'],asof=cut,
                    start=r['start_long'],end=r['end_main'],vix_end=r['last_pre'] if h=='later' else cut,
                    market_n=clock[i][0],market_last=clock[i][1],dow_n=len(train),dow_last=tstamp,
                    actual=y[i],rolling=roll,ewma=ewma(u,task),published_price=old[1],published_blend=old[2],
                    multiscale=reduced[i],vix_model=anchor[i],decision=r.get('label',''),old_events='',old_rolling_events='')
                def adjust(name,source=train,add=False):
                    w,center=overlay(X[name],source,i,err_raw if add else err,5 if name.startswith('text') else 0)
                    z=(X[name][i]-center)@w
                    if name=='combined' and source is train and not add:designs[task,h,k]=(w,center,X[name][i])
                    return max(.001,float(anchor[i]+z if add else anchor[i]*math.exp(z)))
                d['text']=adjust('text')
                keys=('labels','stage','events','text_events','strong','additive','half','other_issuer','embargo')
                if r['cohort']=='History':
                    assert k not in {x[2] for x in saved} and 'yes' not in r
                    d.update(dict.fromkeys(keys,''))
                else:
                    original=saved[task,h,k];assert cut==original['origin']
                    for col,new in [('actual',y[i]),('price',old[1]),('mix',old[2])]:check(original[col],new)
                    d['old_events']=float(original['combined'])
                    if h=='refresh':
                        ctrl=oldroll[task,k];check(roll,ctrl['price']);check(y[i],ctrl['actual'])
                        d['old_rolling_events']=float(ctrl['combined'])
                    verified+=1
                    embargo=(dt.date.fromisoformat(cut)-dt.timedelta(days=30)).isoformat()
                    other=[j for j in train if rec[j]['ticker']!=r['ticker']]
                    delay=[j for j in train if rec[j]['end_main']<embargo]
                    assert min(len(other),len(delay))>=15
                    event=adjust('combined')
                    d.update(labels=adjust('labels'),stage=adjust('stage_only'),events=event,text_events=adjust('text_plus'),
                       strong=adjust('strict'),additive=adjust('combined',add=True),half=math.sqrt(event*anchor[i]),
                       other_issuer=adjust('combined',other),embargo=adjust('combined',delay))
                assert d['dow_last']<cut and d['market_last']<cut and d['vix_end']<=cut
                assert all(math.isfinite(d[z]) and d[z]>0 for z in ['text','multiscale','vix_model','ewma','rolling',*[j for j in keys if d[j]!='']])
                book.append(d)
    assert len(book)==4*219 and verified==4*111
    return book,designs
if __name__=='__main__':
    a,b,_=load();v,models=generate(a,b)
    print(len(v),len(models))

