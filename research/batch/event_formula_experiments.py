"""Finite, reproducible exploratory comparisons of price + event increments.

All coefficients and prequential selections use matured historical outcomes.
Full-sample ranking is exploratory model selection, not untouched validation.
The frozen specification is supplied separately and every model is retained.
"""
import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

TRANSFORMS=('additive','relative','log')
ESTIMATORS=('mean','median','winsor')
WEIGHTS=(.10,.25,.50,1.)
MIN_TRAIN=12
MIN_CLASS=3
MIN_VALIDATION=8
FIXED=[(f'{t}_{e}_w{int(w*100):03d}',t,e,w) for t in TRANSFORMS for e in ESTIMATORS for w in WEIGHTS]
MODELS=['persistence']+[x[0] for x in FIXED]+['past_select_mae','past_select_mse']


def quantile(values,p):
    xs=sorted(values);v=(len(xs)-1)*p;i=int(v);j=min(i+1,len(xs)-1)
    return xs[i]+(xs[j]-xs[i])*(v-i)


def transform(row,kind):
    if kind=='additive':return row['future']-row['trailing']
    if kind=='relative':return row['future']/row['trailing']-1
    return math.log(row['future']/row['trailing'])


def inverse(base,delta,kind):
    if kind=='additive':return max(0.,base+delta)
    if kind=='relative':return max(0.,base*(1+delta))
    return base*math.exp(delta)


def fit_increment(train,label,kind,estimator):
    values=[transform(r,kind) for r in train]
    if estimator=='winsor':
        lo,hi=quantile(values,.1),quantile(values,.9)
        values=[min(hi,max(lo,v)) for v in values]
    location=median if estimator=='median' else mean
    yes=[v for r,v in zip(train,values) if r['label']=='yes']
    no=[v for r,v in zip(train,values) if r['label']=='no']
    beta=location(yes)-location(no)
    prevalence=len(yes)/len(train)
    return beta*((label=='yes')-prevalence), beta, prevalence


def replay(events,allowed):
    history=[];long=[]
    for row in sorted(events,key=lambda r:(r['filed'],r['case'],r['window'])):
        if (row['case'],row['window']) not in allowed:continue
        train=[r for r in events if r['window']==row['window'] and r['end']<row['filed']]
        yes=sum(r['label']=='yes' for r in train);no=len(train)-yes
        ready=len(train)>=MIN_TRAIN and min(yes,no)>=MIN_CLASS
        predictions={'persistence':row['trailing']};details={}
        for model,kind,estimator,weight in FIXED:
            delta,beta,p=fit_increment(train,row['label'],kind,estimator) if ready else (0.,0.,yes/len(train) if train else 0.)
            prediction=inverse(row['trailing'],weight*delta,kind)
            assert math.isfinite(prediction) and prediction>=0
            predictions[model]=prediction
            details[model]=(beta,p,weight,kind,estimator)
        validation=[r for r in history if r['window']==row['window'] and r['end']<row['filed']]
        selections={}
        for loss in ['mae','mse']:
            if len(validation)<MIN_VALIDATION:chosen='persistence'
            else:
                # Stable ties prefer persistence, then lower fixed weights.
                candidates=['persistence']+[x[0] for x in sorted(FIXED,key=lambda x:(x[3],TRANSFORMS.index(x[1]),ESTIMATORS.index(x[2])))]
                power=1 if loss=='mae' else 2
                chosen=min(candidates,key=lambda m:sum(abs(v['actual']-v['predictions'][m])**power for v in validation)/len(validation))
            name='past_select_'+loss;predictions[name]=predictions[chosen];selections[name]=chosen
        for model in MODELS:
            beta,p,weight,kind,estimator=details.get(model,(0.,0.,0.,'',''))
            selected=selections.get(model,model)
            long.append(dict(case=row['case'],ticker=row['case'].split('-')[0],filed=row['filed'],outcome_end=row['end'],window=row['window'],model=model,label=row['label'],actual=row['future'],baseline=row['trailing'],prediction=predictions[model],n_train=len(train),n_yes=yes,n_no=no,train_ready=ready,last_training_outcome=max((r['end'] for r in train),default=''),beta=beta,prevalence=p,weight=weight,transform=kind,estimator=estimator,selected_model=selected,n_validation=len(validation) if model in selections else 0,last_validation_outcome=max((v['end'] for v in validation),default='') if model in selections else ''))
        history.append(dict(window=row['window'],end=row['end'],actual=row['future'],predictions=predictions))
    return long


