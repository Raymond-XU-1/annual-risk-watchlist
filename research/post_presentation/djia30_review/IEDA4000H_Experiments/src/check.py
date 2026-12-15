"""Stand-alone second calculation. No imports from the model implementation."""
import math,csv,sys,statistics as st,json
from collections import Counter
from pathlib import Path
from functools import lru_cache
import numpy as np
ROOT=Path(__file__).resolve().parents[1];I=ROOT/'inputs'
def load(p):
 with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def index(rows):return {r['case']:r for r in rows}
def eq(a,b,k):
 d=abs(float(a)-float(b))
 if not math.isfinite(d) or d>1e-8:raise ValueError((a,b,k))
 diff[k]=max(diff.get(k,0),d);counts[k]+=1
def check(ok,label):
 if not ok:raise ValueError(label)
def fraction(a,l):
 return st.fmean(1. if x<a else .5 if x==a else 0. for x in l) if l else .5
def weight(x,key,others):return fraction(float(x[key]),[float(z[key]) for z in others])
def scores(x,others):
 f=lambda k:weight(x,k,others)
 return [sum(f(k)/8 for k in ('assertions','consequence','money','conditional_link'))+sum(f(k)/6 for k in ('top','mass','density')),
         .5*(f('t')+f('realized_w'))]
def audit_ranks(d,panel,xt):
 # Direct enumeration of positive-negative pairs. All 437 result rows are re-aggregated from scores.
 rows=load(d/'ranks.csv')
 r={}
 for x in rows:r.setdefault(x['sample'],[]).append(x)
 for typ,group in r.items():
  for row in group:
   a=xt[row['case']]
   refs=[z for z in xt.values() if not (typ.startswith('binary') and z['label']=='review') and ('full' in typ or z['filed']<a['filed'])]
   check(int(row['n_ref'])==len(refs),typ)
   new,old=scores(a,refs)
   eq(row['independent_text'],new,'priority');eq(row['original'],old,'old_priority')
 past=r['all_prior']
 for y in ['2023','2024','2025','2026']:r[y]=[x for x in past if x['filed'].startswith(y)]
 r['from_2025']=[x for x in past if x['filed']>='2025'];r['through_2024']=[x for x in past if x['filed']<'2025']
 for z in load(d/'screen.csv'):
  sub=r[z['sample']];k=z['model'];n=int(z['k'])
  sel=sorted(sub,key=lambda x:(-float(x[k]),x['case']))[:n]
  check(all(sum(x['label']==a for x in sel)==int(z[a]) for a in ['yes','no','review']),'hits')
  yes=[float(x[k]) for x in sub if x['label']=='yes'];no=[float(x[k]) for x in sub if x['label']=='no']
  wins=sum(2 if a>b else int(a==b) for a in yes for b in no)
  eq(wins/(2*len(yes)*len(no)),z['auc_definite'],'screen_auc')
 tb=[z for z in load(d/'screen.csv') if z['sample']=='through_2024' and z['model']!='price']
 check(max(tb,key=lambda z:float(z['auc_definite']))['model']=='independent_text','selection')
def alt_regression(X,y,z,robust=False):
 # Augmented least squares with an unpenalized intercept. The first implementation uses centered normal equations.
 mean=X.mean(axis=0);s=np.sqrt(np.mean((X-mean)**2,0));s[s<1e-8]=1
 A=(X-mean)/s;b=(z-mean)/s
 if robust:A=A.clip(-3,3);b=b.clip(-3,3)
 A=np.c_[np.ones(len(y)),A];b=np.r_[1,b]
 reg=np.diag(np.r_[0,np.ones(len(z))*np.sqrt(60)])
 wt=np.ones(len(y))
 for _ in range(6 if robust else 1):
  sq=np.sqrt(wt/np.mean(wt))
  co=np.linalg.lstsq(np.vstack((A*sq[:,None],reg)),np.r_[sq*y,np.zeros(len(b))],rcond=None)[0]
  e=np.maximum(1e-9,np.abs(A@co-y))
  wt=np.minimum(1,1.35*np.median(e)/e)
 return float(b@co)
