"""Supplementary controls. The main forecast and test family remain unchanged."""
from score import *
from math import comb
from collections import defaultdict
def blocked(v,name,key,m):
 ids=block_id(v);num=den=hits=capacity=0
 for k in set(ids):
  h=[w for w,i in zip(v,ids) if i==k]
  row=adverse(h,name,key,m);hits+=row['hits'];capacity+=row['capacity']
  for a in h:
   if a[key]:
    for b in h:
     if not b[key]:den+=1;num+=float(a[m]>b[m])+.5*(a[m]==b[m])
 return dict(group=name,endpoint=key,model=m,comparable=den,blocked_auc=num/den if den else '',hits=hits,slots=capacity)
def alternative(v,name,mode):
 ids=block_id(v);rng=np.random.default_rng(20261214)
 cells=defaultdict(list);B=20000;choices=1;trials=np.zeros(B)
 for i,(w,k) in enumerate(zip(v,ids)):
  cells[(k,w['lead'] if mode=='period_label' else '')].append(i)
 for idx in cells.values():
  count=sum(v[j]['unanimous'] for j in idx);n=len(idx)
  choices*=comb(n,count)
  if count:
   d=np.array([100*(error(v[j],'base')-error(v[j],'always')) for j in idx])
   trials+=d[np.argsort(rng.random((B,n)),axis=1)[:,:count]].sum(1)
 observed=sum(w['saved_pp'] for w in v)
 return dict(group=name,match=mode,supported_allocations=choices,repetitions=B,observed_pp=observed/len(v),mean_random_pp=trials.mean()/len(v),tied_or_better=np.mean(trials>=observed-1e-9))
def extra(info):
 v=info['predictions'];a=info['quotes'];tab={(e['reader'],e['case']):e for e in a}
 train=[r for r in data.load()[0] if r['cohort']=='Dow']
 X=data.eng.feature_sets(train)['combined']
 Y=np.array([z['truth']['down'] for z in train]);B=np.array([roll(r['recent'][0]) for r in train])
 ends=[z['end_main'] for z in train]
 def change(row,who):
  q=tab[who,row['case']]
  return dict(row,lead=q['decision'],driver=q['driver'],stage=int(q['stage']),amount=int(q['amount']))
 risks=[];shuffles=[];coding=[];agreement=[]
 for g in SETS+['Feb','Offcycle']:
  x=[r for r in v if r['sample']==g or (r['sample']=='External' and g in ('Feb','Offcycle') and ((g=='Feb')==(r['filed'][:7]=='2026-02')))]
  for y in ('draw10','loss5','either'):
   for m in METHODS[:3]:risks.append(blocked(x,g,y,m))
  if g in ('Feb','Offcycle'):continue
  for k in ('period','period_label'):shuffles.append(alternative(x,g,k))
  for r in x:
   if r['unanimous'] and r['lead']=='yes':
    q=[tab[w,r['case']] for w in names]
    agreement.append(dict(group=g,case=r['case'],stage=' / '.join(t['stage'] for t in q),driver=' / '.join(t['driver'] for t in q),
                 amount=' / '.join(t['amount'] for t in q),identical=int(all(len(set(t[j] for t in q))==1 for j in ('stage','driver','amount')))))
  for who in names:
   alt=[]
   for r in x:
    delta,_,_=fit(X,Y,B,ends,r['asof'],evt(change(r,who)))
    value=max(.001,r['base']+delta) if r['unanimous'] else r['base']
    if who=='lead':near(value,r['selective'])
    alt.append(dict(r,selective=value))
   coding.append(mainstat(alt,g,who))
 return dict(within_period=risks,random_activation=shuffles,coding_agreement=agreement,coding_scores=coding)
def run(folder):
 d=calculate(folder)
 for k,vals in extra(d).items():write(folder/(k+'.csv'),vals);d[k]=vals
 return d
if __name__=='__main__':
 d=run(D/'results')
 for a in d['random_activation'][:2]:print(a)
 for a in d['within_period'][:9]: print(a['endpoint'],a['model'],a['comparable'],round(a['blocked_auc'],4),a['hits'],a['slots'])
 for a in d['coding_scores']:print(a['group'],a['subset'],round(a['gain'],3))
 for g in SETS:print(g,Counter(x['identical'] for x in d['coding_agreement'] if x['group']==g))

