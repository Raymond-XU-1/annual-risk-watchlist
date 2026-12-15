"""Exploratory recent-history and cross-issuer event increments; no label edits."""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import date
from pathlib import Path
from event_formula_experiments import transform, inverse, paired_stats, bootstrap, save

SCHEMES = ('recent365', 'recent730', 'issuer_balanced', 'other_issuers')
KINDS = ('additive', 'log')
WEIGHTS = (.1, .25, .5)
EVENTS = [(f'{s}_{f}_{k}_w{int(w*100):03d}',s,f,k,w)
          for s in SCHEMES for f in ('centered','yes_only') for k in KINDS for w in WEIGHTS]
CONTROLS = [(f'{s}_control_{k}_w{int(w*100):03d}',s,'control',k,w)
            for s in SCHEMES for k in KINDS for w in WEIGHTS]
FIXED = EVENTS + CONTROLS
MODELS = ['persistence'] + [x[0] for x in FIXED] + ['past_select_mae','past_select_mse']

def ticker(row):
    return row['case'].split('-')[0]

def sample(train, current, scheme):
    rows = [r for r in train if r['end'] < current['filed']]
    if scheme == 'other_issuers':
        rows = [r for r in rows if ticker(r) != ticker(current)]
    counts = Counter(ticker(r) for r in rows)
    if scheme.startswith('recent'):
        half = int(scheme[6:])
        weights = [2 ** (-(date.fromisoformat(current['filed'])-date.fromisoformat(r['end'])).days / half) for r in rows]
    elif scheme == 'issuer_balanced':
        weights = [1 / counts[ticker(r)] for r in rows]
    else:
        weights = [1. for r in rows]
    return rows, weights

def effective(weights):
    return sum(weights)**2/sum(w*w for w in weights) if weights else 0.

def wmean(values, weights):
    return sum(v*w for v,w in zip(values,weights))/sum(weights)

def estimate(train, current, scheme, family, kind):
    rows, weights = sample(train,current,scheme)
    yesw = [w for r,w in zip(rows,weights) if r['label']=='yes']
    now = [w for r,w in zip(rows,weights) if r['label']=='no']
    ready = len(rows)>=12 and min(len(yesw),len(now))>=3 and min(effective(yesw),effective(now))>=3-1e-10
    info = dict(n_train=len(rows),n_yes=len(yesw),n_no=len(now),ess_yes=effective(yesw),ess_no=effective(now),train_ready=ready,last_training_outcome=max((r['end'] for r in rows),default=''))
    if not ready:
        return 0.,0.,0.,info
    values = [transform(r,kind) for r in rows]
    prevalence = sum(yesw)/sum(weights)
    yesmean = wmean([v for r,v in zip(rows,values) if r['label']=='yes'],yesw)
    if family=='control':
        beta = wmean(values,weights); z = 1.
    elif family=='yes_only':
        beta = yesmean; z = float(current['label']=='yes')
    else:
        nomean = wmean([v for r,v in zip(rows,values) if r['label']=='no'],now)
        beta = yesmean-nomean; z = float(current['label']=='yes')-prevalence
    return beta*z,beta,z,info

