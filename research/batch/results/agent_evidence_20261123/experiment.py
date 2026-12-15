"""Reproduce the nested order/agent experiment on the earlier common cohort."""
import argparse
import csv
import hashlib
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean

import numpy as np

TERMS = re.compile(r'\b(?:revenues?|sales|margins?|earnings|charges?|loss(?:es)?|write[- ]?(?:offs?|downs?)|impairments?|penalt(?:y|ies)|provisions?|profit(?:ability|s)?|operating income)\b|(?:\$|USD\s*)\s*\d|\b\d+(?:\.\d+)?\s*(?:%|million\b|billion\b)', re.I)
MODELS = {
    'B+raw_order': ['order'],
    'C_content': ['content_order'],
    'B+label': ['event'],
    'B+whole_text_language': ['language_share'],
    'D_evidence': ['event', 'financial_anchor'],
    'CD_joint': ['content_order', 'event', 'financial_anchor']
}
FLAGS = {'event', 'financial_anchor'}


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def save(path, rows):
    with path.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def cosine_distance(a, b):
    scale = math.sqrt(sum(n*n for n in a.values()) * sum(n*n for n in b.values()))
    return max(0., 1 - sum(n*b[w] for w,n in a.items())/scale) if scale else 0.


def build_inputs(project):
    from djia_order_test import key, WORDS, read_filing
    from djia_backtest import sessions_list, window_status_market

    def rows(name):
        return read(project / name)
    registry = {r['case']: r for r in rows('batch/results/programme_cases.csv')}
    holds = {r['case'] for r in rows('batch/hold_closure_20261119/queue.csv') if r['task']=='source_repair'}
    headings = {r['case']: r for r in rows('batch/results/djia_order_coverage.csv')}
    universe = json.loads((project/'batch/djia_universe.json').read_text())
    moves = defaultdict(list)
    for r in rows('batch/results/djia_order_moves.csv'):
        moves[r['case']].append(r)
    sessions = sessions_list()

    @lru_cache(None)
    def document(doc_id):
        record = universe[doc_id]
        path = project/record['text']
        text = path.read_text(encoding='utf-8-sig')
        tokens = Counter(WORDS.findall(text.lower()))
        return text, tokens, hashlib.sha256(path.read_bytes()).hexdigest()

    @lru_cache(None)
    def heading_bodies(doc_id):
        record = universe[doc_id]
        _, verified = read_filing(project, doc_id, record)
        lines = [line.strip() for line in document(doc_id)[0].splitlines()
                 if line.strip() and not line.strip().isdigit()]
        result = {}
        for caption, body in zip(lines, lines[1:]):
            if key(caption) in verified and key(body) not in verified:
                words = WORDS.findall(body.lower())
                if len(words)>=8:
                    result[key(caption)] = Counter(words)
        return result

    data, audit = [], []
    for r in rows('batch/results/djia_panel.csv'):
        case = r['case']
        review = registry[case]
        if case in holds or review['model_decision'] not in ('yes','no') or headings[case]['status']!='usable headings':
            continue
        ticker, first, last = case.split('-')
        earlier_id, later_id = ticker+'-'+first, ticker+'-'+last
        old, old_words, old_hash = document(earlier_id)
        new, new_words, new_hash = document(later_id)
        assert r['text_prior']==review['prior_text']==universe[earlier_id]['text']
        assert r['text_later']==review['later_text']==universe[later_id]['text']
        candidates_path = project/review['review_folder']/'candidates.csv'
        candidates = read(candidates_path)
        yes_quotes = []
        for c in candidates:
            assert c['earlier_anchor'] in old and c['later_anchor'] in new, case
            if c['decision']=='yes':
                yes_quotes.append(c['later_anchor'])
        event = int(review['model_decision']=='yes')
        # Filing-level decisions govern. Legacy decisions can overrule a candidate.
        financial_anchor = int(bool(event and any(TERMS.search(q) for q in yes_quotes)))
        paragraphs = [line for line in new.splitlines() if len(WORDS.findall(line))>=8]
        language_share = mean(bool(TERMS.search(line)) for line in paragraphs)
        shared = int(headings[case]['shared'])
        denom = sum(1/math.log2(i+1) for i in range(1,shared+1))
        content_order, matched = 0., 0
        for h in moves[case]:
            a = heading_bodies(earlier_id).get(key(h['earlier_heading']))
            b = heading_bodies(later_id).get(key(h['later_heading']))
            if a and b:
                weight = 1/math.log2(1+int(h['later_shared_rank']))-1/math.log2(1+int(h['prior_shared_rank']))
                content_order += weight*cosine_distance(a,b)/denom
                matched += 1

        features = dict(case=case,ticker=ticker,filed=r['filed'],event=event,financial_anchor=financial_anchor,
                        language_share=language_share,novelty=cosine_distance(old_words,new_words),
                        order=float(headings[case]['heading_order']),content_order=content_order)
        audit.append(dict(**features,moved_headings=len(moves[case]),matched_paragraphs=matched,
                          earlier_hash=old_hash,later_hash=new_hash,candidates_hash=hashlib.sha256(candidates_path.read_bytes()).hexdigest()))
        market = window_status_market(r,sessions)
        assert market is not None, case
        after = [day for day in sessions if day>r['filed']]
        for horizon, idx in [('1_21',20),('22_63',62)]:
            base = market['trailing']
            level = market['future_'+horizon]-base
            data.append(dict(**features,window=horizon,end=after[idx],base=base,level=level,
                             excess=level-market['spy_'+horizon]+market['spy_trailing']))
    return data,audit


