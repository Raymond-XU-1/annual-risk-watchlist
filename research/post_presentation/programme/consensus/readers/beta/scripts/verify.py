from pathlib import Path
import csv,json,re,hashlib,pickle,collections
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for src,name,pkl,n in [('source','votes','segments',67),('additional','additional','extra',14)]:
 d=Path('..')/src
 m=list(csv.DictReader((d/'manifest.csv').open()))
 db=pickle.load(open(pkl+'.pickle','rb'))
 p=Path(name+'.csv')
 assert sha(p)==Path(name+'.csv.sha256').read_text().strip().split()[0]
 v=list(csv.DictReader(p.open()))
 assert len(m)==len(db)==len(v)==n==len(set(x['case'] for x in v))
 assert list(v[0])=='case decision earlier_anchor later_anchor reason stage driver amount'.split()
 details=[]
 for orig,r,((a,b),diff) in zip(m,v,db):
  assert r['case']==orig['case']
  detail={'case':r['case'],'changed_passages_indexed':len(diff)}
  for k,segments,anchor in [('a',a,r['earlier_anchor']),('b',b,r['later_anchor'])]:
   raw=d/orig[k]
   assert sha(raw)==orig[k+'_sha']
   full=raw.read_text()
   assert ''.join(''.join(segments).split())==''.join(full.split())
   assert anchor in full and len(re.findall(r'\b\w+\b',anchor))>=4 and len(anchor.split())>=4
   detail[k+'_bytes']=raw.stat().st_size
   detail[k+'_segments']=len(segments)
   detail[k+'_char_offset']=full.index(anchor)
   detail[k+'_word_count']=len(anchor.split())
   detail[k+'_matches']=full.count(anchor)
  assert r['decision'] in ['yes','no','review']
  assert (r['stage'] in ['1','2','3']) if r['decision']=='yes' else (r['stage']=='0' and r['amount']=='0')
  assert r['amount'] in ['0','1']
  assert len(r['reason'])>30
  assert r['driver'] in 'policy legal operations commercial macro technology'.split()
  details.append(detail)
 with open(name+'_checks.csv','w',newline='') as f:
  cw=csv.DictWriter(f,fieldnames=list(details[0]));cw.writeheader();cw.writerows(details)
 print(name,len(details),sha(p),collections.Counter(r['decision'] for r in v),min(min(x['a_word_count'],x['b_word_count']) for x in details),sum(x['a_bytes']+x['b_bytes'] for x in details))
