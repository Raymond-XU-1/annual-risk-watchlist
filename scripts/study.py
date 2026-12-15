"""Run a new private panel or regenerate the Dow exhibit from a local snapshot."""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import math
import os
import re
import statistics as st
import sys
from bisect import bisect_left, bisect_right
from pathlib import Path

for var in ('OPENBLAS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[var]='1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / 'research'
ENGINE = Path('post_presentation/djia30_review/IEDA4000H_Experiments')
sys.path[:0] = [str(ROOT / part) for part in (
    ENGINE/'src', ENGINE/'replication', 'batch', 'batch/results/agent_evidence_20261123', 'Paper/analysis')]
import disclosures, priority, market, forecasts, replay, queue_check
import djia_signal, djia_order_test as order, prepare_panel, experiment
from disclosures import read, save

def require(ok, why):
    if not ok:
        raise ValueError(why)

def unique(rows, key):
    result = {r[key]:r for r in rows}
    require(len(result)==len(rows) and '' not in result, f'Duplicate or empty {key}')
    return result

def within(root, rel):
    path=(root/rel).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), 'Missing or unsafe input file')
    return path

def iso(value):
    d=dt.date.fromisoformat(value)
    require(d.isoformat()==value,'Expected ISO date')
    return d

def series(path):
    items=read(path)
    result={i['date']:float(i['adjusted_close']) for i in items}
    require(items and len(result)==len(items) and list(result)==sorted(result),'Check unique ascending dates')
    for date, close in result.items():
        iso(date)
        require(math.isfinite(close) and close>0,'Price must be finite and positive')
    return result

def prices(source, names):
    tapes={t:series(source/'prices'/(t+'.csv')) for t in sorted(set(names)|{'SPY'})}
    days=list(tapes['SPY'])
    def window(ticker,filed,case):
        j,k=bisect_left(days,filed),bisect_right(days,filed)
        if j<253 or k+63>len(days):
            return None
        prior=days[j-253:j]
        after=days[k-1:k+63]
        def returns(t,dates):
            if any(day not in tapes[t] for day in dates):
                return None
            return np.diff(np.log([tapes[t][day] for day in dates]))
        r,s=returns(ticker,prior),returns('SPY',prior)
        u,v=returns(ticker,after),returns('SPY',after)
        if any(z is None for z in (r,s,u,v)):
            return None
        f=market.measures(r,s)
        require(all(np.isfinite(list(f.values()))) and min(f['fv63'],f['mv63'])>0,'Degenerate window')
        vol=lambda x: np.std(x,ddof=1)*np.sqrt(252)
        return dict(case=case,ticker=ticker,filed=filed,last_pre=prior[-1],end_short=after[21],
                    end_main=after[63],fallback=0,source=ticker+'.csv',**f,
                    short=vol(u[:21])-vol(v[:21])-f['fv63']+f['mv63'],medium=vol(u[21:]))
    return days,window

def evidence(decision, candidates, old, new):
    require(decision in ('yes','no','review') and candidates,'Missing evidence or invalid decision')
    anchor=False
    labels=set()
    for q in candidates:
        require(q['decision'] in ('yes','no','review') and q['reason_en'].strip(),'Bad candidate')
        for k,s in [('earlier_anchor',old),('later_anchor',new)]:
            require(q[k].strip() and q[k] in s, 'Unsupported '+k)
        labels.add(q['decision'])
        if q['decision']=='yes' and experiment.TERMS.search(q['later_anchor']):
            anchor=True
    require(decision!='yes' or 'yes' in labels, 'Yes needs a positive candidate')
    return int(decision=='yes' and anchor)

