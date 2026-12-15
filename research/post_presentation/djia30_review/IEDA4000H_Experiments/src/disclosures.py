"""Read only filing text, no historical review outcomes, for linguistic features and review leads."""
import csv,hashlib,math,re,sys
from pathlib import Path
from collections import Counter,defaultdict
from functools import lru_cache
from statistics import fmean
R=Path(__file__).resolve().parents[1]
def read(p):
 with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def save(p,rows):
 with Path(p).open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def tokens(s):return re.findall("[a-z0-9]+",s.lower())
stop=set('the for at were was have been will our with and other any into are may can could from there such that these was did has who such more could including this also either their might should would about than'.split())
def bag(s):return {k for k in tokens(s) if k not in stop and len(k)>2}
def norm(s):return ' '.join(re.sub(r'\b(19|20)\d\d\b','year',s.lower()).split())
def split(raw):
 out=[];seen=set()
 for j,line in enumerate(raw.splitlines(),1):
  for s in re.split(r'(?<!\bU\.S\.)(?<!\bInc\.)(?<!\bNo\.)(?<=[.?!])\s+(?=[A-Z•])',line):
   t=norm(s)
   if len(tokens(s))<7 or t in seen:continue
   seen.add(t);out.append((j,s.strip(),bag(t),t))
 return out
past=re.compile(r'\b(?:affected|caused|resulted|triggered|led to|declined|increased|decreased|has had|have had|did|was|were|experienced|faced|suffered|impacted|implemented|incurred|discontinued|recalled|ceased|reduced|paid|agreed|imposed|recognized|recorded|suspended|slowed|halted|completed|restricted|lost|disrupted|closed|required|adversely impacted|terminated|settled|prevented|negatively affected|delayed|impaired|retired|realized|took|reached|found|entered into|had to|filed|brought|resolved|restructured|sustained|stopped|exited|limited|announced|experienced|began|imposed|generated|adopted|determined|shut down|removed|revised|declared|accelerated|resulting in|reduction in|has been|have been|has affected|have seen|has seen|we are experiencing|we are subject to)\b',re.I)
effect=re.compile(r'\b(?:earnings|income|costs?|loss(?:es)?|sales|profits?|revenue[s]?|demand|operation[s]?|produc\w+|margin\w*|orders?|cash|performance|charg\w+|expens\w+|prices?|payment\w*|fine[s]?|expend\w+|customers?|employ\w+|invest\w+|results?|prices?|disrupt\w*|suppl\w+|activit\w+|capacity|impair\w+|damages|penalties|debt|liabilit\w+|deliver\w+|costly|fees?|default\w*|restrict\w+|compensation|tariffs?|borrow\w+|dividend\w+|capit\w+|settle\w+|decline\w*|delay\w*|access|remediat\w+|advers\w+|write.off|impacts?|exposure|tax\w*|staff|personnel|workforce|spending|manufactur\w*|reduce\w*|inventor\w*|facilit\w+)\b',re.I)
cond=re.compile(r'\b(?:if|might|possibly|may|could|potential\w*|would|can|whether|will|expect\w*|forecast\w*|anticipat\w*|unlikely|likely|future|believe)\b',re.I)
firm=re.compile(r'\b(?:we|our|us|company|corporation|registrant|group)\b',re.I)
amount=re.compile(r'(?:[\$€£]\s*\d|\d+(?:\.\d+)?\s*(?:%|million|billion|basis points))',re.I)
hard=re.compile(r'\b(?:paid|incurred|impaired|elected to|resulted in|entered into|suspended|closed|settled|terminated|suffered|were forced|discontinued|recognized|recorded|withdrew|halted|experienced|have seen|has had|have had|have made|took|lost|decreased|declined|increased|reduced|imposed|implemented|prevented|ceased|delayed|recalled|grounded|restricting|disrupted|resulting in)\b',re.I)
def compare(old,new):
 a=split(old); b=split(new)
 vocab=defaultdict(list)
 for k,(_,_,words,_) in enumerate(a):
  for w in sorted(words):vocab[w].append(k)
 oldtexts={x[-1] for x in a}; leads=[];nov=0;raw=0
 for i,(j,s,w,t) in enumerate(b):
  if t in oldtexts:continue
  hits=Counter(m for term in sorted(w) for m in vocab.get(term,()))
  score,k=max(((2*v/(len(w)+len(a[k][2])),k) for k,v in hits.items()),default=(0.,0))
  aj,prior,_,_=a[k]; change=1-score; nov+=change
  if score>.955:continue
  raw+=1
  v=bool(past.search(s)); h=bool(hard.search(s)); c=bool(cond.search(s)); f=bool(firm.search(s)); e=bool(effect.search(s)); d=bool(amount.search(s))
  was=bool(past.search(prior)); transition=(score>.14 and bool(cond.search(prior)) and not bool(hard.search(prior)))
  q=(.5+change)*(.22+v+.9*h+.32*d)*(.45+.55*f)*(.5+.5*e)*(.35 if c else 1)*(1+.5*transition)*(.7 if was and score>.65 else 1.)
  leads.append((q,j,s,aj,prior,score,v,h,c,f,e,d,transition))
 leads.sort(reverse=True); n=max(len(b),1)
 feats=dict(sentences=n,changed=raw,ratio=raw/n,new_words=nov/n,assertions=sum(v and not c and (f or e) for *_,v,h,c,f,e,d,tr in leads),consequence=sum(h and not c and f and e for *_,v,h,c,f,e,d,tr in leads),money=sum(d and not c and (v or e) for *_,v,h,c,f,e,d,tr in leads),conditional_link=sum(tr and v and not c for *_,v,h,c,f,e,d,tr in leads),high=max([x[0] for x in leads]+[0.]),top=sum(x[0] for x in leads[:4]),mass=sum(x[0] for x in leads),density=sum(x[0] for x in leads)/n)
 return feats,leads
def collect(project,output,private):
 docs=read(R/'inputs/sources.csv'); src={}
 for r in docs:
  p=project/r['file']
  if hashlib.sha256(p.read_bytes()).hexdigest()!=r['text_sha256']:raise ValueError(r['document'])
  src[r['document']]=p.read_text(encoding='utf-8-sig')
 chosen={r['case']:r['id'] for r in read(R/'review/selection.csv')}
 result=[]
 for f in docs:
  end=f['document'];tick,year=end.split('-'); prev=tick+'-'+str(int(year)-1)
  if prev not in src:continue
  key=prev+'-'+year
  if key=='JNJ-2022-2023':continue
  features,leads=compare(src[prev],src[end])
  result.append(dict(case=key,**features))
  if private and key in chosen:
   private.mkdir(exist_ok=True,parents=True)
   save(private/(chosen[key]+'.csv'),[dict(line=j,quote=s,earlier_line=i,earlier=p,score=q,similarity=sim) for q,j,s,i,p,sim,*rest in leads])
 save(output,result)
 print('Text comparisons',len(result),'in scheduled AI review',len(chosen))
if __name__=='__main__':collect(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)
