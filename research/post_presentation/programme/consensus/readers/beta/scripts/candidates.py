import sys,re,pickle
from readrisk import M,F
db=pickle.load(open('segments.pickle','rb'))
act=re.compile(r'\b(?:has|have|had|was|were|been|did|paid|incur|requires?|must|subject|recently|resulted|lost|led|incurred|experienced|saw|increased|decreased|caused|received|affected|continues|began|record|completed|implemented|reduced|unable|pending|issued|announced|failed|impaired|terminated|imposed|filed|forced|prevented|rejected|raised|reported|denied|litigation|2\d\d\d|\w{3,}ed)\b|[$%]',re.I)
strong=re.compile(r'\b(?:has|have|had|was|were|been|did|paid|incur|requires?|must|subject|recently|resulted|lost|led|incurred|experienced|saw|caused|received|affected|continues|began|record|completed|implemented|pending|issued|announced|failed|impaired|terminated|imposed|filed|forced|prevented|rejected|raised|reported|denied|20\d\d)\b|[$%]',re.I)
def show(i,size=128):
 (a,b),d=db[i-1];print('===',i,M[i-1]['case'])
 for j,(k,ns,q) in d.items():
  s=b[j];ts=list(re.finditer(r'[\w$%]+',s))
  if len(ts)<6 or ('10-K' in s and len(s)<88):continue
  nw=' '.join(ts[n][0] for n in ns)
  if q<3 and (F.search(s) or not act.search(s)) and not strong.search(nw):continue
  if not strong.search(s) and q<4 and F.search(s):continue
  if F.search(s) and not strong.search(nw) and not re.search(r'\b(?:led|caused|causing|adversely|have|incurred|occurred|experienced|has|had|were|are|been|resulted|was)\b',s,re.I):continue
  if re.match(r'(?:See |Refer to )',s,re.I):continue
  if len(s)>size:
   def score(n):return 7*int(bool(re.fullmatch(r'(?:incurred|experienced|affected|caused|resulted|paid|lost|implemented|imposed|filed|recorded|entered|increased|decreased|have|has|had|were|was|issued)',ts[n][0],re.I)))+4*int(bool(strong.fullmatch(ts[n][0])))+int(bool(act.fullmatch(ts[n][0])))
   m=max(ns,key=score) if ns else len(ts)//2
   off=max(0,min(len(s)-size,ts[m].start()-size//3))
   s=('…' if off else '')+s[off:off+size]
  print(j,s)
for x in sys.argv[1:]:
 for i in range(int(x.split('-')[0]),int(x.split('-')[-1])+1):show(i)
