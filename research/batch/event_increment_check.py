"""Exploratory price-baseline + centered event increment, with past-only shrinkage.

This diagnostic was specified after inspecting earlier project results; it is
not a newly untouched holdout. It does not replace the frozen primary results.
No new text labels, sources, windows, or eligible cases are selected here.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import mean

MODELS = ('persistence', 'historical_mean', 'event_group_mean',
          'centered_event', 'past_validated_event')
MIN_VALIDATION = 8


def replay(events):
    forecasts = []
    for row in sorted(events, key=lambda r: (r['filed'], r['case'], r['window'])):
        train = [r for r in events if r['window'] == row['window'] and r['end'] < row['filed']]
        counts = Counter(r['label'] for r in train)
        if not counts['yes'] or not counts['no']:
            continue
        prevalence = counts['yes'] / len(train)
        for target in ('level_change', 'excess'):
            level = target == 'level_change'
            base = row['trailing'] if level else 0.0
            actual = row['future'] if level else row['excess']
            mu_yes = mean(r[target] for r in train if r['label'] == 'yes')
            mu_no = mean(r[target] for r in train if r['label'] == 'no')
            beta = mu_yes - mu_no
            centered_label = (row['label'] == 'yes') - prevalence
            delta = beta * centered_label
            pooled = mean(r[target] for r in train)
            group = mu_yes if row['label'] == 'yes' else mu_no
            assert abs(group - pooled - delta) < 1e-12
            validation = [r for r in forecasts if r['window'] == row['window']
                          and r['target_key'] == target and r['outcome_end'] < row['filed']]
            # Each validation delta was itself fitted using only outcomes that
            # had matured at that historical prediction date. Tune one bounded
            # scalar by past squared errors; zero means abstain from adjustment.
            numerator = sum(r['raw_event_increment'] * (r['actual'] - r['persistence']) for r in validation)
            denominator = sum(r['raw_event_increment'] ** 2 for r in validation)
            weight = max(0.0, min(1.0, numerator / denominator)) if len(validation) >= MIN_VALIDATION and denominator > 0 else 0.0
            project = (lambda x: max(0.0, x)) if level else (lambda x: x)
            forecasts.append(dict(case=row['case'], filed=row['filed'], outcome_end=row['end'],
                window=row['window'], target='firm_level' if level else 'SPY_adjusted_change',
                target_key=target, label=row['label'], n_train=len(train), n_yes=counts['yes'], n_no=counts['no'],
                last_training_outcome=max(r['end'] for r in train), prevalence=prevalence, beta=beta,
                pooled_change=pooled, raw_event_increment=delta, n_validation=len(validation),
                last_validation_outcome=max((r['outcome_end'] for r in validation), default=''),
                shrink_weight=weight, actual=actual, persistence=base,
                historical_mean=project(base+pooled), event_group_mean=project(base+group),
                centered_event=project(base+delta), past_validated_event=project(base+weight*delta)))
    return forecasts


def summarize(rows):
    out = []
    for window in ('22-63', '1-21'):
        for target in ('firm_level', 'SPY_adjusted_change'):
            group = [r for r in rows if r['window']==window and r['target']==target]
            baseline_sse = sum((r['actual']-r['persistence'])**2 for r in group)
            for model in MODELS:
                sse = sum((r['actual']-r[model])**2 for r in group)
                out.append(dict(window=window,target=target,model=model,n=len(group),
                    mae_pp=100*mean(abs(r['actual']-r[model]) for r in group),
                    rmse_pp=100*(sse/len(group))**0.5,
                    oos_r2_vs_persistence=1-sse/baseline_sse,
                    nonzero_adjustments=sum(abs(r[model]-r['persistence'])>1e-12 for r in group)))
    return out


def save(path, rows):
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def main(project, output):
    import sys
    sys.path.insert(0,str(project/'batch'))
    from djia_direct_event_eval import load_events
    events=load_events(project)
    rows=replay(events)
    with (project/'batch/results/djia_direct_event_forecasts.csv').open() as f:old=list(csv.DictReader(f))
    key=lambda r:(r['case'],r['window'],r['target'])
    original={key(r):r for r in old};assert len(original)==len(rows)
    for r in rows:
        assert r['last_training_outcome']<r['filed']
        assert not r['last_validation_outcome'] or r['last_validation_outcome']<r['filed']
        for model in ('actual','persistence','historical_mean','event_group_mean'):
            assert abs(r[model]-float(original[key(r)][model]))<1e-12,(key(r),model)
    output.mkdir(parents=True,exist_ok=True)
    save(output/'forecasts.csv',rows);scores=summarize(rows);save(output/'scores.csv',scores)
    hashes={str(f.relative_to(project)):hashlib.sha256(f.read_bytes()).hexdigest() for f in
       [project/'batch/results/programme_cases.csv',project/'batch/results/djia_panel.csv',project/'batch/results/djia_direct_event_forecasts.csv']}
    (output/'specification.json').write_text(json.dumps(dict(
        status='Exploratory diagnostic after prior results were observed; not a fresh holdout.',
        formula='max(0, trailing_volatility + lambda * beta * (event_indicator - historical_event_prevalence))',
        beta='Mean future-minus-trailing volatility in past yes cases minus past no cases, using only outcomes ending before the current filing.',
        lambda_rule='Bounded [0,1] least-squares weight on prior prequential forecast increments; requires 8 mature validation cases; otherwise zero. No full-sample tuning.',
        market_adjusted_target='Same construction with baseline zero and SPY-adjusted volatility change; no nonnegative projection.',
        caveat='The shrink weight minimizes unprojected historical squared error; nonnegative projection is applied to volatility-level forecasts.',
        comparisons='Identical cases, labels, sources, windows and original predictions confirmed to 1e-12.',
        source_hashes=hashes),indent=2)+'\n')
    for r in scores:
        if r['window']=='22-63':print(json.dumps(r))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args();main(a.project,a.output)
