"""Source-only intake. No decisions or market data are opened."""
import csv, json, re, hashlib
from pathlib import Path
from collections import Counter
p=Path(__file__).resolve().parents[3]
packet=p/'post_presentation/fy2026_validation/blind_review'
def read(f):
    with f.open(encoding='utf-8-sig',newline='') as h:return list(csv.DictReader(h))
def sha(s):return hashlib.sha256(s).hexdigest()
def pairs():
    for r in read(packet/'manifest.csv'):
        t=r['ticker'];paths=[packet/'texts'/(t+'_'+z+'.txt') for z in ['earlier','later']]
        assert [sha(f.read_bytes()) for f in paths]==[r['earlier_hash'],r['later_hash']]
        yield t,t+'@'+r['later_filed'],r['earlier_filed'],r['later_filed'],paths
    original={x['document']:x for x in read(p/'post_presentation/djia30_review/IEDA4000H_Experiments/inputs/sources.csv')}
    for t in ['HON','IBM','MCD','SHW','UNH']:
        a,b=[original[t+'-'+str(y)] for y in (2024,2025)]
        assert all(sha((p/z['file']).read_bytes())==z['text_sha256'] for z in (a,b))
        yield t,t+'-2024-2025',a['filed'],b['filed'],[p/a['file'],p/b['file']]
def normalized(x):return ' '.join(x.lower().split())
def sentences(text):
    return [line.strip() for line in re.split(r'(?<=[.!?])\s+(?=[A-Z“"(])|\n+',text) if line.strip()]
def scan(f):
    a,b=[sentences(w.read_text(encoding='utf-8-sig')) for w in f]
    seen={normalized(s) for s in a}
    return a,b,[(j,s) for j,s in enumerate(b) if normalized(s) not in seen]
if __name__=='__main__':
    import sys
    patterns=r"\b(?:incurred|settled|experienced|decreased|increased|reduced|imposed|implement(?:ed|ation)|resulted|wrote|led to|adversely|negative(?:ly)?|impacted|denied|terminated|ceased|suspended|caused|breached|charge|charges|paid|recorded|recognized|issued|restricted|blocked|made|fined|lost|declined|forced|lawsuit|harmed|impairment|suffered|disrupted|lower|fiscal 2026|2026)\b|\$\s*\d"
    for t,case,d1,d2,paths in pairs():
        a,b,changed=scan(paths)
        if len(sys.argv)==1:
            print(t,len(a),len(b),len(changed),sum(bool(re.search(patterns,s,re.I)) for _,s in changed));continue
        for spec in sys.argv[1:]:
            arg=spec.split(':')
            if arg[0]!=t:continue
            rgx=arg[2] if len(arg)>2 else patterns
            side=(arg[1] if len(arg)>1 else 'c')
            print(t,side)
            pool=list(enumerate(a if side=='a' else b)) if side!='c' else changed
            for i,s in pool:
                found=re.search(rgx,s,re.I)
                if not found:continue
                if len(arg)==1 and re.search(r'\b(?:could|would|may|potential|will|might)\b',s,re.I) and not re.search(r'\b(?:has|have|had|was|experienced|incurred|paid|resulted|occurred|increased|announced|2026)\b',s,re.I):continue
                j=max(0,found.start()-84)
                print(i,s[j:j+(210 if len(arg)>1 else 155)])

