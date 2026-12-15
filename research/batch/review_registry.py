"""Validate saved evidence and build a price-blind queue for the panel."""
import csv
import json
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from djia_backtest import FLAGGED, read_csv
from djia_direction_r2 import TEXT_QC, touches

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/filing-risk-review"))
from check_evidence import check


def read_registry(root, panel):
    results = root / "batch/results"
    runs = root / "workswarm/runs/djia-agent-audit"
    legacy = {r["case"]:r["agent"] for r in read_csv(results / "djia_agent_audit_summary.csv")}
    audit = read_csv(results / "djia_17_source_audit.csv")
    disputed = {r["case"] for r in audit if r["qc_disposition"] == "review before modeling"}
    for row in audit:
        case, label = row["case"], row["saved_event_decision"]
        if case in legacy and legacy[case] != label:
            raise ValueError(f"Conflicting filing-level judgments for {case}")
        legacy[case] = label
    recovery_file = root / "batch/source_recovery/accepted_cases.json"
    accepted = json.loads(recovery_file.read_text()) if recovery_file.is_file() else {}
    cases = {r["case"] for r in panel}
    if set(accepted) - cases:
        raise ValueError("Accepted source recheck contains an unknown case")
    unknown = (set(legacy) | {p.name for p in runs.iterdir() if p.is_dir() and not p.name.startswith('.')}) - cases
    if unknown:
        raise ValueError(f"Unrecognized audit case IDs: {sorted(unknown)}")

    registry = []
    for entry in panel:
        case = entry["case"]
        recheck = accepted.get(case)
        folder = root / recheck["output"] if recheck else runs / case
        if recheck and any(recheck[key] != entry[field] for key, field in
                           (("prior_text", "text_prior"), ("later_text", "text_later"))):
            # Recovered/repaired sources may differ from the original panel entries.
            # Use the recheck-corrected paths for evidence verification.
            paths = [root / recheck[k] for k in ("prior_text", "later_text")]
        else:
            paths = [root / entry[k] for k in ("text_prior", "text_later")]
        if not all(p.is_file() for p in paths):
            raise ValueError(f"Missing source: {case}")
        label = ""
        required = ("candidates.csv", "review.md", "filing_decision.txt")
        partial = folder.exists() and case not in legacy and not all((folder / name).is_file() for name in required)
        if case in legacy or (folder.exists() and not partial):
            with redirect_stdout(StringIO()):
                check(*paths, folder)
            candidates = read_csv(folder / "candidates.csv")
            if not candidates:
                raise ValueError(f"No candidate evidence for {case}")
            if case in legacy and not recheck:
                label = legacy[case]
            else:
                label = (folder / "filing_decision.txt").read_text().strip()
                decisions = {r["decision"] for r in candidates}
                if label == "yes" and "yes" not in decisions:
                    raise ValueError(f"Filing-level yes lacks a supported positive: {case}")
                if label == "no" and decisions != {"no"}:
                    raise ValueError(f"Filing-level no conflicts with candidate evidence: {case}")
            if label not in {"yes","no","review"}:
                raise ValueError(f"Invalid filing decision: {case}")
        if label and (folder / "adjudication_hold.md").is_file():
            disputed.add(case)
        held = touches(case, FLAGGED | TEXT_QC)
        status = "source hold" if held else "adjudication hold" if case in disputed else "reviewed" if label else "pending"
        if partial and not held:
            status = "incomplete"
        registry.append(dict(case=case, review_status=status, saved_decision=label,
                             model_decision=label if status == "reviewed" and label in {"yes","no"} else "",
                             review_folder=str(folder.relative_to(root)),
                             prior_text=entry["text_prior"], later_text=entry["text_later"]))
    if len(cases) != len(panel):
        raise ValueError("Duplicate filing pairs in the panel")
    return registry


def write_status(folder, registry):
    counts = Counter(r["case"].split("-")[0] for r in registry if r["saved_decision"])
    pending = defaultdict(list)
    for r in sorted(registry, key=lambda r:r["case"]):
        if r["review_status"] in {"pending","incomplete"}:
            pending[r["case"].split("-")[0]].append(r)
    queue = []
    while pending:
        ticker = min(pending, key=lambda t:(counts[t], t))
        queue.append(pending[ticker].pop(0))
        counts[ticker] += 1
        if not pending[ticker]:
            del pending[ticker]
    for name, rows, fields in [
        ("programme_cases.csv",registry,list(registry[0])),
        ("remaining_agent_cases.csv",queue,["case","prior_text","later_text"]),
    ]:
        with (folder / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f,fields,extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
