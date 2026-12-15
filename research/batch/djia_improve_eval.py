"""Evaluate the improved DJIA features and the supervised realized-event signal.

Pre-committed design for this revision:
  * Primary disclosure-response window: trading days 1-21 post filing (SPY-excess).
    Days 22-63 remain as robustness. Literature (Kravet & Muslu 2013; Campbell et
    al. 2014) locates the risk-disclosure response in the days right after the 10-K.
  * Text signals tested:
      - raw features: new_token_share, d_words, d_neg_tone, upward_w, T
      - prob_realized: LOO logistic probability that the pair is an agent-confirmed
        realized event (audited pairs use LOO; unaudited use full-sample fit)
  * Outcome cleaning: SPY-excess; cohort-demeaned and idiosyncratic reported as
    descriptive only (they use in-sample month peers).
  * Out-of-time: same chronological eligibility as djia_backtest; intercept-free tilt.
"""
import csv
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "finance"))
sys.path.insert(0, str(HERE))
from djia_backtest import read_csv, sessions_list, window_status_market, rank_transform, percentile, mae, rmse, spearman  # noqa: E402

OUT = HERE / "results"
FEATURES = ["t", "upward_w", "realized_w", "new_block_w", "new_token_share", "d_words", "d_neg_tone"]
OUTCOMES = ["excess21", "excess63", "cohort21", "cohort63", "idio21", "idio63"]


def main():
    sessions = sessions_list()
    ticker_of = {r["case"]: r["ticker"] for r in read_csv(OUT / "djia_panel.csv")}
    panel = []
    for r in read_csv(OUT / "djia_improved_panel.csv"):
        if r["excess21"] == "":
            continue
        r["ticker"] = ticker_of.get(r["case"], "")
        st = window_status_market(r, sessions)
        if st is None:
            continue
        panel.append(dict(
            case=r["case"], filed=r["filed"], month=r["filed"][:7],
            t=float(r["t"]), upward_w=float(r["upward_w"]), realized_w=float(r["realized_w"]),
            new_block_w=float(r["new_block_w"]), new_token_share=float(r["new_token_share"]),
            d_words=float(r["d_words"]), d_neg_tone=float(r["d_neg_tone"]),
            prob=float(r["prob_realized"]), label=r["label"],
            excess21=float(r["excess21"]), excess63=float(r["excess63"]),
            cohort21=float(r["cohort21"]), cohort63=float(r["cohort63"]),
            idio21=float(r["idio21"]) if r["idio21"] != "" else None,
            idio63=float(r["idio63"]) if r["idio63"] != "" else None,
            trailing=st["trailing"], f1=st["future_1_21"], f63=st["future_22_63"],
            spy_trail=st["spy_trailing"], spy_f1=st["spy_1_21"], spy_f63=st["spy_22_63"]))
    print(f"rows with windows: {len(panel)}")
    print("\nSpearman(feature, outcome) — full sample (descriptive):")
    print(f"{'feature':15s} {'ex21':>7s} {'ex63':>7s} {'coh21':>7s} {'coh63':>7s} {'idio21':>7s} {'idio63':>7s}")
    for f in FEATURES + ["prob"]:
        row = []
        for o in OUTCOMES:
            vals = [(r[f], r[o]) for r in panel if r[o] is not None]
            row.append(spearman([v[0] for v in vals], [v[1] for v in vals]))
        print(f"{f:15s} " + " ".join(f"{v:7.3f}" if v is not None else "     -" for v in row))

    aud = [r for r in panel if r["label"] in ("yes", "no")]
    yes = [r for r in aud if r["label"] == "yes"]
    no = [r for r in aud if r["label"] == "no"]
    print(f"\naudited n={len(aud)} (yes {len(yes)}, no {len(no)})")
    for o in ["excess21", "excess63", "cohort21", "idio21"]:
        yv = [r[o] for r in yes if r[o] is not None]
        nv = [r[o] for r in no if r[o] is not None]
        if yv and nv:
            print(f"  {o}: yes mean={statistics.mean(yv)*100:+.1f}pp (n={len(yv)}) vs no mean={statistics.mean(nv)*100:+.1f}pp (n={len(nv)})")
    ps = spearman([r["prob"] for r in aud], [r["excess21"] for r in aud])
    print(f"  Spearman(prob_realized, excess21) on audited = {ps:.3f}")

    # Out-of-time backtest on the primary window (days 1-21 excess)
    print("\nOut-of-time backtest — primary window days 1-21 (SPY-excess):")
    for label, feat in [("prob_realized", ["prob"]),
                        ("prob+up+newtok+dtone", ["prob", "upward_w", "new_token_share", "d_neg_tone"])]:
        run_oot(panel, sessions, feat, "excess21", label)
    print("\nRobustness — days 22-63 (SPY-excess):")
    for label, feat in [("prob_realized", ["prob"]),
                        ("prob+up+newtok+dtone", ["prob", "upward_w", "new_token_share", "d_neg_tone"])]:
        run_oot(panel, sessions, feat, "excess63", label)


def run_oot(panel, sessions, feats, outcome, label):
    panel_sorted = sorted(panel, key=lambda r: (r["filed"], r["case"]))
    forecasts = []
    eligible = []
    for r in panel_sorted:
        after = [d for d in sessions if d > r["filed"]][:63]
        r["outcome_end"] = after[-1]
        train = [s for s in eligible if s["outcome_end"] < r["filed"]]
        current = dict(case=r["case"], filed=r["filed"], actual=float(r[outcome]))
        if len(train) >= 8 and all(len({round(float(s[f]), 4) for s in train}) > 3 for f in feats):
            xm = [[rank_transform([float(s[f]) for s in train])[i] for f in feats]
                  for i in range(len(train))]
            yt = [float(s[outcome]) for s in train]
            b = ols_tilt(xm, yt)
            means = [statistics.mean([v[j] for v in xm]) for j in range(len(feats))]
            train_vals = {f: sorted([float(s[f]) for s in train]) for f in feats}
            z = [percentile(float(r[f]), train_vals[f]) for f in feats]
            current["forecast"] = sum(b[j] * (z[j] - means[j]) for j in range(len(feats)))
        else:
            current["forecast"] = 0.0
        forecasts.append(current)
        eligible.append(r)
    scored = [f for f in forecasts if f["actual"] is not None]
    if not scored:
        print(f"  {label:22s} no scored rows")
        return
    m_p = mae([f["actual"] for f in scored], [0.0] * len(scored))
    m_t = mae([f["actual"] for f in scored], [f["forecast"] for f in scored])
    r_p = rmse([f["actual"] for f in scored], [0.0] * len(scored))
    r_t = rmse([f["actual"] for f in scored], [f["forecast"] for f in scored])
    sp = spearman([f["actual"] for f in scored], [f["forecast"] for f in scored])
    n_win = sum(1 for f in scored if abs(f["actual"] - f["forecast"]) < abs(f["actual"]))
    print(f"  {label:22s} n={len(scored):3d} | pers MAE={m_p*100 if m_p else float('nan'):6.2f} RMSE={r_p*100 if r_p else float('nan'):6.2f} | "
          f"text MAE={m_t*100 if m_t else float('nan'):6.2f} RMSE={r_t*100 if r_t else float('nan'):6.2f} | "
          f"Spearman={sp if sp is not None else float('nan'):.3f} | win={n_win}/{len(scored)}")


def ols_tilt(xs_matrix, ys):
    from djia_backtest import ols_tilt as _ot
    return _ot(xs_matrix, ys)


if __name__ == "__main__":
    main()