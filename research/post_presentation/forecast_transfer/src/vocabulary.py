"""Exploratory measurement audit. All old, extension and transfer snapshots stay intact."""
from market import *
from forecast import timing,tasks,Bank
from collections import Counter
def run(p,out,h,c,ext,grid):
    post=p/'post_presentation'
    table={x['case']:x['review_folder'] for x in read(p/'batch/results/programme_cases.csv')}
    audit={z['case']:z['candidate_sha256'] for z in read(post/'djia30_review/IEDA4000H_Experiments/inputs/flow.csv')}
    old=post/'fy2026_validation/inputs'
    snap={r['ticker']:r['candidates_sha'] for r in read(old/'decisions.csv')}
    trans={r['case']:r for r in read(data/'screens.csv')}
    narrow=runpy.run_path(str(p/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    financial=re.compile(r'\b(?:costs?|expenses?|expenditures?|cash flows?|cash outflows?|damages|fines?|liabilit(?:y|ies)|settlements?|reimbursements?|payments?|interest expense|accru(?:al|als|ed))\b',re.I)
    operations=re.compile(r'\b(?:production|disrupt(?:ion|ions|ed)?|operations?|operational|interruptions?|delay(?:s|ed)?|volumes?|demand|outages?|suspension|deliver(?:y|ies)|shutdowns?|cancellations?|scheduled?|capacity)\b',re.I)
    test=[x for x in ext if 'yes' in x]
    feat=[]
    for r in h+c+test:
        t=r['ticker'];k=r['case']
        if k in trans:
            quotes=[trans[k]['later_anchor']] if trans[k]['decision']=='yes' else []
            source='transfer'
        else:
            if k in table:path=p/table[k]/'candidates.csv';expect=audit[k];source='original'
            else:path=old/'readings'/t/'candidates.csv';expect=snap[t];source='FY2026'
            assert sha(path.read_bytes())==expect
            quotes=[z['later_anchor'] for z in read(path) if z['decision']=='yes']
        assert bool(quotes)==bool(r['yes'])
        narrowval=int(any(narrow.search(s) for s in quotes))
        assert narrowval==r['fin']
        add=sorted({m.group(0).lower() for s in quotes for m in financial.finditer(s)})
        op=sorted({m.group(0).lower() for s in quotes for m in operations.finditer(s)})
        r['expanded']=int(bool(add) or narrowval);r['operations']=int(bool(op))
        feat.append(dict(cohort=source,case=k,yes=r['yes'],original_financial=narrowval,expanded=r['expanded'],operations=r['operations'],financial_terms=' | '.join(add),operating_terms=' | '.join(op)))
    write(out/'quote_terms.csv',feat)
    import models
    detail=[];summary=[]
    for task in tasks:
        origin,finish,target=timing(task);bank=Bank(grid,task)
        for x in h+c+test:
            if x[origin]:x['dated']=bank.predict(x)['incumbent']
        for label,group in [('prior49',[x for x in h if x['filed']>='2025']),('FY2026',c),('screen30',test)]:
            seen=[]
            for x in group:
                if not x[finish]:continue
                hist=[z for z in h if z[finish]<x[origin]];prior=x['dated']
                for variant in ('original','expanded','separate','split_no_amount'):
                    def vec(r):
                        f=r['fin'] if variant=='original' else r['expanded']
                        if variant=='split_no_amount':return [r['yes'],r['unresolved'],f,r['operations']]
                        return [r['yes'],r['unresolved'],f,r['amount'],r['adverse']]+([r['operations']] if variant=='separate' else [])
                    A=np.stack([vec(z) for z in hist]);cen=A.mean(0);sd=A.std(0).clip(min=.15)
                    X=(A-cen)/sd
                    err=np.array([z[target]-z['dated'] for z in hist])
                    y=prior+((np.array(vec(x))-cen)/sd)@np.linalg.solve(X.T@X+80*np.eye(X.shape[1]),X.T@err)
                    if task!='short':y=max(.001,y)
                    if variant=='original':
                        assert abs(y-models.predict_adjust(hist,dict(x,filed=x[origin]),base='dated',target=target))<1e-8
                    for mode in (['always','lt20'] if task=='short' else ['always']):
                        forecast=prior if mode=='lt20' and x['vix']>=20 else y
                        row=dict(cohort=label,case=x['case'],task=task,mode=mode,variant=variant,baseline=prior,forecast=forecast,actual=x[target])
                        detail.append(row);seen.append(row)
            for mode,variant in sorted({(r['mode'],r['variant']) for r in seen}):
                g=[r for r in seen if (r['mode'],r['variant'])==(mode,variant)]
                b=np.array([abs(r['actual']-r['baseline'])*100 for r in g]);loss=np.array([abs(r['actual']-r['forecast'])*100 for r in g])
                summary.append(dict(cohort=label,task=task,mode=mode,variant=variant,n=len(g),baseline=b.mean(),mae=loss.mean(),gain_pct=100*(1-loss.mean()/b.mean()),wins=int(sum(loss<b-1e-9)),losses=int(sum(loss>b+1e-9))))
    write(out/'vocabulary_cases.csv',detail);write(out/'vocabulary_scores.csv',summary)

