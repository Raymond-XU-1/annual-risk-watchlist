"""Build the offline analyst view from the project's checked local outputs."""
import argparse
import json
from html import escape
from pathlib import Path
from urllib.parse import quote

from djia_direction_r2 import TEXT_QC, case_forecasts, read
from djia_backtest import FLAGGED, sessions_list


def link(path, label):
    return f'<a href="{quote(str(path), safe="/")}">{escape(label)}</a>'


def pct(value):
    return f"{100 * value:.2f}%"


FROZEN_RUN = Path("batch/results/agent_evidence_20261123")
PRIMARY = ("22_63", "level")
SECONDARY = ("1_21", "excess")
DISPLAY_MODELS = {
    PRIMARY: (("A", "Historical stock volatility"), ("B", "Filing text"),
              ("C_content_20", "Text + promoted risk passages"),
              ("D_evidence_20", "Text + agent event evidence")),
    SECONDARY: (("price_drift", "Prices only"), ("calibrated_B", "Filing text"),
                ("calibrated_C_content_20", "Text + promoted risk passages"),
                ("calibrated_B+label_20", "Text + agent yes/no only"),
                ("calibrated_D_evidence_20", "Text + agent event evidence")),
}


def read_frozen_run(root):
    folder = root / FROZEN_RUN
    if not folder.is_dir():
        return "", {}
    scores = {(r["window"], r["target"], r["model"]): r for r in read(folder / "scores.csv")}
    per_case = {}
    for r in read(folder / "predictions.csv"):
        endpoint = (r["window"], r["target"])
        if r["model"] in dict(DISPLAY_MODELS.get(endpoint, ())):
            per_case.setdefault(r["case"], {}).setdefault(endpoint, {})[r["model"]] = r
    summary = ['<details><summary>Final model comparison · 23 November 2026</summary>',
               '<p>Mean absolute forecast error (MAE) is in annualized volatility percentage points. Lower is better. The benchmark-relative R² compares squared errors with a forecast of unchanged volatility or zero market-adjusted change.</p>']
    for endpoint, models in DISPLAY_MODELS.items():
        n = scores[(*endpoint, models[0][0])]["n"]
        title = ("Days 22–63 · stock volatility" if endpoint == PRIMARY
                 else "Days 1–21 · stock volatility change less SPY volatility change")
        summary.append(f'<h3>{title}</h3><p>{escape(n)} filing pairs'
                       + (' · common historical mean-change adjustment for every model' if endpoint == SECONDARY else '')
                       + '.</p><table><tr><th>Model</th><th>MAE</th><th>R²</th></tr>')
        for model, label in models:
            row = scores[(*endpoint, model)]
            summary.append(f'<tr><th>{escape(label)}</th><td>{float(row["mae"]):.3f}</td><td>{float(row["r2"]):.3f}</td></tr>')
        summary.append('</table>')
    delta = scores[(*SECONDARY, "calibrated_D_evidence_20")]
    summary.append('<p>The short-window comparison was exploratory. The issuer-bootstrap 95% interval for the MAE difference between the evidence model and filing text was '
                   + f'{float(delta["ci_low"]):+.3f} to {float(delta["ci_high"]):+.3f} percentage points.</p>')
    summary += [link(FROZEN_RUN / "scores.csv", "All model scores"), ' · ',
                link(FROZEN_RUN / "README.md", "Sample rules and limitations"), '</details>']
    return ''.join(summary), per_case


def frozen_forecasts(case_results):
    content = ['<h3>Forecast comparison for this filing</h3>']
    for endpoint, models in DISPLAY_MODELS.items():
        title = ('Days 22–63 · stock volatility' if endpoint == PRIMARY
                 else 'Days 1–21 · stock volatility change less SPY volatility change')
        content.append(f'<p><strong>{title}</strong></p>')
        if endpoint not in case_results:
            content.append('<p>This filing was outside the scored sample for this window.</p>')
            continue
        rows = case_results[endpoint]
        def value(x):
            amount = 100 * float(x)
            return f'{amount:.2f}%' if endpoint == PRIMARY else f'{amount:+.2f} pp'
        content.append('<table><tr><th>Model</th><th>Prediction</th></tr>')
        for model, label in models:
            content.append(f'<tr><th>{escape(label)}</th><td>{value(rows[model]["prediction"])}</td></tr>')
        actual = rows[models[0][0]]["actual"]
        content.append('</table><details><summary>Reveal observed outcome</summary>'
                       + f'<p>{title} <strong>{value(actual)}</strong></p></details>')
    return ''.join(content)


