"""Manual, purposefully selected public-record checks. These are not features."""
from datetime import date
from read_pairs import table, dump

# The input contains annotations and passages. Supply it locally.
from pathlib import Path as _InputPath
import json as _input_json
import os as _env
checks = _input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'timing_checks.json').read_text(encoding='utf-8'))
def run(project, rows, output):
    index={r['case']:r for r in table(project/'batch/results/programme_cases.csv')}
    data=[]
    for key,public,note,link,match in checks:
        r=next(r for r in rows if r['case']==key)
        old=r['label']=='yes'
        assert (old and r['filed']>='2025-01-01') or r['label']=='no'
        block=table(project/index[key]['review_folder']/'candidates.csv') if old else table(output/'exception_review.csv')
        assert any(match in (t['later_anchor'] if old else t['later_quote']) and (not old or t['decision']=='yes') for t in block)
        lead=(date.fromisoformat(r['filed'])-date.fromisoformat(public)).days
        assert lead>0
        meta=link.rsplit('/',1)[0]+'/' if 'sec.gov/Archives' in link else ''
        if meta:
            p=meta.split('/')[-2]
            meta+=p[:10]+'-'+p[10:12]+'-'+p[12:]+'-index.htm'
        data.append(dict(case=key,group='later original Yes' if old else 'earlier disputed No',
            public_by=public,annual_filed=r['filed'],calendar_days_at_least=lead,scope=note,earlier_source=link,
            earlier_filing_index=meta,annual_source=r['link']))
    # Deliberately conservative. Compare one documented event, never the entire 10-K.
    partial = set(_input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'timing_partial.json').read_text()))
    for r in data:
        r['match']='outside cohort' if r['group']=='earlier disputed No' else ('partial' if r['case'] in partial else 'same event')
        if r['case']=='AXP-2023-2024':r['earlier_filing_index']='https://www.sec.gov/Archives/edgar/data/4962/0000004962-24-000068-index.html'
    remaining = _input_json.loads((_InputPath(_env.environ['WATCHLIST_ANNOTATIONS']) / 'timing_remaining.json').read_text())
    for key,note in remaining.items():
        r=next(r for r in rows if r['case']==key)
        data.append(dict(case=key,group='later original Yes',match='unresolved',scope=note,annual_filed=r['filed'],annual_source=r['link']))
    assert len(data)==21 and {d['case'] for d in data[0:] if d['group']=='later original Yes'}=={r['case'] for r in rows if r['filed']>='2025-01-01' and r['label']=='yes'}
    data.sort(key=lambda r:(r['annual_filed'],r['case']))
    dump(output/'public_timing.csv',data)
    return {k:sum(d['match']==k for d in data) for k in ['same event','partial','unresolved','outside cohort']}

