"""Compare filing order with an order-invariant text benchmark on identical cases.

Run from the project root with python3 batch/djia_order_test.py. Uses the
local filing HTML referenced by the universe and the existing daily prices.
"""
import argparse
import csv
from html.parser import HTMLParser
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean

from djia_backtest import FLAGGED, ols_tilt, percentile, window_status_market

EMPHASIS = re.compile(r'font-weight\s*:\s*(bold|[6-9]00)|font-style\s*:\s*italic', re.I)
WORDS = re.compile(r"[a-z0-9]+")


def key(text):
    return " ".join(WORDS.findall(text.lower()))


class StyledHeadings(HTMLParser):
    """Collect contiguous emphasized text within blocks, including nested inline tags."""

    blocks = {"p", "div", "td", "th", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
    emphasis = {"b", "strong", "em", "i", "h1", "h2", "h3", "h4", "h5", "h6"}
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self, wanted):
        super().__init__(convert_charrefs=True)
        self.wanted = wanted
        self.stack = []
        self.parts = []
        self.found = set()

    def flush(self):
        if self.parts:
            phrase = key("".join(self.parts))
            if phrase in self.wanted:
                self.found.add(phrase)
            self.parts.clear()

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            self.flush()
        if tag in self.void:
            if tag == "br":
                self.parts.append(" ")
            return
        inherited = bool(self.stack and self.stack[-1][1])
        style = dict(attrs).get("style") or ""
        self.stack.append((tag, inherited or tag in self.emphasis or bool(EMPHASIS.search(style))))

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.flush()
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == tag:
                del self.stack[idx:]
                break

    def handle_data(self, data):
        if self.stack and self.stack[-1][1]:
            self.parts.append(data)
        elif data.strip():
            self.flush()
        elif self.parts:
            self.parts.append(data)


def read_filing(project, case, record):
    text = (project / record["text"]).read_text(encoding="utf-8-sig")
    raw = project / "batch/local_djia_raw" / (case + ".htm")
    if not raw.is_file() and record.get("provenance", "").endswith("_Item1A_full.txt"):
        raw = Path(record["provenance"].replace("_Item1A_full.txt", "_10K.htm"))
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    counts = Counter(key(line) for line in lines)
    parser = StyledHeadings({phrase for phrase, count in counts.items()
                             if count == 1 and len(phrase.split()) >= 6})
    if raw.is_file():
        parser.feed(raw.read_text(errors="replace"))
        parser.close()
        parser.flush()
    styled = parser.found
    # Require the whole line to match emphasized source text. Drop repeated
    # captions (including summary/body duplicates) and page furniture.
    headings = {}
    for line in lines:
        phrase = key(line)
        if phrase in styled and counts[phrase] == 1 and not re.search(
            r'\b(form 10 k|annual report|table of contents|forward looking statements)\b', phrase
        ) and not re.match(r'^(item \d|risk factors? related to|risks related to|risks relating to)', phrase):
            headings[phrase] = line
    return Counter(WORDS.findall(text.lower())), headings


def compare(prior, later):
    first, old = prior
    second, new = later
    dot = sum(n * second[k] for k, n in first.items())
    scale = math.sqrt(sum(n*n for n in first.values()) * sum(n*n for n in second.values()))
    novelty = 1 - dot / scale
    # Ranking only shared captions prevents a deletion or insertion on its
    # own from being reported as a reordering of surviving risks.
    previous = {k: i for i, k in enumerate((k for k in old if k in new), 1)}
    current = [k for k in new if k in old]
    moves = []
    gain = 0.0
    for pos, k in enumerate(current, 1):
        before = previous[k]
        if before > pos:
            gain += 1 / math.log2(1 + pos) - 1 / math.log2(1 + before)
            moves.append((before, pos, old[k], new[k]))
    score = gain / sum(1 / math.log2(1+i) for i in range(1, len(current)+1)) if current else None
    return novelty, len(current), score, moves