def build(root, output, results=None):
    results = results or root / "batch/results"
    frozen_summary, frozen_cases = read_frozen_run(root)
    panel = read(results / "djia_panel.csv")
    universe = json.loads((root / "batch/djia_universe.json").read_text())
    preds = {case: (actual, pred, base) for case, target, actual, pred, base in
             case_forecasts(read(results / "djia_forecasts.csv"), TEXT_QC, sessions_list())
             if target == "firm_level"}
    from review_registry import read_registry
    reviews = {r["case"]:r for r in read_registry(root, panel)}
    passage_file = results / "filing_passages.csv"
    passages = {r["case"]:r for r in read(passage_file)} if passage_file.is_file() else {}
    moves = {}
    for r in read(results / "djia_order_moves.csv"):
        moves.setdefault(r["case"], r)
    cases = []
    for entry in sorted(panel, key=lambda r: r["case"]):
        case = entry["case"]
        ticker, prev, curr = case.split("-")
        held = bool({ticker+"-"+prev,ticker+"-"+curr} & (FLAGGED | TEXT_QC))
        content = [f'<h2>{escape(ticker)} <small>{prev} → {curr}</small></h2>',
                   f'<p>Filing date <strong>{escape(entry["filed"])}</strong></p>']
        for yr in (prev,curr):
            path = Path(universe[ticker+"-"+yr]["text"])
            absolute = (root/path).resolve()
            content.append(link(absolute.relative_to(root.resolve()), yr+" Item 1A")+" ")
        if held:
            content.append('<p class="note">Source under review. This pair is excluded from the forecast replay.</p>')
        if case=="AAPL-2024-2025":
            run = root / "workswarm/runs/AAPL-2024-2025-watchlist"
            tariff = next(r for r in read(run/"watchlist.csv") if "tariff" in r["risk"].lower())
            kpi = read(run/"metrics.csv")
            content += ['<h3>What changed for the analyst?</h3>',
                        '<p>Apple disclosed new tariffs. Management identified a drag on Products gross margin even as consolidated gross margin rose from '
                        +escape(kpi[0]["gross_margin_pct"])+'% to '+escape(kpi[1]["gross_margin_pct"])+'%.</p>',
                        '<blockquote>'+escape(tariff["check_anchor"])+'</blockquote>',
                        '<p><strong>Next earnings question</strong><br>'+escape(tariff["next_question"])+'</p>',
                        link("Apple Risk Watchlist.html","Inspect both 10-Ks, the margin reconciliation and all three questions")]
        elif reviews[case]["saved_decision"]:
            folder=root/reviews[case]["review_folder"]
            rows=read(folder/"candidates.csv")
            decision=reviews[case]["saved_decision"]
            r=next((r for r in rows if r["decision"]==decision),rows[0])
            content += ['<h3>Agent evidence</h3>','<p>'+escape(r["risk"])+'</p>']
            if reviews[case]["review_status"] in {"source hold", "adjudication hold"}:
                content.append('<p class="note">Event judgment under review.</p>')
            else:
                content.append('<p>Filing-level decision: <strong>'+escape(decision)+'</strong></p>')
            content += ['<blockquote>'+escape(r["earlier_anchor"])+'</blockquote>',
                        '<blockquote>'+escape(r["later_anchor"])+'</blockquote>',
                        link((folder/"review.md").relative_to(root),"Open the case review")]
            for filename, label in (("adjudication_hold.md", "Why this event judgment needs review"),
                                    ("order_correction.md", "Read the corrected heading-order evidence")):
                note = folder / filename
                if note.is_file():
                    content.append('<p>'+link(note.relative_to(root), label)+'</p>')
        else:
            content.append('<p>No completed filing-level audit in this set.</p>')
        if not held and case in passages:
            pair = passages[case]
            content.append("<details><summary>Compare a change in Item 1A wording</summary>"
                           "<p>The programme matched these paragraphs by shared words. Read both passages to judge the business implication.</p>")
            for side, year in (("prior",prev),("later",curr)):
                content.append("<small>"+year+" · source line "+escape(pair[side+"_line"])+"</small>"
                               "<blockquote>"+escape(pair[side+"_quote"])+"</blockquote>")
            content.append("</details>")
        if not held and case in moves:
            m = moves[case]
            content.append("<details><summary>Inspect a risk heading that moved earlier</summary>"
                           "<p>Position among matched headings: "+escape(m["prior_shared_rank"])+" → "+escape(m["later_shared_rank"])+".</p>"
                           "<blockquote>"+escape(m["earlier_heading"])+"</blockquote><blockquote>"+escape(m["later_heading"])+"</blockquote>"
                           "<p>A change of position may also follow a reorganization of a whole category.</p></details>")
        if frozen_summary:
            content.append(frozen_forecasts(frozen_cases.get(case, {})))
        if case in preds:
            actual,pred,base=preds[case]
            if frozen_summary:
                content.append('<details><summary>Earlier position-weighted text benchmark</summary>')
            content+=['<h3>Volatility forecast at filing</h3>',
                      '<p>Annualized stock volatility for trading days 22–63. The text model uses Item 1A wording changes and paragraph positions. It uses no later price observations to fit this forecast.</p>',
                      f'<table><tr><th>Prior 63-day price baseline</th><td>{pct(base)}</td></tr><tr><th>Price baseline + filing text</th><td>{pct(pred)}</td></tr></table>',
                      '<details><summary>Reveal the observed outcome</summary>',
                      f'<p>Realized volatility: <strong>{pct(actual)}</strong>.</p><p>Absolute error: {100*abs(base-actual):.2f} percentage points for the price baseline and {100*abs(pred-actual):.2f} for the text model.</p>',
                      link("batch/results/djia_benchmark_r2.csv","Compare aggregate out-of-sample results (structural_text_qc_sensitivity)")+'</details>']
            if frozen_summary:
                content.append('</details>')
        elif not held and not frozen_summary:
            content.append('<p class="note">Insufficient mature training history or signal variation for this forecast.</p>')
        cases.append((case,''.join(content)))
    options=''.join(f'<option value="{k}"'+(' selected' if k=='AAPL-2024-2025' else '')+f'>{k}</option>' for k,_ in cases)
    articles=''.join(f'<article id="{k}"'+('' if k=='AAPL-2024-2025' else ' hidden')+'>'+v+'</article>' for k,v in cases)
    output.write_text('''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>10-K risk and volatility review</title>
<style>*{box-sizing:border-box}body{max-width:780px;margin:0 auto;padding:35px 20px 60px;background:#f7f6f1;color:#1a3531;font:17px/1.55 system-ui,sans-serif}h1,h2{font-family:Georgia,serif;line-height:1.1}h1{font-size:clamp(2.3rem,6vw,3.6rem);margin:.25em 0 .55em}h2{font-size:2rem}small{font:normal 1.05rem system-ui}h3{margin:1.55em 0 .2em}select{padding:.5em;font:inherit}a,summary{color:#155639}summary{cursor:pointer;font-weight:650}blockquote,.note,details{background:#eaf0e8;padding:14px 18px;margin:1em 0;border-left:3px solid #528067}table{border-collapse:collapse;width:100%}th,td{padding:.45em 0;border-bottom:1px solid #b4c4ba;text-align:left}td{text-align:right}article{margin-top:1em;border-top:2px solid #265e49}</style>
<header><h1>10-K risk and volatility review</h1></header>'''+frozen_summary+'''<label for="case">Filing pair </label><select id="case">'''+options+'</select><main>'+articles+'''</main>
<script>const select=document.getElementById("case"); select.addEventListener("change",()=>{for(const a of document.querySelectorAll("article")){a.hidden=a.id!==select.value;for(const d of a.querySelectorAll("details"))d.open=false;}});</script></html>''', encoding="utf-8")


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[1])
    cli.add_argument("--output",type=Path)
    args=cli.parse_args()
    if args.output is None or args.output.resolve()==(args.project/"Filing Risk Review.html").resolve():
        import subprocess,sys
        raise SystemExit(subprocess.call([sys.executable, "-B", args.project.resolve()/"post_presentation/programme/build.py"]))
    build(args.project,args.output)
