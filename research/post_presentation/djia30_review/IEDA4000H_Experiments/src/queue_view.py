"""Create a single offline, searchable queue from score and forecast exports."""
from disclosures import read,save,R
from pathlib import Path
import sys,json
def generate(results,output):
 ss={x['document']:x for x in read(R/'inputs/sources.csv')}
 text={x['case']:x for x in read(R/'inputs/text.csv')}
 flags={x['case']:x for x in read(results/'reconciliation.csv')}
 preds={(x['case'],x['window']):x for x in read(results/'routing_cases.csv')}
 def link(x):
  u=x['url']
  return u+(x['accession']+'-index.html' if u.endswith('/') else '')
 cards=[]
 for s in read(results/'ranks.csv'):
  if s['sample']!='all_prior':continue
  k=s['case'];sym,a,b=k.split('-');d=text[k]
  h=ss[sym+'-'+a];j=ss[sym+'-'+b]
  fs=[]
  for w in ['short','medium']:
   p=preds.get((k,w))
   fs.append([round(float(p[n])*100,8) for n in ('price','text','all_agent','gated','actual')] if p else None)
  cards.append(dict(id=k,t=sym,f=s['filed'],p=float(s['price'])*100,old=float(s['original']),score=float(s['independent_text']),
      lab=s['label'],prior=link(h),latest=link(j),start=h['filed'],reads=int(s['n_ref']),
      counts=[int(d[key]) for key in ['changed','assertions','consequence','money']],fs=fs,
      check=[flags[k][v] for v in ('second','open_recheck','reason')] if k in flags else None))
 assert len(cards)==111
 markup=(R/'src/queue_template.html').read_text()
 output.write_text(markup.replace('/*DATA*/',json.dumps(cards,ensure_ascii=False).replace('</','<\\/')),encoding='utf-8')
if __name__=='__main__':generate(Path(sys.argv[1]),Path(sys.argv[2]))
