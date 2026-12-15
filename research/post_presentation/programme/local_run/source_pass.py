"""Local AI-assisted reading support. Input boundary is the annual source packet."""
import csv,hashlib,sys,re,collections,json,subprocess,tempfile,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
PACK=HERE.parents[1]/'fy2026_validation/blind_review'
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def write(f,rows):
    with f.open('x',encoding='utf-8',newline='') as h:
        w=csv.DictWriter(h,rows[0].keys());w.writeheader();w.writerows(rows)
def sha(b):return hashlib.sha256(b).hexdigest()
def parse(t):
    manifest=next(z for z in read(PACK/'manifest.csv') if z['ticker']==t)
    docs=[]
    for s in ['earlier','later']:
        f=PACK/'texts'/(t+'_'+s+'.txt')
        assert sha(f.read_bytes())==manifest[s+'_hash']
        raw=f.read_text(encoding='utf-8-sig')
        parts={};n=0
        for j,ln in enumerate(raw.splitlines(),1):
            for q in re.split(r'(?<=[.?!])\s+(?=[A-Z0-9“(])',ln):
                q=q.strip()
                if not q:continue
                if parts and parts[n][0].endswith(('U.S.','E.U.','U.K.','e.g.','i.e.','No.','Inc.','Ltd.','Co.','U.S.A.')) and parts[n][1]==j:
                    parts[n]=(parts[n][0]+' '+q,j)
                else:
                    n+=1;parts[n]=(q,j)
        assert all(a in raw for a,b in parts.values())
        assert ''.join(raw.split())==''.join(''.join(x[0].split()) for x in parts.values())
        docs.append((raw,parts))
    return manifest,docs
def words(s):return re.findall(r'[a-z0-9]+',s.lower())
def norm(s):return ' '.join(words(s))
effect=r'(?:\b(?:ha[sv]e?|had|were|was|did|experienced|incurred|recognized|imposed|implemented|suspended|recorded|resulted|took effect|entered into|became|effective|led to|adversely affected|caused|experienced|increased|declined|decreased|reduced|terminated|limited our|fined|issued|paid|charged|contributed|prompted|agreed|received|banned|assessed|alleged|negatively impacted|harm(?:ed)|rejected|disrupted|suffered|no longer|are subject to)\b|\$|\d+%|202[56])'
weight=r'(?:charge|inventory|wrote|expense|revenue|cost|gross|profit|payment|margin|advers|suppl|impact|loss|capacity|harm|demand|delay|order|provision|disrupt|fine|require|restrict|operat|affect|litigation|limit|paid|penalt|tax|sanction|control|uncertain|prohibit|result|sales|liab|licen[cs]|price|spend|invest|cash|lawsuit|breach|obligat|unable|borrowing|tariff)'
def changed(docs):
    prior={norm(v) for v,_ in docs[0][1].values()}
    return [i for i,(s,_) in docs[1][1].items() if norm(s) not in prior]
def candidates(t,k=18):
    m,z=parse(t)
    new=changed(z)
    print(t,[len(q[1]) for q in z],len(new))
    old=collections.Counter(u for s,_ in z[0][1].values() for u in zip(words(s),words(s)[1:]))
    rank=[]
    for j in new:
        line=z[1][1][j][0]
        if len(line)<33:continue
        w=words(line)
        hits=re.findall(effect,line,re.I)
        if not hits:continue
        penalties=bool(re.search(r'\b(?:could|would|may|might|will|if)\b',line,re.I))
        extra=[q for q in zip(w,w[1:]) if not old[q]]
        definite=re.search(r'(?:\b(?:have|has|had|was|were|we|in|and|is|including|which)\s+(?:(?:already|also|recently|negatively|materially|significantly|adversely|previously|directly|been|not)\s+){0,4}(?:incurred|[a-z]+ed|an? (?:negative|adverse)|subject to|higher|taken|led|had|seen|in effect|began)|\b(?:impacted|resulted|increased|declined|decreased|terminated|fined|settled|took effect|became|no longer|paid|imposed)\b)',line,re.I)
        score=(bool(definite)*4+min(4,len(re.findall(weight,line,re.I))*.75)+min(2,len(hits)*.6)+bool(re.search(r'\$|million|billion|202[56]',line))*1.6-penalties*1.7+min(1,len(extra)/9))
        rank.append((score,j,line))
    for _,j,line in sorted(rank,reverse=True)[:k]:
        print(j,line[:230])
def find(t,s,pat,limit=200):
    m,z=parse(t)
    for side in s:
        for i,(q,j) in z[int(side)][1].items():
            match=re.search(pat,q,re.I)
            if match:
                a=max(0,min(len(q)-limit,match.start()-limit//2))
                print(side+'-'+str(i),q[a:a+limit])
def get(t,spec):
    _,z=parse(t)
    for side,q in zip(z,spec.split('/')):
        for i in q.split():
            p=list(map(int,i.split('-')))
            for j in range(p[0],p[-1]+1):print(j,side[1][j][0])
if __name__=='__main__':
    if not __debug__:raise ValueError('Enable assertions')
    for t in sys.argv[1:]:candidates(t)

