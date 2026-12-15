"""Recheck a fixed existing filing-screening score on the accepted binary registry.

Exploratory internal validation, not independent human-labeled accuracy or
prediction of future events. Pending closure submissions are deliberately excluded.
"""
import argparse,csv,hashlib,json,random
from pathlib import Path
from collections import defaultdict

DEVELOPMENT={'BA','NVDA','WMT','AAPL','MSFT','GOOGL','HD','JPM'}

def pct(value,values):
    return (sum(x<value for x in values)+.5*sum(x==value for x in values))/len(values)

def auc(rows,key):
    pos=[r[key] for r in rows if r['label']=='yes'];neg=[r[key] for r in rows if r['label']=='no']
    if not pos or not neg:return None
    return sum((x>y)+.5*(x==y) for x in pos for y in neg)/(len(pos)*len(neg))

def scores(rows):
    out=[dict(r) for r in rows]
    for r in out:
        r['text_score']=.5*pct(r['t'],[x['t'] for x in out])+.5*pct(r['realized_w'],[x['realized_w'] for x in out])
        prior=[x for x in out if x['filed']<r['filed']]
        r['n_prior']=len(prior)
        r['last_prior_filing']=max((x['filed'] for x in prior),default='')
        r['past_text_score']=.5*pct(r['t'],[x['t'] for x in prior])+.5*pct(r['realized_w'],[x['realized_w'] for x in prior]) if len(prior)>=8 else None
    return out

def metrics(rows,key):
    order=sorted(rows,key=lambda r:(-r[key],r['case']))
    top=order[:20]
    return dict(n=len(rows),n_yes=sum(r['label']=='yes' for r in rows),base_rate=sum(r['label']=='yes' for r in rows)/len(rows),auc=auc(rows,key),top20_events=sum(r['label']=='yes' for r in top),top20_n=len(top),top20_precision=sum(r['label']=='yes' for r in top)/len(top))

def quantile(xs,p):
    xs=sorted(xs);n=(len(xs)-1)*p;i=int(n);j=min(i+1,len(xs)-1)
    return xs[i]+(xs[j]-xs[i])*(n-i)

def intervals(rows,reps=3000):
    groups=defaultdict(list)
    for r in rows:groups[r['ticker']].append(r)
    names=sorted(groups);rng=random.Random(20261122);vals=[];diff=[]
    for _ in range(reps):
        draw=[r for k in rng.choices(names,k=len(names)) for r in groups[k]]
        a=auc(draw,'text_score');b=auc(draw,'trailing_vol')
        if a is not None and b is not None:vals.append(a);diff.append(a-b)
    return dict(draws=len(vals),text_auc_ci95=[quantile(vals,.025),quantile(vals,.975)],text_minus_price_auc_ci95=[quantile(diff,.025),quantile(diff,.975)],caveat='Issuer-cluster resampling of frozen scores/labels; descriptive, not adjusted for past model exploration, reference-label uncertainty or common-year dependence.')

def save(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main(project,output):
    inputs=['batch/results/programme_cases.csv','batch/results/djia_panel.csv','batch/results/event_formula_experiment_20261119/events_snapshot.json']
    registry={r['case']:r for r in csv.DictReader((project/inputs[0]).open())}
    panel=list(csv.DictReader((project/inputs[1]).open()))
    events=json.loads((project/inputs[2]).read_text());vols={}
    for r in events:
        if r['case'] in vols:assert abs(vols[r['case']]-r['trailing'])<1e-12
        vols[r['case']]=r['trailing']
    rows=[]
    for r in panel:
        status=registry[r['case']]
        if status['review_status']!='reviewed' or status['model_decision'] not in ('yes','no'):continue
        rows.append(dict(case=r['case'],ticker=r['ticker'],filed=r['filed'],label=status['model_decision'],t=float(r['t']),realized_w=float(r['realized_w']),trailing_vol=vols[r['case']],review_folder=status['review_folder']))
    assert len(rows)==len({r['case'] for r in rows})
    rows=scores(rows)
    for r in rows:assert not r['last_prior_filing'] or r['last_prior_filing']<r['filed']
    methods=[dict(cohort='all accepted binary cases',method=k,**metrics(rows,k)) for k in ['text_score','trailing_vol','t','realized_w']]
    past=[r for r in rows if r['past_text_score'] is not None]
    methods += [dict(cohort='strictly earlier filing ranks; minimum 8 prior cases',method=k,**metrics(past,k)) for k in ['past_text_score','trailing_vol']]
    sensitivity=scores([r for r in rows if r['ticker'] not in DEVELOPMENT])
    methods += [dict(cohort='exclude eight known pilot/worked-example issuers; sensitivity only',method=k,**metrics(sensitivity,k)) for k in ['text_score','trailing_vol']]
    result={'date':'2026-11-22','score':'0.5 * percentile(existing t) + 0.5 * percentile(existing realized_w); same weights as the existing screening script, no refitting','reference':'Current registry model_decision, reviewed yes/no only; agent-assisted reference labels, not independently held-out human ground truth','excluded':'All source/adjudication holds and review labels, including the newly submitted closure batch pending acceptance','scope':'Rank already-filed disclosures for analyst review. Do not call this future-event prediction, classifier accuracy, financial returns or causal volatility reduction.','ranking_note':'Top20 tables are retrospective fixed-budget selections; chronological scores use only filings strictly before each case, but selecting the global top20 is still retrospective. Same-day filings excluded from rank history.','methods':methods,'intervals':intervals(rows),'input_sha256':{name:hashlib.sha256((project/name).read_bytes()).hexdigest() for name in inputs},'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'limitations':['Exploratory reuse of previously seen data and developed text features; no untouched test set.','Labels and scores both derive from the same filings; shared ambiguities and agent errors can inflate agreement.','Review effort and time saving were not measured.','Known development-issuer exclusion is a sensitivity analysis, not independent validation.','Scores trained/frozen for future deployment would require prospective validation; these comparisons do not select a volatility formula.']}
    output.mkdir(parents=True,exist_ok=True)
    save(output/'screening_cases.csv',rows);save(output/'screening_comparison.csv',methods)
    (output/'screening_summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',required=True,type=Path);p.add_argument('--output',required=True,type=Path);a=p.parse_args();main(a.project,a.output)
