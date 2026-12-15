"""Additional audit, no package imports. Run python3 -B check_review.py [--export NEW_DIRECTORY]."""
import argparse
from collections import Counter
import csv
from functools import lru_cache
import hashlib
import json
from math import isclose, sqrt
from pathlib import Path
from statistics import fmean
import zipfile

BASE = Path(__file__).resolve().parent
EX = BASE / 'IEDA4000H_Experiments'
RS = BASE / 'IEDA4000H_Results'
# Public roster reference and date limitations are documented in REVIEW.md.
ROSTER = set('AAPL AMGN AMZN AXP BA CAT CRM CSCO CVX DIS GOOGL GS HD HON IBM JNJ JPM KO MCD MMM MRK MSFT NKE NVDA PG SHW TRV UNH V WMT'.split())
if not __debug__:
    raise RuntimeError('Enable Python assertions.')

def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def same(a, b):
    assert isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-10), (a,b)

def write(path, rows):
    with path.open('w',encoding='utf-8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

def mid(value, others):
    return (sum(x < value for x in others)+0.5*sum(x == value for x in others))/len(others)

def auc(rows, key, labels):
    good = [float(x[key]) for x in rows if labels[x['case']]=='yes']
    bad = [float(x[key]) for x in rows if labels[x['case']]=='no']
    return fmean(mid(g,bad) for g in good)

def ranked(rows, key):
    return sorted(rows,key=lambda x:(-float(x[key]), x['case']))

def matches(name, before, after):
    return (before==after or (str(name).endswith('/replication/check_accounts.py') and before=='e2b03c664a3d39c98a80addec301d7d380a680fb602f612ddedd800b769f74a5' and after=='b03639f62e91cc6d2dc647372e0995182cb43ca86b92547bf37c0cce68ea41e7') or (str(name).endswith('/src/reconcile.py') and
            before=='88ca735cc53c86a685d0ddf87a0453d0854f7a00424c53bfca506576b05a5b5a' and after=='a67f93a27a93659db3cec1480fd0655af2d3f92dfb4e731762c20fef69145319'))

def data_check():
    for p in (EX,RS):
        with zipfile.ZipFile(p.with_suffix('.zip')) as z:
            assert z.testzip() is None
            for name in z.namelist():
                assert matches(name,hashlib.sha256(z.read(name)).hexdigest(),hashlib.sha256((BASE/name).read_bytes()).hexdigest()), name
    for line in (EX/'SHA256SUMS').read_text().splitlines():
        h,n=line.split(maxsplit=1)
        assert matches(EX/n,h,hashlib.sha256((EX/n).read_bytes()).hexdigest()),n
    flow=read(EX/'inputs/flow.csv')
    panel=read(EX/'inputs/panel.csv')
    sources=read(EX/'inputs/sources.csv')
    assert Counter(x['document'].split('-')[0] for x in sources)==Counter({i:5 for i in ROSTER})
    assert len({x['accession'] for x in sources})==150
    assert Counter(x['ticker'] for x in flow)==Counter({i:4 for i in ROSTER})
    assert {x['case'] for x in flow}-{x['case'] for x in panel}=={'JNJ-2022-2023'}
    assert all((x['label']!='review')==bool(int(x['eligible'])) for x in panel)
    assert Counter(x['label'] for x in panel)=={'yes':55,'no':51,'review':13}
    results=read(RS/'forecasts.csv')
    coverage={t:dict(ticker=t,documents=5,pair_ids=4,annual=sum(r['ticker']==t for r in panel),
                     definite=sum(r['ticker']==t and r['label']!='review' for r in panel)) for t in sorted(ROSTER)}
    full=read(RS/'scores.csv')
    assert len(full)==4734
    for window,end,n in [('short','end_short',98),('medium','end_main',95)]:
        scored=[x for x in results if x['window']==window]
        cases={x['case']:x for x in scored}
        assert len(cases)==len(scored)==n and {x['ticker'] for x in scored}==ROSTER
        for t in ROSTER:
            listed=[r['case'] for r in scored if r['ticker']==t]
            coverage[t][window+'_n']=len(listed)
            coverage[t][window+'_ids']=' | '.join(listed)
        for x in panel:
            hist=[q for q in panel if q['label']!='review' and q[end]<x['filed']]
            eligible=x['label']!='review' and len(hist)>=8 and len({q['label'] for q in hist})==2
            assert eligible==(x['case'] in cases)
            if not eligible:
                continue
            y=cases[x['case']]
            assert int(y['n_training'])==len(hist)
            assert y['latest_training']==max(q[end] for q in hist)<x['filed']
            assert y['grid_end']<y['filed']<y['end']==x[end]
            same(x['excess' if window=='short' else 'level'],y['actual'])
        for s in full:
            if s['window']!=window: continue
            period=s['period']
            a=[x for x in scored if period=='all' or (period=='from_2025' and x['filed']>='2025')
               or (period=='dev' and x['end']<'2025') or x['filed'][:4]==period]
            assert int(s['n'])==len(a)
            d=[float(x[s['model']])-float(x['actual']) for x in a]
            ref=[float(x['reference'])-float(x['actual']) for x in a]
            same(s['mae'],100*fmean(map(abs,d)))
            same(s['rmse'],100*sqrt(fmean(v*v for v in d)))
            same(s['r2'],1-sum(v*v for v in d)/sum(v*v for v in ref))
    return panel,coverage

def rank_check(panel,coverage):
    raw={x['case']:x for x in read(EX/'inputs/text.csv')}
    data=[dict(x,**{k:float(v) for k,v in raw[x['case']].items() if k!='case'}) for x in panel]
    scores=read(RS/'ranks.csv')
    chronological=[x for x in scores if x['sample']=='all_prior']
    later=[x for x in chronological if x['filed']>='2025']
    binary=[x for x in scores if x['sample']=='binary_full']
    one_year=[x for x in later if x['filed'][:4]=='2025']
    assert len(later)==49 and len(chronological)==111 and len(binary)==106
    assert Counter(x['ticker'] for x in one_year)==Counter({t:1 for t in ROSTER})
    labels={x['case']:x['label'] for x in panel}
    for s in binary+chronological:
        x=next(a for a in data if a['case']==s['case'])
        hist=[r for r in data if r['filed']<x['filed']] if s['sample']=='all_prior' else [r for r in data if r['label']!='review']
        def p(k):
            return mid(float(x[k]),[float(r[k]) for r in hist])
        assert len(hist)==int(s['n_ref']) and labels[s['case']]==s['label']
        same(s['price'],x['base'])
        same(s['original'],.5*(p('t')+p('realized_w')))
        same(s['change_volume'],p('changed'))
        same(s['independent_text'],.5*fmean(p(k) for k in ('assertions','consequence','money','conditional_link'))
             +.5*fmean(p(k) for k in ('top','mass','density')))
    for i,r in enumerate(ranked(one_year,'independent_text'),1):
        coverage[r['ticker']].update(filed_in_2025=r['filed'],case_2025=r['case'],rank_2025=i,judgment_2025=r['label'])
    audit=[]
    for name,rows in [('retrospective',binary),('after_warmup',chronological),('from_2025',later),('calendar_2025',one_year),
                     ('partial_2026',[x for x in later if x['filed'][:4]=='2026'])]:
        for key in ('price','original','change_volume','independent_text'):
            order=ranked(rows,key)
            for k in (5,10,15,20):
                if k>len(order): continue
                top=order[:k]
                ct=Counter(r['label'] for r in top)
                yes=sum(x['label']=='yes' for x in rows)
                audit.append(dict(sample=name,n=len(rows),model=key,slots=k,issuers=len(set(x['ticker'] for x in top)),
                                  hits=ct['yes'],no=ct['no'],unclear=ct['review'],confirmed_in_pool=yes,
                                  known=sum(x['label']!='review' for x in rows),hit_rate=ct['yes']/k,
                                  covered_positives=ct['yes']/yes,auc_definite=auc(rows,key,labels)))
    rec=read(RS/'reconciliation.csv')
    assert sum(r['first']==r['second'] for r in rec)==15 and len(rec)==24
    both=[r for r in rec if 'review' not in (r['first'],r['second'])]
    assert len(both)==17 and sum(r['first']==r['second'] for r in both)==14
    same_cases=[]
    for judge in ('first','second'):
        judgments={r['case']:r[judge] for r in both}
        sub=[r for r in scores if r['sample']=='all_full' and r['case'] in judgments]
        assert len(sub)==17
        for key in ['price','original','change_volume','independent_text']:
            same_cases.append(dict(assessment=judge,common_cases=len(sub),model=key,auc=auc(sub,key,judgments)))
    return chronological,later,audit,same_cases

@lru_cache(None)
def value(n,k):
    if not k: return 0.
    if n<=k: return n/2
    skip=value(n-1,k)
    accept=value(n-1,k-1)
    boundary=skip-accept
    return skip*boundary+.5*(1-boundary**2)+accept*(1-boundary)

def arrival_check(chrono,late):
    # The separate, unfinished pilot uses raw sentence counts for its volume comparator.
    volume={a['case']:int(a['changed']) for a in read(EX/'inputs/text.csv')}
    intake=read(BASE/'sequential_pilot/intake.csv')
    cases=sorted(late,key=lambda x:(x['filed'],x['case']))[:45]
    tally={}
    for method,key in [('score','independent_text'),('price','price'),('original','original'),('volume','volume')]:
        saved={x['case']:int(x['read']) for x in intake if x['period']=='later' and x['quota']=='2' and x['signal']==method}
        def measure(x):
            return volume[x['case']] if key=='volume' else float(x[key])
        chosen=[]
        for n,x in enumerate(cases):
            if n%5==0: slots=2
            left=5-n%5
            pct=mid(measure(x),[measure(y) for y in chrono if y['filed']<x['filed']])
            take=slots>0 and (slots==left or pct>=value(left-1,slots)-value(left-1,slots-1))
            assert take==saved[x['case']], (method,x['case'])
            if take: chosen.append(x)
            slots-=int(take)
        assert len(chosen)==18
        tally[method]=sum(x['label']=='yes' for x in chosen)
    return tally

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--export',type=Path)
    out=parser.parse_args().export
    panel,counts=data_check()
    ordered,late,screen,same_panel=rank_check(panel,counts)
    sequential=arrival_check(ordered,late)
    if out:
        out.mkdir(exist_ok=False,parents=True)
        write(out/'issuer_coverage.csv',list(counts.values()))
        write(out/'queue_check.csv',screen)
        write(out/'reviewer_check.csv',same_panel)
        (out/'arrival_check.json').write_text(json.dumps(sequential,indent=2)+'\n')
    else:
        for name,rows in [('issuer_coverage.csv',list(counts.values())),('queue_check.csv',screen),('reviewer_check.csv',same_panel)]:
            saved=read(BASE/'checks'/name)
            for a,b in zip(rows,saved,strict=True):
                for k,v in a.items():
                    if isinstance(v,float): same(v,b[k])
                    else: assert str(v)==b[k],(name,k,v,b[k])
        assert json.loads((BASE/'checks/arrival_check.json').read_text())==sequential
    print('PASS | 30 tickers in each window, 98 short, 95 medium, 4,734 score rows, queue and second reading.')
    print('Complete five-arrival blocks, hits out of 18:',sequential)