def mat(a):
 def vec(p):
  v=lambda k:float(a[p+k])
  return [math.log(v(k)) for k in ('v5','v21','v63','v252','win63','med252','drop63','abs63','bipower')]+[v('ret21'),v('ret63'),v('jump')/v('v63')]
 return vec('f')+vec('m')+[float(a['beta63']),float(a['beta252']),math.log(float(a['idio63'])),math.log(float(a['idio252']))]
def audit_forecasts(d,table,xt):
 f=load(d/'forecasts.csv');prices=load(d/'price_grid.csv');hist=load(I/'grid.csv')
 a={x['case']:scores(x,[z for z in xt.values() if z['filed']<x['filed']])+[math.log1p(1000*float(x['novelty'])),float(x['event']),float(x['financial_anchor'])] for x in xt.values() if x['eligible']=='1'}
 check(len(f)==193 and len(prices)==212 and len(a)==106,'dimensions')
 for z in load(d/'scores.csv'):
  p=z['period'];key=z['model']
  sel=[r for r in f if r['window']==z['window'] and (p=='all' or (p=='dev' and r['end']<'2025') or (p=='from_2025' and r['filed']>='2025') or r['filed'][:4]==p)]
  check(len(sel)==int(z['n']),'denominator')
  dif=[float(r[key])-float(r['actual']) for r in sel]
  rss=math.fsum(q*q for q in dif);zero=math.fsum((float(r['actual'])-float(r['reference']))**2 for r in sel)
  eq(100*st.fmean(map(abs,dif)),z['mae'],'mae');eq(100*math.sqrt(rss/len(sel)),z['rmse'],'rmse');eq(1-rss/zero,z['r2'],'r2')
 for win,ending in [('medium','end_main'),('short','end_short')]:
  scored=[x for x in f if x['window']==win]
  histpx=index([x for x in prices if x['window']==win])
  picks=index([x for x in load(d/'choices.csv') if x['window']==win])
  checks=[x for x in scored if x['end']<'2025']
  candidates=list(next(iter(histpx.values())).keys())[4:]
  def best(group):
   if len(group)<12:return 'consensus'
   return min(candidates,key=lambda k:(round(st.fmean(abs(float(v['actual'])-float(v[k])) for v in group),12),k))
  locked=best(checks)
  gh=np.array([x[ending] for x in hist])
  if win=='medium':
   Z=np.array([mat(v) for v in hist])
   y=np.log([float(x[win]) for x in hist])
  else:
   line=lambda r:np.array([float(r[k]) for k in 'fv5 fv21 fv63 fv252 fmed252 mv5 mv21 mv63 mv252 mmed252 idio63'.split()])
   Z=np.array([line(v) for v in hist])
   y=np.array([float(r[win])+float(r['fv63'])-float(r['mv63']) for r in hist])
  for x in scored:
   k=x['case'];p=table[k];date=x['filed'];h=gh<date
   earlier=[v for v in scored if v['end']<date]
   pick=best(earlier)
   check(pick==picks[k]['chosen_price'] and len(earlier)==int(picks[k]['n_past']),'earlier choice')
   check(locked==x['locked_price_name'],'locked price')
   check(p['last_pre']<date and max(gh[h])==x['grid_end']<date and sum(h)==int(x['grid_n']),'price chronology')
   if win=='medium':
    val=math.exp(alt_regression(Z[h],y[h],np.array(mat(p))))
    eq(val,x['multi'],'log_ridge')
   else:
    val=alt_regression(Z[h],y[h],line(p),True)-float(p['fv63'])+float(p['mv63'])
    eq(val,x['HAR_huber'],'robust_har')
    eq(float(p['fwin126'])-float(p['mwin126'])-float(p['fv63'])+float(p['mv63']),x['win126'],'clipped_premium')
   eq(x[pick],x['earlier_choice'],'price_selection')
   tr=sorted([c for c in a if table[c][ending]<date])
   check(len(tr)==int(x['n_training']) and max(table[c][ending] for c in tr)==x['latest_training']<date,'event chronology')
   eq(a[k][0],x['priority'],'feature')
   for nm,inds,pen,col in [(pick,[0,1,2,3,4],80,'earlier_choice_D80'),(pick,[0,1,2],80,'earlier_choice_T80'),('win126',[3,4],20,'win126_event20'),('multi',[0],80,'multi_S80')]:
    b=np.array([a[t] for t in tr])[:,inds];now=np.array(a[k])[inds];sd=np.maximum(.15,b.std(0));mu=b.mean(0)
    e=np.array([float(table[c][win])-float(histpx[c][nm]) for c in tr])
    par=np.linalg.lstsq(np.vstack(((b-mu)/sd,np.eye(len(inds))*math.sqrt(pen))),np.r_[e,np.zeros(len(inds))],rcond=None)[0]
    est=float(histpx[k][nm])+np.dot(par,(now-mu)/sd)
    eq(x[col],est if win=='short' else max(0,est),'agent_or_text_refit')
 for line in load(d/'contrasts.csv'):
  sel=[v for v in f if v['window']==line['window'] and (line['stage']=='full' or v['filed']>='2025')]
  def price(v,m):
   if m=='gated':m='earlier_choice_D80' if float(v['priority'])>=.80 else 'earlier_choice_T80'
   return abs(float(v[m])-float(v['actual']))
  eq(line['gain_pp'],100*st.fmean(price(q,line['old'])-price(q,line['new']) for q in sel),'contrasts')
