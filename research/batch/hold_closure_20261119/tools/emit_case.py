"""Emit the four required files for one reviewable case, then run the evidence checker.

Input is a case JSON with: case, output_folder, decision, prior, later, candidates
and review_md. Every anchor is verified literally (whitespace-normalised) against
the specified source text before anything is written, so a rejected anchor is
reported rather than saved.

Usage: python3 -B batch/hold_closure_20261119/tools/emit_case.py cases/CASE.json
"""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FIELDS = ["risk", "decision", "earlier_anchor", "later_anchor", "reason_en"]


def norm(text):
    return " ".join(text.split())


def main(case_json):
    spec = json.loads(Path(case_json).read_text(encoding="utf-8"))
    recpath = ROOT / "batch/hold_closure_20261119/recovery_manifest.json"
    recs = {r["document"]: r for r in json.loads(recpath.read_text())} if recpath.exists() else {}
    for side in ("prior", "later"):
        meta = spec[side]
        if meta.get("from_recovery"):
            rec = recs[meta["document"]]
            meta.update(document=rec["document"], text=rec["text"], sha256=rec["text_sha256"],
                        filed=rec["filed"], accession=rec["accession"], cik=rec["cik"],
                        fiscal_year_focus=rec["fiscal_year_focus"], period_end=rec["period_end"],
                        coverage_complete=rec["status"] == "verified",
                        identity_evidence=rec.get("identity_evidence") or (
                            f"{rec['issuer']} (CIK {rec['cik']}), form {rec['form']}, fiscal year {rec['fiscal_year_focus']}, "
                            f"period end {rec['period_end']}, filed {rec['filed']}, accession {rec['accession']}. "
                            f"Verified from the primary document {rec['official_url']} and cross-checked against the EDGAR submissions record; "
                            f"raw sha256 {rec['raw_sha256'][:16]}..., extracted text sha256 {rec['text_sha256'][:16]}..., "
                            f"boundaries lines {rec.get('start_heading','')[:40]!r} to {rec.get('next_heading_excluded','')[:40]!r}. {rec['issue']}"))
    folder = ROOT / spec["output_folder"]
    folder.mkdir(parents=True, exist_ok=True)
    texts = {}
    rawtexts = {}
    for side in ("prior", "later"):
        meta = dict(spec[side])
        path = ROOT / meta["text"]
        if not path.is_file():
            raise SystemExit(f"missing text {path}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if meta.get("sha256") and meta["sha256"] != actual:
            raise SystemExit(f"{side} sha256 mismatch: recorded {meta['sha256']} actual {actual}")
        meta["sha256"] = actual
        meta["coverage_complete"] = bool(meta["coverage_complete"])
        spec[side] = meta
        texts[side] = norm(path.read_text(encoding="utf-8-sig"))
        rawtexts[side] = path.read_text(encoding="utf-8-sig")

    bad = []
    for row in spec["candidates"]:
        for field, side in (("earlier_anchor", "prior"), ("later_anchor", "later")):
            if row[field] not in rawtexts[side]:
                if norm(row[field]) in texts[side]:
                    bad.append((row["risk"], field, "normalised-only match (line break inside): " + row[field][:60]))
                else:
                    bad.append((row["risk"], field, row[field][:80]))
        if row["decision"] not in ("yes", "no", "review"):
            bad.append((row["risk"], "decision", row["decision"]))
        for k in FIELDS:
            if not str(row.get(k, "")).strip():
                bad.append((row["risk"], k, "blank"))
    if bad:
        print("REJECTED (anchor/field problems):")
        for b in bad:
            print("  ", b)
        raise SystemExit(1)

    with (folder / "candidates.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        for row in spec["candidates"]:
            writer.writerow({k: row[k] for k in FIELDS})

    (folder / "filing_decision.txt").write_text(spec["decision"].strip() + "\n", encoding="utf-8")

    inputs = {"case": spec["case"], "prior": spec["prior"], "later": spec["later"]}
    (folder / "input_manifest.json").write_text(json.dumps(inputs, indent=2, ensure_ascii=False) + "\n",
                                                encoding="utf-8")

    review = spec["review_md"]
    marker = "## Checker output"
    pre = review.split(marker)[0].rstrip()
    (folder / "review.md").write_text(pre + "\n", encoding="utf-8")
    run = [sys.executable, "-B", str(ROOT / "skills/filing-risk-review/check_evidence.py"),
           str(ROOT / spec["prior"]["text"]), str(ROOT / spec["later"]["text"]), str(folder)]
    proc = subprocess.run(run, capture_output=True, text=True)
    out = (proc.stdout + proc.stderr).strip()
    review = pre + "\n\n" + marker + "\n\n```\n" + out + "\n```\n"
    (folder / "review.md").write_text(review, encoding="utf-8")

    print(f"wrote {folder}")
    print("checker rc", proc.returncode)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])