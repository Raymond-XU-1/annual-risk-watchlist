"""Date-ordered frozen forecasts. The return from close 21 to 22 is the first target return."""
from evidence import *
from bisect import bisect_right
from math import log,sqrt,exp,isfinite,prod
import numpy as np
from statistics import mean
from datetime import datetime
from functools import lru_cache
R=D.parent/'replication'
sys.path.insert(0,str(R))
import data
def near(a,b,tol=1.e-10):
 assert abs(float(a)-float(b))<tol,(a,b)
@lru_cache(None)
def price(f):
 z=read(f);c={r['date']:float(r['adjusted_close']) for r in z}
 assert list(c)==sorted(c) and len(c)==len(z) and min(c.values())>0
 return c
def downside(u):
 return sqrt(252*sum(min(v,0)**2 for v in u)/len(u))
def roll(a):
 return .5*(downside(a[-21:])+downside(a[-63:]))
def tape(r,cal,vi):
 k=r['case'];t=r['ticker'];x=r['filed']
 f=F/('prices' if (F/'prices'/(t+'.csv')).exists() else 'new_prices')/(t+'.csv')
 p=price(f);j=bisect_right(cal,x);ds=cal[j+20-63:j+63]
 assert len(ds)==106 and ds[42]<=x<ds[43] and ds[-1]<='2026-12-11',(k,ds[:1],len(ds))
 assert all(d in p for d in ds),(k,set(ds)-set(p))
 seq=[p[z] for z in ds]
 u=[log(b/a) for a,b in zip(seq,seq[1:])]
 w=seq[63:]
 dd=max(1-b/max(w[:j+1]) for j,b in enumerate(w))
 worst=min(b/a-1 for a,b in zip(w,w[1:]))
 assert len(u[63:])==42 and len(w)==43
 return dict(asof=ds[63],start=ds[64],end=ds[-1],vix=vi[ds[63]],base=roll(u[:63]),actual=downside(u[63:]),
             max_drawdown=dd,worst_day=worst,draw10=int(dd>=.1),loss5=int(worst<=-.05),either=int(dd>=.1 or worst<=-.05),price_path=str(f.relative_to(Q)))
def fit(X,y,base,end,asof,target,lam=80):
 sel=[i for i,a in enumerate(end) if a<asof]
 if len(sel)<15:raise ValueError(('Training history too short',asof,len(sel)))
 u=X[sel];m=u.mean(0);s=u.std(0).clip(min=.15)
 a=(u-m)/s;z=(target-m)/s
 w=np.linalg.solve(a.T@a+lam*np.eye(len(z)),a.T@(y[sel]-base[sel]))
 # Independent numerical solution through augmented least squares.
 q=np.linalg.lstsq(np.vstack([a,np.eye(len(z))*sqrt(lam)]),np.r_[y[sel]-base[sel],np.zeros(len(z))],rcond=None)[0]
 near(z@w,z@q,1e-11)
 return float(z@w),len(sel),max(end[i] for i in sel)
def evt(r):
 return np.array([float(r['lead']=='review'),r['stage']/3,r['amount']]+[float(r['lead']=='yes' and v==r['driver']) for v in drivers])
def main(z):
 old,_,_=data.load()
 lookup={r['case']:r for r in old}
 train=[r for r in old if r['cohort']=='Dow']
 assert len(train)==119
 X=data.eng.feature_sets(train)['combined']
 Y=np.asarray([r['truth']['down'] for r in train]);B=np.asarray([roll(r['recent'][0]) for r in train])
 end=[r['end_main'] for r in train]
 pub={r['case']:r for r in read(O.parent/'output/benchmark_cases.csv') if r['task']=='down' and r['model']=='rolling_mean'}
 time={r['case'] for r in read(F.parent/'output/predictions.csv')}
 prev={u['case']:u for u in read(R/'results/predictions.csv') if u['task']=='down' and u['origin']=='refresh'}
 root=Q.parent
 cal=sorted(set(price(root/'research/local_inputs/SPY.csv'))|set(price(Q/'fy2026_validation/inputs/prices/SPY.csv')))
 vi={datetime.strptime(r['DATE'],'%m/%d/%Y').date().isoformat():float(r['CLOSE']) for r in read(Q/'volatility_review/local_inputs/VIX_History.csv')}
 assert max(cal)==max(vi)=='2026-12-11'
 out=[];charts=[];omitted=[]
 for r in z:
  k=r['case'];group=r['sample']
  assert k not in {t['case'] for t in train}
  if group=='NewDates':assert k not in prev and k not in time and k not in pub
  if group=='Repaired':assert k in time and k not in prev and k not in pub
  if group=='Historical':assert k in prev and k not in pub
  q=tape(r,cal,vi);b=q['base'];g=r['unanimous'];y=q['actual']
  completed=sum(h<q['asof'] for h in end)
  if completed<15:
   assert group=='Historical'
   omitted.append(dict(case=k,sample=group,forecast_date=q['asof'],matured=completed,reason='Fewer than 15 earlier Dow outcomes'))
   continue
  f,n,l=fit(X,Y,B,end,q['asof'],evt(r))
  assert l<q['asof']<q['start']<q['end']
  e=max(.001,b+f);s=e if g else b
  if k in prev:
   near(prev[k]['actual'],y);near(prev[k]['rolling'],b);near(prev[k]['vix_end']==q['asof'],1)
  if group=='External':
   v=pub[k];assert v['label']==r['lead'] and q['asof']==v['asof']
   for a,d in [(v['actual'],y),(v['price'],b),(v['combined'],e),(prev[k]['old_rolling_events'],e)]:near(a,d)
   assert np.max(abs(evt(r)-data.eng.feature_sets([lookup[k]])['combined'][0]))<1.e-12
  out.append(dict(**r,**q,training=n,last_target=l,always=e,selective=s,inverse=b if g else e,
                  yes_only=e if g and r['lead']=='yes' else b,saved_pp=100*(abs(y-b)-abs(y-s)),
                  vs_always_pp=100*(abs(y-e)-abs(y-s)),previous_price_case=int(k in time or k in prev)))
 # Replay the original 17 using the same implementation.
 for v in read(R/'results/gate_cases.csv'):
  k=v['case'];r=lookup[k];b=roll(r['recent'][0]);g=int(v['unanimous'])
  f,n,l=fit(X,Y,B,end,r['end_short'],data.eng.feature_sets([r])['combined'][0])
  e=max(.001,b+f);s=e if g else b;y=r['truth']['down']
  for key,val in [('baseline',b),('actual',y),('original',e),('gate',s)]:near(v[key],val)
  charts.append(dict(sample=v['sample'],case=k,baseline=b,actual=y,always=e,selective=s,unanimous=g,last_target=l,asof=r['end_short']))
 assert len(charts)==17 and len(out)+len(omitted)==81
 return out,charts,omitted
if __name__=='__main__':
 out,rep,omitted=main(gather()[0]);print(omitted)
 for g in ['External','Historical','NewDates','Repaired']:
  r=[v for v in out if v['sample']==g]
  print(g,len(r),sum(z['unanimous'] for z in r),min(z['training'] for z in r),[round(100*mean(abs(z[k]-z['actual']) for z in r),3) for k in ['base','always','selective','inverse']])

