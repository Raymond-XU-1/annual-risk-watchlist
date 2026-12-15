"""Matched, expanding-window evaluation. All pre-fit transforms use earlier data only."""
from disclosures import read,save,R
from priority import make,screens,columns
from pathlib import Path
from collections import Counter
from functools import lru_cache
import sys,numpy as np
def decode(d):
 return {k:(v if k in ['case','ticker','filed','last_pre','end_short','end_main','source','label'] or v=='' else float(v)) for k,v in d.items()}
def designs(rows):
 v=lambda k:np.asarray([x[k] for x in rows])
 f=v('fv63');m=v('mv63');x=f-m
 forecasts=['v5','v21','v63','v252','win63','med252','drop63','abs63','bipower']
 def basis(p):
  s=v(p+'v63')
  return [np.log(v(p+q)) for q in forecasts]+[v(p+'ret21'),v(p+'ret63'),v(p+'jump')/s]
 z=np.column_stack(basis('f')+basis('m')+[v('beta63'),v('beta252'),np.log(v('idio63')),np.log(v('idio252'))])
 simple=np.column_stack([v(q) for q in 'fv5 fv21 fv63 fv252 fmed252 mv5 mv21 mv63 mv252 mmed252 idio63'.split()])
 prem=np.column_stack([v('f'+q)-v('m'+q) for q in forecasts]+[v('idio63'),v('idio252'),f,m])
 return z,simple,prem
def fit(x,y,z,pen=60,robust=False):
 mu=x.mean(0);sd=x.std(0);sd[sd<1e-8]=1
 X=(x-mu)/sd;Z=(z-mu)/sd
 if robust:
  X=np.clip(X,-3,3);Z=np.clip(Z,-3,3)
 w=np.ones(len(X));I=np.eye(X.shape[1])
 for j in range(6 if robust else 1):
  w=w/w.mean();a=w@X/len(w);c=w@y/len(w)
  xx=X-a
  b=np.linalg.solve((xx.T*w)@xx+pen*I,(xx.T*w)@(y-c))
  if robust:
   err=abs(y-c-xx@b)
   w=np.minimum(1,1.35*np.median(err)/np.maximum(err,1e-9))
 return c+(Z-a)@b
def price(rows,grid,h):
 short=h=='short';end='end_short' if short else 'end_main'
 known=[q[end] for q in grid]
 g=np.array(known); y=np.array([q[h] for q in grid]); gp=np.array([q['fv63']-q['mv63'] for q in grid])
 xx=designs(grid);zz=designs(rows);out={};meta={}
 for i,q in enumerate(rows):
  key=q['case'];p=lambda k:q['f'+k];m=lambda k:q['m'+k]
  base=p('v63');diff=base-m('v63')
  def level(t):return t-diff if short else max(0.,t)
  def pair(k):return p(k)-m(k) if short else p(k)
  def combined(fun):return fun(p)-(fun(m) if short else 0.)
  source=['v21','v42','v63','v126','v252','ew10','ew21','ew42','ew63','win63','win126','win252','drop63','drop126','drop252','med63','med126','med252','abs63','abs126','abs252','bipower']
  raw={k:pair(k) for k in source}
  raw['typical']=combined(lambda v:np.sqrt(v('v63')*v('med252')))
  raw['idiosyncratic']=np.hypot(q['idio63'],q['beta63']*m('med252'))-(m('med252') if short else 0.)
  for w in [.25,.5,.75]:
   for a,b in [('v63','med252'),('win63','med252'),('v21','v252'),('drop63','v126'),('v63','v252'),('abs63','med252')]:
    raw[f'{a}_{b}_{int(w*100)}']=w*raw[a]+(1-w)*raw[b]
  # Conservative shrinkage of noisy extremes within issuer.
  raw['robust_pool']=np.median([raw[z] for z in ['med252','win63','ew42','v126','abs63','typical']])
  past=g<q['filed']; n=sum(past)
  meta[key]=dict(grid_n=int(n),grid_end=max((known[j] for j in np.flatnonzero(past)),default=''))
  have=n>=100 and not q['fallback']
  for name,j,log,rb in [('HAR',1,False,False),('HAR_huber',1,False,True),('multi',0,True,False),('multi_huber',0,True,True),('spread',2,False,True)]:
   if not have:raw[name]=raw['typical'];continue
   response=y[past]+gp[past] if short else y[past]
   use_log=log and not short
   val=fit(xx[j][past],np.log(response) if use_log else response,zz[j][i],60,rb)
   raw[name]=np.exp(val) if use_log else val
  raw['grid_mix']=np.median([raw[k] for k in ['HAR','HAR_huber','multi','multi_huber','spread']])
  raw['blend50']=.5*raw['grid_mix']+.5*raw['robust_pool']
  raw['consensus']=np.median([raw[k] for k in ['grid_mix','typical','robust_pool','HAR_huber','multi_huber']])
  if q['fallback']:raw={k:raw['v63'] for k in raw}
  out[key]={k:float(level(v)) for k,v in raw.items()}
 return out,meta
