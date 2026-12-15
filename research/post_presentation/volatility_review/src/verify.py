"""Offline arithmetic audit with the Python standard library. No imports from the modelling code."""
import math, csv, sys, hashlib, json, argparse
from pathlib import Path
from statistics import mean
from datetime import date,timedelta
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
def records(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def validate(project,out):
    if not __debug__:raise RuntimeError('Disable -O before running this file')
    def table(name):return records(out/(name+'.csv'))
    def check(x,y):assert abs(float(x)-float(y))<1e-8,(x,y)
    meta=json.loads((out/'checks.json').read_text())
    for category,base in [('price_history',project/'research/local_inputs'),('tables',project/'post_presentation/decision_study/data'),('option_inputs',ROOT/'local_inputs')]:
        for name,expected in meta[category].items():assert digest(base/name)==expected,name
    texts={}
    for src in records(project/'post_presentation/evidence_lab/inputs/sources.csv'):
        p=project/src['file']
        assert digest(p)==src['text_sha256']
        texts[src['document']]=p.read_text(encoding='utf-8-sig')
    def sources(k):
        issuer,a,b=k.split('-')
        return texts[issuer+'-'+a],texts[issuer+'-'+b]
    cases=table('adjudication');issues=table('evidence')
    assert len(texts)==150 and len(cases)==22 and len(issues)==43
    for r in cases:
        k=r['case'];sub=out/'adjudications'/k
        items=records(sub/'candidates.csv')
        rows=[x for x in issues if x['case']==k]
        assert len(items)==len(rows)==int(r['issues'])
        assert all(all(t[q]==i[q] for q in i) for t,i in zip(rows,items))
        assert r['alternative']==(sub/'filing_decision.txt').read_text().strip()
        assert r['alternative']==next(c for c in ['yes','review','no'] if any(z['decision']==c for z in items))
        for x in rows:
            for ix,(quote,line) in enumerate([('earlier_anchor','prior_line'),('later_anchor','later_line')]):
                body=sources(k)[ix]
                assert x[quote] and x[quote] in body
                assert int(x[line])==1+body.count('\n',0,body.index(x[quote]))
    assert sum(r['first']!=r['alternative'] for r in cases)==7
    assert all(x['original_close']<x['filed']<x['updated_close']<x['start_long']<x['end_long'] for x in table('origin_check'))
    assert len(table('origin_check'))==1883
    assert all(r['last_mature']<r['cutoff']<=r['origin'] for r in table('price_timing'))
    pred=table('predictions')
    assert len(pred)==len({(x['task'],x['case'],x['mode']) for x in pred})==588
    for x in pred:
        cut=x['origin']
        if x['mode']=='gap30':cut=(date.fromisoformat(cut)-timedelta(days=30)).isoformat()
        if x['mode']=='frozen':cut=min(cut,'2025-01-01')
        assert x['last_text_target']<cut
    def losses(group,model):
        return [100*abs(float(x[model])-float(x['actual'])) for x in group]
    stats=table('scores');n=0
    for x in stats:
        a=x['subset']
        g=[r for r in pred if r['task']==x['task'] and r['mode']==x['training'] and
          (a=='all' or r['filed'][:4]==a or r['quarter']==a or r['original']==a or
           (a=='definite' and r['original']!='review') or
           (a=='vix_ge20' and float(r['previous_vix'])>=20) or (a=='vix_lt20' and float(r['previous_vix'])<20))]
        assert len(g)==int(x['n'])
        if a=='all':assert len(g)==49 and len(set(r['ticker'] for r in g))==30
        err=losses(g,x['method']);base=losses(g,'reference')
        check(mean(err),x['mae']);check(math.sqrt(mean(t*t for t in err)),x['rmse'])
        check(1-sum(k*k for k in err)/sum(k*k for k in base),x['r2'])
        if x['task']!='short':
            ratios=[(float(z['actual'])/float(z[x['method']]))**2 for z in g]
            check(mean(v-1-math.log(v) for v in ratios),x['qlike'])
        n+=1
    assert n==1968
    gate=table('conditional_rows')
    for r in gate:
        p=float(r['incumbent']);e=float(r['incumbent_events']);w=float(r['weight'])
        if r['rule']=='lt20':assert w==int(float(r['previous_vix'])<20)
        check(r['proposed'],(1-w)*p+w*e)
    for x in table('conditional_diagnostics'):
        g=[r for r in gate if r['rule']==x['rule'] and r['training']==x['training'] and x['subset'] in ('all',r['filed'][:4])]
        check(x['mae'],mean(losses(g,'proposed')))
        check(x['gain_pp'],mean(losses(g,'incumbent'))-float(x['mae']))
    for file,spec,keys in [('later_price','anchor',['task']),('calibration','all',['task','training','method'])]:
        detail=table('later_price_predictions' if file=='later_price' else 'calibration_rows')
        if spec=='anchor':
            assert len(detail)==94 and all(r['last_grid_target']<r['information_cut']<r['start'] for r in detail)
            assert len(table('later_price_gaps'))==13
        for x in table('later_price_scores' if file=='later_price' else 'calibration'):
            g=[r for r in detail if all(r[a]==x[a] for a in keys) and (spec=='all' or x['anchor'] in ['all',r['anchor']])]
            check(x['mae'],mean(losses(g,x['method' if spec=='anchor' else 'model'])))
    draws=table('placebo_draws');q=table('quote_randomizations')
    assert len(draws)==24000 and len(q)==8000
    for x in table('placebo'):
        items=[r for r in draws if r['task']==x['task'] and r['shuffle_within']==x['shuffle_within'] and r['model']==x['comparison']]
        assert len(items)==2000 and sum(float(r['gain_pp'])>=float(x['actual_gain_pp'])-1e-12 for r in items)==int(x['exceed'])
    for x in table('quote_controls'):
        if x['rule'] not in ('always','lt20'):continue
        items=[r for r in q if all(x[k]==r[k] for k in ['task','shuffle_within'])]
        assert len(items)==2000
        for c,d in [('single_tail',x['rule']),('family_tail','best')]:
            check(x[c],(1+sum(float(r[d])>=float(x['increment'])-1e-12 for r in items))/2001)
    recon=table('corrected_cost/cost_reconciliation')
    assert len(recon)==49 and sum(int(r['delta'])!=0 for r in recon)==10
    wc={r['case']:sum(len(t.split()) for t in sources(r['case'])) for r in recon}
    assert all(wc[r['case']]==int(r['corrected_count']) for r in recon)
    jobs=table('corrected_cost/budget_assignments')
    for row in table('corrected_cost/budget_checks'):
        if row['capacity_pct']!='40' or row['judgment']!='label':continue
        active=[x for x in jobs if x['method']==row['method'] and x['mode']==row['mode']]
        assert len(active)==int(row['selected']) and sum(x['label']=='yes' for x in active)==int(row['yes'])
        assert sum(wc[x['case']] for x in active)==int(row['words_used'])
        if row['word_cap']:assert int(row['words_used'])<=int(row['word_cap'])
    print('PASS | 150 source hashes, 86 exact passages, 22 decisions, 588 dated forecasts, 1,968 scores, 32,000 shuffled curves, price diagnostics and corrected word costs.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=ROOT.parents[1])
    parser.add_argument('--output',type=Path,default=ROOT/'output')
    args=parser.parse_args();validate(args.project,args.output)

