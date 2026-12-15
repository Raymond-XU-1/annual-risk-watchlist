"""Out-of-company forecasts and as-of-time calibration. No transfer stock enters a fit."""
import numpy as np,math,datetime as dt
from functools import lru_cache
from market import write
tasks=['medium','short','update']
def timing(task):
    return ('end_short' if task=='update' else 'filed','end_short' if task=='short' else 'end_main','short' if task=='short' else 'medium')
def log(x):return math.log(max(1.e-6,x))
def factors(r,task):
    # Ratio features avoid tying an outside issuer's volatility level to the Dow cross-section.
    v=[]
    for a in ['f','m']:
        annual=r[a+'v252']
        v.extend(log(r[a+k]/annual) for k in ['v5','v21','v63','win126','med252'])
        v.extend([r[a+'ret21']/annual,r[a+'ret63']/annual,r[a+'jump']/annual])
    v.extend([r['beta63'],r['beta252'],log(r['idio63']/r['fv252']),log(r['fv252']/r['mv252']),log(r['vix']/(100*r['mv63']))])
    if task=='update':
        for a,k in [('f','stock21'),('m','spy21')]:
            v.extend([log(r[k]/r[a+'v252']), log(r[a+'_end5']/r[k]),r[a+'_post_return']/r[a+'v252']])
    return np.array(v)
def fit(A,y,lam,robust):
    center=A.mean(0);s=A.std(0);s[s<1e-8]=1
    X=np.column_stack([np.ones(len(A)),(A-center)/s])
    w=np.ones(len(y));p=lam*np.eye(X.shape[1]);p[0,0]=0
    for _ in range(8 if robust else 1):
        b=np.linalg.solve(X.T@(X*w[:,None])+p,X.T@(w*y))
        if robust:
            u=y-X@b;cutoff=max(1e-6,1.345*1.4826*np.median(abs(u-np.median(u))))
            w=np.minimum(1,cutoff/np.maximum(1e-9,abs(u)))
    return lambda z:b[0]+((z-center)/s)@b[1:]
class Bank:
    def __init__(self,grid,task):
        from forecasting import basis
        self.task=task
        self.origin,self.finish,self.target=timing(task)
        self.bas=lambda r:basis(r,task=='update')
        self.X=np.vstack([factors(r,task) for r in grid])
        self.F=np.vstack([self.bas(r) for r in grid])
        self.y=np.array([log(r['medium']) for r in grid])
        self.norm=np.array([(r['short']+r['fv63']-r['mv63'])/r['fv252'] if task=='short' else log(r['medium']/r['fv252']) for r in grid])
        self.ends=np.array([r[self.finish] for r in grid])
    @lru_cache(None)
    def params(self,cut,lam):
        a=self.ends<cut
        n=int(a.sum())
        if n<100:return None
        last=max(self.ends[a])
        assert last<cut
        old=None if self.task=='short' else fit(self.F[a],self.y[a],60,False)
        return old,fit(self.X[a],self.norm[a],lam,True),n,str(last)
    def predict(self,r,lam=100,until=None):
        origin=r[self.origin]
        assert origin
        cutoff=min(until or origin,origin)
        z=self.params(cutoff,lam)
        if z is None:return None
        old,new,n,last=z
        if r['fallback']:
            inc=rob=anchor=0. if self.task=='short' else r['fv63']
        elif self.task=='short':
            gap=r['fv63']-r['mv63']
            inc=r['price']
            rob=new(factors(r,self.task))*r['fv252']-gap
            anchor=r['fmed252']-r['mmed252']-gap
        else:
            inc=math.exp(old(self.bas(r)))
            rob=math.exp(new(factors(r,self.task)))*r['fv252']
            anchor=math.sqrt(r['fv63']*r['fmed252'])
            if self.task=='update':anchor=math.sqrt(anchor*r['stock21'])
        return dict(incumbent=inc,normalized=rob,anchor=anchor,blend=(inc+rob+anchor)/3,price_n=n,latest_grid_end=last)
    def ranges(self,grid):
        self.past=[]
        for r in grid:
            z=self.predict(r)
            if z is None:continue
            assert z['latest_grid_end']<r[self.origin]
            self.past.append((r[self.finish],*[abs(r[self.target]-z[k])/(r['fv252'] if self.task=='short' else z[k]) for k in ('incumbent','blend')]))
    @lru_cache(None)
    def radii(self,day,level):
        arr=np.asarray([x[1:] for x in self.past if x[0]<day])
        n=len(arr);assert n>=100
        return n,np.sort(arr,axis=0)[min(n,math.ceil(level*(n+1)))-1]
