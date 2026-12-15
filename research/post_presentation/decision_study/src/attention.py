"""Sequential choice with a fixed budget and no future scores."""
from tableio import *
from collections import Counter, defaultdict
from itertools import groupby,product
import random,sys,json
FIELDS=['price','original','volume','score']
@lru_cache(None)
def V(n,k):
 if k<=0:return 0.
 if k>=n:return n/2
 a=V(n-1,k);b=V(n-1,k-1)
 return a+.5*(1-a+b)**2
def limit(n,k):
 if k<=0:return 2.
 if k>=n:return 0.
 return V(n-1,k)-V(n-1,k-1)
def make_items(data):
 pool=sorted(data,key=lambda x:(x['filed'],x['case']))
 scored=[]
 for x in pool:
  hist=[z for z in pool if z['filed']<x['filed']]
  def rk(k):return rank(x[k],[z[k] for z in hist])
  x['score']=.5*fmean(rk(k) for k in ('assertions','consequence','money','conditional_link'))+.5*fmean(rk(k) for k in ('top','mass','density'))
  x['original']=(rk('t')+rk('realized_w'))/2
  x['volume']=x['changed'];x['price']=x['fv63']
  x['prior_n']=len(hist)
  if len(hist)<8:continue
  assert abs(x['score']-x['old_independent_text'])<1e-12 and abs(x['original']-x['old_original'])<1e-12
  scored.append(x)
 return scored
def order(rows,field='filed',rev=False):
 z=sorted(rows,key=lambda x:(x[field],x['case']))
 return [x for d,g in groupby(z,key=lambda x:x[field]) for x in sorted(g,key=lambda x:x['case'],reverse=rev)]
def percentile(rows,fields,date_key):
 for x in rows:
  past=[v for v in rows if v[date_key]<x[date_key]]
  for m in fields:x['u_'+m]=rank(x[m],[q[m] for q in past])
def choose(rows,k,attr):
 result={};left=k
 for i,r in enumerate(rows):
  if not i%5:left=k
  rest=5-i%5;bound=limit(rest,left);u=r[attr]
  take=int(u>=bound)
  result[r['case']]=dict(block=i//5+1,position=i%5+1,slots=left,cutoff=bound,rank=u,read=take,forced=int(left in (0,rest)))
  left-=take
  assert left>=0 and (rest!=1 or not left)
 return result
def exact_random(rows,k):
 dist={0:1.}
 for i in range(0,len(rows),5):
  q=rows[i:i+5];assert len(q)==5
  n=sum(x['label']=='yes' for x in q);d=defaultdict(float)
  for total,p in dist.items():
   for y in range(k+1):
    if y<=n and k-y<=5-n:d[total+y]+=p*math.comb(n,y)*math.comb(5-n,k-y)/math.comb(5,k)
  dist=dict(d)
 return dist
def performance(rows,dec,key='label'):
 def value(r):return r[key] or r['label']
 chosen=[r for r in rows if dec[r['case']]['read']]
 c=Counter(value(r) for r in chosen);y=sum(value(r)=='yes' for r in rows)
 return dict(n=len(rows),issuers=len({r['ticker'] for r in rows}),reviewed=len(chosen),selected_issuers=len({r['ticker'] for r in chosen}),yes=c['yes'],no=c['no'],uncertain=c['review'],all_yes=y,missed=y-c['yes'],yield_per_slot=c['yes']/len(chosen) if chosen else '',recall=c['yes']/y if y else '',forced_choices=sum(dec[r['case']]['forced'] for r in chosen))
def routes(items,rev=False):
 percentile(items,FIELDS,'filed')
 logs=[];summary=[];blocks=[]
 for part in ('development','later'):
  rows=order([x for x in items if (x['filed']>=START)==(part=='later')],rev=rev)
  n=len(rows)//5*5;whole=rows[:n]
  for k in [1,2,3]:
   dist=exact_random(whole,k)
   for m in FIELDS:
    actions=choose(rows,k,'u_'+m)
    for r in rows:
     a=actions[r['case']]
     if k==2 and m=='score':r['take']=a['read']
     logs.append(dict(period=part,quota=k,signal=m,case=r['case'],filed=r['filed'],ticker=r['ticker'],raw=r[m],**a,judgment=r['label']))
    for sub,section in [('full_blocks',whole),('all_arrivals',rows),('last_partial',rows[n:])]:
     if not section:continue
     for judge in (['label','second','recheck'] if part=='later' and k==2 and sub!='last_partial' else ['label']):
      perf=performance(section,actions,judge)
      use=judge=='label' and sub=='full_blocks'
      pval=sum(p for j,p in dist.items() if j>=perf['yes']) if use else ''
      summary.append(dict(period=part,sample=sub,quota=k,signal=m,judge=judge,**perf,random_mean=sum(j*p for j,p in dist.items()) if use else '',p_random_right=pval))
    if part=='later' and k==2:
     for i in range(0,n,5):
      unit=rows[i:i+5]
      blocks.append(dict(block=i//5+1,signal=m,start=unit[0]['filed'],end=unit[-1]['filed'],**performance(unit,actions)))
 return logs,summary,blocks
def paired(blocks):
 out=[]
 a=[x['yes'] for x in blocks if x['signal']=='score']
 for m in FIELDS[:-1]:
  b=[x['yes'] for x in blocks if x['signal']==m]
  change=[x-y for x,y in zip(a,b)]
  vals=[abs(sum(i*j for i,j in zip(change,signs))) for signs in product([-1,1],repeat=len(change))]
  out.append(dict(baseline=m,n_blocks=len(change),total_difference=sum(change),blocks_better=sum(t>0 for t in change),blocks_same=change.count(0),
      blocks_worse=sum(t<0 for t in change),p_paired_two_sided=sum(s>=abs(sum(change)) for s in vals)/len(vals),leave_block_min=min(sum(change)-t for t in change),leave_block_max=max(sum(change)-t for t in change)))
 return out
def stress(items):
 rng=random.Random(819); test=order([r for r in items if r['filed']>=START]);out=[]
 for pattern in ['ticker','reverse','permuted']:
  for trial in range(500 if pattern=='permuted' else 1):
   rows=[x for day,group in groupby(test,key=lambda q:q['filed']) for x in sorted(group,key=lambda r:rng.random() if pattern=='permuted' else r['case'],reverse=pattern=='reverse')]
   y=rows[:len(rows)//5*5]
   out.append(dict(order=pattern,seed_index=trial,**{k:performance(y,choose(rows,2,'u_'+k))['yes'] for k in FIELDS}))
 return out
def run(dest):
 queue=make_items(typed(DATA/'events.csv'))
 assert len(queue)==111 and sum(x['filed']>=START for x in queue)==49
 logs,totals,blocks=routes(queue)
 write(dest/'intake.csv',logs);write(dest/'reading_yield.csv',totals);write(dest/'blocks.csv',blocks);write(dest/'block_test.csv',paired(blocks))
 write(dest/'tie_orders.csv',stress(queue))
 for x in totals:
  if x['period']=='later' and x['sample']=='full_blocks' and x['judge']=='label':
   print('quota',x['quota'],x['signal'],'found',x['yes'],'reviews',x['reviewed'],'total yes',x['all_yes'],'uncertain',x['uncertain'],'p vs random',round(x['p_random_right'],4))
 return queue
if __name__=='__main__':run(Path(sys.argv[1]))
