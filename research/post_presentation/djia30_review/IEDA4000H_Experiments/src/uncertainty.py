"""Fixed-forecast sensitivity analysis. Positive MAE gain favours the new model."""
from disclosures import read,save,R
from priority import auc
from pathlib import Path
import numpy as np,sys,math,collections
N=10000
rng=np.random.default_rng(63530)
def cols(rows,k):
 return np.array([float(r[k]) for r in rows])
def grps(rows,key='ticker'):
 names=sorted({r[key] for r in rows})
 return names,np.array([[float(r[key]==name) for r in rows] for name in names])
def boot(d,g):
 w=rng.multinomial(len(g),[1/len(g)]*len(g),size=N)
 return np.percentile((w@(g@d))/(w@g.sum(1)),[2.5,97.5])
def families(rows,k0,names):
 # Sign-flip max statistic over all searched models, clustered by company.
 keys,g=grps(rows);y=cols(rows,'actual')
 err=abs(cols(rows,k0)-y)
 gap=err[:,None]-abs(np.column_stack([cols(rows,k) for k in names])-y[:,None])
 grouped=g@gap;norm=np.sqrt((grouped**2).sum(0));norm[norm<1e-14]=1
 scaled=grouped/norm
 stat=abs(scaled.sum(axis=0));ind=np.zeros(len(names));mx=[]
 for j in range(20):
  z=np.abs(rng.choice([-1.,1.],(N//20,len(g)))@scaled)
  ind+=(z>=stat-1e-11).sum(axis=0);mx.extend(np.max(z,axis=1))
 return {k:((ind[i]+1)/(N+1),(1+sum(t>=stat[i]-1e-11 for t in mx))/(N+1)) for i,k in enumerate(names)}
def compute(rows,k0,k):
 t,g=grps(rows);y=cols(rows,'actual');a=abs(cols(rows,k0)-y)*100;b=abs(cols(rows,k)-y)*100;d=a-b
 lo,hi=boot(d,g)
 blockdates,gs=grps(rows,'quarter')
 l2,h2=boot(d,gs)
 loo=(d.sum()-g@d)/(len(d)-g.sum(1))
 yr=sorted({r['filed'][:4] for r in rows})
 om=[np.mean([v for v,r in zip(d,rows) if r['filed'][:4]!=yy]) for yy in yr] if len(yr)>1 else ['']
 return dict(n=len(rows),issuers=len(t),old=k0,new=k,old_mae=a.mean(),new_mae=b.mean(),gain_pp=d.mean(),relative_pct=100*d.mean()/a.mean(),
        ci_low=lo,ci_high=hi,quarters=len(blockdates),quarter_low=l2,quarter_high=h2,case_wins=sum(d>1e-10),issuer_wins=sum(g@d>1e-10),
        loo_min=min(loo),loo_max=max(loo),omit_year_min=min(om),omit_year_max=max(om))
def forecasts(root):
 data=read(root/'forecasts.csv');score=read(root/'scores.csv')
 out=[];mtest=[];subsets=[];gates=[];instance=[]
 for r in data:r['quarter']=r['filed'][:4]+'Q'+str((int(r['filed'][5:7])+2)//3)
 for h,base,explore in [('short','old_D','win126'),('medium','old_B','multi')]:
  rows=[x for x in data if x['window']==h]
  for r in rows:
   r['focus']=float(r['priority'])>=.80
   r['gated']=r['earlier_choice_D80'] if r['focus'] else r['earlier_choice_T80']
   instance.append(dict(case=r['case'],filed=r['filed'],window=h,score=r['priority'],route='agent' if r['focus'] else 'text',
        price=r['earlier_choice'],text=r['earlier_choice_T80'],all_agent=r['earlier_choice_D80'],gated=r['gated'],actual=r['actual']))
  for stage,obs in [('full',rows),('from_2025',[r for r in rows if r['filed']>='2025'])]:
   ms=[x['model']for x in score if x['window']==h and x['period']==('all' if stage=='full' else stage) and not x['model'].startswith('old_')]
   fam=families(obs,base,ms)
   mtest.extend(dict(window=h,stage=stage,base=base,method=k,n_search=len(ms),p_sign=v[0],p_max=v[1]) for k,v in fam.items())
   pairs=[(base,'earlier_choice'),(base,'earlier_choice_D80'),(base,explore),(base,explore+'_event20'),(base,explore+'_S80'),
          ('earlier_choice','earlier_choice_T80'),('earlier_choice_T80','earlier_choice_D80'),('earlier_choice_T80','gated'),
          (explore,explore+'_event20'),(explore,explore+'_S80'),('old_B','old_D'),('v63',explore),('v63','earlier_choice_D80')]
   if stage!='full':pairs.extend([(base,'lock_all'),(base,'lock_D'),('lock_price','lock_T'),('lock_T','lock_D')])
   for k0,k in pairs:
    z=compute(obs,k0,k)
    pv=fam[k] if k0==base and k in fam else ('','')
    out.append(dict(window=h,stage=stage,**z,p_sign=pv[0],p_max=pv[1]))
   for s,g in [('all',obs),('above_threshold',[r for r in obs if r['focus']]),('others',[r for r in obs if not r['focus']])]:
    for k in ['earlier_choice','earlier_choice_T80','earlier_choice_D80','gated']:
     loss=100*abs(cols(g,k)-cols(g,'actual'))
     gates.append(dict(window=h,stage=stage,group=s,n=len(g),model=k,current_agent_reads=(sum(a['focus'] for a in g) if k=='gated' else len(g) if k.endswith('_D80')else 0),mae=loss.mean()))
  for grouping in ['year','issuer']:
   fn=(lambda r:r['filed'][:4]) if grouping=='year' else (lambda r:r['ticker'])
   for cat in sorted({fn(r) for r in rows}):
    for keep in [False,True]:
     group=[r for r in rows if (fn(r)==cat)==keep]
     for method in [base,'earlier_choice','earlier_choice_T80','earlier_choice_D80','gated',explore,explore+'_event20',explore+'_S80']:
      loss=100*abs(cols(group,method)-cols(group,'actual'))
      subsets.append(dict(window=h,dimension=grouping,slice=cat,operation='only' if keep else 'omit',n=len(group),model=method,mae=loss.mean()))
 save(root/'contrasts.csv',out);save(root/'search_correction.csv',mtest);save(root/'sensitivity.csv',subsets)
 save(root/'routing.csv',gates);save(root/'routing_cases.csv',instance)
def auc_by_weights(rows,key,g,w):
 a=cols(rows,key);yy=np.array([r['label']=='yes' for r in rows]);nn=np.array([r['label']=='no' for r in rows])
 d=a[yy,None]-a[None,nn];u=g[:,yy]@((d>0)+.5*(d==0))@g[:,nn].T
 num=((w@u)*w).sum(1)
 den=(w@g[:,yy].sum(1))*(w@g[:,nn].sum(1))
 return np.divide(num,den,out=np.full(len(w),np.nan),where=den!=0)
def hitweights(rows,key,g,w):
 idx=sorted(range(len(rows)),key=lambda j:(-float(rows[j][key]),rows[j]['case']))
 counts=(w@g)[:,idx]; prior=counts.cumsum(1)-counts
 use=np.minimum(counts,np.maximum(20-prior,0))
 return use@np.array([float(rows[j]['label']=='yes') for j in idx])
def priority(root):
 data=read(root/'ranks.csv');out=[];checks=[];perf=[]
 for x in data:
  for k in list(x)[6:]:x[k]=float(x[k])
 late=[x for x in data if x['sample']=='all_prior' and x['filed']>='2025']
 for nm in ['binary_full','binary_prior','all_full','all_prior','from_2025']:
  rows=late if nm=='from_2025' else [x for x in data if x['sample']==nm]
  t,g=grps(rows);w=rng.multinomial(len(g),[1/len(g)]*len(g),size=N)
  k='independent_text'
  ax=auc_by_weights(rows,k,g,w);hx=hitweights(rows,k,g,w)
  for old in ['price','original']:
   c=auc(rows,k)-auc(rows,old)
   v=ax-auc_by_weights(rows,old,g,w);lo,hi=np.nanpercentile(v,[2.5,97.5])
   hit=hx-hitweights(rows,old,g,w)
   # Drop one issuer from the scoring set. Scores themselves are fixed.
   loo=[auc([r for r in rows if r['ticker']!=i],k)-auc([r for r in rows if r['ticker']!=i],old) for i in t]
   out.append(dict(sample=nm,n=len(rows),known=sum(r['label']!='review' for r in rows),control=old,auc_new=auc(rows,k),auc_old=auc(rows,old),
        delta=c,lo=lo,hi=hi,omit_one_min=min(loo),omit_one_max=max(loo),hits_delta_lo=np.percentile(hit,2.5),hits_delta_hi=np.percentile(hit,97.5)))
 labels=read(root/'reconciliation.csv')
 for key in ['first','second','open_recheck']:
  labs={x['case']:x[key] for x in labels}
  pairs=[dict(r,label=labs[r['case']]) for r in data if r['sample']=='all_full' and r['case'] in labs]
  for k in ['price','original','independent_text']:
   top=sorted(pairs,key=lambda x:(-x[k],x['case']))[:5]
   checks.append(dict(label_set=key,n=len(pairs),n_known=sum(x['label']!='review' for x in pairs),model=k,auc=auc(pairs,k),top5_yes=sum(x['label']=='yes' for x in top),top5_unknown=sum(x['label']=='review' for x in top)))
 # Stress test unresolved labels set uniformly to either extreme. Include the operational threshold.
 for nm in ['all_full','all_prior','from_2025']:
  rows=late if nm=='from_2025' else [x for x in data if x['sample']==nm]
  for k in ['price','original','independent_text']:
   alt=lambda z:auc([dict(x,label=z if x['label']=='review' else x['label']) for x in rows],k)
   flagged=[a for a in rows if a[k]>=.80] if k!='price' else []
   perf.append(dict(sample=nm,model=k,auc_all_uncertain_no=alt('no'),auc_all_uncertain_yes=alt('yes'),threshold_n=len(flagged) if k!='price' else '',
           yes=sum(x['label']=='yes' for x in flagged) if k!='price' else '',review=sum(x['label']=='review' for x in flagged) if k!='price' else ''))
 save(root/'screen_uncertainty.csv',out);save(root/'screen_second_reading.csv',checks);save(root/'screen_stress.csv',perf)
if __name__=='__main__':
 root=Path(sys.argv[1]);forecasts(root);priority(root)
 print('Paired firm and calendar-quarter resampling, selection sensitivity, screening, routing complete.')
