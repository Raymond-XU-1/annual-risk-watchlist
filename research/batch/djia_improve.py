"""Improve the DJIA text-volatility signal: literature-aligned features and outcomes.

Improvements over djia_signal/djia_backtest v2:
  * Outcome alignment (risk-factor disclosure responses are short-lived, e.g.
    Kravet & Muslu 2013; Campbell et al. 2014):
      - primary window days 1-21 (SPY-excess and idiosyncratic), pre-committed here
      - days 22-63 kept as robustness
  * New features:
      - new_token_share: tokens in later blocks with prior-match sim < 0.5 / all later tokens
      - d_words: (later words - prior words) / prior words
      - d_neg_tone: later - prior share of LM-style negative words (public subset)
      - existing: novelty_w, new_block_w, realized_w, upward_w, top10_signal, T
  * Outcome cleaning:
      - cohort-demeaned excess (minus mean excess of same filing-month cohort)
      - idiosyncratic vol change from daily (r_firm - r_SPY) residuals
  * Supervised calibration: realized-event probability via leave-one-out logistic
    regression on the audited pairs (features -> agent yes), used as text signal;
    unaudited pairs use a full-sample fit (marked separately).
"""
import csv
import json
import math
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "finance"))
import djia_signal as ds  # noqa: E402
from djia_backtest import read_csv, sessions_list, window_status_market, SPY  # noqa: E402

OUT = HERE / "results"

# Public Loughran-McDonald-style negative word subset (10-K tone proxy; not the full dictionary)
NEGATIVE = set("""abandon abandonments abnormal adverse adversely alleviate alleged allegations
arbitration assessment assessments assumption assumptions breach breaches burden burdens
cancel cancellation challenge charges claims collapse collateral condemnation conduct
confidentiality confiscation conflict conflicts consequences constraints contamination
contingent contractual corrective costly court criminal cyber damage damages debt debts
decline decreased decreases default defaults deficiency deficiencies deficit delay delays
delinquency delinquencies demand deterioration deteriorated deter deterrent difficulties
discontinuance disruption disputes dissolution distress diversion divestiture downgrade
elimination embargo embargoes enforcement epidemic erosion error errors escalations
evasion exception excess exclusion expropriation failure failures fault fines fluctuation
fluctuations forfeiture fraud fraudulent impairment impairments inability inadequate
incident incidents increases increasing ineffectiveness inflation infringement infringement
inspections instability insufficient insurance interruptions invalid intervention
investigations investor labor lawsuits liability liabilities liable limitation limitations
litigation losses loss margin markdowns misappropriated misconduct mitigation moratorium
negative negligence nonperformance obligations obsolescence operational overcapacity
oversight pandemic penalties penalty pension petition plaintiffs potential precautionary
prejudice pressure pricing privacy proceedings prohibitions provisions prudential quarantine
quality recall recalls reclamation recourse redundancy regulatory rejection remediation
repayments repercussions repudiation reputation reputational reserves rescission restructuring
restrictions retaining revocation revocations risk risks sanction sanctions scrutiny security
seizure settlement settlements shortages solvency strain stress strikes stringent subpoena
subpoenas surcharges suspension tariffs tax taxation terminate terminated termination threat
threats tighten tightening uncertainties uncertainty unfavorable unpaid unrest unusual
valuation volatility violations vulnerabilities vulnerability warning warrant warranty
write-down write-offs written-down""".split())


def negative_share(text):
    tokens = ds.tokens(text)
    if not tokens:
        return 0.0
    return sum(1 for w in tokens if w in NEGATIVE) / len(tokens)


