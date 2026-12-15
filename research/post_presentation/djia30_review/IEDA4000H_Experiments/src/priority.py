"""Case-level screening models. Queue formation never uses its own verdict."""
from disclosures import read,save,R
from collections import Counter
import numpy as np
def rank(v,ref):return (sum(a<v for a in ref)+sum(a<=v for a in ref))/(2*len(ref))
def auc(rows,key):
 good=[a[key] for a in rows if a['label']=='yes'];bad=[a[key] for a in rows if a['label']=='no']
 return float(np.mean([rank(t,bad) for t in good])) if good and bad else ''
def columns():
 txt={x['case']:x for x in read(R/'inputs/text.csv')}
 out=[]
 for r in read(R/'inputs/panel.csv'):
  k=r['case'];d=dict(case=k,filed=r['filed'],ticker=r['ticker'],label=r['label'])
  for s in ['t','realized_w','novelty','base']:d[s]=float(r[s])
  d.update({j:float(v) for j,v in txt[k].items() if j!='case'})
  out.append(d)
 return sorted(out,key=lambda r:(r['filed'],r['case']))
KEYS='t realized_w novelty ratio new_words assertions consequence money conditional_link high top mass density changed'.split()
def screens(rows,prior=True):
 out=[]
 for r in rows:
  ref=[q for q in rows if q['filed']<r['filed']] if prior else rows
  if prior and len(ref)<8:continue
  z={k:rank(r[k],[a[k] for a in ref]) for k in KEYS}
  u=z['t'];v=z['realized_w']
  old=(u+v)*.5
  act=(z['assertions']+z['consequence']+z['money']+z['conditional_link'])/4
  news=(z['top']+z['mass']+z['density'])/3
  mix=(act+news)/2
  s=dict(price=r['base'],original=old,action=act,sentence=news,priority=.5*mix+.5*old,
         independent_text=mix)
  for w in [0,.25,.75,1]:s['T_'+str(round(w*100))]=u*w+v*(1-w)
  for w in [.25,.75]:s['new_'+str(round(w*100))]=mix*w+old*(1-w)
  s['change_volume']=z['changed']
  s['assertion_count']=z['assertions']
  s['word_distance']=z['novelty']
  s['new_amounts']=z['money']
  s['density']=z['density']
  s['top_four']=z['top']
  s['assertion_mass']=z['mass']
  out.append(dict(case=r['case'],filed=r['filed'],ticker=r['ticker'],label=r['label'],n_ref=len(ref),**s))
 return out
def summarize(sample,rows,keys,budgets):
 out=[]
 for k in keys:
  order=sorted(rows,key=lambda a:(-a[k],a['case']))
  for n in budgets:
   t=Counter(r['label'] for r in order[:n])
   out.append(dict(sample=sample,N=len(rows),definite=sum(r['label']!='review' for r in rows),model=k,k=n,
                   yes=t['yes'],no=t['no'],review=t['review'],yield_lower=t['yes']/n,yield_upper=1-t['no']/n,
                   tie=int(order[n-1][k]==order[n][k]),auc_definite=auc(rows,k)))
 return out
def make(out):
 r=columns();d=[x for x in r if x['label']!='review']
 allpast=screens(r);simple=screens(d,False);chron=screens(d)
 every=screens(r,False)
 names=list(simple[0])[5:]
 assert len(r)==119 and len(d)==106
 metrics=[];ranks=[]
 for name,src in [('binary_full',simple),('all_full',every),('binary_prior',chron),('all_prior',allpast),
                  ('known_scored_from_all_prior',[x for x in allpast if x['label']!='review'])]:
  metrics.extend(summarize(name,src,names,[10,20,30]))
  ranks.extend(dict(sample=name,**x) for x in src)
 for y in ['2023','2024','2025','2026']:
  group=[x for x in allpast if x['filed'][:4]==y]
  metrics.extend(summarize(y,group,names,[5]))
 # Choose once using previous end-of-year batches only. Tie break by priority of dictionary order.
 dev=[r for r in allpast if r['filed']<'2025']
 select=max([k for k in names if k!='price'],key=lambda k:auc(dev,k))
 cohorts=[]
 for nm,src in [('through_2024',dev),('from_2025',[r for r in allpast if r['filed']>='2025'])]:
  metrics.extend(summarize(nm,src,names,[10,20]))
  for k in ['price','original','priority',select]:
   if k==select and k in ['price','original','priority'] and any(x['model']==k and x['period']==nm for x in cohorts):continue
   z=sorted(src,key=lambda s:(-s[k],s['case']))[:20]
   cohorts.append(dict(period=nm,model=k,choice=select,n=len(src),top20=sum(x['label']=='yes' for x in z),
                       uncertain=sum(x['label']=='review' for x in z),auc_definite=auc(src,k)))
 save(out/'screen.csv',metrics);save(out/'ranks.csv',ranks);save(out/'screen_split.csv',cohorts)
 return {a['case']:a for a in allpast},select
if __name__=='__main__':
 import sys
 from pathlib import Path
 dest=Path(sys.argv[1]);z,sel=make(dest)
 print('Screen selected before 2025',sel)
 for r in read(dest/'screen.csv'):
  if r['sample'] in ['binary_full','binary_prior','all_prior','from_2025'] and r['k']=='20' and r['model'] in ['original','price','priority','independent_text',sel]:
   print(r['sample'],r['model'],r['yes'],r['review'],round(float(r['auc_definite']),3))
