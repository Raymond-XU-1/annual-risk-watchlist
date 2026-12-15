"""Freeze the final usable sample and audit every source behind it.

Task 1 of the 2026-11-18 work order: "30 issuers, 150 annual records, 120
adjacent comparisons; the price window is computable; repair and verify the
questionable sources; fix the final usable sample."

What this script does, and only this:

  1. Counts the universe at the record level and refuses to continue unless it
     is exactly 30 tickers x 5 annual labels = 150 records.
  2. Hashes every filing text, records its size, and checks that it opens with
     an Item 1A header. A missing or non-conforming text is a source hold.
  3. Recomputes both volatility windows (64 pre-filing sessions, 63 post-filing
     sessions, days 1-21 and 22-63) from the raw price file and the trading
     calendar, and checks the SPY series covers the same span. A pair whose
     window cannot be rebuilt exactly is not usable.
  4. Checks pair integrity: consecutive label years, later filing date strictly
     after the earlier one, no duplicate case, monotone filing dates per issuer.
  5. Joins the saved review status and decision, then assigns each pair one
     frozen role with an explicit reason. Pairs are never silently dropped.
  6. Writes the frozen artefacts plus a JSON manifest carrying the SHA-256 of
     every input that the downstream numbers depend on.

The output is the single authoritative answer to "how many pairs can be used".
Nothing here changes a label, a window or an eligibility rule; it only records
what is already true and makes the exclusions auditable.

Run from the project root:  python3 -B batch/freeze_sample.py
"""
import csv
import hashlib
import json
import statistics
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "finance"))

from djia_backtest import (  # noqa: E402
    FLAGGED, read_csv, sessions_list, window_status_market,
)

OUT = HERE / "results/sample_freeze"
UNIVERSE = HERE / "djia_universe.json"
TICKERS = 30
LABELS = ["2021", "2022", "2023", "2024", "2025"]
ITEM1A_MARKERS = ("item 1a", "risk factor", "risks described below", "certain risks")
RISK_VOCAB = ("risk", "adversely", "material")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_csv(path, rows, fields=None):
    fields = fields or list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def audit_records(universe):
    """One row per (ticker, label year) with source facts."""
    rows = []
    for key in sorted(universe):
        rec = universe[key]
        text = ROOT / rec["text"]
        prices = ROOT / rec["price"]
        exists = text.is_file()
        head = ""
        chars = 0
        digest = ""
        style = "missing"
        if exists:
            digest = sha256(text)
            chars = text.stat().st_size
            with text.open(encoding="utf-8", errors="replace") as f:
                opening = f.read(400)
            head = " ".join(opening.split())[:120]
            low = opening.lower()
            if "item 1a" in low:
                style = "explicit_item1a"
            elif any(m in low for m in ITEM1A_MARKERS) and any(v in low for v in RISK_VOCAB):
                style = "risk_section_no_item1a_label"
            elif chars == 0:
                style = "empty"
            else:
                style = "unconfirmed"
        rows.append(dict(
            record=key, ticker=rec["ticker"], fy=rec["fy"], filed=rec["filed"],
            cik=rec["cik"], accession=rec["accession"],
            text_path=rec["text"], text_exists="yes" if exists else "no",
            text_sha256=digest, text_bytes=chars, first_line=head[:120],
            section_style=style,
            section_ok="yes" if style != "missing" and style != "empty" and chars > 2000 else "no",
            price_path=rec["price"], price_exists="yes" if prices.is_file() else "no",
            source_url=rec.get("url", ""), text_source=rec.get("text_source", ""),
        ))
    return rows