def features_for(prior_text, later_text):
    p_tok = len(ds.tokens(prior_text))
    l_tok = len(ds.tokens(later_text))
    d_words = (l_tok - p_tok) / max(p_tok, 1)
    prior = ds.blocks(prior_text)
    later = ds.blocks(later_text)
    prior_items = [(p, ds.tokens(t), 0) for p, t, _ in
                   ds.dedupe_prior([(p, t, 0) for p, t in prior])]
    new_tok = 0
    all_tok = 0
    for p, t in later:
        lt = ds.tokens(t)
        if not lt:
            continue
        all_tok += len(lt)
        sim, _, _ = max(((ds.cos_sim(lt, pt), pp, 0) for pp, pt, _ in prior_items), default=(0.0, 0, 0))
        if sim < 0.5:
            new_tok += len(lt)
    new_token_share = new_tok / all_tok if all_tok else 0.0
    d_neg = negative_share(later_text) - negative_share(prior_text)
    return dict(d_words=d_words, new_token_share=new_token_share, d_neg_tone=d_neg)


def agent_labels():
    labels = {}
    base = ROOT / "workswarm/runs/djia-agent-audit"
    if not base.exists():
        return labels
    for folder in sorted(base.iterdir()):
        cand = folder / "candidates.csv"
        if not cand.is_file():
            continue
        rows = read_csv(cand)
        if rows:
            labels[folder.name] = rows[0]["decision"]
    return labels


def idio_excess(price_rows, spy_rows, filed, sessions):
    """Idiosyncratic (market-residual) realized-vol changes for days 1-21 and 22-63."""
    firm = {d: p for d, p in price_rows}
    spy = {d: p for d, p in spy_rows}
    before = [d for d in sessions if d < filed][-64:]
    after = [d for d in sessions if d > filed][:63]
    if len(before) != 64 or len(after) != 63:
        return None
    common = sorted([d for d in firm if d in spy and before[0] <= d <= after[-1]])
    rs = []
    for i in range(1, len(common)):
        d = common[i]
        prev = common[i - 1]
        if firm.get(prev) and spy.get(prev):
            rf = math.log(firm[d] / firm[prev])
            rm = math.log(spy[d] / spy[prev])
            rs.append((d, rf - rm))
    if len(rs) < 10:
        return None

    def vol(xs):
        if len(xs) < 5:
            return None
        m = statistics.mean(xs)
        return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1) * 252)

    before_r = [r for d, r in rs if d < filed]
    after21 = [r for d, r in rs if d > filed][:21]
    after63 = [r for d, r in rs if d > filed][:63]
    vb, v21, v63 = vol(before_r), vol(after21), vol(after63)
    if vb is None or v21 is None or v63 is None:
        return None
    return dict(idio21=v21 - vb, idio63=v63 - vb)


def _det(m):
    if len(m) == 1:
        return m[0][0]
    return sum(((-1) ** j) * m[0][j] * _det([r[:j] + r[j + 1:] for r in m[1:]])
               for j in range(len(m)))


def _sigmoid(z):
    return 1.0 / (1.0 + math.exp(-max(min(z, 700), -700)))


def _logistic_fit(Xtr, Ytr, iters=60, step=0.5):
    k = len(Xtr[0])
    means = [statistics.mean([x[j] for x in Xtr]) for j in range(k)]
    Xc = [[x[j] - means[j] for j in range(k)] for x in Xtr]
    beta = [0.0] * k
    for _ in range(iters):
        p = [_sigmoid(sum(beta[j] * Xc[i][j] for j in range(k))) for i in range(len(Xtr))]
        W = [p[i] * (1 - p[i]) for i in range(len(Xtr))]
        H = [[sum(W[i] * Xc[i][a] * Xc[i][b] for i in range(len(Xtr))) for b in range(k)] for a in range(k)]
        g = [sum(Xc[i][j] * (Ytr[i] - p[i]) for i in range(len(Xtr))) for j in range(k)]
        try:
            d = _det(H)
            if abs(d) < 1e-12:
                break
            inv = [[((-1) ** (a + b)) * _det([row[:b] + row[b + 1:] for row in (H[:a] + H[a + 1:])]) / d
                    for b in range(k)] for a in range(k)]
            delta = [sum(inv[a][b] * g[b] for b in range(k)) for a in range(k)]
        except Exception:  # noqa: BLE001
            break
        beta = [beta[j] + step * delta[j] for j in range(k)]
    return beta, means


def _predict(beta, means, x, names):
    return _sigmoid(sum(beta[j] * (x[names[j]] - means[j]) for j in range(len(names))))