def replay(events, allowed):
    rows=[]; history=[]
    for current in sorted(events,key=lambda r:(r['filed'],r['case'],r['window'])):
        if (current['case'],current['window']) not in allowed:
            continue
        train = [r for r in events if r['window']==current['window'] and r['end']<current['filed']]
        predictions={'persistence':current['trailing']}; details={}
        for model,scheme,family,kind,weight in FIXED:
            delta,beta,z,info = estimate(train,current,scheme,family,kind)
            predictions[model] = inverse(current['trailing'],weight*delta,kind)
            details[model] = dict(scheme=scheme,family=family,transform=kind,weight=weight,beta=beta,label_component=z,**info)
        valid = [r for r in history if r['window']==current['window'] and r['end']<current['filed']]
        selections={}
        for loss in ('mae','mse'):
            options = ['persistence']+[r[0] for r in sorted(EVENTS,key=lambda x:(x[4],x[1],x[2],x[3]))]
            power = 1 if loss=='mae' else 2
            chosen = min(options,key=lambda m:sum(abs(v['actual']-v['predictions'][m])**power for v in valid)) if len(valid)>=8 else 'persistence'
            model = 'past_select_'+loss
            predictions[model]=predictions[chosen]; selections[model]=chosen
        for model in MODELS:
            chosen=selections.get(model,model)
            detail=details.get(chosen,dict(scheme='',family='',transform='',weight=0.,beta=0.,label_component=0.,n_train=0,n_yes=0,n_no=0,ess_yes=0.,ess_no=0.,train_ready=False,last_training_outcome=''))
            pred=predictions[model]
            assert math.isfinite(pred) and pred>=0
            rows.append(dict(case=current['case'],ticker=ticker(current),filed=current['filed'],outcome_end=current['end'],window=current['window'],label=current['label'],model=model,actual=current['future'],baseline=current['trailing'],prediction=pred,**detail,selected_model=chosen,n_validation=len(valid) if model in selections else 0,last_validation_outcome=max((v['end'] for v in valid),default='') if model in selections else ''))
        history.append(dict(window=current['window'],end=current['end'],actual=current['future'],predictions=predictions))
    return rows

def main(project, experiment):
    spec=json.loads((experiment/'specification.json').read_text())
    assert spec['fixed_weights']==list(WEIGHTS) and spec['fixed_event_variants']==len(EVENTS)
    for name,h in spec['input_sha256'].items():
        assert hashlib.sha256((project/name).read_bytes()).hexdigest()==h, name
    raw=experiment/'events_snapshot.json'
    assert hashlib.sha256(raw.read_bytes()).hexdigest()==spec['events_sha256']
    events=json.loads(raw.read_text())
    assert all(r['label'] in ('yes','no') and r['trailing']>0 and r['future']>0 for r in events)
    with (project/'batch/results/djia_direct_event_forecasts.csv').open() as f:
        original={(r['case'],r['window']):r for r in csv.DictReader(f) if r['target']=='firm_level'}
    rows=replay(events,set(original))
    assert len(rows)==len(original)*len(MODELS)
    assert len({(r['case'],r['window'],r['model']) for r in rows})==len(rows)
    for r in rows:
        old=original[r['case'],r['window']]
        assert abs(r['actual']-float(old['actual']))<1e-12 and abs(r['baseline']-float(old['persistence']))<1e-12
        for field in ('last_training_outcome','last_validation_outcome'):
            assert not r[field] or r[field]<r['filed']
    save(experiment/'predictions.csv',rows)
    scores=[];years=[];issuers=[]
    for window in ('22-63','1-21'):
        for model in MODELS:
            group=[r for r in rows if r['window']==window and r['model']==model]
            scores.append(dict(window=window,model=model,**paired_stats(group),**bootstrap(group)))
            for year in sorted({r['filed'][:4] for r in group}):
                years.append(dict(window=window,model=model,filing_year=year,**paired_stats([r for r in group if r['filed'].startswith(year)])))
            for name in sorted({r['ticker'] for r in group}):
                issuers.append(dict(window=window,model=model,ticker=name,**paired_stats([r for r in group if r['ticker']==name])))
    save(experiment/'all_model_scores.csv',scores);save(experiment/'scores_by_filing_year.csv',years);save(experiment/'scores_by_issuer.csv',issuers)
    eventnames={x[0] for x in EVENTS}
    summary={'fixed_event_variants':len(EVENTS),'controls':len(CONTROLS),'prediction_rows':len(rows),'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'interpretation':'Exploratory search; all variants retained. Selected best observed performance is not untouched confirmation.'}
    for window in ('22-63','1-21'):
        group=sorted([r for r in scores if r['window']==window and r['model'] in eventnames],key=lambda r:r['mae_pp'])
        summary[window]={'best_fixed_event_mae':group[0],'fixed_event_mae_wins':sum(r['mae_change_pp']<0 for r in group),'fixed_event_joint_wins':sum(r['mae_change_pp']<0 and r['oos_r2_vs_persistence']>0 for r in group),'adaptive':[r for r in scores if r['window']==window and r['model'].startswith('past_select')]}
    (experiment/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True);parser.add_argument('--experiment',type=Path,required=True)
    args=parser.parse_args();main(args.project,args.experiment)
