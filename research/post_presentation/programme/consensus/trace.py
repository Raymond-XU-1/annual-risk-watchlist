"""Lead source pass. No result, price, or reader files are used here."""
from collect import *
import re,math,sys,difflib
def split(z):
 return [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z“(\d])|\n+',z) if s.strip()]
def canon(s):
 return re.sub('[^a-z0-9]','',s.lower())
R=read(D/'manifest.csv')[55:]+read(D/'supplement.csv')
def doc(x):
 old,now=[(D/'private/texts'/x[side]).read_text() for side in 'ab']
 assert sha(old.encode())==x['a_sha'] and sha(now.encode())==x['b_sha']
 return split(old),split(now)
def load():
 return {i:doc(v) for i,v in enumerate(R)}
if __name__=='__main__':
 pairs=load()
 rx=r"(?i)\b(incurred|has reduced|have reduced|had to|has led to|experienced|occurred|declined|increased|have resulted|has resulted|resulted in|have been adversely|were adversely|terminated|suffered|negatively impacted|caused|was required|completed|imposed|recognized|recorded|paid|suspended|settled|issued|disrupted|filed|damaged|began|was subject|has been|have been|was impacted|decreased|experienced|closed|sustained|were impacted|was affected|exceeded|ceased|were required|announced|required us|took effect|effective in|implemented|recently|harm(ed)?|[0-9]+ million|billion|entered into)\b|\$\d|adverse(?:ly)? (?:impact|affected)"
 for tok in sys.argv[1:]:
  args=tok.split(':');mx=int(args[1]) if len(args)>1 and args[1].isdigit() else 4
  for i in (range(*map(int,args[0].split('-'))) if '-' in args[0] else [int(args[0])]):
   a,b=pairs[i];old={canon(s) for s in a};print(i,R[i]['case'],len(a),len(b),sum(canon(s) not in old for s in b))
   if len(args)>1 and args[1].isalpha():
    for side in args[1]:
     for j,s in enumerate(a if side=='a' else b):
      if side=='c' and canon(s) in old:continue
      m=re.search(':'.join(args[2:]),s,re.I) if not args[2].startswith('#') else int(str(j) in args[2][1:].split(','))
      if m:
       k=0 if type(m)==int else max(0,m.start()-90);print(side,j,s[k:k+ (570 if type(m)==int else 212)])
    continue
   top=[]
   for j,s in enumerate(b):
    if canon(s) in old or len(s)<36:continue
    n=re.search(rx,s)
    t=re.search(r'(?i)\b(we|our|us|company|its|affected|impact|202[2-6]|charge|finalized)\b',s)
    z=re.search(r'(?i)\b(could|may|will|would|if|might|potential|can)\b',s)
    y=re.search(r"(?i)\b(has|have|was|had|were|did|led to|caused|resulted|took|impacted|began|paid|implemented|imposed|increased|incurred|we [a-z]+ed)\b",s)
    rank=5*bool(n)+3*bool(y)+2*bool(t)-4*bool(z)+2*bool(re.search('20[2][2-6]',s))+len(re.findall(rx,s))/3
    if rank>0:
     k=max(0,n.start()-85) if n else 0;top.append((rank,j,s[k:k+188]))
   for score,j,s in sorted(top,key=lambda r:-r[0])[:mx]:print(j,s)

