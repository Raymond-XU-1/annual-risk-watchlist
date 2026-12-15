"""Second exploratory round: conditional event increments and yes-only updates."""
import argparse,csv,hashlib,json,math
from pathlib import Path
from statistics import mean
from event_formula_experiments import transform,inverse,paired_stats,bootstrap,save

WEIGHTS=(.1,.25,.5)
EVENTS=[(f'{f}_{t}_w{int(w*100):03d}',f,t,w) for f in ['partial_event','yes_only'] for t in ['additive','log'] for w in WEIGHTS]
CONTROLS=[(f'price_control_{t}_w{int(w*100):03d}','price_control',t,w) for t in ['additive','log'] for w in WEIGHTS]
FIXED=EVENTS+CONTROLS
MODELS=['persistence']+[m[0] for m in FIXED]+['past_select_mae','past_select_mse']

def component(train,current,family,kind):
    ys=[transform(r,kind) for r in train]
    labels=[float(r['label']=='yes') for r in train]
    if family=='price_control':return mean(ys),mean(ys),1.
    if family=='yes_only':
        beta=mean(y for y,s in zip(ys,labels) if s)
        return beta*float(current['label']=='yes'),beta,float(current['label']=='yes')
    xs=[math.log(r['trailing']) for r in train];xc=mean(xs);yc=mean(ys);sc=mean(labels)
    variance=sum((x-xc)**2 for x in xs)
    yslope=sum((x-xc)*(y-yc) for x,y in zip(xs,ys))/variance if variance>1e-12 else 0.
    sslope=sum((x-xc)*(s-sc) for x,s in zip(xs,labels))/variance if variance>1e-12 else 0.
    yr=[y-yc-yslope*(x-xc) for x,y in zip(xs,ys)]
    sr=[s-sc-sslope*(x-xc) for x,s in zip(xs,labels)]
    denominator=sum(s*s for s in sr)
    beta=sum(s*y for s,y in zip(sr,yr))/denominator if denominator>1e-12 else 0.
    label_residual=float(current['label']=='yes')-(sc+sslope*(math.log(current['trailing'])-xc))
    return beta*label_residual,beta,label_residual

def replay(events,allowed):
    history=[];out=[]
    for row in sorted(events,key=lambda r:(r['filed'],r['case'],r['window'])):
        if (row['case'],row['window']) not in allowed:continue
        train=[r for r in events if r['window']==row['window'] and r['end']<row['filed']]
        yes=sum(r['label']=='yes' for r in train);no=len(train)-yes;ready=len(train)>=12 and min(yes,no)>=3
        preds={'persistence':row['trailing']};details={}
        for model,family,kind,weight in FIXED:
            delta,beta,z=component(train,row,family,kind) if ready else (0.,0.,0.)
            preds[model]=inverse(row['trailing'],weight*delta,kind)
            assert math.isfinite(preds[model]) and preds[model]>=0
            details[model]=(beta,z,weight,family,kind)
        validation=[r for r in history if r['window']==row['window'] and r['end']<row['filed']]
        selections={}
        for loss in ['mae','mse']:
            candidates=['persistence']+[x[0] for x in sorted(EVENTS,key=lambda x:(x[3],x[1],x[2]))]
            power=1 if loss=='mae' else 2
            chosen=min(candidates,key=lambda m:sum(abs(v['actual']-v['preds'][m])**power for v in validation)) if len(validation)>=8 else 'persistence'
            model='past_select_'+loss;preds[model]=preds[chosen];selections[model]=chosen
        for model in MODELS:
            beta,z,w,family,kind=details.get(model,(0.,0.,0.,'',''))
            out.append(dict(case=row['case'],ticker=row['case'].split('-')[0],filed=row['filed'],outcome_end=row['end'],window=row['window'],model=model,actual=row['future'],baseline=row['trailing'],prediction=preds[model],label=row['label'],beta=beta,label_residual=z,weight=w,family=family,transform=kind,n_train=len(train),n_yes=yes,n_no=no,last_training_outcome=max((r['end'] for r in train),default=''),n_validation=len(validation) if model in selections else 0,last_validation_outcome=max((r['end'] for r in validation),default='') if model in selections else '',selected_model=selections.get(model,model)))
        history.append(dict(window=row['window'],end=row['end'],actual=row['future'],preds=preds))
    return out

def main(project,experiment):
    parent=json.loads((experiment.parent/'specification.json').read_text())
    for p,h in parent['input_sha256'].items():assert hashlib.sha256((project/p).read_bytes()).hexdigest()==h
    raw=experiment.parent/'events_snapshot.json';assert hashlib.sha256(raw.read_bytes()).hexdigest()==parent['events_sha256']
    events=json.loads(raw.read_text())
    with (project/'batch/results/djia_direct_event_forecasts.csv').open() as f:original={(r['case'],r['window']):r for r in csv.DictReader(f) if r['target']=='firm_level'}
    rows=replay(events,set(original));assert len(rows)==len(original)*len(MODELS)
    for r in rows:
        old=original[r['case'],r['window']]
        assert abs(r['actual']-float(old['actual']))<1e-12 and abs(r['baseline']-float(old['persistence']))<1e-12
        assert not r['last_training_outcome'] or r['last_training_outcome']<r['filed']
        assert not r['last_validation_outcome'] or r['last_validation_outcome']<r['filed']
    save(experiment/'predictions.csv',rows)
    summary=[];byyear=[];byticker=[]
    for window in ['22-63','1-21']:
        for model in MODELS:
            group=[r for r in rows if r['window']==window and r['model']==model]
            summary.append(dict(window=window,model=model,**paired_stats(group),**bootstrap(group)))
            for year in sorted({r['filed'][:4] for r in group}):byyear.append(dict(window=window,model=model,filing_year=year,**paired_stats([r for r in group if r['filed'].startswith(year)])))
            for ticker in sorted({r['ticker'] for r in group}):byticker.append(dict(window=window,model=model,ticker=ticker,**paired_stats([r for r in group if r['ticker']==ticker])))
    save(experiment/'all_model_scores.csv',summary);save(experiment/'scores_by_filing_year.csv',byyear);save(experiment/'scores_by_issuer.csv',byticker)
    primary=sorted([r for r in summary if r['window']=='22-63'],key=lambda r:r['mae_pp'])
    result=dict(best_observed_primary_mae=primary[0],primary_event_models_better_on_mae=[r for r in primary if not r['model'].startswith('price_control') and r['mae_change_pp']<0],primary_adaptive=[r for r in primary if r['model'].startswith('past_select')],interpretation='Exploratory after round 1; all results retained. Training and prequential selection use past-only matured outcomes. Full-sample ranking and intervals are not independent/selection-adjusted confirmation.',code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (experiment/'summary.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print('PRIMARY ALL',json.dumps(primary,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',type=Path,required=True);p.add_argument('--experiment',type=Path,required=True);a=p.parse_args();main(a.project,a.experiment)
