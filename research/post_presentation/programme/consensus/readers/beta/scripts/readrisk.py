from pathlib import Path
from collections import defaultdict,Counter
from hashlib import sha256
import re,csv,sys,pickle,json
D=Path('../source')
M=list(csv.DictReader((D/'manifest.csv').open()))
A=re.compile(r'\b(?:has|have|had|was|were|is|are|been|did|do|does|am|paid|found|face|faces|incur|requires?|must|subject|depend|rely|impacts?|affects?|imposes?|currently|continue|recently|resulted|lost|led|incurred|experienced|saw|increased|decreased|adversely|caused|received|affected|negatively|underway|remain|remains|continues|began|record|completed|expect|implemented|reduced|unable|pending|issued|announced|failed|impaired|limited|challeng\w+|terminated|imposed|filed|forced|prevented|rejected|raised|reported|denied|litigation|we|our|us|2\d\d\d|\w{3,}ed)\b|[$%]',re.I)
R=re.compile(r'\b(?:has|have|had|was|were|been|did|paid|found|incur|requires?|must|subject|imposes?|currently|recently|resulted|lost|led|incurred|experienced|saw|increased|decreased|caused|received|affected|underway|continues|began|record|completed|implemented|reduced|unable|pending|issued|announced|failed|impaired|terminated|imposed|filed|forced|prevented|rejected|raised|reported|denied|litigation|2\d\d\d|\w{3,}ed)\b|[$%]',re.I)
F=re.compile(r'\b(?:could|may|might|would|if|should|potentially|potential|possibly|can|will|ability|failure|expect|uncertainty|possible|risk|could|risks|uncertain|anticipated)\b',re.I)
def sentences(s):
 t=re.sub(r'\b(?:U\.S\.|Inc\.|e\.g\.|i\.e\.|Mr\.|Ltd\.|Co\.|vs\.|No\.|Corp\.|Jan\.|Feb\.|Mar\.|Apr\.|Jun\.|Jul\.|Aug\.|Sep\.|Oct\.|Nov\.|Dec\.|P\.S\.)',lambda m:m[0].replace('.','\uE000'),s)
 out=[]; start=0
 for m in re.finditer(r'\n+|(?<=[!?\.])\s+(?=[“"\(A-Z0-9•])',t):
  seg=s[start:m.start()].strip()
  if seg:out.append(seg)
  start=m.end()
 if s[start:].strip():out.append(s[start:].strip())
 assert ''.join(''.join(out).split())==''.join(s.split())
 return out
def tokens(s):
 return re.findall(r"[\w$%]+",s.lower().replace('’',"'"))
def grams(t,n):return list(zip(*(t[i:] for i in range(n))))
def grammap(t,n):
 p=defaultdict(set)
 for j,ts in enumerate(t):
  for g in grams(ts,n):p[g].add(j)
 return p
def gather(i):
 row=M[i-1]; docs=[]
 for k in ('a','b'):
  b=(D/row[k]).read_bytes(); assert sha256(b).hexdigest()==row[k+'_sha']
  docs.append(sentences(b.decode()))
 a,b=docs; u,v=([tokens(x) for x in y] for y in docs)
 g1,g2,g4=[grammap(u,n) for n in (1,2,4)]
 diff={}
 for ix,(s,ts) in enumerate(zip(b,v)):
  if not ts:continue
  c=Counter()
  for g in grams(ts,2):
   for j in g2.get(g,()):c[j]+=1
  if not c: 
   for g in grams(ts,1):
    for j in g1.get(g,()):c[j]+=1
  best=max(c,key=lambda j:c[j]/(len(u[j])+len(ts))) if c else 0
  if u[best]==ts:continue
  from difflib import SequenceMatcher
  seq=SequenceMatcher(None,u[best],ts,autojunk=False)
  novel=[];lost=[]
  for tag,aa,ab,ba,bb in seq.get_opcodes():
   if tag!='equal':novel.extend(range(ba,bb));lost.extend(u[best][aa:ab])
  if not novel and not any(x in lost for x in ('may','might','could','would','not','never','no','if','will','potentially','can')):continue
  hits=[j for j,g in enumerate(grams(ts,4)) if g not in g4]
  if not hits and len(ts)>=4 and len(novel)>1:continue
  novelty=' '.join(ts[j] for j in novel)
  score=0
  if R.search(novelty):score+=2
  if re.search(r"\b(?:has|have|had|was|were|been|lost|incurred|experienced|recorded|incur|resulted|adversely|negatively|we|our|us|entered|required|subject|must|affected|2\d\d\d)\b|[$%]",novelty):score+=1
  if not F.search(s) and A.search(s):score+=1
  if R.search(s) and re.search(r'\b(?:we|our|us|company|registrants?)\b',s,re.I):score+=1
  if re.search(r"\b(?:has|have|had|was|were|been|lost|incurred|experienced|recorded|resulted|affected|paid|faced|caused|entered|initiated|led|must)\b|[$%]",novelty):score+=1
  if any(x in lost for x in ('not','never','no')):score+=1
  if len(ts)<7:score-=2
  if 'may' in novelty and not R.search(novelty):score-=1
  diff[ix]=(best,novel,score)
 return docs,diff
def show(i,j,size=175,score=False,both=False):
 (a,b),d=db[i-1]
 if j not in d: print(j,b[j]);return
 k,nov,q=d[j]
 s=b[j]; toks=list(re.finditer(r'[\w$%]+',s))
 if size and len(s)>size:
  x=max(nov,key=lambda x:2*int(bool(R.fullmatch(toks[x][0])))+int(bool(re.fullmatch(r"has|have|had|incurred|decreased|increased|affected|experienced|resulted|recorded|paid|were|was|led|caused|entered|initiated|lost|must",toks[x][0],re.I)))) if nov else len(toks)//2
  mid=toks[x].start()
  lo=max(0,min(mid-size//3,len(s)-size))
  s=('…' if lo else '')+s[lo:lo+size]+('…' if lo+size<len(s) else '')
 print(str(j)+('/'+str(q) if score else ''),s)
 if both:print('a'+str(k),a[k])
def main(args):
 global db
 if args[0]=='build':
  db=[gather(i+1) for i in range(len(M))]
  pickle.dump(db,open('segments.pickle','wb'))
  return
 db=pickle.load(open('segments.pickle','rb'))
 if args[0]=='list':
  for i,((a,b),d) in enumerate(db,1):
   print(i,M[i-1]['case'].split('@')[0],len(a),len(b),len(d),*(str(sum(q>=k for _,__,q in d.values())) for k in [1,3,4,5]))
  return
 if args[0]=='scan':
  for i in map(int,args[3:]):
   (a,b),d=db[i-1]
   print('===',i,M[i-1]['case'])
   for j,(_,__,q) in d.items():
    if q>=int(args[1]):show(i,j,int(args[2]),True)
  return
 for p in args:
  idx,*a0=p.split(':');i=int(idx)
  (a,b),d=db[i-1]
  print('===',i,M[i-1]['case'])
  for x in a0:
   if x[0] in 'ABX':
    for m,doc in zip('ab',[a,b]):
     if m!=x[0].lower() and x[0]!='X':continue
     for j,s in enumerate(doc):
      if re.search(x[1:],s,re.I):print(m+str(j),s)
   else:
    for j in x.split(','):
     md=j[0] if j[0] in 'ab' else None
     ns=[int(n) for n in (j[1:] if md else j).split('-')]
     for v in range(ns[0],ns[-1]+1):
      if md:print(md+str(v),a[v] if md=='a' else b[v])
      else:show(i,v,0,False,True)
if __name__=='__main__':main(sys.argv[1:])
