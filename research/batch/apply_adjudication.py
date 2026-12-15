"""Apply the written adjudication decisions and re-run the two affected layers.

The eight adjudication holds and the two pending pairs were decided on
2026-11-19 against the frozen filing texts, under the standard in
`batch/adjudication_rubric.json`. The decisions and the rule each one applies
are in `batch/adjudication/decisions_20261119.csv`.

This script is the bridge from those decisions to the numbers:

  1. It re-verifies R1 mechanically: both quoted anchors of every decision must
     occur literally in the corresponding filing text. A failure aborts the run
     rather than producing a label.
  2. It builds the final label set: the 82 usable pairs keep their saved labels,
     the 8 holds take their adjudicated decision, the 2 pending pairs take
     theirs. The 28 pairs held for source reasons are untouched and stay out of
     the binary model.
  3. It re-runs the filing-level forecast layer twice, once on the old labels and
     once on the adjudicated labels, using the programme's own replay function
     so that the out-of-time protocol is identical, and reports the change.
  4. It re-runs the screening layer: AUC and shortlist precision of the
     label-free text score against the extended label set.

Nothing is written into `workswarm/runs`: the saved reviews stay as the original
reviewer left them, and this file is the accepted override.

Run from the project root:  python3 -B batch/apply_adjudication.py
"""
import csv
import json
import statistics as st
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "finance"))

import djia_direct_event_eval as direct  # noqa: E402
from adjudication_standard import load_text, norm  # noqa: E402
from djia_backtest import percentile, read_csv  # noqa: E402
from item1a_value import auc, auc_cluster_ci, fisher, perm_p  # noqa: E402

OUT = HERE / "results/adjudication/after"
DECISIONS = HERE / "adjudication/decisions_20261119.csv"


def verify_anchors(decisions, panel):
    problems = []
    by_case = {r["case"]: r for r in panel}
    for row in decisions:
        entry = by_case[row["case"]]
        prior = load_text(entry["text_prior"])
        later = load_text(entry["text_later"])
        a = norm(row["prior_anchor"].replace("...", ""))
        b = norm(row["later_anchor"].replace("...", ""))
        if a not in prior:
            problems.append((row["case"], "prior anchor not literal"))
        if b not in later:
            problems.append((row["case"], "later anchor not literal"))
    if problems:
        raise SystemExit("R1 failed, refusing to build labels: " + "; ".join(
            f"{c}: {r}" for c, r in problems))


def final_labels(panel, decisions):
    """82 saved labels + 8 holds + 2 pending; source-held pairs stay out."""
    registry = {r["case"]: r for r in read_csv(HERE / "results/programme_cases.csv")}
    frozen = {r["case"]: r for r in read_csv(HERE / "results/sample_freeze/frozen_pairs.csv")}
    labels = {}
    origin = {}
    for case, reg in registry.items():
        role = frozen.get(case, {}).get("frozen_role", "")
        held = reg["review_status"] in ("adjudication hold", "pending")
        if role == "scored" and reg["saved_decision"] in ("yes", "no"):
            labels[case] = reg["saved_decision"]
            origin[case] = "saved"
        elif held:
            pass          # decided below
        elif reg["saved_decision"] in ("yes", "no"):
            origin[case] = "excluded: source hold"
    for row in decisions:
        labels[row["case"]] = row["decided"]
        origin[row["case"]] = f"adjudicated ({row['rule']})"
    return labels, origin


