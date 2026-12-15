"""Locked forward evaluation. Historical prices only until a new local close snapshot arrives."""
from predict import *
from pathlib import Path
from ledger import dates as trading,default_price,CUT
import tempfile
from datetime import date
def lock():
 train=[r for r in data.load()[0] if r['cohort']=='Dow']
 x=data.eng.feature_sets(train)['combined']
 y=np.array([r['truth']['down'] for r in train]);b=np.array([roll(r['recent'][0]) for r in train])
 end=[r['end_main'] for r in train];assert len(x)==119 and max(end)<CUT
 reg={z['case']:z for z in read(O.parent/'output/filings.csv')}
 cal=read(D.parent/'windows/calendar.csv')
 result=[]
 checks={}
 for name in names[1:]:
  fp=D/'readers'/name/'next.csv'
  assert sha(fp.read_bytes())==fp.with_suffix('.csv.sha256').read_text().split()[0]
  checks[name]={z['case']:z for z in read(fp)}
 for m in read(D/'next.csv'):
  k=m['case'];a=reg[k];t=a['ticker']
  assert t in ['DIS','BDX'] and a['filed']==m['later'] and not a['day21']
  votes=[a['label']]
  for g in names[1:]:
   r=checks[g][k];assert r['decision'] in labels;votes.append(r['decision'])
   for i,p in [('a','earlier_anchor'),('b','later_anchor')]:
    doc=(S/m[i]).read_bytes();assert sha(doc)==m[i+'_sha'] and len(r[p].split())>=4 and r[p] in doc.decode()
  u=[z for z in cal if z['ticker']==t];assert len(u)==2
  day21,day63=sorted(z['scheduled_close'] for z in u)
  features=np.array([int(a['label']=='review'),int(a['stage'])/3,int(a['cash_amount'])]+[int(int(a[f])>0) for f in drivers])
  delta,n,last=fit(x,y,b,end,day21,features)
  result.append(dict(case=k,ticker=t,filed=m['later'],day21=day21,day63=day63,lead=votes[0],alpha=votes[1],beta=votes[2],apply=int(len(set(votes))==1),
                     adjustment=round(delta,13),n_train=n,last_target=last))
 return result
def assess(t,src,asof,capture=None):
 date.fromisoformat(asof)
 if asof<CUT or asof>'2027-03-31':raise ValueError('Outside supported calendar')
 ticker=t['ticker'];f=src/(ticker+'.csv') if src else default_price(ticker)
 series=read(f);d={s['date']:float(s['adjusted_close']) for s in series}
 if not all(isfinite(x) and x>0 for x in d.values()) or list(d)!=sorted(d) or len(d)!=len(series) or max(d)!=asof:raise ValueError('Price checks failed')
 past=sorted(set(price(Q/'fy2026_validation/inputs/prices/SPY.csv')))
 cal=past+list(trading('2026-12-12','2027-03-31'))
 j=bisect_right(cal,t['filed']);window=cal[j-43:j+63]
 if window[63]!=t['day21'] or window[-1]!=t['day63']:raise ValueError('Schedule changed')
 if not all(k in d for k in window if k<=asof):raise ValueError('Price gap')
 z=dict(case=t['case'],asof=asof,price_sha=sha(f.read_bytes()),state='Await day 21',base='',always='',selective='',actual='',source_capture='')
 if asof<t['day21']:return z
 u=[log(d[c]/d[b]) for b,c in zip(window,window[1:]) if c<=asof]
 base=roll(u[:63]);a=max(.001,base+float(t['adjustment']))
 z.update(base=base,always=a,selective=a if int(t['apply']) else base,state='Await day 63' if asof==t['day21'] else 'Retrospective only')
 if capture is not None and asof>=t['day63']:
  v=json.loads(capture.read_text())
  if v['case']!=t['case'] or v['asof']!=t['day21'] or v['state']!='Await day 63' or v['actual']!='':raise ValueError('Expected day-21 capture')
  for k in ('base','always','selective'):
   if abs(float(v[k])-z[k])>1e-8:raise ValueError('Origin price revision or snapshot mismatch')
   z[k]=float(v[k])
  z.update(actual=downside(u[63:]),state='Complete',source_capture=sha(capture.read_bytes()))
 return z
def test():
 cases=read(D/'frozen.csv')
 assert cases==[{k:str(v) for k,v in row.items()} for row in lock()]
 assert len(cases)==2
 for t in cases:
  assert assess(t,None,CUT)['state']=='Await day 21'
  # Synthetic paths validate behavior, never enter study files.
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);path=p/(t['ticker']+'.csv');prev=read(default_price(t['ticker']));d=prev[-1]['adjusted_close']
   for ts in (t['day21'],t['day63']):
    rows=prev+[dict(date=a,adjusted_close=float(d)*(.998**(j+1))) for j,a in enumerate(trading('2026-12-12',ts))]
    write(path,rows);c=p/'origin.json'
    if ts==t['day21']:
     rec=assess(t,p,ts);assert rec['actual']=='';c.write_text(json.dumps(rec))
    else:
     assert assess(t,p,ts)['actual']==''
     near(assess(t,p,ts,c)['actual'],-log(.998)*sqrt(252))
     for broken in [rows[:-2]+rows[-1:],rows+[rows[-1]],rows[:-1]+[dict(rows[-1],adjusted_close=0)]]:
      write(path,broken)
      try:assess(t,p,ts,c)
      except ValueError:continue
      raise AssertionError('Faulty price accepted')
if __name__=='__main__':
 if sys.argv[1:]==['--test']:test();print('PASS. Two pending dates, synthetic maturity and data fault checks.')
 elif sys.argv[1:]==['--init']:
  if (D/'frozen.csv').exists():raise FileExistsError('Frozen file exists')
  write(D/'frozen.csv',lock())
 elif len(sys.argv) in (5,6):
  t=next(q for q in read(D/'frozen.csv') if q['ticker']==sys.argv[1])
  r=assess(t,Path(sys.argv[2]),sys.argv[3],Path(sys.argv[5]) if len(sys.argv)==6 else None)
  with Path(sys.argv[4]).open('x') as fp:json.dump(r,fp,indent=2)
 else:raise SystemExit('forward.py --test | TICKER PRICE_DIRECTORY YYYY-MM-DD OUTPUT.json [ORIGIN.json]')
