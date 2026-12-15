"""Build a separate Codex evidence archive from reviewed sentence references."""
from pathlib import Path
import csv,io,sys,hashlib,runpy,contextlib
import read_pairs as rp

def build(project,dest):
    rp.setup(project)
    parsed=list(csv.DictReader((rp.root/'decisions.psv').read_text().splitlines(),delimiter='|'))
    dest.mkdir(parents=True,exist_ok=False)
    rows=[];checks=[];summaries=[]
    checker=runpy.run_path(str(project/'skills/filing-risk-review/check_evidence.py'))['check']
    for cid,rec in rp.cases.items():
        p=dest/rec['case'];p.mkdir()
        (f,s),(g,t)=rp.sources(cid)
        a,b,r=rp.scan(cid)
        data=[];extra=[]
        for x in parsed:
            if x['id']!=cid:continue
            i,j=int(x['a']),int(x['b'])
            e,v=a[i][1],b[j][1]
            data.append(dict(risk=x['risk'],decision=x['decision'],earlier_anchor=e,later_anchor=v,reason_en=x['reason']))
            extra.append('### '+x['risk']+' ('+x['decision']+')\n\n'+x['reason']+'\n\nSearch terms include '+x['search']+'. See earlier line '+str(a[i][0])+' and later line '+str(b[j][0])+'.')
            rows.append(dict(id=cid,case=rec['case'],early_line=a[i][0],late_line=b[j][0],search=x['search'],**data[-1]))
        assert data and all(z['earlier_anchor'] in s and z['later_anchor'] in t for z in data)
        label=next(k for k in ['yes','review','no'] if any(v['decision']==k for v in data))
        n={k:sum(z['decision']==k for z in data) for k in ['yes','no','review']}
        rp.dump(p/'candidates.csv',data)
        (p/'filing_decision.txt').write_text(label+'\n')
        md=f"""# {rec['case']} | Third AI review
       
Filing dates {rec['earlier_filed']} and {rec['later_filed']}. [Earlier filing]({rec['earlier_SEC']}) and [later filing]({rec['later_SEC']}).

**{label.upper()}** | {n['yes']} Yes, {n['no']} No, {n['review']} Review candidates retained. One qualifying conversion suffices. Ambiguity takes precedence over a negative.

Both complete saved Item 1A extracts were compared computationally. The comparison segmented {len(a)} and {len(b)} text units, including headings and fragments. {len(r)} later units differed from all earlier strings ignoring case. Codex inspected selected candidate passages and related prior context. No prices entered this reading. Earlier project discussions exposed some cases and decisions. This is a targeted third AI assessment. It provides neither human validation nor exhaustive proof of absence. A No documents a search without a qualifying discovery. The evidence is limited to the two extracts and cannot date the first public announcement.

"""
        (p/'review.md').write_text(md+'\n\n'.join(extra)+'\n')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):checker(f,g,p)
        (p/'check.log').write_text(out.getvalue())
        checks.append(dict(case=rec['case'],early_hash=rp.digest(f.read_bytes()),late_hash=rp.digest(g.read_bytes()),
                          earlier_units=len(a),later_units=len(b),changed_strings=len(r),literal_anchors=len(data)*2,check=out.getvalue().splitlines()[0]))
        summaries.append(dict(id=cid,case=rec['case'],third=label,**n))
    assert len(rows)==len(parsed) and len(summaries)==24
    rp.dump(dest/'evidence.csv',rows)
    rp.dump(dest/'verification.csv',checks)
    rp.dump(dest/'third_AI.csv',summaries)
    fingerprint=''.join(rp.digest((dest/k).read_bytes())+'  '+k+'\n' for k in ('third_AI.csv','evidence.csv','verification.csv'))
    (dest/'SHA256SUMS').write_text(fingerprint)
    print('Checked',len(checks),'pairs and',len(rows)*2,'exact anchors.',rp.collections.Counter(x['third'] for x in summaries))
    print(fingerprint)
if __name__=='__main__':build(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))