X_NAMES = ["t", "upward_w", "realized_w", "new_block_w", "new_token_share", "d_words", "d_neg_tone"]


def build():
    sessions = sessions_list()
    rows = []
    for r in read_csv(OUT / "djia_panel.csv"):
        if "error" in r:
            continue
        st = window_status_market(r, sessions)
        if st is None:
            continue
        prior_text = Path(r["text_prior"]).read_text(encoding="utf-8", errors="replace")
        later_text = Path(r["text_later"]).read_text(encoding="utf-8", errors="replace")
        feats = features_for(prior_text, later_text)
        excess63 = (float(st["future_22_63"]) - float(st["trailing"])) - \
                   (float(st["spy_22_63"]) - float(st["spy_trailing"]))
        excess21 = (float(st["future_1_21"]) - float(st["trailing"])) - \
                   (float(st["spy_1_21"]) - float(st["spy_trailing"]))
        price_rows = [(x["date"], float(x["adjusted_close"]))
                      for x in read_csv(ROOT / "research/local_inputs" / f"{r['ticker']}.csv")]
        spy_rows = [(x["date"], float(x["adjusted_close"])) for x in read_csv(SPY)]
        idio = idio_excess(price_rows, spy_rows, r["filed"], sessions)
        rows.append(dict(case=r["case"], filed=r["filed"], month=r["filed"][:7],
                         novelty_w=float(r["novelty_w"]), new_block_w=float(r["new_block_w"]),
                         realized_w=float(r["realized_w"]), upward_w=float(r["upward_w"]),
                         top10_signal=float(r["top10_signal"]), t=float(r["t"]),
                         **feats, excess63=excess63, excess21=excess21,
                         idio21=idio["idio21"] if idio else None,
                         idio63=idio["idio63"] if idio else None))
    months = {}
    for x in rows:
        months.setdefault(x["month"], []).append(x)
    for m, xs in months.items():
        m63 = statistics.mean([x["excess63"] for x in xs])
        m21 = statistics.mean([x["excess21"] for x in xs])
        for x in xs:
            x["cohort63"] = x["excess63"] - m63
            x["cohort21"] = x["excess21"] - m21

    labels = agent_labels()
    rows_by = {x["case"]: x for x in rows}
    audited = [c for c in labels if c in rows_by and labels[c] in ("yes", "no")]
    for case in audited:
        others = [c for c in audited if c != case]
        if len({labels[c] for c in others}) < 2:
            rows_by[case]["prob_realized"] = 0.5
            continue
        Xtr = [[rows_by[c][n] for n in X_NAMES] for c in others]
        Ytr = [1.0 if labels[c] == "yes" else 0.0 for c in others]
        beta, means = _logistic_fit(Xtr, Ytr)
        rows_by[case]["prob_realized"] = _predict(beta, means, rows_by[case], X_NAMES)
    if len({labels[c] for c in audited}) == 2:
        Xtr = [[rows_by[c][n] for n in X_NAMES] for c in audited]
        Ytr = [1.0 if labels[c] == "yes" else 0.0 for c in audited]
        beta, means = _logistic_fit(Xtr, Ytr)
        for x in rows:
            if "prob_realized" not in x:
                x["prob_realized"] = _predict(beta, means, x, X_NAMES)
    for x in rows:
        x["prob_realized"] = x.get("prob_realized", 0.5)
        x["label"] = labels.get(x["case"], "")

    keys = ["case", "filed", "month", "t", "upward_w", "realized_w", "new_block_w",
            "top10_signal", "novelty_w", "new_token_share", "d_words", "d_neg_tone",
            "prob_realized", "label", "excess63", "excess21", "cohort63", "cohort21",
            "idio21", "idio63"]
    with (OUT / "djia_improved_panel.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for x in rows:
            w.writerow({k: ("" if x.get(k) is None else x[k]) for k in keys})
    print(f"improved panel: {len(rows)} rows -> results/djia_improved_panel.csv")


if __name__ == "__main__":
    build()