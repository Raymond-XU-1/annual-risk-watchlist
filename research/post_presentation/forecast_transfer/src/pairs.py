"""Build text features only, with explicit eligibility and no price access."""
from pathlib import Path
import sys, csv, datetime as dt,json,hashlib
from archive import write,sha
import re
def run(project,source,out,leads):
    sys.path.insert(0,str(project/'post_presentation/djia30_review/IEDA4000H_Experiments/src'))
    from disclosures import compare,read,cond,past,hard,effect,firm
    records=read(Path(__file__).resolve().parents[1]/'inputs/edgar.csv')
    original={int(r['url'].split('/')[6]) for r in read(project/'post_presentation/evidence_lab/inputs/sources.csv')}
    assert len(original)==30 and not original.intersection({int(r['cik']) for r in records})
    available={r['id']:r for r in read(source/'sources.csv')}
    def doc(key):
        b=(source/'sections'/(key+'.txt')).read_bytes();assert sha(b)==available[key]['text_sha'];return b.decode()
    aud=[];rows=[];eligible={}
    for rec in sorted(records,key=lambda r:(r['filed'],r['ticker'])):
        if rec['filed']<'2023':continue
        t=rec['ticker'];k=t+'@'+rec['filed']
        prev=max(q['filed'] for q in records if q['cik']==rec['cik'] and q['filed']<rec['filed'])
        a=t+'@'+prev
        gap=(dt.date.fromisoformat(rec['filed'])-dt.date.fromisoformat(prev)).days
        reason='no current section' if k not in available else 'no prior section' if a not in available else 'nonannual' if not 250<=gap<=470 else 'verified pair'
        x=dict(case=k,ticker=t,filed=rec['filed'],previous=a,industry='utilities' if rec['sic'].startswith('49') else 'transport and communications',status=reason)
        aud.append(x)
        if reason!='verified pair':continue
        first,second=doc(a),doc(k)
        assert first!=second
        feats,lead=compare(first,second)
        rows.append(dict(case=k,**feats))
        if rec['filed']>='2026' and leads:
            # Preserve all changed sentences and closest lexical anchor for targeted review.
            eligible[t]=[a,k,[[int(j),s,int(ai),prior,round(float(score),3)] for score,j,s,ai,prior,*rest in lead]]
    assert len(aud)==144 and len({x['ticker'] for x in aud})==36
    write(out/'eligibility.csv',aud);write(out/'text.csv',rows)
    if leads:leads.write_text(json.dumps(eligible))
    print('Pairs',len(rows),'out of',len(aud),' | new screens',len(eligible))
if __name__=='__main__':run(*map(Path,sys.argv[1:]))

