"""Keep the second reading frozen; separately record the result of an open evidence check."""
from disclosures import read,save,R
from collections import Counter
import hashlib,sys,json,re
from pathlib import Path

# The input contains annotations and passages. Supply it locally.
from pathlib import Path as _InputPath
import json as _input_json
import os as _env
adj = _input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'reconcile_adj.json').read_text(encoding='utf-8'))
def summary(first,second):
 n=len(first);m=Counter(zip(first,second));a=Counter(first);b=Counter(second)
 obs=sum(x==y for x,y in zip(first,second))/n; chance=sum(a[c]*b[c] for c in a)/n**2
 tp=m['yes','yes'];tn=m['no','no'];fp=m['yes','no'];fn=m['no','yes']
 return dict(pairs=n,agree=round(obs*n),agreement=obs,kappa=(obs-chance)/(1-chance),both_definite=tp+tn+fp+fn,
             binary_agreement=(tp+tn)/(tp+tn+fp+fn),matrix_first_by_second={x:{y:m[x,y] for y in ['yes','no','review']} for x in ['yes','no','review']})
def run(out,project=None):
 r=R/'review'; p=r/'second_AI.csv'
 assert hashlib.sha256(p.read_bytes()).hexdigest() in (r/'commitment.txt').read_text()
 a=read(p);base={x['case']:x for x in read(R/'inputs/panel.csv')}
 docs={r['document']:r for r in read(R/'inputs/sources.csv')}
 if project:
  idx={r['case']:r for r in read(project/'batch/results/programme_cases.csv')}
  for row in a:
   t,j,k=row['case'].split('-')
   for f,m in [('earlier',j),('later',k)]:
    content=(project/docs[t+'-'+m]['file']).read_text(encoding='utf-8-sig')
    assert row[f+'_quote'] in content.splitlines()[int(row[f+'_line'])-1]
   if row['id'] in adj:assert adj[row['id']][1] in content
   if row['id']=='R23':
    c=read(project/idx[row['case']]['review_folder']/'candidates.csv')
    assert len(c)==4 and not any(re.search('food safety|coli',str(q),re.I) for q in c)
  print('24 pairs with 48 quoted lines, 9 additional anchor checks, historical R23 shortlist verified.')
 order=sorted(base,key=lambda k:hashlib.sha256(('IEDA4000H|20261212|'+k).encode()).hexdigest())[:24]
 assert [q['case'] for q in a]==order
 data=[]
 for x in a:
  c=x['case'];v=base[c]['label'];b=x['second_AI']
  assert (v!=b)==(x['id'] in adj)
  d,quote,reason=adj.get(x['id'],(b,'','No initial disagreement.'))
  data.append(dict(id=x['id'],case=c,first=v,second=b,match=int(v==b),open_recheck=d,extra_later_quote=quote,reason=reason))
 save(out/'reconciliation.csv',data)
 z=summary([x['first'] for x in data],[x['second'] for x in data]);z['interpretation']='Second AI, prior project exposure, targeted search, no human gold standard. Reconciliation is post-comparison, excluded from agreement and all model fits.'
 (out/'agreement.json').write_text(json.dumps(z,indent=2)+'\n')
 print(z)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
