"""Independent scalar checks and offline app payload. Use --full for a complete refit."""
from evidence import *
from statistics import mean
from math import log,sqrt,exp,isfinite
from bisect import bisect_right
import argparse, tempfile
from private_review import FORM,form
root=D/'results'
def check():
 locks()
 v,a=gather();scores=read(root/'predictions.csv')
 def strrows(x):return [{k:str(m) for k,m in z.items()} for z in x]
 assert strrows(v)==read(root/'votes.csv') and strrows(a)==read(root/'quotes.csv')
 assert FORM.read_text()==form()
 allcases={q['case']:q for q in v}
 assert len(scores)==79 and len({q['case'] for q in scores})==79
 excluded=read(root/'excluded.csv')
 assert set(q['case'] for q in excluded)=={'JBLU@2023-02-27','AWK@2023-02-15'}
 assert set(q['case'] for q in scores+excluded)==set(allcases)
 original=read(D.parent/'replication/results/predictions.csv')
 assert len({x['case'] for x in original}|set(r['case'] for r in scores))==233
 day=sorted({q['date'] for f in [Q.parent/'research/local_inputs/SPY.csv',Q/'fy2026_validation/inputs/prices/SPY.csv'] for q in read(f)})
 delta=[]
 def cmp(x,y):
  e=abs(float(x)-float(y));delta.append(e)
  assert e<1e-8,(x,y)
 for r in scores:
  x=allcases[r['case']]
  assert all(r[k]==str(b) for k,b in x.items())
  price={m['date']:float(m['adjusted_close']) for m in read(Q/r['price_path'])}
  ii=bisect_right(day,r['filed'])+20
  assert [day[ii+j] for j in (0,1,42)]==[r[k] for k in ('asof','start','end')]
  assert r['last_target']<r['asof'] and int(r['training'])>=15
  d=[price[t] for t in day[ii-63:ii+43]]
  def risk(f):
   return sqrt(252*mean(0 if s<=t else (log(s)-log(t))**2 for s,t in zip(f,f[1:])))
  p=(risk(d[:64])+risk(d[42:64]))/2
  target=risk(d[63:]);a=d[63:]
  draw=max(1-s/t for j,s in enumerate(a) for t in a[:j+1]);worst=min(y/x-1 for x,y in zip(a,a[1:]))
  active=len({r[k] for k in names})==1
  sel=float(r['always']) if active else p
  for k,y in [('base',p),('actual',target),('selective',sel),('max_drawdown',draw),('worst_day',worst),('draw10',draw>=.1),('loss5',worst<=-.05),('either',draw>=.1 or worst<=-.05),('saved_pp',100*(abs(p-target)-abs(sel-target)))]:cmp(r[k],y)
  if r['sample']=='External':
   assert (float(r['vix'])>=20)==(r['filed'][:7]=='2026-02')
 def subset(z):
  g=z['group']
  return [x for x in scores if x['sample']==g or g in ('Feb','Offcycle') and x['sample']=='External' and ((g=='Feb')==(x['filed'][:7]=='2026-02'))]
 for f in ['summary','comparisons','subgroups']:
  for r in read(root/(f+'.csv')):
   y=subset(r);m=r['model'];b=r['reference'];g=r['subset']
   if g in ('Agree','Split'):y=[q for q in y if (q['unanimous']=='1')==(g=='Agree')]
   elif g.startswith('VIX'):
    y=[q for q in y if (float(q['vix'])>=int(g.split()[-1]))==('>=' in g)]
   elif g!='All':y=[q for q in y if int(q[g])]
   cmp(r['n'],len(y))
   if y:
    def mae(c):return mean(100*abs(float(x[c])-float(x['actual'])) for x in y)
    cmp(r['mae'],mae(m));cmp(r['mae_ref'],mae(b));cmp(r['gain'],100*(mae(b)-mae(m))/mae(b))
   else:assert not r['gain']
 periods=read(root/'within_period.csv')
 assert len(periods)==54
 assert len(set((r['group'],r['endpoint'],r['model']) for r in periods))==54
 for r in read(root/'adverse.csv'):
  v=subset(r);m=r['model'];tag=r['endpoint']
  ordered=sorted(v,key=lambda x:(-float(x[m]),x['case']))
  cmp(r['hits'],sum(int(x[tag]) for x in ordered[:(len(v)+4)//5]))
  pos=sum(int(x[tag]) for x in v);neg=len(v)-pos
  if pos and neg:
   rank=sorted(float(x[m]) for x in v)
   rs=sum((rank.index(float(x[m]))+len(v)-rank[::-1].index(float(x[m]))+1)/2 for x in v if x[tag]=='1')
   cmp(r['auc'],(rs-pos*(pos+1)/2)/(pos*neg))
 assert len(allcases)==81 and sum(1-z['unanimous'] for z in allcases.values())==44
 return dict(reviewed=81,source_quotes=486,blind_votes=162,scored=79,disagreements=sum(1-z['unanimous'] for z in allcases.values()),omitted=2,forward_cases=2,human_submissions=0,
             values_checked=len(delta),maximum_difference=max(delta))
def files():
 ls=[p for p in D.rglob('*') if p.is_file() and p.name not in ['.DS_Store','verified.json','README.md','view.js'] and (p.suffix!='.json' or p.parent!=D) and '__pycache__' not in p.parts and 'returned' not in p.parts]
 return {str(p.relative_to(D)):sha(p.read_bytes()) for p in sorted(ls)}
def full():
 import diagnose, forward, add_sources
 with tempfile.TemporaryDirectory() as path:
  work=Path(path)
  log=diagnose.run(work)
  for k in log:
   a=read(work/(k+'.csv'));b=read(root/(k+'.csv'))
   assert len(a)==len(b)
   for x,y in zip(a,b):
    assert x.keys()==y.keys()
    for field in x:
     if x[field]!=y[field]:assert abs(float(x[field])-float(y[field]))<1e-8,(field,x[field],y[field])
  forward.test()
  # Rendered source lines and their saved boundaries must still reproduce each section.
  for z in read(D/'boundaries.csv'):
   fn=D/'private/offsets'/(z['case'].split('@')[0]+'.jsonl')
   assert sha(fn.read_bytes())==z['render_sha']
   assert [json.loads(t)[0] for t in fn.read_text().splitlines()]==list(range(int(z['first']),int(z['stop'])+1))
   assert sha((S/(z['case']+'-'+z['document']+'.txt')).read_bytes())==z['text_sha']
def payload(meta):
 def number(s):
  if not s:return None
  try:return float(s)
  except ValueError:return s
 def pack(rs):
  return [{k:number(v) for k,v in q.items()} for q in rs]
 d={'meta':meta,'forward':pack(read(D/'frozen.csv'))}
 for name in ('summary','comparisons','votes','predictions','agreement','subgroups','adverse','excluded','quotes','within_period','coding_scores'):
  d[name]=pack(read(root/(name+'.csv')))
 d['docs']={v['case']:[v['a_source'],v['b_source']] for v in read(D/'manifest.csv')+read(D/'supplement.csv')}
 return d
if __name__=='__main__':
 if not __debug__:raise SystemExit('Enable assertions')
 cli=argparse.ArgumentParser();cli.add_argument('--full',action='store_true');cli.add_argument('--out',type=Path);cli.add_argument('--record',action='store_true')
 args=cli.parse_args()
 if args.full:full()
 meta=check()
 f=D/'verified.json'
 if args.record:
  if not args.full:raise ValueError('Full recomputation required')
  f.write_text(json.dumps(dict(audit=meta,files=files()),indent=2)+'\n')
 else:
  old=json.loads(f.read_text());assert old['files']==files(),'Frozen inputs or outputs changed'
  assert all(meta[k]==old['audit'][k] for k in meta if k!='maximum_difference')
  meta=old['audit']
 if args.out:args.out.write_text(json.dumps(payload(meta),allow_nan=False))
 print('PASS consensus and independent checks',meta)