def adjustment(train, row, features, target):
    if not features:
        return 0.0
    columns = []
    current = []
    for name in features:
        values = [r[name] for r in train]
        if len(set(values)) == 1:
            continue
        ordered = sorted(values)
        columns.append([percentile(v, ordered) for v in values])
        current.append(percentile(row[name], ordered))
    if not columns:
        return 0.0
    slopes = ols_tilt(list(zip(*columns)), [r[target] for r in train])
    return sum(b * (now - mean(col)) for b, now, col in zip(slopes, current, columns))


def save(path, fields, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(project, output, panel=None):
    # Apply source QC before both training and evaluation. Exact shared
    # headings alone do not establish that a section is complete.
    from djia_direction_r2 import TEXT_QC
    excluded = FLAGGED | TEXT_QC
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((project / "batch/djia_universe.json").read_text())
    filings = {k: read_filing(project, k, r) for k, r in manifest.items() if k not in excluded}
    if panel is None:
        with (project / "batch/results/djia_panel.csv").open() as stream:
            panel = list(csv.DictReader(stream))
    sessions = [r["date"] for r in csv.DictReader((project / "research/local_inputs/sessions.csv").open())]
    coverage, evidence, rows = [], [], []
    for r in sorted(panel, key=lambda r: (r["filed"], r["case"])):
        ticker, y1, y2 = r["case"].split("-")
        a, b = (ticker + "-" + year for year in (y1, y2))
        cov = dict(case=r["case"], filed=r["filed"], status="source quality hold", shared="", heading_order="")
        coverage.append(cov)
        if r.get("error"):
            cov["status"] = "signal extraction error"
            continue
        if a not in filings or b not in filings:
            continue
        novelty, shared, order, moves = compare(filings[a], filings[b])
        cov.update(shared=shared, heading_order=order)
        for before, after, old, new in moves:
            evidence.append(dict(case=r["case"], prior_shared_rank=before, later_shared_rank=after,
                                 earlier_heading=old, later_heading=new))
        market = window_status_market(r, sessions)
        if not market:
            cov["status"] = "missing market window"
            continue
        cov["status"] = "usable headings" if shared >= 4 else "limited heading coverage"
        base = market["trailing"]
        actual = market["future_22_63"]
        excess = actual-base-(market["spy_22_63"]-market["spy_trailing"])
        rows.append(dict(case=r["case"], filed=r["filed"], end=market["outcome_end"], base=base,
                         actual=actual, level_change=actual-base, excess=excess, novelty=novelty, paragraph=float(r["upward_w"]),
                         order=order, shared=shared))
    predictions, summary = [], []
    for cohort in ("paragraph", "verified_headings"):
        pool = rows if cohort == "paragraph" else [r for r in rows if r["shared"] >= 4]
        models = {"price_only": (), "unordered_text": ("novelty",),
                  "text_plus_paragraph_order": ("novelty", "paragraph")}
        if cohort == "verified_headings":
            models["text_plus_heading_order"] = ("novelty", "order")
        for i, row in enumerate(pool):
            train = [s for s in pool[:i] if s["end"] < row["filed"]]
            if len(train) < 8:
                continue
            for name, features in models.items():
                excess_pred = adjustment(train, row, features, "excess")
                level_pred = adjustment(train, row, features, "level_change")
                predictions.append(dict(cohort=cohort, model=name, case=row["case"], filed=row["filed"],
                                        n_train=len(train), excess_forecast=excess_pred, excess_actual=row["excess"],
                                        level_forecast=row["base"]+level_pred, level_actual=row["actual"]))
        for name in models:
            group = [p for p in predictions if p["cohort"] == cohort and p["model"] == name]
            if group:
                summary.append(dict(cohort=cohort, model=name, n=len(group),
                                    **{target+"_mae_pp": 100*mean(abs(p[target+"_actual"]-p[target+"_forecast"])
                                      for p in group) for target in ("level","excess")}))
    save(output/"djia_order_coverage.csv", list(coverage[0]), coverage)
    save(output/"djia_order_moves.csv", ["case","prior_shared_rank","later_shared_rank",
                                         "earlier_heading","later_heading"], evidence)
    save(output/"djia_order_forecasts.csv", list(predictions[0]), predictions)
    save(output/"djia_order_comparison.csv", list(summary[0]), summary)
    print(Counter(r["status"] for r in coverage))
    for r in summary:
        print(r)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    main(root, args.output or root / "batch/results")
