"""All preselected outcomes, including negative forecasts and unsupported subgroups."""
from predict import *
from itertools import product
from math import ceil
from statistics import median
from paired_eval import block_id
SETS=['External','Historical','NewDates','Repaired']
METHODS=['base','always','selective','inverse','yes_only']
def error(t,m):
 return abs(t[m]-t['actual'])
def mae(v,m):
 return mean(error(t,m)*100 for t in v)
def gain(v,m='selective',b='base'):
 return 100*(1-mae(v,m)/mae(v,b))
def sign(v,b='base',m='selective'):
 sig=block_id(v);ng=max(sig)+1
 savings=[sum(error(t,b)-error(t,m) for i,t in enumerate(v) if sig[i]==h) for h in range(ng)]
 assert ng<=16
 p=sum(abs(sum(q*z for q,z in zip(weights,savings)))>=abs(sum(savings))-1e-12 for weights in product((-1,1),repeat=ng))/2**ng
 return ng,p
def mainstat(v,tag,subset='All',m='selective',b='base'):
 vals=[100*(error(t,b)-error(t,m)) for t in v]
 n=len(v)
 out=dict(group=tag,subset=subset,reference=b,model=m,n=n,active=sum(t['unanimous'] for t in v),
          wins=sum(z>1e-8 for z in vals),ties=sum(abs(z)<=1e-8 for z in vals),losses=sum(z< -1e-8 for z in vals))
 out.update({k:'' for k in ['groups','mae_ref','mae','change_pp','gain','rmse','skill','avg_shortfall','cost_gain','block_p','holm_p']})
 if not v:return out
 def mse(m):return mean((t[m]-t['actual'])**2 for t in v)
 def under(m):return 100*mean(max(t['actual']-t[m],0) for t in v)
 ng,p=sign(v,b,m)
 out.update(groups=ng,mae_ref=mae(v,b),mae=mae(v,m),change_pp=mean(vals),gain=gain(v,m,b),rmse=100*sqrt(mse(m)),
            skill=1-mse(m)/mse(b),avg_shortfall=under(m),cost_gain=100*(1-(mae(v,m)+under(m))/(mae(v,b)+under(b))),block_p=p)
 return out
def adverse(v,tag,key,m):
 positives=[x[m] for x in v if x[key]]
 negatives=[x[m] for x in v if not x[key]]
 cap=ceil(len(v)/5)
 take=sorted(v,key=lambda x:(-x[m],x['case']))[:cap]
 auc=mean(float(x>y)+0.5*int(x==y) for x in positives for y in negatives) if positives and negatives else ''
 return dict(group=tag,endpoint=key,model=m,n=len(v),positives=len(positives),auc=auc,capacity=cap,hits=sum(t[key] for t in take),
             hit_rate=mean(t[key] for t in take),ranked_cases='|'.join(z['case'] for z in take))
def scores(z):
 stats=[];sub=[];omit=[];risk=[];tests=[];robust=[]
 for tag in SETS+['Feb','Offcycle']:
  v=[x for x in z if x['sample']==tag or (tag in ('Feb','Offcycle') and x['sample']=='External' and ((tag=='Feb')==(x['filed'][:7]=='2026-02')))]
  assert len(v)==dict(External=55,Historical=10,NewDates=9,Repaired=5,Feb=30,Offcycle=25)[tag]
  for m in METHODS:
   stats.append(mainstat(v,tag,m=m))
  for ref in ['base','always']:
   tests.append(mainstat(v,tag,b=ref))
  for s,q in [('Agree',[t for t in v if t['unanimous']]),('Split',[t for t in v if not t['unanimous']])]:
   for m in ['always','selective']:sub.append(mainstat(q,tag,s,m))
  for level in [20,15,25]:
   for high in [False,True]:
    q=[r for r in v if (r['vix']>=level)==high]
    for m in ['always','selective']:
     sub.append(mainstat(q,tag,'VIX '+('>= ' if high else '< ')+str(level),m))
  for key in ['draw10','loss5','either']:
   for m in METHODS:
    risk.append(adverse(v,tag,key,m))
   for m in ['always','selective']:sub.append(mainstat([r for r in v if r[key]],tag,key,m))
  indices=block_id(v)
  for dim,ids in [('issuer',[r['ticker'] for r in v]),('block',indices),('filing_month',[r['filed'][:7] for r in v])]:
   if len(set(ids))==1:continue
   for k in sorted(set(ids)):
    rest=[r for i,r in enumerate(v) if ids[i]!=k]
    omit.append(dict(group=tag,dimension=dim,omitted=k,n=len(rest),mae_price=mae(rest,'base'),mae_always=mae(rest,'always'),
       mae_selective=mae(rest,'selective'),gain=gain(rest),vs_always=gain(rest,b='always')))
 # Holm family of two prespecified tests only.
 primary=sorted([t for t in tests if t['group']=='External'],key=lambda r:r['block_p'])
 primary[0]['holm_p']=min(1,2*primary[0]['block_p']);primary[1]['holm_p']=max(primary[0]['holm_p'],primary[1]['block_p'])
 return dict(summary=stats,comparisons=tests,subgroups=sub,adverse=risk,omissions=omit)
def calculate(dest):
 votes,audit=gather()
 v,r,o=main(votes)
 cm,xtab=matrix(votes)
 d=dict(votes=votes,quotes=audit,agreement=cm,cross_tab=xtab,predictions=v,replayed=r,excluded=o,**scores(v))
 for name,x in d.items():write(dest/(name+'.csv'),x)
 return d
if __name__=='__main__':
 d=calculate(D/'results')
 for row in d['comparisons']:
  print(row['group'],row['reference'],row['n'],row['active'],row['groups'],row['wins'],row['losses'],*[round(row[k],4) for k in ['mae_ref','mae','gain','skill','cost_gain','block_p']],row['holm_p'])
 for z in d['subgroups']:
  if z['group']=='External' and z['subset'] in ['VIX >= 20','VIX < 20','Agree','Split','either']:
   print(z['subset'],z['model'],z['n'],round(z['gain'],2) if z['n'] else '-')
 for z in d['adverse']:
  if z['group']=='External' and z['model'] in METHODS[:3]:print(z['endpoint'],z['model'],z['positives'],z['hits'],str(z['auc'])[:6])

