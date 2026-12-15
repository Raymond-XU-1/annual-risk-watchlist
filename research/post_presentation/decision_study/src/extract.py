"""Optional derivation with only the earlier experiment tables and project price archive."""
from tableio import *
import sys,bisect,statistics,hashlib,json,re
def extract(prev,original,out):
 data=prev/'inputs';res=prev.parent/'IEDA4000H_Results'
 out.mkdir(exist_ok=False,parents=True)
 root=original/'research/local_inputs'
 cal=[q['date'] for q in read(root/'sessions.csv')]
 require(cal==sorted(set(cal)),'date list')
 @lru_cache(None)
 def series(filename):
  p=root/filename
  require(p.resolve().is_relative_to(root.resolve()),'out of scope')
  return {x['date']:float(x['adjusted_close']) for x in read(p)}
 logs=[]
 def measures(row):
  cut=bisect.bisect_right(cal,row['filed'])
  days=cal[cut-1:cut+63];assert len(days)==64
  assert days[21]==row['end_short'] and days[63]==row['end_main'] and row['last_pre']<row['filed']<days[1]
  def chunks(p):
   z=series(p);u=[math.log(z[b]/z[a]) for a,b in zip(days,days[1:])]
   return [statistics.stdev(u[:21])*math.sqrt(252),statistics.stdev(u[16:21])*math.sqrt(252),sum(u[:21]),statistics.stdev(u[21:])*math.sqrt(252)]
  sf,sm=chunks(row['source']),chunks('SPY.csv')
  logs.extend([abs(sf[3]-float(row['medium'])),abs(sf[0]-sm[0]-float(row['fv63'])+float(row['mv63'])-float(row['short']))])
  keep=['case','ticker','filed','last_pre','end_short','end_main','source','fallback']+PRE+['fwin126','mwin126','short','medium']
  return dict({k:row[k] for k in keep},start_long=days[22],stock21=sf[0],spy21=sm[0],f_end5=sf[1],m_end5=sm[1],f_post_return=sf[2],m_post_return=sm[2])
 grid=[measures(g) for g in read(data/'grid.csv')]
 panel=index(read(data/'panel.csv'));text=index(read(data/'text.csv'))
 rankings=index([s for s in read(res/'ranks.csv') if s['sample']=='all_prior'])
 previous={(x['case'],x['window']):x for x in read(res/'forecasts.csv')}
 audit=index(read(res/'reconciliation.csv'));docs={r['document']:r for r in read(data/'sources.csv')}
 cand=index(read(prev/'validation/candidate_checks.csv'))
 def link(k):
  d=docs[k];u=d['url'];assert u.startswith('https://www.sec.gov/')
  return u+(d['accession']+'-index.html' if u.endswith('/') else '')
 allrows=[]
 for row in read(data/'market.csv'):
  k=row['case'];t,a,b=k.split('-');p=panel[k];z=measures(row)
  t1,t2=t+'-'+a,t+'-'+b
  assert docs[t2]['filed']==row['filed'] and docs[t1]['filed']<row['filed']
  original_row=cand[k]
  z.update(label=p['label'],second=audit.get(k,{}).get('second',''),recheck=audit.get(k,{}).get('open_recheck',''),
        event=p['event'],anchor=p['financial_anchor'],yes_count=original_row['candidate_yes'],checks=original_row['n'],
        novelty=p['novelty'],t=p['t'],realized_w=p['realized_w'],pre_date=docs[t1]['filed'],earlier_link=link(t1),link=link(t2))
  z.update({c:text[k][c] for c in ['changed','assertions','consequence','money','conditional_link','top','mass','density']})
  for q in ['independent_text','original','change_volume']:z['old_'+q]=rankings.get(k,{}).get(q,'')
  for h,method,base in [('short','win126','old_D'),('medium','multi','old_B')]:
   v=previous.get((k,h),{})
   z[h+'_old']=v.get(base,'');z[h+'_bestprice']=v.get(method,'');z[h+'_rolling']=v.get('earlier_choice_D80','')
  allrows.append(z)
 assert len(grid)==1764 and len(allrows)==119 and max(logs)<1e-10
 write(out/'grid.csv',grid);write(out/'events.csv',sorted(allrows,key=lambda v:(v['filed'],v['case'])))
 print('Verified archive outcomes',len(logs),'max absolute difference',max(logs))
if __name__=='__main__':extract(*map(Path,sys.argv[1:]))
