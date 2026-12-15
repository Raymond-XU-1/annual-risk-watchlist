"""Reproduce the entire local comparison or verify the stored results."""
import shutil,statistics,hashlib
from rescore import *
from ledger import CUT
OUT=D/'output'
def blocks(group):
    blocks=[];end=''
    for x in sorted(group,key=lambda r:r['start']):
        if x['start']>end:blocks.append([])
        blocks[-1].append(x);end=max(end,x['end'])
    return blocks
def paired(blocks,delta):
    ds=[sum(delta[x['ticker']] for x in group) for group in blocks]
    obs=abs(sum(ds))
    return sum(abs(sum(d*s for d,s in zip(ds,signs)))>=obs-1e-12 for signs in itertools.product((-1,1),repeat=len(ds)))/2**len(ds)
def gain(r,s):
    assert sum(r)>0
    return float((1-sum(s)/sum(r))*100)
def analyse(rec,out):
    scores=[];omitted=[];diffs=[];diagnostics=[]
    for task,h,anchor in sorted(set((v['task'],v['window'],v['anchor']) for v in rec)):
        sample=[x for x in rec if (x['task'],x['window'],x['anchor'])==(task,h,anchor)]
        assert len(sample)==len({x['ticker'] for x in sample})==(9 if h=='first' else 7)
        meta=dict(task=task,window=h,anchor=anchor,metric='Brier' if task.startswith('spike') else 'MAE_pp')
        def err(z,m):
            return loss(task,z[m],z['actual'])
        for r in sample:
            diffs.append(dict(**meta,ticker=r['ticker'],decision_match=r['decision_match'],coding_match=r['coding_match'],
                **{m:err(r,m) for m in ('reference',*METHODS)},local_minus_original=err(r,'local')-err(r,'original'),range_pp_or_brier=max(err(r,m) for m in NAMES)-min(err(r,m) for m in NAMES)))
        for scope,key,match in [('all',None,None),('agree','decision_match',1),('split','decision_match',0),('coding_split','coding_match',0)]:
            data=[x for x in sample if not key or x[key]==match]
            ref=[err(r,'reference') for r in data]
            b=blocks(data);n=len(data)
            assert n and sum(ref)>0
            if scope=='all':
                individual=[[err(r,m) for m in NAMES] for r in data]
                diagnostics.append(dict(**meta,n=n,price_loss=statistics.mean(ref),
                    strongest_if_chosen_after_outcomes=gain(ref,[min(z) for z in individual]),weakest_if_chosen_after_outcomes=gain(ref,[max(z) for z in individual]),
                    blocks=' / '.join(','.join(x['ticker'] for x in group) for group in b)))
            for m in METHODS:
                pred=[err(r,m) for r in data];delta={r['ticker']:x-y for r,x,y in zip(data,ref,pred)}
                loo={}
                if scope=='all':
                    for kind,excluded in [('issuer',[[z] for z in data]),('block',b)]:
                        for group in excluded:
                            drop=','.join(v['ticker'] for v in group)
                            pos=[i for i,r in enumerate(data) if r not in group]
                            if not pos:continue
                            pct=gain([ref[i] for i in pos],[pred[i] for i in pos])
                            omitted.append(dict(**meta,method=m,unit=kind,dropped=drop,n=len(pos),gain_pct=pct))
                            loo.setdefault(kind,[]).append((pct,drop))
                def span(k):
                    if k not in loo:return ('','','')
                    low,who=min(loo[k]);high=max(loo[k])[0]
                    return low,high,who
                low,high,worst=span('issuer');blo,bhi,when=span('block')
                av=statistics.mean
                scores.append(dict(**meta,scope=scope,method=m,n=n,reference=av(ref),loss=av(pred),gain_pct=gain(ref,pred),saved=av(ref)-av(pred),
                    wins=sum(v>1e-12 for v in delta.values()),ties=sum(abs(v)<=1e-12 for v in delta.values()),
                    blocks=len(b),two_sided_block_flip=paired(b,delta),drop_one_low=low,drop_one_high=high,drop_for_low=worst,drop_block_low=blo,drop_block_high=bhi,drop_block_for_low=when))
    write(out/'scores.csv',scores);write(out/'deletions.csv',omitted);write(out/'case_losses.csv',diffs)
    write(out/'bounds.csv',diagnostics)
    return scores,diagnostics
