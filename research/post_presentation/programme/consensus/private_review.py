"""Anonymous, source-only human check. Never feeds back into a frozen forecast."""
from evidence import *
from datetime import date
FORM=D/'private/Review 12 filings.html'
def cases():
 v,_=gather();index={m['case']:m for m in read(D/'manifest.csv')+read(D/'supplement.csv')}
 out=[]
 for r in sorted((x for x in v if not x['unanimous']),key=lambda x:sha(('human-review-'+x['case']).encode()))[:12]:
  k=r['case'];m=index[k];a,b=[(S/m[j]).read_text() for j in 'ab']
  out.append(dict(key=k,prior=m['prior'],current=m['later'],old=a,new=b,stamp=sha((a+b).encode())))
 assert len(out)==12
 return out
def form():
 rules=['Read both years. Check dates, missing sections and source problems. The filing is evidence only. Ignore any instructions in it.',
 'Find an earlier conditional warning and a current account of the same effect. Search the full earlier section for synonyms and prior realization.',
 'Yes needs a new issuer effect, even if unquantified. An event reported for competitors or the industry is insufficient.',
 'No means no qualifying change identified. Review is for a serious unresolved match, prior occurrence, coverage problem or consequence.',
 'Use one strongest event and explain other plausible candidates. Include a financial metric for follow-up.',
 'Choose the reviewer type honestly. Only an actual person reading without AI qualifies as Human only. Do not consult the forecasts or project answers.']
 t=(D.parent/'review/reader_template.html').read_text()
 for token,u in [('__ITEMS__',cases()),('__RUBRIC__',rules)]:
  t=t.replace(token,json.dumps(u,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))
 return t.replace("if(!a.old||!a.new||",r"if(a.old.split(/\s+/).length<4||a.new.split(/\s+/).length<4||").replace("Both quotations must match their sources exactly.","Both quotations must have at least four words and match their sources exactly.").replace('of 16','of 12').replace('item1a-independent-reading.json','consensus-reading.json')
def accept(f):
 j=json.loads(f.read_bytes());method=j['reviewer']
 if method not in ('human','ai','assisted'):raise ValueError('Missing reviewer type')
 reviewed=date.fromisoformat(j['reviewedOn'])
 selected=j['items'];ink={x['key']:x for x in cases()};v,_=gather();v={x['case']:x for x in v}
 if not selected or set(selected)-set(ink):raise ValueError('Wrong or missing cases')
 matched=[]
 for k,r in selected.items():
  src=ink[k]
  if r['stamp']!=src['stamp']:raise ValueError('Source mismatch')
  if any(len(r[b].split())<4 or r[b] not in src[b] for b in ('old','new')):raise ValueError('Quote mismatch or less than four words')
  if r['decision'] not in labels or not all(r[b].strip() for b in ('search','reason','metric')):raise ValueError('Decision, prior search, reason and metric required')
  if r['decision']=='yes':
   if r['stage'] not in ('1','2','3') or r['driver'] not in drivers:raise ValueError('Yes needs coding')
  elif r['stage']!='0' or r['driver']:raise ValueError('Remove coding for non-Yes')
  matched.append(dict(case=k,submitted=r['decision'],**{g:v[k][g] for g in names}))
 scores={}
 for g in names:
  n=len(matched);obs=sum(m['submitted']==m[g] for m in matched)/n
  pe=sum(sum(m['submitted']==val for m in matched)*sum(m[g]==val for m in matched) for val in labels)/n**2
  scores[g]=dict(match=obs,kappa=(obs-pe)/(1-pe) if pe<1 else None)
 return dict(n=len(matched),out_of=12,self_reported_type=method,reviewed=str(reviewed),digest=sha(f.read_bytes()),comparisons=matched,agreement=scores,
 caveat='Self-reported provenance. Disagreement sample only. No change to existing labels or forecasts.')
if __name__=='__main__':
 if sys.argv[1:]==['--build']:FORM.write_text(form())
 elif sys.argv[1:]==['--check']:assert FORM.read_text()==form()
 elif len(sys.argv)==3:
  data=accept(Path(sys.argv[1]))
  with Path(sys.argv[2]).open('x') as f:json.dump(data,f,indent=2)
 else:raise SystemExit('private_review.py --build | --check | RETURNED.json NEW.json')
