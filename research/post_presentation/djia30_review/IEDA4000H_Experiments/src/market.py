"""Rebuild derived price features from the archive. No adjusted closing prices are exported."""
import numpy as np
from disclosures import read,save,R
from pathlib import Path
import json,sys,hashlib,math
from functools import lru_cache
from bisect import bisect_left,bisect_right

def series(v):
 std=lambda r:np.std(r,ddof=1)*np.sqrt(252)
 def ew(h):
  w=np.exp2(-np.arange(len(v)-1,-1,-1)/h);w/=w.sum()
  return math.sqrt(252*w@((v-w@v)**2)/(1-w@w))
 def win(k,n):
  r=v[-n:]
  middle=np.median(r)
  width=1.4826*np.median(abs(r-middle))*k
  return std(np.clip(r,middle-width,middle+width))
 def drop(k,n):
  r=v[-n:]
  keep=abs(r).argsort()[:-k]
  return std(r[keep])
 z={f'v{n}':std(v[-n:]) for n in [5,10,21,42,63,126,252]}
 for h in [10,21,42,63]:z[f'ew{h}']=ew(h)
 for n in [63,126,252]:
  z[f'win{n}']=win(2.5,n)
  z[f'drop{n}']=drop(n//63,n)
  z[f'med{n}']=np.median([std(v[j:j+21]) for j in range(len(v)-n,len(v),21)])
  z[f'abs{n}']=np.mean(abs(v[-n:]))*math.sqrt(252*math.pi/2)
 z.update(ret21=sum(v[-21:]),ret63=sum(v[-63:]),jump=max(abs(v[-21:])),bipower=math.sqrt(252*math.pi/2*np.mean(abs(v[-63:-1])*abs(v[-62:]))))
 return z
def measures(r,s):
 out={c+k:v for c,y in [('f',r),('m',s)] for k,v in series(y).items()}
 for n in [63,252]:
  a=r[-n:];b=s[-n:]
  beta=np.cov(a,b)[0,1]/np.var(b,ddof=1)
  out['beta'+str(n)]=beta
  out['idio'+str(n)]=np.std(a-beta*b,ddof=1)*math.sqrt(252)
 return out

def make(project,dest):
 pr=project/'research/local_inputs'
 days=[r['date'] for r in read(pr/'sessions.csv')]
 assert sorted(set(days))==days
 @lru_cache(None)
 def load(t):
  allmaps=[]
  for ext in ['.csv','_yahoo_2026_06.csv']:
   file=pr/(t+ext)
   if file.exists():
    rr=read(file)
    vals={r['date']:float(r['adjusted_close']) for r in rr}
    assert len(vals)==len(rr) and list(vals)==sorted(vals) and min(vals.values())>0
    assert all(np.isfinite(list(vals.values())))
    allmaps.append((file.name,vals))
  return allmaps
 def select(t,b,a,full=False):
  for name,z in load(t):
   if all(d in z for d in b[-64:]+a) and (not full or all(d in z for d in b)):
    take=b if all(d in z for d in b) else b[-64:]
    return name,np.diff(np.log([z[d] for d in take])),np.diff(np.log([z[d] for d in a]))
 def row(t,filed,tag,grid=False):
  b=days[:bisect_left(days,filed)][-253:];a=days[bisect_right(days,filed):][:63]
  actual=days[bisect_left(days,b[-1]):bisect_right(days,a[-1])]
  assert len(b)==253 and len(a)==63 and actual[-64:][1:]==a
  rs=select(t,b,actual,grid);ms=select('SPY',b,actual,grid)
  if not rs or not ms:return None
  fn,r,r2=rs;mn,s,s2=ms
  assert len(r2)>=63 and len(s2)>=63
  r2=r2[-63:];s2=s2[-63:]
  fallback=min(len(r),len(s))<252
  if fallback:r,s=np.tile(r[-63:],4),np.tile(s[-63:],4)
  f=measures(r,s)
  std=lambda v:np.std(v,ddof=1)*np.sqrt(252)
  return dict(case=tag,ticker=t,filed=filed,last_pre=b[-1],end_short=a[20],end_main=a[62],fallback=int(fallback),
      source=fn,**f,short=std(r2[:21])-std(s2[:21])-f['fv63']+f['mv63'],medium=std(r2[21:]))
 panel=read(R/'inputs/panel.csv')
 zz=[];gaps=[]
 for r in panel:
  x=row(r['ticker'],r['filed'],r['case'])
  assert x and x['end_short']==r['end_short'] and x['end_main']==r['end_main'] and x['fallback']==int(r['fallback'])
  gaps.extend(abs(float(r[k])-x[t]) for k,t in [('base','fv63'),('level','medium'),('excess','short')])
  zz.append(x)
 assert max(gaps)<1e-8,max(gaps)
 save(dest/'market.csv',zz)
 # A 21-session grid has no dependency on the timing or content of particular filings.
 grid=[]
 for d in days[bisect_left(days,'2021-02-01'):-63:21]:
  if d>=max(x['filed'] for x in panel):break
  for t in sorted({r['ticker'] for r in panel}):
   x=row(t,d,t+'@'+d,True)
   if x:grid.append(x)
 save(dest/'grid.csv',grid)
 print('Calendar check',len(zz),'rows. Absolute discrepancy',max(gaps),'grid',len(grid))
if __name__=='__main__':make(Path(sys.argv[1]),Path(sys.argv[2]))
