from common import *
from collections import defaultdict
import sys,pickle
def sent(t):
 return [s.strip() for s in re.split(r'(?<!\bU\.S\.)(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bNo\.)(?<!\bInc\.)(?<!\bCo\.)(?<!\bLtd\.)(?<=\.) +(?=[“"•(A-Z0-9])|\n+',t) if s.strip()]
def words(x):return re.findall(r"\b[\w$%]+\b",x.lower())
def grams(w,n):return set(zip(*(w[i:] for i in range(n))))
def cr(p):return re.compile(r'\b(?:'+p+r')\b',re.I)
act=cr(r'has|have|having|had|did|was|were|now|currently|to date|as of|as a result|in the past|recently|since|began|begun|became|effective|continues? to|remains?|already|\w+ed|lost|paid|taken|made|grew|saw|brought|put|took|incurs?|arose|led|fell|grown|rose|no longer|incur|underway|due to|despite|following|are required|are subject|must|requires?|obligat\w+')
me=cr(r'our|we|us|the company|registrants?|subsidiar\w+|the group')
cond=cr(r'could|would|may|might|possible|potential\w*|if|in the event|any|will|expected to|expect to')
impact=cr(r'impact\w*|effect\w*|affect\w*|consequen\w+|result\w*|lost|loss\w*|damage\w*|disrupt\w*|declin\w+|delay\w*|material\w*|decreas\w*|defect\w*|increas\w*|degrad\w*|constrain\w*|limit\w*|reduc\w*|lower\w*|losses|litigation|pay\w*|paid|charges?|outag\w*|cost\w*|expens\w*|adverse\w*|obligat\w*|stop\w*|requir\w*|restrict\w*|dispute\w*|tariffs?|incidents?|penalt\w*|fees?|incur\w*|liabil\w*|cancel\w*|suspend\w*|challeng\w+|investigat\w*|lawsuit\w*|class action|complaint\w*|headwind\w*|impos\w+|shortag\w*|under|settle\w*|delayed|fine\w*|impair\w*|write-\w*|burden\w*|weak\w*|suffer\w+|higher|spending|slow\w*|experienced?|faced?|inflation\w*')
hit=cr(r'((?:has|have|had|was|were|is|are|also|which|we|that|already) (?:\w+ ){0,3})?(?:impacted|affected|incurred|caused|arisen|resulted|led|experienced|adopted|increased|decreased|declined|delayed|constrained|disrupted|reduced|required|restricted|agreed|rejected|notified|brought|imposed|limited|exposed|received|paid|filed|recorded|accrued|recognized|exceeded|initiated|implemented|challenged|lost|terminated|disclosed|alleged|restricted|suffered|triggered|announced|undergone|entered into|continue to experience|subject to|issued|in effect|came into force|applies to|took effect|became effective|disallowed|bound by|suspended|halted|dedicated|named|compounded|eliminated|repealed|removed|closed|prevented|unable to|barred|waived|forgone|in response|cancelled|canceled|impaired|prompted|intensified|heightened|responded|exacerbated|adjusted|forced|modified|cut|failed|operated|stranded|forced|obligated|are paying|sanctioned|reporting|sanctions)')
date=cr(r'202[34567]|million|billion|million[s]?|thousand')
def analyze(i):
 a,b=map(sent,read(i))
 old=defaultdict(set)
 for j,s in enumerate(a):
  for g in grams(words(s),4):old[g].add(j)
 short=set().union(*(grams(words(s),2) for s in a))
 out=[]
 for k,s in enumerate(b):
  w=words(s);gg=grams(w,4);nov=gg-old.keys()
  if not nov or len(w)<6:continue
  nv=len(nov)/len(gg)
  cnt=defaultdict(int)
  for g in gg:
   for j in old.get(g,[]):cnt[j]+=1
  j=max(cnt,key=cnt.get) if cnt else -1
  oldtext=a[j] if j>=0 else ''
  def fresh(p):return sum(1 for m in p.finditer(s) if m[0].lower() not in oldtext.lower())
  score=1.5*bool(me.search(s))+1.1*bool(impact.search(s))+1.3*bool(act.search(s))+1.0*bool(date.search(s))+1*bool(hit.search(s))+min(3,fresh(hit)*1.7)+min(1,fresh(impact))+min(1,fresh(act))+.6*fresh(date)-1.5*bool(cond.search(s))+1.3*nv
  if j>=0 and re.sub('[0-9]+','',s.lower())==re.sub('[0-9]+','',oldtext.lower()):score-=4
  out.append((round(score,2),k,j,round(nv,2)))
 return a,b,sorted(out,reverse=True)
if __name__=='__main__':
 cache=[analyze(i) for i in range(len(cases))]
 pickle.dump(cache, open('cache','wb'))
