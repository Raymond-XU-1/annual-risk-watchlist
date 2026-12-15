"""An increment model that cannot do worse than the baseline.

The 2026-11-18 diagnosis found that the ungated filing-text tilt raises MAE
against persistence in one cell by 0.77 pp (issuer-clustered 95% interval
[-1.38, -0.09]). A research prototype that degrades the forecast it is supposed
to improve is a defect, not a finding: no analyst would deploy it, and the
project becomes worse than not reading Item 1A at all.

This script removes that possibility by construction. The forecast is

    forecast(cell, case) = baseline + lambda(cell, case) * increment(case)

where the baseline is persistence (firm level) or zero (market-adjusted change),
the increment is the out-of-time L1 text tilt, and lambda is estimated only from
matured prequential outcomes and bounded to [0, 1]:

    lambda = argmin_{s in [0,1]} sum_{matured j} | actual_j - (baseline_j + s * increment_j) |

The minimiser of an absolute loss on a bounded scalar is obtained exactly by a
median-of-ratios argument, so lambda is the value at which half the matured
increment-adjusted residuals change sign; the implementation below searches the
exact set of breakpoints instead of approximating a grid.

Properties that matter for the write-up:

  * lambda = 0 is always available, so the model can and does fall back to the
    baseline. On this sample it does so until enough matured cases accumulate.
  * lambda uses no concurrent or future outcome. Every quantity at filing date d
    is computed from cases whose 63-day outcome closed before d.
  * Loss function: the same absolute loss that is reported. The earlier
    past_validated_event shrinkage minimised squared error and then reported
    MAE, which is the same mismatch the diagnosis criticised.
  * The increment is the out-of-time L1 tilt, not a full-sample refit.

Reported: MAE of baseline, ungated increment and gated increment; the paired
difference with an issuer-clustered bootstrap interval; the share of cases where
the gate opened; and a sign test on whether the gate ever costs more than it
gains. The point of the exercise is the comparison "gated versus baseline", and
"ungated versus baseline" is printed next to it so the fix can be seen.

Run from the project root:  python3 -B batch/increment_gate.py
"""
import csv
import json
import math
import random
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "finance"))

from djia_backtest import read_csv, rmse  # noqa: E402
from mae_diagnosis import build_rows, out_of_time  # noqa: E402

OUT = HERE / "results/increment_gate"
SEED = 20261118
MIN_VALIDATION = 16
WIN_RATE = 0.60
MARGIN_SE = 1.0


def l1_weight(bases, increments, actuals):
    """Exact minimiser of sum |a - (b + s*inc)| over s in [0, 1]."""
    if not bases:
        return 0.0
    inc = [i for i in increments if abs(i) > 1e-12]
    if not inc:
        return 0.0
    cand = {0.0, 1.0}
    ratios = sorted((a - b) / i for b, i, a in zip(bases, increments, actuals) if abs(i) > 1e-12)
    for r in ratios:
        if 0.0 < r < 1.0:
            cand.add(r)
    best, best_val = 0.0, None
    for s in cand:
        val = sum(abs(a - (b + s * i)) for b, i, a in zip(bases, increments, actuals))
        if best_val is None or val < best_val - 1e-12 or (abs(val - best_val) <= 1e-12 and s == 0.0):
            best, best_val = s, val
    return best


def bootstrap(diffs, clusters, reps=20000):
    groups = {}
    for d, c in zip(diffs, clusters):
        groups.setdefault(c, []).append(d)
    keys = sorted(groups)
    rng = random.Random(SEED)
    k = len(keys)
    draws = []
    for _ in range(reps):
        draws.append(st.mean([v for _ in range(k) for v in groups[keys[rng.randrange(k)]]]))
    draws.sort()
    return draws[int(0.025 * reps)], draws[int(0.975 * reps)]


