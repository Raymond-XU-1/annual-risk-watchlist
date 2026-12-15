"""Post-result sensitivity to the archived forecast used before applying consensus.

Read only the archived forecasts and vote records. No fitting or model selection.
Use --write to save a new audit CSV, or no arguments to compare it to a replay.
"""
from pathlib import Path
import argparse
import csv
import io
import itertools
import math
from statistics import mean

HERE = Path(__file__).resolve().parent
DEST = HERE / 'validation/consensus_benchmarks.csv'
PAIRS = [
    ('rolling', 'old_rolling_events', 'rolling_mean'),
    ('published_price', 'old_events', 'regression'),
    ('vix_model', 'events', None),
    ('text', 'text_events', None),
]


def read(path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def unique(rows, key):
    out = {}
    for row in rows:
        k = key(row)
        assert k not in out, k
        out[k] = row
    return out


def same(x, y):
    assert math.isclose(float(x), float(y), abs_tol=1e-10, rel_tol=1e-10), (x, y)


def gain(rows, ref='base'):
    return 100 * (1 - sum(x['gate'] for x in rows) / sum(x[ref] for x in rows))


def sign_test(rows):
    # Simultaneously reverse paired savings within each connected outcome period.
    stop, savings = '', []
    for r in sorted(rows, key=lambda x: x['start']):
        if r['start'] > stop:
            savings.append(0.)
        stop = max(stop, r['end'])
        savings[-1] += r['base'] - r['gate']
    assert len(savings) == 2
    tail = [abs(sum(s*w for s, w in zip(savings, weights))) >= abs(sum(savings)) - 1e-10
            for weights in itertools.product((-1, 1), repeat=len(savings))]
    return len(savings), mean(tail)


def run():
    data = read(HERE / 'replication/results/predictions.csv')
    votes = unique((r for r in read(HERE / 'consensus/results/predictions.csv')
                    if r['sample'] == 'External'), lambda r: r['case'])
    prior = unique(read(HERE.parent / 'risk_extensions/output/benchmark_cases.csv'),
                   lambda r: (r['case'], r['task'], r['model']))
    assert len(votes) == len({v['ticker'] for v in votes.values()}) == 55
    out = []
    for task in ('down', 'total'):
        rows = unique((r for r in data if r['case'] in votes and r['task'] == task
                       and r['origin'] == 'refresh'), lambda r: r['case'])
        assert rows.keys() == votes.keys()
        for base, adj, source in PAIRS:
            scored = []
            for key, r in rows.items():
                v = votes[key]
                assert all(r[j] == v[j] for j in ('ticker', 'filed', 'asof', 'start', 'end'))
                assert r['decision'] == v['lead'] and r['asof'] < r['start'] <= r['end']
                assert max(r['market_last'], r['dow_last']) < r['asof']
                unanimous = v['lead'] == v['alpha'] == v['beta']
                assert int(v['unanimous']) == int(unanimous)
                b, a, truth = (float(r[j]) for j in (base, adj, 'actual'))
                assert all(math.isfinite(x) and x > 0 for x in (b, a, truth))
                g = a if unanimous else b
                if source:
                    prev = prior[key, task, source]
                    assert r['asof'] == prev['asof'] and r['decision'] == prev['label']
                    for x, j in zip((b, a, truth), ('price', 'combined', 'actual')):
                        same(x, prev[j])
                if task == 'down':
                    same(truth, v['actual'])
                    if base == 'rolling':
                        for x, j in zip((b, a, g), ('base', 'always', 'selective')):
                            same(x, v[j])
                scored.append(dict(start=r['start'], end=r['end'], cohort=r['cohort'],
                                   active=unanimous, base=abs(b-truth)*100,
                                   always=abs(a-truth)*100, gate=abs(g-truth)*100,
                                   half=abs((a+b)*0.5-truth)*100))
            feb = [x for x in scored if x['cohort'] == 'Feb']
            rest = [x for x in scored if x['cohort'] == 'Offcycle']
            assert (len(feb), len(rest), sum(x['active'] for x in scored)) == (30, 25, 26)
            loo = [gain(scored[:i] + scored[i+1:]) for i in range(len(scored))]
            diff = [x['base'] - x['gate'] for x in scored]
            blocks, p = sign_test(scored)
            out.append(dict(target=task, reference=base, adjusted=adj, n=len(scored),
                            unanimous=sum(x['active'] for x in scored),
                            reference_mae_pp=mean(x['base'] for x in scored),
                            always_mae_pp=mean(x['always'] for x in scored),
                            consensus_mae_pp=mean(x['gate'] for x in scored),
                            gain_vs_reference_pct=gain(scored), gain_vs_always_pct=gain(scored, 'always'),
                            half_mae_pp=mean(x['half'] for x in scored), gain_vs_half_pct=gain(scored, 'half'),
                            saved_pp=mean(diff), wins=sum(d>1e-8 for d in diff),
                            ties=sum(abs(d)<=1e-8 for d in diff), losses=sum(d< -1e-8 for d in diff),
                            feb_gain_pct=gain(feb), offcycle_gain_pct=gain(rest),
                            leave_one_out_min_pct=min(loo), leave_one_out_max_pct=max(loo),
                            time_blocks=blocks, two_sided_block_p=p))
    main = read(HERE / 'consensus/results/comparisons.csv')
    for ref, col in [('base', 'gain_vs_reference_pct'), ('always', 'gain_vs_always_pct')]:
        saved = next(x for x in main if x['group'] == 'External' and x['reference'] == ref)
        same(saved['gain'], out[0][col])
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    results = run()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, results[0].keys(), lineterminator='\n')
    writer.writeheader()
    for result in results:
        writer.writerow({k: format(x, '.10f') if isinstance(x, float) else x
                         for k, x in result.items()})
    if args.write:
        DEST.write_text(buf.getvalue(), encoding='utf-8')
    else:
        replay = list(csv.DictReader(io.StringIO(buf.getvalue())))
        existing = read(DEST)
        assert len(existing) == len(replay) == 8
        for a, b in zip(existing, replay):
            assert a.keys() == b.keys()
            for k, val in a.items():
                if k in ('target', 'reference', 'adjusted'):
                    assert val == b[k]
                else:
                    same(val, b[k])
    print('PASS 55 matched issuers, 2 targets, 4 references, 8 paired consensus checks.')