def score_layer(panel, labels):
    cases, yes = [], 0
    for entry in panel:
        case = entry["case"]
        if case not in labels:
            continue
        cases.append(dict(case=case, issuer=case.split("-")[0],
                          label=labels[case],
                          t=float(entry["t"]), realized=float(entry["realized_w"])))
    ts = sorted(c["t"] for c in cases)
    rs = sorted(c["realized"] for c in cases)
    for c in cases:
        c["score"] = 0.5 * percentile(c["t"], ts) + 0.5 * percentile(c["realized"], rs)
        c["binary"] = 1 if c["label"] == "yes" else 0
    yes = sum(c["binary"] for c in cases)
    score = [c["score"] for c in cases]
    binary = [c["binary"] for c in cases]
    clusters = [c["issuer"] for c in cases]
    a = auc(score, binary)
    lo, hi = auc_cluster_ci(score, binary, clusters, reps=8000)
    ranked = sorted(cases, key=lambda c: -c["score"])
    terc = max(1, len(cases) // 3)
    top, bottom = ranked[:terc], ranked[-terc:]
    rt = sum(c["binary"] for c in top) / len(top)
    rb = sum(c["binary"] for c in bottom) / len(bottom)
    k10 = ranked[:10]
    return dict(n=len(cases), n_yes=yes, base_rate=yes / len(cases),
                auc=a, auc_ci95=[lo, hi], permutation_p=perm_p(score, binary, reps=8000),
                top_tercile_rate=rt, bottom_tercile_rate=rb,
                lift_vs_base=rt / (yes / len(cases)),
                fisher_p=fisher(sum(c["binary"] for c in top), len(top) - sum(c["binary"] for c in top),
                                sum(c["binary"] for c in bottom), len(bottom) - sum(c["binary"] for c in bottom)),
                top10_precision=sum(c["binary"] for c in k10) / len(k10)), \
           ranked


def main():
    panel = read_csv(HERE / "results/djia_panel.csv")
    decisions = read_csv(DECISIONS)
    verify_anchors(decisions, panel)

    labels, origin = final_labels(panel, decisions)
    old_labels = {}
    for r in read_csv(HERE / "results/programme_cases.csv"):
        if r["model_decision"] in ("yes", "no"):
            old_labels[r["case"]] = r["model_decision"]

    def replay(label_map, out):
        registry = [dict(case=c, model_decision=v) for c, v in sorted(label_map.items())]
        direct.main(ROOT, out, panel=panel, registry=registry)
        scores = read_csv(out / "djia_direct_event_scores.csv")
        return {(r["window"], r["target"]): r for r in scores}

    OUT.mkdir(parents=True, exist_ok=True)
    old_scores = replay(old_labels, OUT / "pre")
    new_scores = replay(labels, OUT / "post")

    flips = []
    for case, lab in labels.items():
        was = old_labels.get(case)
        if was != lab:
            flips.append(dict(case=case, was=was or "(none)", now=lab, origin=origin[case]))

    quality, ranked = score_layer(panel, labels)

    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "label_changes.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["case", "was", "now", "origin"])
        w.writeheader()
        w.writerows(flips)
    with (OUT / "scores_before_after.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["window", "target", "model", "n_before", "mae_before_pp",
                                          "n_after", "mae_after_pp", "change_pp"])
        w.writeheader()
        for key, before in old_scores.items():
            after = new_scores[key]
            for model in ("persistence", "historical_mean", "event_group_mean"):
                w.writerow(dict(window=key[0], target=key[1], model=model,
                                n_before=before["n"], mae_before_pp=before[model + "_mae_pp"],
                                n_after=after["n"], mae_after_pp=after[model + "_mae_pp"],
                                change_pp=float(after[model + "_mae_pp"]) - float(before[model + "_mae_pp"])))
    with (OUT / "screen_after.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["case", "label", "score"])
        w.writeheader()
        for c in ranked:
            w.writerow(dict(case=c["case"], label=c["label"], score="%.6f" % c["score"]))

    summary = dict(
        decisions=len(decisions),
        decided_yes=sum(1 for r in decisions if r["decided"] == "yes"),
        decided_no=sum(1 for r in decisions if r["decided"] == "no"),
        anchors_verified=2 * len(decisions),
        labels_before=len(old_labels), labels_after=len(labels),
        yes_before=sum(1 for v in old_labels.values() if v == "yes"),
        yes_after=sum(1 for v in labels.values() if v == "yes"),
        label_changes=flips,
        forecast_layer={f"{k[0]}|{k[1]}": dict(
            n_before=old_scores[k]["n"], n_after=new_scores[k]["n"],
            persistence_mae_before=float(old_scores[k]["persistence_mae_pp"]),
            persistence_mae_after=float(new_scores[k]["persistence_mae_pp"]),
            event_group_mae_before=float(old_scores[k]["event_group_mean_mae_pp"]),
            event_group_mae_after=float(new_scores[k]["event_group_mean_mae_pp"]))
            for k in old_scores},
        screen_layer=quality,
        note=("The saved reviews are untouched. This file is the accepted override, so a reader "
              "can reproduce the adjudicated numbers and still see the original reviewer's work. "
              "Label changes are smaller than the design's resolution for MAE, so the forecast "
              "layer is expected to move little; the screening layer gains cases."),
    )
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"anchors verified: {summary['anchors_verified']} / {2*len(decisions)}")
    print(f"labels {len(old_labels)} -> {len(labels)}  (yes {summary['yes_before']} -> {summary['yes_after']})")
    print("\nlabel changes:")
    for f in flips:
        print(f"  {f['case']:16s} {f['was']:6s} -> {f['now']:4s}  {f['origin']}")
    print("\nforecast layer (filing-level replay, identical out-of-time protocol):")
    for key in sorted(old_scores):
        b, a = old_scores[key], new_scores[key]
        print(f"  {key[0]:6s} {key[1]:20s} n {b['n']:>3s}->{a['n']:<3s} "
              f"persistence {float(b['persistence_mae_pp']):6.3f}->{float(a['persistence_mae_pp']):6.3f}  "
              f"label model {float(b['event_group_mean_mae_pp']):6.3f}->{float(a['event_group_mean_mae_pp']):6.3f}")
    print("\nscreening layer on the extended label set:")
    print(f"  n={quality['n']} yes={quality['n_yes']} base={quality['base_rate']:.2f} "
          f"AUC={quality['auc']:.3f} p={quality['permutation_p']:.4f} "
          f"top10 precision={quality['top10_precision']:.2f} "
          f"top tercile {quality['top_tercile_rate']:.2f} vs bottom {quality['bottom_tercile_rate']:.2f} "
          f"(Fisher p={quality['fisher_p']:.4f})")
    print(f"\nwrote {OUT.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()