def mean_abs(rows,k):
 return np.mean([abs(r[k]-r['actual']) for r in rows])
def select(rows,methods,default='consensus'):
 return min(methods,key=lambda k:(round(float(mean_abs(rows,k)),12),k)) if len(rows)>=12 else default
def run(out):
 raw=columns();past,choice=make(out)
 market=sorted([decode(x) for x in read(R/'inputs/market.csv')],key=lambda x:(x['filed'],x['case']))
 grid=[decode(x) for x in read(R/'inputs/grid.csv')]
 panel={x['case']:decode(x) for x in read(R/'inputs/panel.csv')}
 ref=read(R/'inputs/reference.csv')
 assert all(q['last_pre']<q['filed']<q['end_short']<q['end_main'] for q in market+grid)
 # Screening scores retain uncertain rows in their reference set. Eight prior pairs for the public queue.
 # To encode early training rows, use every earlier pair and a neutral 0.5 when none are available.
 from priority import rank,KEYS
 for x in raw:
  if x['case'] in past: continue
  hist=[r for r in raw if r['filed']<x['filed']]
  z={j:(rank(x[j],[a[j] for a in hist]) if hist else .5) for j in KEYS}
  t=(z['assertions']+z['consequence']+z['money']+z['conditional_link'])/4
  w=(z['top']+z['mass']+z['density'])/3
  past[x['case']]=dict(independent_text=(t+w)/2,original=(z['t']+z['realized_w'])/2)
 pool=[x for x in market if panel[x['case']]['eligible']]
 def features(x):
  k=x['case'];p=panel[k]
  return np.array([past[k]['independent_text'],past[k]['original'],np.log1p(1000*p['novelty']),p['event'],p['financial_anchor']])
 final=[];preds=[];selection=[];lag=[];scores=[]
 for h,w,ending,rule,main in [('short','1_21','end_short','Robust','D'),('medium','22_63','end_main','Q','B')]:
  old={r['case']:r for r in ref if r['window']==w and r['rule']==rule}
  pp,meta=price(pool,grid,h)
  names=list(next(iter(pp.values())))
  rows=[];ledger=[]
  for x in pool:
   k=x['case']
   hist=[a for a in pool if a[ending]<x['filed']]
   if len(hist)<8 or len({panel[u['case']]['event'] for u in hist})<2:
    assert k not in old;continue
   assert k in old and len(hist)==int(old[k]['n_training']) and abs(float(old[k]['actual'])-x[h])<1e-10
   prev=[r for r in rows if r['end']<x['filed']]
   q=dict(case=k,ticker=x['ticker'],window=h,filed=x['filed'],end=x[ending],actual=x[h],reference=x['fv63'] if h=='medium' else 0.,
        latest_training=max(a[ending] for a in hist),n_training=len(hist),**meta[k],priority=past[k]['independent_text'])
   lag.append(q.copy())
   prior_name=select(prev,names)
   choices={**pp[k],'earlier_choice':pp[k][prior_name]}
   # Fixed blend of short, medium and long history. Learn the value of text separately for each price rule.
   F=np.array([features(a) for a in hist]);z=features(x)
   Y=np.array([[a[h]-pp[a['case']][nm] for nm in names] for a in hist])
   center=F.mean(0);sd=np.maximum(.15,F.std(0));X=(F-center)/sd;Z=(z-center)/sd
   vm={'P':np.zeros(len(names))}
   for label,cols in [('T',[0,1,2]),('D',[0,1,2,3,4]),('event',[3,4]),('S',[0])]:
    for pen in (20,80):
     A=X[:,cols];par=np.linalg.solve(A.T@A+pen*np.eye(len(cols)),A.T@Y)
     vm[label+str(pen)]=Z[cols]@par
   row={**q,**{f'old_{m}':float(old[k][m]) for m in ['A','B','D']}}
   for nm in names+['earlier_choice']:
    j=names.index(nm if nm!='earlier_choice' else prior_name)
    for tag,v in vm.items():
     value=choices[nm]+v[j]
     row[nm+('_'+tag if tag!='P' else '')]=value if h=='short' else max(0.,value)
   row['old_best']=row['old_'+main]
   rows.append(row)
   selection.append(dict(case=k,window=h,filed=x['filed'],n_past=len(prev),latest_validation=max((r['end'] for r in prev),default=''),chosen_price=prior_name))
  assert len(rows)==len(old)
  dev=[r for r in rows if r['end']<'2025'];test=[r for r in rows if r['filed']>='2025']
  pr=select(dev,names)
  extra=[pr+'_'+m for m in ('S20','S80','D20','D80','T20','T80','event20','event80')]
  adj=select(dev,extra+[pr]);adj_d=select(dev,[pr+'_D20',pr+'_D80'])
  for r in rows:
   r['lock_price']=r[pr];r['lock_all']=r[adj];r['lock_D']=r[adj_d];r['lock_T']=r[pr+('_T20' if adj_d.endswith('20') else '_T80')]
  methods=[k for k in rows[0] if k not in q and k!='old_best']
  # Fixed model table is complete. Locked choices are scored only from 2025.
  for seg,sub in [('all',rows),('dev',dev),('from_2025',test),('2025',[r for r in rows if r['filed'][:4]=='2025']),('2026',[r for r in rows if r['filed'][:4]=='2026'])]:
   Y=np.array([r['actual'] for r in sub]);base=np.array([r['reference'] for r in sub])
   mx=[k for k in methods if not k.startswith('lock_') or seg not in ('all','dev')]
   e=np.array([[r[k] for k in mx] for r in sub])-Y[:,None]
   mae=np.mean(abs(e),axis=0)*100;mse=(e*e).mean(0);den=np.mean((Y-base)**2)
   for j,m in enumerate(mx):
    scores.append(dict(window=h,period=seg,n=len(sub),model=m,mae=mae[j],rmse=np.sqrt(mse[j])*100,r2=1-mse[j]/den))
  print(h,'total',len(rows),'dev',len(dev),'future',len(test),'locked',pr,adj,adj_d)
  for seg in ['all','from_2025']:
   rank=sorted([r for r in scores if r['window']==h and r['period']==seg],key=lambda a:a['mae'])
   print(seg, 'retrospective best',[(r['model'],round(r['mae'],3)) for r in rank[:3]])
   print([(r['model'],round(r['mae'],3)) for r in rank if r['model'] in ['v63','old_'+main,'earlier_choice','earlier_choice_D80','lock_price','lock_D','lock_all','lock_T','consensus','consensus_D80','consensus_T80','robust_pool','grid_mix']])
  for r in rows:
   r.update(locked_price_name=pr,locked_all_name=adj,locked_agent_name=adj_d)
   if r['filed']<'2025':
    for key in ('lock_price','lock_all','lock_D','lock_T'):r[key]=''
   final.append(r)
  for x in pool:
   k=x['case']
   preds.append(dict(case=k,window=h,**meta[k],**pp[k]))
 save(out/'forecasts.csv',final);save(out/'price_grid.csv',preds);save(out/'choices.csv',selection);save(out/'scores.csv',scores)
if __name__=='__main__':
 out=Path(sys.argv[1]);out.mkdir(exist_ok=True,parents=True);run(out)