def raw_check(p,rows):
 base=p/'research/local_inputs';days=[q['date'] for q in load(base/'sessions.csv')]
 @lru_cache(None)
 def actual(fn):return {r['date']:float(r['adjusted_close']) for r in load(base/fn)}
 def vol(q):return st.stdev(q)*math.sqrt(252)
 for r in rows:
  day=r['filed'];b=[d for d in days if d<day][-253:];af=[d for d in days if d>day][:63]
  check(af[20]==r['end_short'] and af[-1]==r['end_main'] and b[-1]==r['last_pre'],'market date')
  ret=[]
  for fn,tag in [(r['source'],'f'),('SPY.csv','m')]:
   s=actual(fn);j=days.index(af[0]);last=s[days[j-1]]
   future=[]
   for d in af:future.append(math.log(s[d]/last));last=s[d]
   ret.append(future)
   if r['fallback']=='1':b=b[-64:]
   hist=[math.log(s[h]/s[l]) for l,h in zip(b,b[1:])]
   eq(vol(hist[-63:]),r[tag+'v63'],'raw_pre')
   if r['fallback']=='0':
    a=hist[-126:];mid=st.median(a);cut=st.median(abs(y-mid) for y in a)*2.5*1.4826
    eq(vol([min(mid+cut,max(mid-cut,y)) for y in a]),r[tag+'win126'],'raw_win126')
  eq(vol(ret[0][21:]),r['medium'],'raw_y')
  eq(vol(ret[0][:21])-vol(ret[1][:21])-float(r['fv63'])+float(r['mv63']),r['short'],'raw_y')
def run(d,archive=None):
 global counts,diff
 counts=Counter();diff={}
 panel=index(load(I/'panel.csv'));market=index(load(I/'market.csv'))
 xt={q['case']:{**panel[q['case']],**q} for q in load(I/'text.csv')}
 if archive:raw_check(archive,list(market.values())+load(I/'grid.csv'))
 audit_ranks(d,panel,xt);audit_forecasts(d,market,xt)
 return dict(status='PASS',comparisons=dict(counts),max_abs_error=diff,max_error=max(diff.values()),archive_price_check=bool(archive))
if __name__=='__main__':
 z=run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
 print(json.dumps(z,indent=2))