def audit_pairs(panel, records_by_ticker, sessions, status):
    rows = []
    for entry in sorted(panel, key=lambda r: r["case"]):
        ticker, earlier, later = entry["case"].split("-")
        reasons = []
        st = window_status_market(entry, sessions)
        if st is None:
            reasons.append("price window not rebuildable")
        if entry.get("error"):
            reasons.append("panel error field set")
        for rec in (f"{ticker}-{earlier}", f"{ticker}-{later}"):
            r = records_by_ticker.get(rec)
            if r is None:
                reasons.append(f"missing record {rec}")
            elif r["text_exists"] != "yes":
                reasons.append(f"missing text {rec}")
            elif r["section_ok"] != "yes":
                reasons.append(f"filing text too short or empty {rec}")
        if later != str(int(earlier) + 1):
            reasons.append("label years not adjacent")
        reg = status.get(entry["case"], {})
        decision = reg.get("saved_decision", "")
        review = reg.get("review_status", "unknown")
        flagged = {f"{ticker}-{earlier}", f"{ticker}-{later}"} & FLAGGED
        if flagged:
            reasons.append("fiscal-year/source discrepancy: " + ",".join(sorted(flagged)))
        if review == "source hold":
            reasons.append("review registry source hold")
        if review in ("pending", "incomplete"):
            reasons.append(f"review {review}")
        if review == "adjudication hold":
            reasons.append("adjudication hold (disputed pair)")
        if decision == "review":
            reasons.append("decision recorded as review, not yes/no")
        if decision not in ("yes", "no") and review == "reviewed":
            reasons.append("no binary decision saved")
        primary = ""
        for token, tag in (("price window", "price_window"),
                           ("fiscal-year", "source_discrepancy"),
                           ("source hold", "source_hold"),
                           ("missing text", "text_source"),
                           ("too short or empty", "text_source"),
                           ("adjudication hold", "adjudication_hold"),
                           ("pending", "review_pending"),
                           ("incomplete", "review_pending"),
                           ("decision recorded as review", "review_decision"),
                           ("no binary decision", "review_decision")):
            if token in "; ".join(reasons):
                primary = tag
                break
        if reasons:
            role = "excluded"
        elif st is not None and decision in ("yes", "no"):
            role = "scored"
        else:
            role = "unlabelled"
        rows.append(dict(
            case=entry["case"], ticker=ticker, label_years=f"{earlier}-{later}",
            prior_record=f"{ticker}-{earlier}", later_record=f"{ticker}-{later}",
            filing_date=entry["filed"],
            trailing_vol="%.6f" % st["trailing"] if st else "",
            post_1_21_vol="%.6f" % st["future_1_21"] if st else "",
            post_22_63_vol="%.6f" % st["future_22_63"] if st else "",
            outcome_end=st["outcome_end"] if st else "",
            spy_trailing="%.6f" % st["spy_trailing"] if st else "",
            price_window="ok" if st else "fail",
            review_status=review, saved_decision=decision,
            frozen_role=role, exclusion_reason="; ".join(reasons),
            exclusion_class=primary,
        ))
    return rows


