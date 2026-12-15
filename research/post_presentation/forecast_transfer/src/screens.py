"""Targeted AI-assisted screening of the 2026 filing-year transfer cohort.
Line references are 1-based in the normalized local extracts. Pairs do not enter training.
"""
from pathlib import Path
import re,sys,runpy,contextlib,io,csv,tempfile
from archive import sha,write
# issuer, decision, subject, prior line, later line, rationale. A screen is not exhaustive adjudication.

# The input contains annotations and passages. Supply it locally.
from pathlib import Path as _InputPath
import json as _input_json
import os as _env
judgments = _input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'screens_judgments.json').read_text(encoding='utf-8'))
def run(project,source,output):
    terms=runpy.run_path(str(project/'batch/results/agent_evidence_20261123/experiment.py'))['TERMS']
    check=runpy.run_path(str(project/'skills/filing-risk-review/check_evidence.py'))['check']
    documents={x['id']:x for x in csv.DictReader(open(source/'sources.csv'))}
    links={x['ticker']:x for x in csv.DictReader(open(output/'eligibility.csv')) if x['filed']>='2026' and x['status']=='verified pair'}
    final=[]
    def excerpt(key,pos):
        f=source/'sections'/(key+'.txt')
        assert sha(f.read_bytes())==documents[key]['text_sha']
        a=pos.split('-')
        return f,'\n'.join(f.read_text().splitlines()[int(a[0])-1:int(a[-1])])
    for line in judgments.splitlines():
        t,decision,topic,a,b,why=line.split('|')
        x=links[t]
        f,u=excerpt(x['previous'],a);g,v=excerpt(x['case'],b)
        # Input passages have already been narrowed by the local analyst.
        # Check the declared lines AND the full documents before using them.
        evidence = {q['case']: q for q in csv.DictReader(
            open(_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'screen_spans.csv', encoding='utf-8-sig'))}
        candidate = evidence[x['case']]
        assert candidate['decision']==decision
        assert candidate['earlier_anchor'] in u and candidate['later_anchor'] in v
        u, v = candidate['earlier_anchor'], candidate['later_anchor']
        u=u.strip();v=v.strip()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);write(d/'candidates.csv',[dict(risk=topic,decision=decision,earlier_anchor=u,later_anchor=v,reason_en=why)])
            (d/'review.md').write_text(why)
            with contextlib.redirect_stdout(io.StringIO()):check(f,g,d)
        def has(pattern):return int(decision=='yes' and bool(pattern.search(v) if hasattr(pattern,'search') else re.search(pattern,v,re.I)))
        final.append(dict(case=x['case'],prior=x['previous'],decision=decision,risk=topic,prior_lines=a,later_lines=b,
            earlier_anchor=u,later_anchor=v,reason_en=why,yes=int(decision=='yes'),unresolved=int(decision=='review'),fin=has(terms),
            amount=has(r'[$€£]\s*\d|\d+(\.\d+)?\s*(million|billion|thousand|%)'),
            adverse=has(r'\b(loss(es)?|costs?|declin\w*|lower|decreas\w+|harm\w*|advers\w*|reduc\w*|negativ\w*|expens\w*|impair\w*|penalt\w*|charg\w*)\b')))
    assert len(final)==len(set(i['case'] for i in final))==len(links)==30
    write(output/'screens.csv',final)
    print(len(final),'AI-assisted screens;',2*len(final),'exact matches')
if __name__=='__main__':run(*map(Path,sys.argv[1:]))

