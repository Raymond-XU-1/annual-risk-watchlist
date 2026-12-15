"""Audit where the two new readings agree with each other but differ from the first.

This table is for analysts only. Keep it separate from blinded human review.
"""
import argparse
import csv
import hashlib
import io
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / 'consensus'
DEST = HERE / 'validation/reader_disagreements.csv'


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def compare():
    cases = [v for v in rows(SRC/'results/votes.csv') if v['sample']=='External']
    manifest = {r['case']:r for r in rows(SRC/'manifest.csv')}
    quotes = {(r['case'],r['reader']):r for r in rows(SRC/'results/quotes.csv')}
    assert len({r['case'] for r in cases}) == len(cases) == 55
    out = []
    for v in cases:
        if v['alpha'] != v['beta'] or v['lead'] == v['alpha']:
            continue
        key = v['case']
        source = manifest[key]
        path = SRC / 'private/texts' / source['b']
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source['b_sha']
        text = path.read_text(encoding='utf-8')
        row = dict(case=key, first=v['lead'], both_readers=v['alpha'])
        spans = []
        for name in ('lead','alpha','beta'):
            q = quotes[key,name]
            assert v[name] == q['decision']
            s, pos = q['later_anchor'], int(q['later_offset'])
            assert text[pos:pos+len(s)] == s
            if name != 'lead':
                assert text.count(s) == 1
                spans.append((pos,pos+len(s)))
            row[name+'_start'] = pos
            row[name+'_end'] = pos + len(s)
            row[name+'_driver'] = q['driver']
        start = max(i for i,j in spans)
        stop = min(j for i,j in spans)
        row.update(overlap_chars=max(0,stop-start),
                   follow_up='Compare the shared passage' if stop>start else 'Compare the two passages separately',
                   later_filing=source['b_source'])
        out.append(row)
    positive = [x for x in out if x['both_readers']=='yes']
    overlap = [x['overlap_chars'] for x in positive if x['overlap_chars']>0]
    assert len(out)==18 and len(positive)==16
    assert (len(overlap),min(overlap),max(overlap))==(12,69,102)
    assert sum(x['first']=='no' for x in positive)==9
    return sorted(out, key=lambda x:x['case'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    result = compare()
    buf = io.StringIO()
    w = csv.DictWriter(buf,result[0].keys(),lineterminator='\n')
    w.writeheader()
    w.writerows(result)
    if parser.parse_args().write:
        DEST.write_text(buf.getvalue(),encoding='utf-8')
    assert DEST.read_text(encoding='utf-8') == buf.getvalue()
    print('PASS 18 shared disagreements, 16 new paired Yes readings, 12 overlapping excerpts.')
