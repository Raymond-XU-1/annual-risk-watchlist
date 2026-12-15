"""Read paired source files, rank new clauses, and verify saved third-reader evidence."""
from pathlib import Path
import re,sys,csv,hashlib,collections,functools,json,math
root=Path(__file__).resolve().parents[1]
project=Path(sys.argv[1]).resolve() if __name__=='__main__' else root.parents[1]
def table(path):
    with path.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def dump(path,rows,fields=None):
    with path.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)
def digest(b):return hashlib.sha256(b).hexdigest()
def setup(p):
    global project,cases,docs
    project=p
    db=p/'post_presentation/djia30_review/IEDA4000H_Experiments'
    cases={x['id']:x for x in table(db/'review/selection.csv')}
    docs={x['document']:x for x in table(db/'inputs/sources.csv')}
    assert len(cases)==24
def sources(case):
    k,a,b=cases[case]['case'].split('-')
    pair=[]
    for year,side in zip((a,b),('earlier','later')):
        d=docs[k+'-'+year]
        assert d['filed']==cases[case][side+'_filed']
        f=project/d['file']
        raw=f.read_bytes()
        assert digest(raw)==d['text_sha256']
        pair.append((f,raw.decode('utf-8-sig')))
    return pair
def sentences(s):
    out=[]
    for l,line in enumerate(s.splitlines(),1):
        line=line.strip()
        for a in re.split(r'(?<!\bInc\.)(?<!\bU\.S\.)(?<!\be\.g\.)(?<!\bU\.K\.)(?<!\bNo\.)(?<=[.?!])\s+(?=[A-Z0-9“•$])',line):
            if a.strip():out.append((l,a.strip()))
    return out
def bow(x):
    return set(re.findall('[a-z0-9]{3,}',x.lower()))-set('are and can the any that our for which this could from their will have may such its other these those with has'.split())
def similar(x,l):
    a=bow(x)
    return max(((2*len(a&b)/(len(a)+len(b)+1e-8),idx) for idx,b in enumerate(l)),default=(0,-1))
def newpairs(a,b):
    previous={s.casefold() for _,s in a}
    prior=[bow(s) for _,s in a]
    past=r'\b(impacted|continued to|had|have|has|taken|experienced|incurred|recorded|resulted|increased|restricted|disruption|paid|imposed|resulting|reached|caused|implemented|affected|entered|were|was|decreased|led to|ended|declined|sold|completed|halted|suspended|suffered|began|stopped|recognized|in response|experienced|took|closed|lost|face|remains|are currently|exited|liquidat\w+|adversely|recently|shutdown|saw|occurred|failure|advers\w*|costs|price increases|ceas\w*|charg\w*)\b'
    firm=r'\b(we|us|our|company|business|consolidated|sales|margin|share|tax|revenue|income|production|cash|manufacturing|suppliers|operations|costs?)\b'
    conditional=r'\b(can|could|may|would|might|expects?|if|future|anticipated|likely|requirement)\b'
    strong=r'\b(has been|have been|resulted|led to|experienced|paid|agreed|closed|incurred|filed|increased|suspended|implemented|imposed|taken|reduced|impacted|newly|realized|have had|shut down|recorded|impaired|declined|negatively|adverse effect|discontinued|exited|recognized|year ended|initiated|challeng\w*|expanded|terminated|lawsuits|faced)\b'
    for j,(_,s) in enumerate(b):
        if s.casefold() in previous:continue
        m,i=similar(s,prior)
        p=lambda patt:bool(re.search(patt,s,re.I))
        num=p(r'\$\s*\d|\d+(\.\d+)?\s*(%|million|billion)')
        rate=3*p(past)+3*p(strong)+2*p(firm)+2*num+1*p(r'\b202[0-6]\b')-2*p(conditional)-2*m-1*(len(s)<65)
        yield j,i,m,rate
def scan(cid):
    (p,s),(q,t)=sources(cid);a=sentences(s);b=sentences(t)
    new=sorted(newpairs(a,b),key=lambda z:-z[3])
    return a,b,new
if __name__=='__main__':
    setup(project)
    if sys.argv[2]=='prepare':
        data={}
        for key in cases:data[key]=scan(key)
        Path(sys.argv[3]).write_text(json.dumps(data))
        print(len(data),sum(len(v[0])+len(v[1]) for v in data.values()),sum(len(v[2]) for v in data.values()))