def fit_predict(train, current, target):
    from djia_backtest import percentile, ols_tilt
    from djia_order_test import adjustment
    y = np.array([r[target] for r in train])
    used = set(f for fs in MODELS.values() for f in fs)|{'novelty'}
    hist, now = {}, {}
    for f in used:
        values = [r[f] for r in train]
        if f in FLAGS:
            col = np.array(values, dtype=float)
            signal = current[f]
        else:
            ordered = sorted(values)
            col = np.array([percentile(v,ordered) for v in values])
            signal = percentile(current[f],ordered)
        hist[f] = col - col.mean()
        now[f] = signal - col.mean()
    base_slope = ols_tilt([[x] for x in hist['novelty']],y)[0]
    B = base_slope*now['novelty']
    original = adjustment(train,current,['novelty'],target)
    assert abs(B-original)<1e-9
    residual = y - base_slope*hist['novelty']
    mu_yes = mean(r[target] for r in train if r['event'])
    mu_no = mean(r[target] for r in train if not r['event'])
    preds = {'A':0., 'B':B,'C_original':adjustment(train,current,['novelty','order'],target),
             'D_original':(mu_yes-mu_no)*now['event'],'price_drift':float(y.mean())}
    for name, features in MODELS.items():
        X = np.column_stack([hist[f] for f in features])
        z = np.array([now[f] for f in features])
        for penalty in [8,20,40]:
            ridge = np.diag(penalty*np.maximum(.02,X.var(axis=0)))
            coeff = np.linalg.solve(X.T@X+ridge,X.T@residual)
            preds[name+'_'+str(penalty)] = B + float(z@coeff)
    for model in ['B','B+raw_order_20','B+label_20','B+whole_text_language_20','C_content_20','D_evidence_20','CD_joint_20']:
        preds['calibrated_'+model] = preds[model]+float(y.mean())
    return preds


def evaluate(data):
    rows = []
    for r in data:
        past = [x for x in data if x['window']==r['window'] and x['end']<r['filed']]
        if len(past)<8 or len({x['event'] for x in past})<2:
            continue
        for target in ['level','excess']:
            base = r['base'] if target=='level' else 0.
            for method, inc in fit_predict(past,r,target).items():
                raw = base+inc
                pred = max(0.,raw) if target=='level' else raw
                rows.append(dict(case=r['case'],ticker=r['ticker'],filed=r['filed'],window=r['window'],
                                 target=target,model=method,prediction=pred,actual=base+r[target],persistence=base,
                                 n_training=len(past),latest_outcome=max(x['end'] for x in past)))
    return rows


def paired(rows, baseline):
    by_issuer = defaultdict(list)
    for r in rows:
        b = baseline[r['case']]
        by_issuer[r['ticker']].append(100*(abs(r['actual']-r['prediction'])-abs(r['actual']-b)))
    grouped = {k:(len(v),sum(v)) for k,v in by_issuer.items()}
    keys = sorted(grouped); rng = random.Random(11232026)
    draws = []
    for _ in range(2000):
        pick = rng.choices(keys,k=len(keys))
        draws.append(sum(grouped[k][1] for k in pick)/sum(grouped[k][0] for k in pick))
    diffs = [v for vals in by_issuer.values() for v in vals]
    return dict(delta_mae_vs_reference=mean(diffs),ci_low=float(np.quantile(draws,.025)),ci_high=float(np.quantile(draws,.975)),
                leave_one_issuer_out_wins=sum(sum(diffs)-grouped[k][1] < -1e-10 for k in keys),issuers=len(keys))


def main(project,out):
    sys.path.insert(0,str(project/'batch'))
    data,audit=build_inputs(project)
    rows=evaluate(data)
    save(out/'features.csv',audit);save(out/'predictions.csv',rows)
    scores=[]
    for window in ['22_63','1_21']:
        for target in ['level','excess']:
            cohort=[r for r in rows if r['window']==window and r['target']==target]
            B={r['case']:r['prediction'] for r in cohort if r['model']=='B'}
            for name in sorted({r['model'] for r in cohort}):
                group=[r for r in cohort if r['model']==name]
                assert len(B)==len(group) and set(B)=={r['case'] for r in group}
                assert all(r['latest_outcome']<r['filed'] for r in group)
                se=sum((r['actual']-r['prediction'])**2 for r in group)
                base_se=sum((r['actual']-r['persistence'])**2 for r in group)
                reference = B
                if name.startswith('calibrated_'):
                    reference = {r['case']:r['prediction'] for r in cohort if r['model']=='calibrated_B'}
                scores.append(dict(window=window,target=target,model=name,n=len(group),
                    paired_reference='calibrated_B' if name.startswith('calibrated_') else 'B',
                    mae=100*mean(abs(r['actual']-r['prediction']) for r in group),
                    rmse=100*math.sqrt(se/len(group)),r2=1-se/base_se,**paired(group,reference)))
    save(out/'scores.csv',scores)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--output',type=Path,default=Path(__file__).parent)
    args=parser.parse_args()
    main(args.project.resolve(),args.output)