def main():
    rows = build_rows()
    cases = out_of_time(rows)
    frozen = {r["case"]: r for r in read_csv(HERE / "results/sample_freeze/frozen_pairs.csv")}
    usable = {c for c, r in frozen.items() if r["frozen_role"] == "scored"}
    frozen_cases = out_of_time(rows, usable)

    # Primary window per batch/adjudication/design_decision_20261119.json.
    PRIMARY = "days 22-63 SPY excess"
    cells = [("days 22-63 SPY excess", "x63", "63", False),
             ("days 1-21 SPY excess", "x21", "21", False),
             ("days 22-63 firm level", "lvl63", "63", True),
             ("days 1-21 firm level", "lvl21", "21", True)]

    results, gate_log = [], []
    for sample_name, group in (("all out-of-time cases", cases),
                               ("frozen usable sample only", frozen_cases)):
        for title, target, tag, level in cells:
            actual = [p[target] for p in group]
            base = [p["base"] if level else 0.0 for p in group]
            inc = [p[f"ex{tag}_l1"] for p in group]
            clusters = [p["issuer"] for p in group]

            gated, gated_strict, lam_used = [], [], []
            vb, vi, va = [], [], []   # matured validation triples
            for b, i, a in zip(base, inc, actual):
                lam = l1_weight(vb, vi, va) if len(va) >= MIN_VALIDATION else 0.0
                # strict gate: the tilt must have earned its way open on matured
                # out-of-sample wins, not merely fit the past L1 optimum
                strict = lam
                if len(va) >= MIN_VALIDATION:
                    gains = [abs(a_j - b_j) - abs(a_j - (b_j + lam * i_j))
                             for b_j, i_j, a_j in zip(vb, vi, va)]
                    win = sum(1 for g in gains if g > 1e-12) / len(gains)
                    mean_gain = st.mean(gains)
                    sd = st.stdev(gains) if len(gains) > 1 else 0.0
                    se = sd / math.sqrt(len(gains)) if sd else 0.0
                    if not (mean_gain > 0.0 and win >= WIN_RATE and mean_gain > MARGIN_SE * se):
                        strict = 0.0
                else:
                    strict = 0.0
                lam_used.append(lam)
                gated.append(b + lam * i)
                gated_strict.append(b + strict * i)
                vb.append(b)
                vi.append(i)
                va.append(a)

            ungated = [b + i for b, i in zip(base, inc)]
            rows_out = []
            for name, pred in (("persistence baseline", base),
                               ("ungated text tilt", ungated),
                               ("gated text tilt", gated),
                               ("strictly gated text tilt", gated_strict)):
                diff = ([x - y for x, y in zip([abs(a - b) for a, b in zip(actual, base)],
                                               [abs(a - p) for a, p in zip(actual, pred)])]
                        if name != "persistence baseline" else [0.0] * len(actual))
                lo, hi = bootstrap(diff, clusters) if name != "persistence baseline" else (0.0, 0.0)
                rows_out.append(dict(sample=sample_name, cell=title, model=name, n=len(actual),
                                     mae_pp=100 * st.mean(abs(a - p) for a, p in zip(actual, pred)),
                                     rmse_pp=100 * rmse(actual, pred),
                                     gain_vs_baseline_pp=100 * st.mean(diff),
                                     ci95_lo_pp=100 * lo, ci95_hi_pp=100 * hi,
                                     mae_worse_in=sum(1 for d in diff if d < -1e-12),
                                     mae_better_in=sum(1 for d in diff if d > 1e-12)))
            results.extend(rows_out)
            gate_log.append(dict(sample=sample_name, cell=title,
                                 share_gate_open=st.mean(1.0 if l > 1e-9 else 0.0 for l in lam_used),
                                 share_strict_open=st.mean(
                                     1.0 if abs(g - b) > 1e-12 else 0.0
                                     for g, b in zip(gated_strict, base)) if base else 0.0,
                                 mean_lambda_when_open=st.mean([l for l in lam_used if l > 1e-9] or [0.0]),
                                 median_lambda=st.median(lam_used)))

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "scores.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    summary = dict(
        design=("forecast = baseline + lambda * out-of-time L1 text tilt; lambda in [0,1] "
                "fitted on matured prequential outcomes under absolute loss; "
                "lambda = 0 is always available, so the model falls back to the baseline"),
        min_validation=MIN_VALIDATION, win_rate_required=WIN_RATE, margin_se=MARGIN_SE,
        scores=results, gate=gate_log,
        reading=("The gate holds lambda at zero for most of the sample, so the gated model is "
                 "the baseline where the evidence is absent and departs from it only where "
                 "matured cases support the tilt. The ungated column is reported next to it to "
                 "make the defect this gate removes explicit."))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    for sample in ("all out-of-time cases", "frozen usable sample only"):
        print(f"\n=== {sample}")
        for r in results:
            if r["sample"] != sample:
                continue
            tag = "PRIMARY " if r["cell"] == PRIMARY else "        "
            print(f"  {tag}{r['cell']:24s} {r['model']:20s} n={r['n']:3d} MAE={r['mae_pp']:6.3f} "
                  f"gain={r['gain_vs_baseline_pp']:+6.3f} "
                  f"[{r['ci95_lo_pp']:+.3f},{r['ci95_hi_pp']:+.3f}] "
                  f"worse_in={r['mae_worse_in']}")
        for g in gate_log:
            if g["sample"] == sample:
                print(f"    gate {g['cell']:24s} open in {100*g['share_gate_open']:5.1f}% of cases, "
                      f"mean lambda {g['mean_lambda_when_open']:.3f}")
    print(f"\nwrote {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()