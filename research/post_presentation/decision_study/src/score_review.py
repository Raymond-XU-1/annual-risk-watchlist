"""Score a real exported worksheet without changing any existing review or forecast."""
from tableio import read, ROOT
from collections import Counter
from statistics import fmean
from pathlib import Path
from hashlib import sha256
import json,argparse

def compare(rows,column):
    if not rows:return None
    n=len(rows)
    hits=sum(x['human']==x[column] for x in rows)
    pair=Counter(x['human'] for x in rows)
    peer=Counter(x[column] for x in rows)
    ref=sum(pair[k]*peer[k] for k in pair)/n**2
    both=[x for x in rows if 'review' not in (x['human'],x[column])]
    return dict(n=n,agree=hits,agreement=hits/n,kappa=(hits/n-ref)/(1-ref) if ref<1 else None,
            definite_n=len(both),definite_matches=sum(x['human']==x[column] for x in both),
            disagreements=[x['id'] for x in rows if x['human']!=x[column]])

def score(doc,project):
    if doc.get('version')!='ieda4000h-review-20261213-v1':raise ValueError('Unknown draft format')
    prev=project/'post_presentation/djia30_review'
    labels={x['id']:x for x in read(prev/'IEDA4000H_Results/reconciliation.csv')}
    inv={x['document']:x for x in read(prev/'IEDA4000H_Experiments/inputs/sources.csv')}
    seen=set();verified=[]
    for entry in doc['records']:
        if not entry.get('saved'):continue
        ident=entry['id'];pair=labels[ident]
        if ident in seen or pair['case']!=entry['case']:raise ValueError('Duplicate or misidentified pair')
        seen.add(ident)
        if entry['verdict'] not in ['yes','no','review'] or entry['seen'] not in ['yes','no','unsure'] or not entry['why'].strip():
            raise ValueError('Incomplete review '+ident)
        t,a,b=pair['case'].split('-')
        for j,key in enumerate([t+'-'+a,t+'-'+b]):
            path=project/inv[key]['file']
            if sha256(path.read_bytes()).hexdigest()!=inv[key]['text_sha256']:raise ValueError('Source changed '+key)
            literal=entry['quote'+str(j)].strip()
            if not literal or literal not in path.read_text(encoding='utf-8-sig'):raise ValueError('Quote mismatch '+ident)
        verified.append(dict(id=ident,human=entry['verdict'],first=pair['first'],second=pair['second'],exposure=entry['seen']))
    if not verified:raise ValueError('No checked and saved judgments in this export')
    unexposed=[x for x in verified if x['exposure']=='no']
    return dict(checked=len(verified),unreviewed=len(labels)-len(verified),verified_passages=2*len(verified),
        self_reported_prior_exposure=dict(Counter(x['exposure'] for x in verified)),
        comparison={c:compare(verified,c) for c in ('first','second')},
        no_reported_exposure={c:compare(unexposed,c) for c in ('first','second')},
        note='Agreement describes the saved subset. Partial or previously seen cases do not provide a blinded estimate. Quotes establish literal support only.')
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('export',type=Path)
    arg.add_argument('--archive',type=Path,default=ROOT.parents[1])
    args=arg.parse_args()
    print(json.dumps(score(json.loads(args.export.read_text()),args.archive),indent=2))

