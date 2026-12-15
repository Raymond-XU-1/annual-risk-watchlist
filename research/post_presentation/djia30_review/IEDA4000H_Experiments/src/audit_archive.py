"""Re-derive all pair decisions from historical candidate rows. Flag weak evidence for attention."""
from pathlib import Path
from disclosures import read,save,R
from collections import Counter
import csv,sys,json,hashlib
def run(root,dest):
 reg=read(root/'batch/results/programme_cases.csv')
 docs={x['document']:x for x in read(R/'inputs/sources.csv')}
 flow={x['case']:x for x in read(R/'inputs/flow.csv')}
 content={}
 for k,x in docs.items():
  p=root/x['file']
  assert hashlib.sha256(p.read_bytes()).hexdigest()==x['text_sha256']
  content[k]=p.read_text(encoding='utf-8-sig')
 kept=[]; counts=Counter();total=0
 for x in reg:
  k=x['case'];t,a,b=k.split('-');first=content[t+'-'+a];last=content[t+'-'+b]
  f=root/x['review_folder']/'candidates.csv'
  assert hashlib.sha256(f.read_bytes()).hexdigest()==flow[k]['candidate_sha256']
  records=read(f);lab=Counter(i['decision'] for i in records);counts+=lab
  d='yes' if lab['yes'] else 'review' if lab['review'] else 'no'
  assert d==x['saved_decision']==flow[k]['label'] and set(lab)<={'yes','review','no'}
  matches=[];repeats=0;ambig=0;missing=0
  for ev in records:
   aa=ev['earlier_anchor'];bb=ev['later_anchor']
   assert aa.strip() and bb.strip() and aa in first and bb in last
   total+=2
   if first.count(aa)>1 or last.count(bb)>1:ambig+=1
   if ev['decision']=='yes' and bb in first:repeats+=1
   if not ev.get('reason_en','').strip():missing+=1
  kept.append(dict(case=k,historical=x['saved_decision'],reconstructed=d,n=len(records),candidate_yes=lab['yes'],candidate_no=lab['no'],
     candidate_review=lab['review'],matched_passages=2*len(records),multiple_source_occurrences=ambig,positive_anchor_already_present=repeats,missing_explanation=missing))
 assert len(kept)==120 and total==746
 save(dest/'candidate_checks.csv',kept)
 s=dict(cases=len(kept),checks_matched=total,candidates=sum(counts.values()),candidate_decisions=dict(counts),
    registry_counts=dict(Counter(r['historical'] for r in kept)),duplicate_location_rows=sum(x['multiple_source_occurrences'] for x in kept),
    positive_anchor_already_present=sum(x['positive_anchor_already_present'] for x in kept),missing_explanation=sum(x['missing_explanation'] for x in kept),
    scope='Literal source, hash and aggregation checks. Repeated strings are flags. Whether an event was new or correctly attributed needs interpretation.')
 (dest/'candidate_checks.json').write_text(json.dumps(s,indent=2)+'\n');print(s)
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