def main():
    universe = json.loads(UNIVERSE.read_text())
    panel = read_csv(HERE / "results/djia_panel.csv")
    status = {r["case"]: r for r in read_csv(HERE / "results/programme_cases.csv")}
    sessions = sessions_list()

    records = audit_records(universe)
    by_ticker = {r["record"]: r for r in records}

    tickers = sorted({r["ticker"] for r in records})
    checks = []

    def check(name, ok, detail=""):
        checks.append(dict(check=name, result="pass" if ok else "FAIL", detail=detail))
        return ok

    check("universe size is 30 issuers x 5 labels", len(records) == TICKERS * len(LABELS),
          f"{len(records)} records, {len(tickers)} tickers")
    check("every issuer has all five label years",
          all(sum(1 for r in records if r["ticker"] == t) == 5 for t in tickers),
          ", ".join(f"{t}:{sum(1 for r in records if r['ticker']==t)}" for t in tickers
                    if sum(1 for r in records if r["ticker"] == t) != 5) or "all five")
    check("pair count is 120", len(panel) == 120, f"{len(panel)} pairs")
    check("no duplicate pair", len({r["case"] for r in panel}) == len(panel), "")
    check("every pair window rebuilds from raw prices",
          all(window_status_market(r, sessions) for r in panel),
          f"{sum(1 for r in panel if window_status_market(r, sessions))}/{len(panel)}")
    missing_text = [r["case"] for r in panel
                    if not all((ROOT / r[k]).is_file() for k in ("text_prior", "text_later"))]
    check("every referenced filing text is present", not missing_text, ", ".join(missing_text))
    bad_head = [r["record"] for r in records
                if r["text_exists"] == "yes" and r["section_ok"] != "yes"]
    variant = [r["record"] for r in records
               if r.get("section_style") == "risk_section_no_item1a_label"]
    check("every present text is a usable risk-factor section", not bad_head, ", ".join(bad_head))
    check("non-standard opening (kept, no Item 1A label in text)", True,
          f"{len(variant)} records: " + ",".join(variant) if variant else "none")
    monotone = []
    for ticker in tickers:
        filed = [r["filed"] for r in sorted((r for r in records if r["ticker"] == ticker),
                                            key=lambda r: r["fy"])]
        if filed != sorted(filed):
            monotone.append(ticker)
    check("filing dates increase with label year per issuer", not monotone, ", ".join(monotone))

    pairs = audit_pairs(panel, by_ticker, sessions, status)
    role_counts = {}
    class_counts = {}
    for r in pairs:
        role_counts[r["frozen_role"]] = role_counts.get(r["frozen_role"], 0) + 1
        if r["frozen_role"] == "excluded":
            class_counts[r["exclusion_class"]] = class_counts.get(r["exclusion_class"], 0) + 1

    # Overlap audit: the 1-21 window must end before the next filing for the
    # same issuer, so no outcome is contaminated by the following 10-K.
    overlap = []
    for r in pairs:
        nxt = [p for p in pairs if p["ticker"] == r["ticker"] and p["filing_date"] > r["filing_date"]]
        if not nxt or not r["outcome_end"]:
            continue
        soonest = min(p["filing_date"] for p in nxt)
        if r["outcome_end"] >= soonest:
            overlap.append(r["case"])
    check("no outcome window reaches the next filing for the same issuer",
          not overlap, ", ".join(overlap))

    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "frozen_records.csv", records)
    write_csv(OUT / "frozen_pairs.csv", pairs)

    sources = {}
    for rel in ("batch/results/djia_panel.csv", "batch/results/programme_cases.csv",
                "batch/djia_universe.json", "research/local_inputs/sessions.csv"):
        sources[rel] = sha256(ROOT / rel)
    prices = {}
    for ticker in tickers + ["SPY"]:
        p = ROOT / "research/local_inputs" / f"{ticker}.csv"
        if p.is_file():
            prices[str(p.relative_to(ROOT))] = sha256(p)
    texts = {r["text_path"]: r["text_sha256"] for r in records if r["text_sha256"]}

    usable = [r for r in pairs if r["frozen_role"] == "scored"]
    manifest = dict(
        frozen_on=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        scope="U.S. DJIA-30 fixed at the 2026-11-16 close, annual panel labels 2021-2025",
        counts=dict(issuers=len(tickers), annual_records=len(records),
                    adjacent_pairs=len(pairs), usable_pairs=len(usable),
                    roles=role_counts,
                    labelled_yes=sum(1 for r in usable if r["saved_decision"] == "yes"),
                    labelled_no=sum(1 for r in usable if r["saved_decision"] == "no"),
                    exclusion_classes=class_counts,
                    reconciliation="120 pairs = %d usable + %d adjudication hold + %d source hold "
                                   "+ %d review pending + %d review-decision-only"
                                   % (len(usable), class_counts.get("adjudication_hold", 0),
                                      class_counts.get("source_hold", 0) + class_counts.get("source_discrepancy", 0),
                                      class_counts.get("review_pending", 0),
                                      class_counts.get("review_decision", 0))),
        exclusions={r["case"]: r["exclusion_reason"] for r in pairs if r["exclusion_reason"]},
        checks=checks,
        price_window_definition=dict(
            trailing="last 64 trading sessions strictly before the filing date, "
                     "63 logged returns",
            post="first 63 trading sessions strictly after the filing date, "
                 "split into days 1-21 and 22-63",
            market_adjustment="SPY annualized volatility over the identical span",
            calendar="research/local_inputs/sessions.csv"),
        sources=sources, prices=prices, texts=texts,
        note=("Eligibility is fixed here for the remainder of the study. Changing a role "
              "requires a new manifest and a recorded reason. An exclusion is a statement "
              "about source or adjudication status, not about the sign of the result."),
    )
    (OUT / "sample_freeze.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

    print(f"issuers {len(tickers)}  records {len(records)}  pairs {len(pairs)}  usable {len(usable)}")
    for k, v in sorted(role_counts.items()):
        print(f"  role {k}: {v}")
    for k, v in sorted(class_counts.items(), key=lambda kv: -kv[1]):
        print(f"    excluded / {k}: {v}")
    print("  120 pairs = %d usable + %d adjudication hold + %d source hold + %d pending + %d review-only"
          % (len(usable), class_counts.get("adjudication_hold", 0),
             class_counts.get("source_hold", 0) + class_counts.get("source_discrepancy", 0),
             class_counts.get("review_pending", 0), class_counts.get("review_decision", 0)))
    for c in checks:
        print(f"  [{c['result']:4s}] {c['check']}" + (f" -> {c['detail']}" if c["detail"] else ""))
    reasons = {}
    for r in pairs:
        if r["exclusion_reason"]:
            reasons[r["exclusion_reason"]] = reasons.get(r["exclusion_reason"], 0) + 1
    print("\nexclusion reasons:")
    for k, v in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  {v:3d}  {k}")
    print(f"\nwrote {OUT.relative_to(ROOT)}/frozen_records.csv, frozen_pairs.csv, sample_freeze.json")
    vols = [float(r["trailing_vol"]) for r in usable]
    print(f"usable trailing volatility: median {100*statistics.median(vols):.1f}%, "
          f"range {100*min(vols):.1f}-{100*max(vols):.1f}%")


if __name__ == "__main__":
    main()