"""Additional post-hoc checks for dependence, document length, candidate coverage and the review budget."""
from pathlib import Path
import sys,math
from collections import Counter
from disclosures import read,save
from priority import auc
import numpy as np
from uncertainty import auc_by_weights, grps
def analyze(dest):
 x=read(dest/'ranks.csv')
 for t in x:
  for k in list(t)[6:]:t[k]=float(t[k])
 past=[z for z in x if z['sample']=='all_prior']
 timeline=[z for z in past if z['filed']>='2025']
 full=[z for z in x if z['sample']=='binary_full']
 rec=read(dest/'reconciliation.csv')
 allcases=read(dest/'routing_cases.csv');contrast=[];budget=[];ids=[]
 rng=np.random.default_rng(20261212)
 for name,source in [('past',past),('later',timeline),('decided_full',full)]:
  for alt in ['first','second','open_recheck']:
   lab={r['case']:r[alt] for r in rec}
   group=[dict(z,label=lab.get(z['case'],z['label'])) for z in source]
   st=[z for z in group if z['label']!='review']
   names,G=grps(st)
   w=rng.multinomial(len(G),[1/len(G)]*len(G),size=6000)
   f='independent_text';a=auc_by_weights(st,f,G,w)
   for k in ['price','original','change_volume','word_distance']:
    b=auc_by_weights(st,k,G,w)
    lo,hi=np.nanpercentile(a-b,[2.5,97.5])
    contrast.append(dict(sample=name,labels=alt,known=len(st),challenger=k,AUC_priority=auc(st,f),AUC_challenger=auc(st,k),delta=auc(st,f)-auc(st,k),low95=lo,high95=hi))
  for method in ['price','original','change_volume','independent_text']:
   order=sorted(source,key=lambda q:(-q[method],q['case']))
   for unique in [0,1]:
    seen=set();lst=[]
    for r in order:
     if unique and r['ticker'] in seen:continue
     seen.add(r['ticker']);lst.append(r)
    for k in [5,10,15,20,25,30]:
     if len(lst)<k:continue
     cnt=Counter(x['label'] for x in lst[:k])
     budget.append(dict(sample=name,method=method,unique_issuer=unique,k=k,firms=len(set(x['ticker'] for x in lst[:k])),confirmed=cnt['yes'],no=cnt['no'],review=cnt['review']))
   if method=='independent_text':
    ids.extend(dict(sample=name,rank=i,case=z['case'],score=z[method],first=z['label']) for i,z in enumerate(order[:20],1))
 routing=[]
 for h in ['short','medium']:
  for period in ['all','later']:
   rows=[r for r in allcases if r['window']==h and (period=='all' or r['filed']>='2025')]
   for gate in (0,.5,.6,.7,.75,.8,.85,.9,1.01):
    users=[float(r['score'])>=gate for r in rows]
    err=[float(r['all_agent' if flag else 'text'])-float(r['actual']) for r,flag in zip(rows,users)]
    routing.append(dict(window=h,period=period,min_score=gate,reads=sum(users),n=len(rows),MAE=100*np.mean(np.abs(err)),RMSE=100*np.sqrt(np.mean(np.square(err)))))
 save(dest/'label_stress.csv',contrast);save(dest/'budgets.csv',budget);save(dest/'top20.csv',ids);save(dest/'gate_sweep.csv',routing)
if __name__=='__main__':analyze(Path(sys.argv[1]))
