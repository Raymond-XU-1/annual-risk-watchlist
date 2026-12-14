"""Verify a two-year watchlist, literal quotations and annual KPI arithmetic."""
import argparse
import csv
from decimal import Decimal, DecimalException, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = (
    "risk,change,state,prior_source,prior_anchor,current_source,current_anchor,"
    "check_source,check_anchor,financial_channel,metric,next_question,assessment"
).split(",")
DEFAULT_METRICS = {
    "gross_margin_pct": {"operation": "percent", "columns": ["gross_profit", "net_sales"]},
    "operating_margin_pct": {"operation": "percent", "columns": ["operating_income", "net_sales"]},
}


def read(path, fields=None):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        names = reader.fieldnames
        if not names or len(set(names)) != len(names) or (fields and names != fields):
            raise ValueError(f"Wrong or duplicate columns in {path.name}")
        rows = list(reader)
    if not rows or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Empty or malformed rows in {path.name}")
    return rows


def check_entry(row, index, cfg, docs):
    if row["change"] not in {"new", "expanded", "reduced", "removed", "repeated"}:
        raise ValueError(f"Invalid change in row {index}")
    if row["state"] not in {"prospective", "realized", "unclear"}:
        raise ValueError(f"Invalid state in row {index}")
    required = ("risk", "financial_channel", "metric", "next_question", "assessment")
    if not all(row[key].strip() for key in required):
        raise ValueError(f"Incomplete analyst entry in row {index}")
    optional = {"prior": row["change"] == "new", "current": row["change"] == "removed", "check": True}
    used_sections = set()
    quotes = 0
    for prefix, can_skip in optional.items():
        key, anchor = row[prefix + "_source"], row[prefix + "_anchor"]
        if can_skip and key == anchor == "":
            continue
        if key not in docs or not anchor.strip() or len(anchor.splitlines()) != 1 or anchor not in docs[key]:
            raise ValueError(f"Invalid {prefix} source or anchor in row {index}")
        year, section = key.split("-")
        if prefix == "check":
            if section not in {"7", "8"} or section in used_sections:
                raise ValueError(f"Use a separate Item 7 or 8 for the financial check in row {index}")
        elif year != str(cfg[prefix]):
            raise ValueError(f"Wrong source year in row {index}")
        used_sections.add(section)
        quotes += 1
    return quotes


def number(row, key):
    raw = row.get(key, "")
    try:
        value = Decimal(raw)
    except DecimalException as exc:
        raise ValueError(f"Missing or invalid {key} in FY{row['fy']}") from exc
    if not value.is_finite():
        raise ValueError(f"Nonfinite {key} in FY{row['fy']}")
    return value


def calculate(data, definition):
    operation = definition["operation"]
    values = [number(data, column) for column in definition["columns"]]
    if operation == "percent":
        numerator, denominator = values
        if not denominator:
            raise ValueError(f"Zero denominator in FY{data['fy']}")
        return (100 * numerator / denominator).quantize(Decimal(".01"), ROUND_HALF_UP)
    if operation == "difference":
        first, second = values
        return first - second
    if operation == "amount":
        value, = values
        return value
    raise ValueError(f"Unsupported metric formula {operation}")


def check(manifest, folder, require_baseline=False):
    cfg = json.loads(manifest.read_text(encoding="utf-8-sig"))
    years = [str(cfg["prior"]), str(cfg["current"])]
    if int(years[1]) != int(years[0]) + 1:
        raise ValueError("Expected consecutive fiscal years")
    expected = {f"{year}-{section}" for year in years for section in ("1A", "7", "8")}
    if set(cfg["sources"]) != expected:
        raise ValueError("Expected Item 1A, 7 and 8 for both fiscal years")
    paths = {key: ROOT / name for key, name in cfg["sources"].items()}
    paths["kpis"] = ROOT / cfg["kpis"]
    if "sha256" in cfg:
        actual = {key: hashlib.sha256(path.read_bytes()).hexdigest() for key, path in paths.items()}
        if actual != cfg["sha256"]:
            raise ValueError("Prepared input changed since extraction. Check the source and prepare again.")
    docs = {key: paths[key].read_text(encoding="utf-8-sig") for key in expected}
    if not all(doc.strip() for doc in docs.values()):
        raise ValueError("Empty filing section")
    required = ["review.md"]
    if require_baseline:
        required.append("item1a_only.md")
    for name in required:
        path = folder / name
        if not path.is_file() or not path.read_text(encoding="utf-8-sig").strip():
            raise ValueError(f"Missing or empty {name}")

    issues = read(folder / "watchlist.csv", FIELDS)
    quotes = sum(check_entry(row, index, cfg, docs) for index, row in enumerate(issues, 1))
    formulas = cfg.get("metrics", DEFAULT_METRICS)
    if not isinstance(formulas, dict) or not formulas or "fy" in formulas:
        raise ValueError("Expected at least one named financial metric")
    metrics = read(folder / "metrics.csv", ["fy", *formulas])
    inputs = read(paths["kpis"])
    for rows in (inputs, metrics):
        if len(rows) != 2 or {row.get("fy") for row in rows} != set(years):
            raise ValueError("Expected the two fiscal years exactly once in each KPI and result file")
    by_year = {row["fy"]: row for row in inputs}
    for row in metrics:
        for output, definition in formulas.items():
            expected_value = calculate(by_year[row["fy"]], definition)
            if not expected_value.is_finite() or number(row, output) != expected_value:
                raise ValueError(f"Incorrect {output} for FY{row['fy']}")
    print(f"{len(issues)} watchlist entries, {quotes} exact anchors, "
          f"{len(metrics) * len(formulas)} annual metric values verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--require-baseline", action="store_true", help="Require a nonempty item1a_only.md")
    args = parser.parse_args()
    try:
        check(args.manifest, args.folder, args.require_baseline)
    except (ValueError, KeyError, TypeError, OSError, csv.Error, DecimalException) as error:
        parser.exit(1, f"Check failed: {error}\n")
