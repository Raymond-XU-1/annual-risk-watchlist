"""Rebuild price observations and paired losses from raw adjusted closes using stdlib."""
from pathlib import Path
from statistics import mean,stdev
from functools import lru_cache
from bisect import bisect_left,bisect_right
import hashlib,math,csv,sys,json,subprocess
D=Path(__file__).resolve().parent
H=D.parent;POST=H.parent;P=POST.parent
W=D/'results';C=D/'challenge';F=POST/'fy2026_validation';T=POST/'forecast_transfer'
def rows(p):
    with p.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
@lru_cache(None)
def stock(p):
    a=rows(p);d={r['date']:float(r['adjusted_close']) for r in a}
    assert list(d)==sorted(d) and len(a)==len(d)
    return d
def value(seq,k):
    if k=='total':return stdev(seq)*math.sqrt(252)
    return math.sqrt(252*mean(x*x if x<0 else 0 for x in seq))
def audit():
    outputs=rows(W/'predictions.csv')
    assert len(outputs)==876 and len({r['case'] for r in outputs})==219
    old=P/'research/local_inputs';new=F/'inputs/prices'
    dates=sorted(set(stock(old/'SPY.csv'))|set(stock(new/'SPY.csv')))
    sources={x['case']:x['source'] for x in rows(POST/'decision_study/data/events.csv')+rows(F/'output/eligibility.csv')}
    checkset={};err=[]
    def cmp(a,b):
        e=abs(float(a)-float(b));assert e<1e-8,(a,b);err.append(e)
    for r in outputs:
        k=r['case'];sym=r['ticker'];g=r['cohort'];t=r['task'];h=r['origin']
        if g in ('Dow','FY26'):
            x=old/sources[k]
            if g=='FY26' and (new/sources[k]).exists():x=new/sources[k]
        else:x=T/'inputs'/('new_prices' if g=='Offcycle' else 'prices')/(sym+'.csv')
        v=stock(x)
        lo=bisect_left(dates,r['filed']);hi=bisect_right(dates,r['filed'])
        assert dates[hi+21]==r['start'] and dates[hi+62]==r['end']
        assert r['asof']==(r['filed'] if h=='later' else dates[hi+20])
        assert r['vix_end']==(dates[lo-1] if h=='later' else r['asof'])
        assert max(r['market_last'],r['dow_last'])<r['asof']<r['start']<r['end']<='2026-12-11'
        def span(a,b):return [math.log(v[dates[j]]/v[dates[j-1]]) for j in range(a,b)]
        f=span(hi+21,hi+63);assert len(f)==42
        cmp(value(f,t),r['actual'])
        cut=lo if h=='later' else hi+21
        obs=span(cut-63,cut);cmp((value(obs[-21:],t)+value(obs,t))/2,r['rolling'])
        if g=='History':assert r['events']==r['decision']==''
        else:assert r['events'] and r['decision']
        assert (k,t,h) not in checkset
        checkset[k,t,h]=r
    paired=rows(W/'paired.csv')
    for x in paired:
        task=x['task'];pop=x['sample']
        keep=[r for r in outputs if r['origin']=='refresh' and r['task']==task and
            (pop==r['cohort'] or pop=='Text' or pop=='Events' and r['cohort']!='History' or pop=='External' and r['cohort'] in ('Feb','Offcycle'))]
        assert len(keep)==int(x['n'])
        def pred(q,s):
            if s.startswith('filed_'):
                return float(checkset[q['case'],task,'later'][{'filed_events':'events','filed_text':'text','filed_blend':'published_blend','filed_model':'vix_model','filed_rolling':'rolling'}[s]])
            return float(q[s])
        def mae(method):return mean(abs(pred(z,method)-float(z['actual']))*100 for z in keep)
        a,b=mae(x['ref']),mae(x['model']);cmp(a,x['baseline_mae']);cmp(b,x['model_mae']);cmp((1-b/a)*100,x['mae_gain'])
    for x in rows(C/'tests.csv'):
        group=[z for z in rows(C/'trials.csv') if z['sample']==x['sample'] and z['variant']==x['variant']]
        assert len(group)==int(x['n'])
        for k,m in [('base','baseline_mae'),('gated','model_mae')]:cmp(100*mean(abs(float(r['actual'])-float(r[k])) for r in group),x[m])
    assert len(paired)==316
    receipt=dict(complete_pairs=219,issuers=len({r['ticker'] for r in outputs}),with_event_labels=len({r['case'] for r in outputs if r['decision']}),
        historical_extras=108,external_event_cases=55,origin_rows=len(outputs),paired_tests=len(paired),sensitivity_checks=23,checked_quantities=len(err),max_difference=max(err))
    assert receipt['issuers']==91 and receipt['with_event_labels']==111
    return receipt
def files():
    files=[*sorted(W.glob('*.csv')),*sorted(C.glob('*.csv')),*sorted(D.glob('*.py')),D/'DESIGN.md',D/'SUPPLEMENT.md',D/'design.sha256',D/'supplement.sha256',
        POST/'evidence_lab/output/judgments.csv',H/'local_run/outputs.json',POST/'risk_extensions/output/benchmark_cases.csv',
        POST/'risk_extensions/output/forecasts.csv',T/'inputs/text.csv',POST/'volatility_review/local_inputs/VIX_History.csv']
    return {str(f.relative_to(P)):digest(f) for f in files}
def load():
    proof=json.loads((D/'verified.json').read_text())
    assert proof['files']==files()
    assert proof['audit']==audit()
    return dict(meta=proof['audit'],gates=rows(C/'tests.csv'),cases=rows(C/'cases.csv'),allocations=rows(C/'allocations.csv'),
        comparisons=rows(W/'external_eight.csv'),aggregate=[x for x in rows(W/'paired.csv') if x['test'] in ('event','increment','timing','published_timing','plain_text','same_date')])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required.')
    if '--record' in sys.argv:
        with (D/'verified.json').open('x') as f:json.dump(dict(audit=audit(),files=files()),f,indent=2)
    if '--full' in sys.argv:
        for script in ('run.py','challenge.py'):
            subprocess.run([sys.executable,'-B',D/script],check=True)
    report=load()
    if '--out' in sys.argv:Path(sys.argv[sys.argv.index('--out')+1]).write_text(json.dumps(report))
    print('PASS independent price and loss checks.',report['meta'])

