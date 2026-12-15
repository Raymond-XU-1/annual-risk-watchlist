"""Offline checker controls using a fictional supplier delay and two years of accounts."""
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check import FIELDS, check


def save(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(rows)


def main(root):
    prior = "Parts shortages could delay delivery."
    current = "Parts shortages delayed orders."
    evidence = "We paid extra freight costs."
    lines = {
        "2023-1A": prior, "2023-7": "Deliveries were on time.", "2023-8": "Sales 100. Gross profit 40. Operating income 20.",
        "2024-1A": current, "2024-7": evidence, "2024-8": "Sales 200. Gross profit 70. Operating income 30.",
    }
    sources = {}
    for name, text in lines.items():
        path = root / f"{name}.txt"
        path.write_text(text)
        sources[name] = str(path)
    kpi = root / "kpis.csv"
    save(kpi, ["fy", "net_sales", "gross_profit", "operating_income"], [[2023, 100, 40, 20], [2024, 200, 70, 30]])
    manifest = root / "case.json"
    case = dict(prior=2023, current=2024, sources=sources, kpis=str(kpi))
    manifest.write_text(json.dumps(case))
    baseline = root / "item1a_only.md"
    baseline.write_text("Order delays occurred. What did they cost?")
    (root / "review.md").write_text("Freight costs rose. The size of the effect is unknown.")
    watch = root / "watchlist.csv"
    save(watch, FIELDS, [["Parts", "expanded", "realized", "2023-1A", prior, "2024-1A", current,
                          "2024-7", evidence, "Freight costs", "Gross margin", "How much extra freight?",
                          "Management confirmed a cost. Its effect on margin remains unclear."]])
    metrics = root / "metrics.csv"
    save(metrics, ["fy", "gross_margin_pct", "operating_margin_pct"], [[2023, 40, 20], [2024, 35, 15]])
    baseline_text = baseline.read_text()
    baseline.unlink()
    check(manifest, root)
    failures = 0

    def must_reject(reason):
        nonlocal failures
        try:
            check(manifest, root, require_baseline=True)
        except ValueError as error:
            if reason not in str(error):
                raise
            failures += 1
            return
        raise AssertionError(f"Unexpected pass for {reason}")

    must_reject("item1a_only.md")
    baseline.write_text(baseline_text)
    controls = [
        (watch, watch.read_text().splitlines()[0], "Empty or malformed"),
        (watch, watch.read_text().replace("2023-1A," + prior, "2024-1A," + current), "Wrong source year"),
        (watch, watch.read_text().replace("2024-7," + evidence, "2024-1A," + current), "separate Item"),
        (watch, watch.read_text().replace(evidence, "Fabricated evidence"), "Invalid check"),
        (kpi, kpi.read_text().replace("200,70", "200,"), "Missing or invalid"),
        (kpi, kpi.read_text().replace("200,70", "0,70"), "Zero denominator"),
        (kpi, kpi.read_text().replace("2024,", "2023,"), "exactly once"),
        (metrics, metrics.read_text().replace(",35,", ",38,"), "Incorrect"),
        (metrics, metrics.read_text().replace(",35,", ",NaN,"), "Nonfinite"),
    ]
    for path, bad_text, reason in controls:
        original = path.read_bytes()
        path.write_text(bad_text)
        must_reject(reason)
        path.write_bytes(original)
    case["sha256"] = {name: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                      for name, path in {**sources, "kpis": str(kpi)}.items()}
    manifest.write_text(json.dumps(case))
    check(manifest, root, require_baseline=True)
    kpi.write_text(kpi.read_text().replace("200,70,30", "400,140,60"))
    must_reject("changed since extraction")
    print(f"PASS. Two valid workflows accepted and {failures} invalid cases rejected.")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        main(Path(folder))