def check():
    from make import process
    process(True,True)
def write_json(path,obj):path.write_text(json.dumps(obj,indent=2,allow_nan=False,ensure_ascii=False)+'\n')
def calculate(out):
    items,a,b,agreement=compare(out)
    records=rescore(items,a,b)
    write(out/'matched_cases.csv',records)
    scores,diag=analyse(records,out)
    # Check the separate legacy implementation for both local readings.
    for folder,name in [(out/'first_month','local'),(R/'comparison/fiscal_check','prior')]:
        ref=index(folder/'matched.csv','rule')
        for method,role in [('original','conditional'),(name,'second')]:
            r=next(x for x in scores if x['task']=='relative' and x['method']==method and x['scope']=='all')
            close(ref[role]['mae'],r['loss']);close(ref[role]['price_mae'],r['reference'])
    pending=[r for r in rows(HERE/'windows/calendar.csv') if r['ticker'] in items]
    actual={(r['ticker'],r['window']) for r in pending}
    expected={(t,w) for t,x in items.items() if t!='HD' for w in ('1–21','22–63') if not x['short' if w=='1–21' else 'later']}
    assert actual==expected and len(actual)==4
    assert all(x['through']==CUT and x['eligible']=='pending' and x['scheduled_close']>CUT for x in pending)
    assert len(diag)==47 and len(scores)==47*4*len(METHODS)
    label_counts=collections.Counter(x['local'] for x in items.values())
    meta=dict(readings=len(items),local_counts=dict(label_counts),anchors=sum(x['anchors'] for x in items.values()),
        codes=len(rows(D/'coding.csv')),issuer_pairs=len(items)-1,short_n=sum(x['short'] for x in items.values()),later_n=sum(x['later'] for x in items.values()),
        unanimous=sum(x['unanimous'] for x in items.values()),strict=sum(x['strict'] for x in items.values()),
        matched_predictions=len(records),method_runs=len(records)*len(METHODS),settings=len(diag),score_rows=len(scores),cut=CUT,packet_lock=digest(D/'locked.sha256'))
    assert meta['anchors']==2*meta['codes'] and meta['short_n']==9 and meta['later_n']==7
    write_json(out/'desk.json',dict(meta=meta,readings=list(items.values()),agreement=agreement,
        scores=[x for x in scores if x['scope']=='all'],pending=pending))
    print('Verified local readings, comparisons and original predictions.',meta)
def locked_files(root):
    files=[D/n for n in ['rescore.py','compare_readings.py','evaluate.py','locked.sha256']]+[F/'src/second_reader.py',E/'src/targets2b.py',E/'src/cases2b.py',R/'readings/frozen.sha256',R/'readings/answers.csv',R/'readings/passages.csv',F/'output/eligibility.csv',E/'output/forecasts.csv',E/'output/filings.csv',HERE/'windows/calendar.csv']
    m={str(f.relative_to(P)):digest(f) for f in files}
    m.update({str((OUT/f.relative_to(root)).relative_to(P)):digest(f) for f in sorted(root.rglob('*')) if f.is_file() and f.name!='.DS_Store'})
    return m
def run(fresh=False):
    check()
    if fresh:
        with tempfile.TemporaryDirectory() as z:
            temp=Path(z)
            calculate(temp)
            if '--create' in sys.argv:
                assert not OUT.exists() and not (D/'outputs.json').exists()
                shutil.copytree(temp,OUT)
                write_json(D/'outputs.json',locked_files(OUT))
            else:
                from replay import compare as same
                for f in temp.rglob('*'):
                    if f.is_file():same(f,OUT/f.relative_to(temp))
    hashes=json.loads((D/'outputs.json').read_text())
    assert hashes==locked_files(OUT),'Changed local input or calculation'
    return json.loads((OUT/'desk.json').read_text())
if __name__=='__main__':
    if not __debug__:raise SystemExit('Enable assertions')
    run(True)