def fresh(source, dest):
    docs=unique(read(source/'filings.csv'),'document')
    by=collections.defaultdict(list)
    for key,d in docs.items():
        require(re.fullmatch(r'[A-Z][A-Z0-9.-]{0,9}',d['ticker']) and d['ticker']!='SPY','Invalid stock ticker')
        require(iso(d['period_end'])<=iso(d['filed']), 'Period ends after filing')
        require(key==d['ticker']+'-'+d['year'] and re.fullmatch(r'\d{4}',d['year']),'Expected TICKER-YYYY')
        by[d['ticker']].append(key)
        text=within(source,d['section']).read_text(encoding='utf-8-sig')
        require(len(text.split())>=60 and disclosures.split(text),'Empty or short section')
        d.update(text=text,words=collections.Counter(order.WORDS.findall(text.lower())),raw=within(source,d['html']))
    decisions=unique(read(source/'decisions.csv'),'case')
    days,window=prices(source,by.keys())
    panel=[]; market_rows=[]; text_rows=[]; words={}; gaps=[]
    for issuer, group in sorted(by.items()):
        keys=sorted(group,key=lambda x:docs[x]['filed'])
        for earlier,later in zip(keys,keys[1:]):
            a,b=docs[earlier],docs[later]
            key=earlier+'-'+b['year']
            span=(iso(b['period_end'])-iso(a['period_end'])).days
            if not 300<=span<=430:
                gaps.append({'case':key,'gap_days':span})
                continue
            require(a['filed']<b['filed'] and a['text']!=b['text'],'Duplicate or reversed filing pair')
            require(key in decisions,'Missing private decision '+key)
            d=decisions.pop(key)
            label=d['decision']
            fin=evidence(label,read(within(source,d['candidates'])),a['text'],b['text'])
            n,change,_,_=prepare_panel.recalc(a,b,order,experiment)
            feat=disclosures.compare(a['text'],b['text'])[0]
            sig=djia_signal.pair_signal(a['text'],b['text'])
            m=window(issuer,b['filed'],key)
            require(m is not None,'Incomplete price history or immature target for '+key)
            elig=int(label!='review' and n>=4)
            q=dict(case=key,ticker=issuer,filed=b['filed'],label=label,
                   event=int(label=='yes') if label!='review' else '',
                   financial_anchor=fin if label!='review' else '',
                   novelty=experiment.cosine_distance(a['words'],b['words']),
                   content_order=change if elig else '',eligible=elig,t=sig['t'],realized_w=sig['realized_w'],
                   base=m['fv63'],level=m['medium'],excess=m['short'],end_short=m['end_short'],end_main=m['end_main'],fallback=0)
            for rule in ('Blend','Year','Robust'):
                def shift(prefix):
                    x=m[prefix+'v63']
                    return {'Blend':(m[prefix+'v252']-x)/2,'Year':m[prefix+'v252']-x,
                            'Robust':math.sqrt(x*m[prefix+'med252'])-x}[rule]
                q['level_'+rule]=shift('f')
                q['excess_'+rule]=shift('f')-shift('m')
            panel.append(q); market_rows.append(m); text_rows.append(dict(case=key,**feat))
            words[key]=sum(len(t['text'].split()) for t in (a,b))
    require(not decisions and panel, 'Unused decision or empty panel')
    if gaps: save(dest/'excluded.csv',gaps)
    last=max(q['filed'] for q in panel)
    grid=[]
    for day in days[bisect_left(days,'2021-02-01'):-63:21]:
        if day>=last: break
        for ticker in sorted(by):
            g=window(ticker,day,ticker+'@'+day)
            if g is not None: grid.append(g)
    require(grid,'No complete training grid')
    for name,rows in [('panel',panel),('market',market_rows),('text',text_rows),('grid',grid)]:
        save(dest/(name+'.csv'),rows)
    return words

def dow(source,dest):
    original=source/ENGINE/'inputs'
    records=unique(read(original/'sources.csv'),'document')
    register=unique(read(source/'batch/results/programme_cases.csv'),'case')
    docs={}
    for key,r in records.items():
        p=within(source,r['file'])
        require(hashlib.sha256(p.read_bytes()).hexdigest()==r['text_sha256'],'Source changed')
        docs[key]=p.read_text(encoding='utf-8-sig')
    words={}; comparisons=[]
    for row in read(original/'panel.csv'):
        case=row['case']
        t,x,y=case.split('-')
        a,b=docs[t+'-'+x],docs[t+'-'+y]
        candidates=read(within(source,register[case]['review_folder']+'/candidates.csv'))
        flag=evidence(row['label'],candidates,a,b)
        if row['label']!='review':
            require(flag==int(row['financial_anchor']),'Anchor feature mismatch')
        feats=disclosures.compare(a,b)[0]
        comparisons.append(dict(case=case,**feats))
        words[case]=len(a.split())+len(b.split())
    require(len(docs)==150 and len(words)==119,'Wrong archive')
    print('Verified 150 extracts, all retained candidate anchors and 119 document comparisons.')
    save(dest/'text.csv',comparisons)
    # Preserve the historical heading features and class assignments as inputs.
    (dest/'panel.csv').write_bytes((original/'panel.csv').read_bytes())
    market.R=dest.parent
    market.make(source,dest)
    return words

