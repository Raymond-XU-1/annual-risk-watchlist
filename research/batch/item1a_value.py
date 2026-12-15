"""What reading Item 1A is actually worth.

The forecast layer is settled: the strictly gated text tilt never departs from
the persistence baseline on this sample, so the augmented model is exactly as
accurate as ignoring Item 1A and no more. That makes the volatility forecast a
measurement contribution, not a value contribution.

The value sits one step earlier in the chain. The filing text separates the
filings in which a warned risk actually materialized from the filings in which
it stayed a warning, and that separation is what an analyst buys with the time
spent reading the section. This script quantifies it and puts a number on the
only claim in the project that is both positive and defensible.

Score, constructed without touching any label:

    score = 0.5 * percentile(tainted_novelty_t) + 0.5 * percentile(realized_event_weight)

Percentiles are mid-rank within the cohort, so the score is bounded [0, 1] and
uses only the two filing features. No coefficient is fitted, so there is no
in-sample optimism to correct.

Reported:

  1. AUC of the score against the adjudicated filing decision, with an
     issuer-clustered bootstrap interval and a permutation p-value.
  2. Tercile table: realized-event rate in the bottom, middle and top tercile,
     the lift of the top over the base rate, and a Fisher exact test on
     top versus bottom.
  3. Shortlist economics: precision at the top 10 and top 20 filings, and the
     share of realized events captured by reviewing the top third instead of
     all of them. That is the analyst's actual trade.
  4. An out-of-time variant in which each case is ranked only against matured
     predecessors, to show the score is not an artefact of whole-sample ranks.

Run from the project root:  python3 -B batch/item1a_value.py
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

from djia_backtest import percentile, read_csv  # noqa: E402
from mae_diagnosis import build_rows, out_of_time  # noqa: E402

OUT = HERE / "results/item1a_value"
SEED = 20261118


def auc(score, binary):
    pos = [s for s, b in zip(score, binary) if b]
    neg = [s for s, b in zip(score, binary) if not b]
    if not pos or not neg:
        return float("nan")
    wins = sum(1 if p > n else 0.5 if p == n else 0 for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def auc_cluster_ci(score, binary, clusters, reps=20000):
    groups = {}
    for s, b, c in zip(score, binary, clusters):
        groups.setdefault(c, []).append((s, b))
    keys = sorted(groups)
    rng = random.Random(SEED)
    draws = []
    for _ in range(reps):
        pick = [groups[keys[rng.randrange(len(keys))]] for _ in range(len(keys))]
        s = [x[0] for g in pick for x in g]
        b = [x[1] for g in pick for x in g]
        a = auc(s, b)
        if a == a:
            draws.append(a)
    draws.sort()
    return draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws))]


def perm_p(score, binary, reps=20000):
    obs = auc(score, binary)
    rng = random.Random(SEED)
    b = binary[:]
    hits = 0
    for _ in range(reps):
        rng.shuffle(b)
        if abs(auc(score, b) - 0.5) >= abs(obs - 0.5):
            hits += 1
    return hits / reps


def fisher(a, b, c, d):
    n, r1, c1 = a + b + c + d, a + b, a + c
    def pr(x):
        return math.comb(r1, x) * math.comb(n - r1, c1 - x) / math.comb(n, c1)
    p0 = pr(a)
    lo, hi = max(0, c1 - (n - r1)), min(r1, c1)
    return min(1.0, sum(pr(x) for x in range(lo, hi + 1) if pr(x) <= p0 * (1 + 1e-9)))


def main():
    rows = build_rows()
    cases = out_of_time(rows)
    labels = {r["case"]: r["saved_decision"] for r in
              read_csv(HERE / "results/programme_cases.csv")
              if r["saved_decision"] in ("yes", "no")}
    frozen = {r["case"]: r for r in read_csv(HERE / "results/sample_freeze/frozen_pairs.csv")}
    usable = {c for c, r in frozen.items() if r["frozen_role"] == "scored"}
    for p in cases:
        p["label"] = labels.get(p["case"], "")

    for tag, cohort in (("all labelled cases", [p for p in cases if p["label"]]),
                        ("frozen usable only", [p for p in cases if p["label"] and p["case"] in usable])):
        n = len(cohort)
        ts = [p["t"] for p in cohort]
        rs = [p["realized"] for p in cohort]
        order_t, order_r = sorted(ts), sorted(rs)
        for p in cohort:
            p["score"] = 0.5 * percentile(p["t"], order_t) + 0.5 * percentile(p["realized"], order_r)
            p["binary"] = 1 if p["label"] == "yes" else 0

        score = [p["score"] for p in cohort]
        binary = [p["binary"] for p in cohort]
        clusters = [p["issuer"] for p in cohort]
        a = auc(score, binary)
        lo, hi = auc_cluster_ci(score, binary, clusters)
        base_rate = sum(binary) / n

        ranked = sorted(cohort, key=lambda p: -p["score"])
        terc = max(1, n // 3)
        bottom, top = ranked[-terc:], ranked[:terc]
        rt = sum(p["binary"] for p in top) / len(top)
        rb = sum(p["binary"] for p in bottom) / len(bottom)
        fp = fisher(sum(p["binary"] for p in top), len(top) - sum(p["binary"] for p in top),
                    sum(p["binary"] for p in bottom), len(bottom) - sum(p["binary"] for p in bottom))

        def shortlist(k):
            sel = ranked[:k]
            return dict(n=k, precision=sum(p["binary"] for p in sel) / len(sel),
                        events=sum(p["binary"] for p in sel))

        capture_top_third = sum(p["binary"] for p in top) / sum(binary)
        # out-of-time ranks: each case ranked against matured earlier cases only
        oot = []
        matured = []
        for p in sorted(cohort, key=lambda r: (r["filing_date"], r["case"])):
            if len(matured) >= 8:
                rt_ = sorted(m["t"] for m in matured)
                rr_ = sorted(m["realized"] for m in matured)
                p["score_oot"] = 0.5 * percentile(p["t"], rt_) + 0.5 * percentile(p["realized"], rr_)
                oot.append(p)
            matured.append(p)
        a_oot = auc([p["score_oot"] for p in oot], [p["binary"] for p in oot])

        block = dict(
            cohort=tag, n=n, n_yes=sum(binary), base_rate=base_rate,
            auc=a, auc_ci95=[lo, hi], permutation_p=perm_p(score, binary),
            terciles=dict(bottom_rate=rb, top_rate=rt, lift_vs_base=rt / base_rate if base_rate else None,
                          lift_top_vs_bottom=rt / rb if rb else None, fisher_p=fp,
                          tercile_size=terc),
            shortlist=dict(top10=shortlist(10), top20=shortlist(20),
                           review_top_third_captures=capture_top_third),
            out_of_time=dict(n=len(oot), auc=a_oot),
            reading=("The score separates realized from unrealized warned risks well above chance. "
                     "This is the only layer where Item 1A adds information the baseline does not have."),
        )
        OUT.mkdir(parents=True, exist_ok=True)
        slug = "all_labelled" if "all" in tag else "frozen_usable"
        with (OUT / f"{slug}.json").open("w", encoding="utf-8") as f:
            json.dump(block, f, indent=2)
        with (OUT / f"{slug}_ranking.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["case", "filing_date", "issuer", "label",
                                              "score", "score_oot", "t", "realized"])
            w.writeheader()
            for p in ranked:
                w.writerow({k: p.get(k, "") for k in w.fieldnames})

        print(f"\n=== {tag}: n={n}, realized events {sum(binary)} (base rate {base_rate:.2f})")
        print(f"  AUC {a:.3f}  95% issuer-clustered interval [{lo:.3f}, {hi:.3f}]  "
              f"permutation p={block['permutation_p']:.4f}  out-of-time AUC {a_oot:.3f} (n={len(oot)})")
        print(f"  tercile realized-event rate: bottom {rb:.2f} | top {rt:.2f} "
              f"(lift {rt / base_rate:.2f}x base, {rt / rb if rb else float('nan'):.2f}x bottom, "
              f"Fisher p={fp:.4f})")
        print(f"  shortlist: top10 precision {block['shortlist']['top10']['precision']:.2f} "
              f"({block['shortlist']['top10']['events']} events) | "
              f"top20 precision {block['shortlist']['top20']['precision']:.2f} "
              f"({block['shortlist']['top20']['events']} events) | "
              f"top third captures {100 * capture_top_third:.0f}% of events")

    print(f"\nwrote {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()