def text_adjust(hist,r,task,k):
    _,_,target=timing(task)
    A=np.stack([g['text'] for g in hist])
    mu=A.mean(0);s=A.std(0);s[s<1e-8]=1;X=(A-mu)/s
    y=np.array([g[target]-g[k] for g in hist])
    pred=r[k]+((r['text']-mu)/s)@np.linalg.solve(X.T@X+80*np.eye(X.shape[1]),X.T@y)
    return max(.001,pred) if task!='short' else pred
def forecasts(history,fy,ext,controls,grid,out):
    import models as fm
    from forecasting import basis
    known=[g for g in history if g['filed']>='2025-01-01']
    groups=[('prior49',known),('FY2026',fy),('external',ext),('calendar',controls)]
    results=[];dates=[];checks=[];intervals=[]
    for task in tasks:
        model=Bank(grid,task);model.ranges(grid)
        origin,end,target=timing(task)
        train=[]
        for z in history:
            a=model.predict(z)
            assert a
            if task=='medium':checks.append(abs(a['incumbent']-z['mprice']))
            train.append(dict(z,**a))
        for group,items in groups:
            for z in items:
                if not z[origin]:continue
                now=z[origin]
                if task=='update':
                    assert (not z['start_long']) or now<z['start_long']
                else:assert now==z['filed']
                baseline=model.predict(z)
                r=dict(z,**baseline)
                carry=0. if task=='short' else r['fv63']
                p=dict(carry=carry,**{k:r[k] for k in ['incumbent','normalized','anchor','blend']})
                if task=='update':
                    p.update(day21=r['stock21'],filed=r['_filed'],filed_blend=r['_blend'])
                    p['refit']=filebank.predict(dict(r,filed=now))['incumbent']
                if task=='medium':z['_filed']=p['incumbent'];z['_blend']=p['blend']
                for penalty in [25,400]:p['penalty'+str(penalty)]=model.predict(z,penalty)['blend']
                p['half_price']=.5*r['incumbent']+.25*(r['anchor']+r['normalized'])
                p['no_incumbent']=.5*(r['anchor']+r['normalized'])
                before=(dt.date.fromisoformat(now)-dt.timedelta(days=21)).isoformat()
                p['embargo']=model.predict(z,until=before)['blend']
                frozen=model.predict(z,until='2023-01-01')
                assert frozen and frozen['latest_grid_end']<'2023-01-01'
                p['frozen_2023']=frozen['blend'];p['frozen_incumbent']=frozen['incumbent']
                eligible=[g for g in train if g[end]<now]
                if 'text' in r:
                    for k in ['incumbent','blend']:
                        p[k+'_text']=text_adjust(eligible,r,task,k)
                if 'yes' in r:
                    at=dict(r,filed=now)
                    for k in ('incumbent','blend'):
                        adj=fm.predict_adjust(eligible,at,base=k,target=target)
                        verdict=fm.predict_adjust(eligible,at,base=k,target=target,coding='labels')
                        p[k+'_evidence']=adj
                        p[k+'_verdict']=verdict
                        if task=='short':
                            p[k+'_gate']=adj if r['vix']<20 else r[k]
                            p[k+'_verdictgate']=verdict if r['vix']<20 else r[k]
                    if task=='short' and 'conditional' in r:checks.append(abs(p['incumbent_gate']-r['conditional']))
                if group=='calendar':assert not ('text' in r or 'yes' in r)
                a=dict(group=group,case=r['case'],ticker=r['ticker'],industry=r.get('industry','Dow'),task=task,filed=r['filed'],origin=now,
                       target_end=r[end],vix=r['vix'],label=r.get('label',''),actual=r[target])
                assert r['latest_grid_end']<now and (not r[end] or now<r[end])
                n,dist=model.radii(now,.80)
                dates.append(dict(group=group,case=r['case'],task=task,origin=now,price_n=r['price_n'],latest_price_response=r['latest_grid_end'],
                    dow_mature=len(eligible),latest_dow_end=max(g[end] for g in eligible),transfer_in_fit=0,calibration_n=n,embargo_cutoff=before,
                    frozen_last=frozen['latest_grid_end']))
                for k,val in p.items():
                    assert np.isfinite(val) and (task=='short' or val>0)
                    results.append(dict(a,method=k,forecast=val,carry=carry,baseline=r['incumbent']))
                for level in (.80,.90):
                    n,dist=model.radii(now,level)
                    for j,k in enumerate(('incumbent','blend')):
                        val=r[k];d=dist[j]*(r['fv252'] if task=='short' else val)
                        l,u=val-d,val+d
                        if task!='short':l=max(l,0)
                        intervals.append(dict(a,method=k,nominal=level,forecast=val,low=l,high=u,n_errors=n))
        if task=='medium':filebank=model
    assert max(checks)<1e-9
    write(out/'predictions.csv',results);write(out/'training.csv',dates);write(out/'intervals.csv',intervals)
    return results,intervals,dict(reference_checks=len(checks),max_deviation=float(max(checks)))

