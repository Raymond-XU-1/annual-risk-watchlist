"""Reconcile isolated evidence without reading market outcomes or changing judgments."""
from collect import *
from collections import Counter
from itertools import combinations
import re,json
S=D/'private/texts'
names=['lead','alpha','beta']
drivers='policy legal operations commercial macro technology'.split()
labels=['yes','no','review']
def locks():
 for f in ('plan.sha256','input.sha256','lead.sha256'):
  for line in (D/f).read_text().splitlines():
   h,w=line.split(None,1)
   assert sha((D/w).read_bytes())==h,w
 for g in names[1:]:
  for f in ['votes.csv','additional.csv']:
   u=D/'readers'/g/f
   assert sha(u.read_bytes())==(u.parent/(f+'.sha256')).read_text().split()[0],f
def original():
 out={}
 approved={r['case']:r for r in read(O.parent/'output/filings.csv') if r['cohort'] in ('Feb','Offcycle') and r['day63']}
 for r in read(F/'screens.csv')+read(O/'offcycle.csv'):
  k=r['case']
  if k not in approved:continue
  a=approved[k];v=r.get('label',r.get('decision'))
  assert a['label']==v
  ds=[t for t in drivers if int(a[t])]
  assert len(ds)==int(v=='yes'),(k,a)
  out[k]=dict(case=k,decision=v,earlier_anchor=r['earlier_anchor'],later_anchor=r['later_anchor'],reason=r['reason_en'],stage=a['stage'],driver=ds[0] if ds else '',amount=a['cash_amount'])
 assert len(out)==55
 return out
def gather():
 locks()
 p=read(D/'manifest.csv');q=read(D/'supplement.csv')
 assert len(p)==67 and len(q)==14
 assert [v['case'] for v in q]==[v['case'] for v in read(D/'intake.csv')]
 refs=original()
 assert set(refs)=={r['case'] for r in p[:55]}
 assert len({x['case'].split('@')[0] for x in p[:55]})==55
 from lead import lead
 assert lead()==read(D/'lead.csv')
 for r in read(D/'lead.csv'):
  assert r['case'] not in refs
  refs[r['case']]=r
 panel=[refs]
 for name in names[1:]:
  u=D/'readers'/name;zs=read(u/'votes.csv')+read(u/'additional.csv')
  assert [r['case'] for r in zs]==[r['case'] for r in p+q]
  panel.append({r['case']:r for r in zs})
 byid={};audit=[]
 for i,m in enumerate(p+q):
  k=m['case'];assert k not in byid and k.endswith('@'+m['later']) and m['prior']<m['later']
  docs=[]
  for h in 'ab':
   w=(S/m[h]).read_bytes()
   assert sha(w)==m[h+'_sha'];docs.append(w.decode())
  assert docs[0]!=docs[1]
  sample='External' if i<55 else 'Historical' if i<67 else 'NewDates' if i<76 else 'Repaired'
  rec=dict(case=k,ticker=k.split('@')[0],sample=sample,prior=m['prior'],filed=m['later'])
  for g,tab in zip(names,panel):
   a=tab[k];v=a['decision'];assert v in labels and a['reason'].strip()
   assert int(a['stage']) in ([1,2,3] if v=='yes' else [0]) and int(a['amount']) in ([0,1] if v=='yes' else [0])
   if v=='yes':assert a['driver'] in drivers
   rec[g]=v
   e=dict(case=k,sample=sample,reader=g,decision=v,stage=a['stage'],driver=a['driver'],amount=a['amount'])
   for x,t in zip(['earlier','later'],docs):
    s=a[x+'_anchor'];assert s.strip() and s in t,(g,k,x,repr(s[:50]))
    if g!='lead' or i>=55:assert len(s.split())>=4
    e[x+'_anchor']=s;e[x+'_offset']=t.index(s);e[x+'_occurrences']=t.count(s)
   e['reason']=a['reason'];audit.append(e)
  votes=[rec[g] for g in names]
  rec.update(unanimous=int(len(set(votes))==1),stage=int(refs[k]['stage']),driver=refs[k]['driver'],amount=int(refs[k]['amount']))
  byid[k]=rec
 assert len(byid)==81 and len(audit)==3*81
 return list(byid.values()),audit
def matrix(votes):
 out=[];tab=[]
 for sample in ['External','Historical','NewDates','Repaired','All']:
  v=[r for r in votes if sample in (r['sample'],'All')];n=len(v)
  for a,b in combinations(names,2):
   u=Counter((r[a],r[b]) for r in v)
   obs=sum(u[x,x] for x in labels)/n
   exp=sum(sum(z[a]==x for z in v)*sum(z[b]==x for z in v) for x in labels)/n**2
   out.append(dict(sample=sample,rater1=a,rater2=b,n=n,match=sum(r[a]==r[b] for r in v),agreement=obs,kappa=(obs-exp)/(1-exp) if exp<1 else '',unanimous=sum(r['unanimous'] for r in v)))
   tab.extend(dict(sample=sample,rater1=a,rater2=b,label1=x,label2=y,count=u[x,y]) for x in labels for y in labels)
 return out,tab
if __name__=='__main__':
 z,log=gather();print(len(z),len(log),sum(x['unanimous'] for x in z));print(matrix(z)[0][:3])

