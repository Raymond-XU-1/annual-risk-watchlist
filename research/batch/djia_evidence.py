"""Evidence cards for the DJIA audit subset: which risk blocks moved UP most.

For each audit pair, use the same matching as djia_signal to list the matched
blocks that moved up by at least two positions, ranked by (later position weight
* shift). Save short verbatim snippets from both years so a reviewer (human or
agent) can open the exact passages.
"""
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import djia_signal as ds  # noqa: E402

OUT = HERE / "results"


def snippet(text, limit=320):
    t = " ".join(text.split())
    return t[:limit] + ("..." if len(t) > limit else "")


def cards_for(prior_text, later_text, top_n=5):
    prior = ds.blocks(prior_text)
    later = ds.blocks(later_text)
    prior_items = ds.dedupe_prior([(p, t, 0) for p, t in prior])
    prior_items = [(p, ds.tokens(t)) for p, t, _ in prior_items]
    cards = []
    for p, t in later:
        lt = ds.tokens(t)
        if not lt:
            continue
        best = max(((ds.cos_sim(lt, pt), pp) for pp, pt in prior_items), default=(0.0, 0))
        sim, pp = best
        if sim >= 0.15 and pp > 0 and (pp - p) >= 2:
            shift = pp - p
            cards.append((ds.w_pos(p) * shift, p, pp, shift, sim, t, prior[pp - 1][1]))
    cards.sort(key=lambda c: -c[0])
    return cards[:top_n], len(later), len(prior)


def main():
    rows = list(csv.DictReader(open(OUT / "djia_audit_manifest.csv", encoding="utf-8-sig")))
    main_rows = list(csv.DictReader(open(OUT / "djia_panel.csv", encoding="utf-8-sig")))
    panel = {r["case"]: r for r in main_rows}
    out_rows = []
    md_lines = ["# DJIA audit evidence cards (top upward-moving risk blocks)", ""]
    for r in rows:
        case = r["case"]
        prior_text = Path(r["prior_text"]).read_text(encoding="utf-8", errors="replace")
        later_text = Path(r["later_text"]).read_text(encoding="utf-8", errors="replace")
        cards, n_later, n_prior = cards_for(prior_text, later_text)
        for rank, (score, later_pos, prior_pos, shift, sim, later_s, prior_s) in enumerate(cards, 1):
            out_rows.append(dict(case=case, later_rank=later_pos, prior_rank=prior_pos,
                                 shift=shift, sim=round(sim, 2), later_snippet=snippet(later_s),
                                 prior_snippet=snippet(prior_s)))
        p = panel.get(case, {})
        md_lines.append(f"## {case}  (T={p.get('t', '')}, up={p.get('upward_w', '')}, "
                        f"blocks {n_prior}->{n_later})")
        if not cards:
            md_lines.append("- no matched block moved up by >=2 positions")
        for rank, (score, later_pos, prior_pos, shift, sim, later_s, prior_s) in enumerate(cards, 1):
            md_lines.append(f"- **Moved up {shift} places (prior {prior_pos} -> later {later_pos}), "
                            f"sim={sim:.2f}**")
            md_lines.append(f"  - later: {snippet(later_s, 220)}")
            md_lines.append(f"  - prior: {snippet(prior_s, 220)}")
        md_lines.append("")
    with (OUT / "djia_evidence_cards.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()) if out_rows else ["case"])
        w.writeheader()
        w.writerows(out_rows)
    (OUT / "djia_evidence_cards.md").write_text("\n".join(md_lines))
    print(f"evidence cards: {len(out_rows)} rows -> djia_evidence_cards.csv/.md")


if __name__ == "__main__":
    main()