def paired_stats(rows):
    baseline=sum((r['actual']-r['baseline'])**2 for r in rows)
    return dict(n=len(rows),mae_pp=100*mean(abs(r['actual']-r['prediction']) for r in rows),baseline_mae_pp=100*mean(abs(r['actual']-r['baseline']) for r in rows),mae_change_pp=100*mean(abs(r['actual']-r['prediction'])-abs(r['actual']-r['baseline']) for r in rows),rmse_pp=100*(mean((r['actual']-r['prediction'])**2 for r in rows))**.5,oos_r2_vs_persistence=1-sum((r['actual']-r['prediction'])**2 for r in rows)/baseline,nonzero_adjustments=sum(abs(r['prediction']-r['baseline'])>1e-12 for r in rows))


def bootstrap(rows,draws=2000,seed=20261119):
    groups=defaultdict(list)
    for r in rows:groups[r['ticker']].append(r)
    grouped={k:(len(v),sum(abs(r['actual']-r['prediction'])-abs(r['actual']-r['baseline']) for r in v)) for k,v in groups.items()}
    names=sorted(grouped);rng=random.Random(seed);means=[]
    for _ in range(draws):
        chosen=rng.choices(names,k=len(names));n=sum(grouped[k][0] for k in chosen)
        means.append(100*sum(grouped[k][1] for k in chosen)/n)
    return {'issuer_bootstrap_mae_change_low_pp':quantile(means,.025),'issuer_bootstrap_mae_change_high_pp':quantile(means,.975)}


def save(path,rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main(project,experiment):
    spec=json.loads((experiment/'specification.json').read_text())
    assert spec['fixed_weights']==list(WEIGHTS)
    for path,expected in spec['input_sha256'].items():
        assert hashlib.sha256((project/path).read_bytes()).hexdigest()==expected,path
    raw=experiment/'events_snapshot.json';assert hashlib.sha256(raw.read_bytes()).hexdigest()==spec['events_sha256']
    events=json.loads(raw.read_text())
    assert all(r['trailing']>0 and r['future']>0 and r['label'] in ['yes','no'] for r in events)
    with (project/'batch/results/djia_direct_event_forecasts.csv').open() as f:
        saved=[r for r in csv.DictReader(f) if r['target']=='firm_level']
    original={(r['case'],r['window']):r for r in saved};rows=replay(events,set(original))
    assert len(rows)==len(original)*len(MODELS)
    assert len({(r['case'],r['window'],r['model']) for r in rows})==len(rows)
    for r in rows:
        old=original[r['case'],r['window']]
        assert abs(r['actual']-float(old['actual']))<1e-12
        assert abs(r['baseline']-float(old['persistence']))<1e-12
        assert not r['last_training_outcome'] or r['last_training_outcome']<r['filed']
        assert not r['last_validation_outcome'] or r['last_validation_outcome']<r['filed']
    save(experiment/'predictions.csv',rows)
    summary=[];byyear=[];byticker=[]
    for window in ['22-63','1-21']:
        for model in MODELS:
            group=[r for r in rows if r['window']==window and r['model']==model]
            summary.append(dict(window=window,model=model,**paired_stats(group),**bootstrap(group)))
            for year in sorted({r['filed'][:4] for r in group}):
                byyear.append(dict(window=window,model=model,filing_year=year,**paired_stats([r for r in group if r['filed'].startswith(year)])))
            for ticker in sorted({r['ticker'] for r in group}):
                byticker.append(dict(window=window,model=model,ticker=ticker,**paired_stats([r for r in group if r['ticker']==ticker])))
    save(experiment/'all_model_scores.csv',summary);save(experiment/'scores_by_filing_year.csv',byyear);save(experiment/'scores_by_issuer.csv',byticker)
    selection=[]
    for r in rows:
        if r['model'].startswith('past_select'):selection.append({k:r[k] for k in ['case','filed','window','model','selected_model','n_validation','last_validation_outcome']})
    save(experiment/'past_selections.csv',selection)
    primary=sorted([r for r in summary if r['window']=='22-63'],key=lambda r:r['mae_pp'])
    best=primary[0]
    result=dict(models_evaluated=len(MODELS),fixed_event_variants=len(FIXED),primary_cases=best['n'],best_observed_primary_mae=best,primary_models_better_on_mae=sum(r['mae_change_pp']<0 for r in primary),primary_models_better_on_mae_and_r2=sum(r['mae_change_pp']<0 and r['oos_r2_vs_persistence']>0 for r in primary),primary_adaptive=[r for r in primary if r['model'].startswith('past_select')],interpretation='Best-observed ranking is selected after seeing these data. Bootstrap intervals are descriptive, not adjusted for model search or common-year dependence. Historical coefficients and adaptive choices use only mature past outcomes.',code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (experiment/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    print('TOP SIX PRIMARY',json.dumps(primary[:6],indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=Path,required=True);p.add_argument('--experiment',type=Path,required=True);a=p.parse_args();main(a.project,a.experiment)
