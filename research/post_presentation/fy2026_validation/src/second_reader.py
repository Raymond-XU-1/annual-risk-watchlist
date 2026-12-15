"""Rescore external candidate rows without replacing either reader's record."""
from models import *
import tempfile
def score(p,out):
    review=ROOT/'blind_review';sys.path.insert(0,str(review))
    from validate import verify
    eligibility=read(IN/'sources.csv')
    done=[r for r in eligibility if (review/'responses'/r['ticker']/'filing_decision.txt').exists()]
    if not done:raise ValueError('No second reading is saved. The main experiment does not require this optional check.')
    for s in done:verify(s['ticker'])
    with tempfile.TemporaryDirectory() as folder:
        h,c=load(p,Path(folder));frozen(h,c,Path(folder),p)
    terms=runpy.run_path(str(p/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    details=[];comparison=[]
    for row in done:
        t=row['ticker'];r=next(z for z in c if z['ticker']==t)
        answers=review/'responses'/t
        yes=[x['later_anchor'] for x in read(answers/'candidates.csv') if x['decision']=='yes']
        label=(answers/'filing_decision.txt').read_text().strip()
        alt=dict(r,label=label,yes=int(label=='yes'),unresolved=int(label=='review'),
            fin=int(any(terms.search(a) for a in yes)),
            amount=int(any(re.search(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)',a,re.I) for a in yes)),
            adverse=int(any(re.search(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b',a,re.I) for a in yes)))
        alt['second']=predict_adjust(h,alt) if gate(alt,'20') else alt['price']
        ok=bool(r['end_short']) and r['issuer_fy']==2026
        if ok:comparison.append(alt)
        details.append(dict(ticker=t,first=r['label'],other=label,agreement=int(label==r['label']),
                            flags_changed=int(any(alt[k]!=r[k] for k in KEYS)),eligible=int(ok),
                            first_prediction=r['conditional'],second_prediction=alt['second']))
    out.mkdir(parents=True,exist_ok=False)
    write(out/'agreement.csv',details)
    if comparison:write(out/'matched.csv',[dict(rule=k,**metrics(comparison,k)) for k in ['price','conditional','second']])
    print('Compared',len(details),'AI readings. Eligible short outcomes',len(comparison),'of 9. Same-subset estimates only.')
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_folder',type=Path)
    parser.add_argument('--project',type=Path,default=ROOT.parents[1])
    args=parser.parse_args()
    score(args.project,args.new_folder)