def policies(panel,word_counts,output):
    ranked=priority.screens(priority.columns())
    rows=[]
    for r in ranked:
        if r['filed']<'2025':continue
        cost=int(word_counts[r['case']])
        require(cost>0,'Invalid reading cost')
        rows.append(dict(case=r['case'],filed=r['filed'],label=r['label'],words=cost,price=r['price'],
                         original=r['original'],score=r['independent_text'],volume_rank=r['change_volume'],
                         longest=cost,shortest=-cost,fifo=0))
    require(rows,'Include arrivals after December 2024')
    measured=[]
    for method in ('score','price','volume_rank','original','fifo','longest','shortest'):
        for cap in (1,2,3):
            for mode in ('slots_only','slots_and_words','words_only'):
                selection,cost=queue_check.choose(rows,method,cap,mode)
                tally=collections.Counter(x['label'] for x in rows if x['case'] in selection)
                measured.append(dict(method=method,budget=20*cap,mode=mode,arrivals=len(rows),chosen=len(selection),
                                     yes=tally['yes'],review=tally['review'],words=cost))
    save(output/'policies.csv',measured)
    return [r for r in measured if r['mode']=='slots_and_words' and r['budget']==40]

def run(folder,counts):
    p=folder/'inputs'
    for mod in (disclosures,priority,forecasts):
        mod.R=folder
    rows=replay.inputs(p/'panel.csv')
    selected=policies(rows,counts,folder)
    preds=replay.forecast(rows)
    require(preds,'No mature history. Use more years and both yes and no.')
    save(p/'reference.csv',preds)
    # Parameterize inventory size without changing the original forecast equations.
    def scores(_out):
        chosen=priority.screens(priority.columns())
        return {r['case']:r for r in chosen},None
    forecasts.make=scores
    for window in ('1_21','22_63'):
        dates={r['filed'][:4] for r in preds if r['window']==window}
        require({'2025','2026'}<=dates and min(dates)<'2025','Need scored filings before 2025 and in 2025 and 2026.')
    forecasts.run(folder)
    trials=read(folder/'forecasts.csv')
    result={'labels':dict(collections.Counter(r['label'] for r in rows)),'reading_budget':selected}
    for k,w,rule,price in [('short','1_21','Robust','win126'),('medium','22_63','Q','multi')]:
        z=[r for r in trials if r['window']==k]
        ref=unique([r for r in preds if r['window']==w and r['rule']==rule],'case')
        require(len(z)==len(ref) and all(r['latest_training']<r['filed'] for r in z),'Mismatched cases or late outcomes')
        scores={m:100*st.fmean(abs(float(r['actual'])-float(ref[r['case']][m])) for r in z) for m in replay.MODELS}
        for m in (price,price+'_event20'):
            scores[m]=100*st.fmean(abs(float(r['actual'])-float(r[m])) for r in z)
        result[k]={'n':len(z),'mae_pp':scores}
    (folder/'summary.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(result,indent=2))


def main():
    if not __debug__:raise SystemExit('Run without -O')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['demo','run','dow'])
    parser.add_argument('output',type=Path,help='New local directory. Keep generated files private.')
    parser.add_argument('--source',type=Path)
    a=parser.parse_args()
    if a.mode!='demo' and not a.source:parser.error('--source is required')
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    dest=out/'inputs';dest.mkdir()
    if a.mode=='demo':
        from simulation import create
        a.source=out/'synthetic'
        create(a.source)
    counts=(dow if a.mode=='dow' else fresh)(a.source.resolve(),dest)
    run(out,counts)

if __name__=='__main__':
    main()
