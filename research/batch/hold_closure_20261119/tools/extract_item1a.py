"""Extract the complete Item 1A body from a 10-K primary document (packet-local).

Read-only on sources. Writes the recovered text to the packet's recovered/ folder.
Each document has an explicit boundary specification, verified by inspection of
the rendered line sequence (heading label, TOC entry, running page headers and
the immediately following item heading).

Usage:
  python3 -B batch/hold_closure_20261119/tools/extract_item1a.py DOC [DOC...]
"""
import hashlib
import json
import re
import sys
from pathlib import Path

from inspect_raw import load, facts, item1a_lines, normalize

ROOT = Path(__file__).resolve().parents[3]
PACKET = ROOT / "batch/hold_closure_20261119"
LOCAL = Path(__import__("os").environ.get("WATCHLIST_SEC", "local_sec"))

# document -> (raw path, start rule, end rule, issuer, cik, ticker, fiscal label note)
DOCS = {
    "AXP-2024": dict(raw=LOCAL / "4962/4962_2024_10K.htm", start="item", end="item"),
    "AXP-2025": dict(raw=PACKET / "raw/AXP-2025.htm", start="item", end="item"),
    "HD-2021": dict(raw=LOCAL / "354950/354950_2021_10K.htm", start="item", end="item"),
    "HD-2022": dict(raw=LOCAL / "354950/354950_2022_10K.htm", start="item", end="item"),
    "HD-2023": dict(raw=LOCAL / "354950/354950_2023_10K.htm", start="item", end="item"),
    "HD-2024": dict(raw=LOCAL / "354950/354950_2024_10K.htm", start="item", end="item"),
    "HD-2025": dict(raw=LOCAL / "354950/354950_2025_10K.htm", start="item", end="item"),
    "HON-2021": dict(raw=LOCAL / "773840/773840_2021_10K.htm", start="risk factors", end="unresolved"),
    "HON-2022": dict(raw=LOCAL / "773840/773840_2022_10K.htm", start="risk factors", end="unresolved"),
    "HON-2023": dict(raw=LOCAL / "773840/773840_2023_10K.htm", start="risk factors", end="unresolved"),
    "HON-2024": dict(raw=LOCAL / "773840/773840_2024_10K.htm", start="risk factors", end="unresolved"),
    "HON-2025": dict(raw=LOCAL / "773840/773840_2025_10K.htm", start="risk factors", end="unresolved"),
    "JNJ-2021": dict(raw=LOCAL / "200406/200406_2021_10K.htm", start="item", end="item"),
    "JNJ-2022": dict(raw=LOCAL / "200406/200406_2022_10K.htm", start="item", end="item"),
    "JNJ-2023": dict(raw=LOCAL / "200406/200406_2023_10K.htm", start="item", end="item"),
    "MCD-2021": dict(raw=PACKET / "raw/MCD-2021.htm", start="risk factors", end="next item"),
    "MCD-2022": dict(raw=PACKET / "raw/MCD-2022.htm", start="risk factors", end="next item"),
    "MCD-2023": dict(raw=PACKET / "raw/MCD-2023.htm", start="risk factors", end="next item"),
    "MCD-2024": dict(raw=PACKET / "raw/MCD-2024.htm", start="risk factors", end="next item"),
    "MCD-2025": dict(raw=PACKET / "raw/MCD-2025.htm", start="risk factors", end="next item"),
    "NKE-2021": dict(raw=LOCAL / "320187/320187_2021_10K.htm", start="item", end="item"),
    "NKE-2022": dict(raw=LOCAL / "320187/320187_2022_10K.htm", start="item", end="item"),
    "NKE-2023": dict(raw=LOCAL / "320187/320187_2023_10K.htm", start="item", end="item"),
    "UNH-2024": dict(raw=LOCAL / "731766/731766_2024_10K.htm", start="item", end="item"),
    "UNH-2025": dict(raw=PACKET / "raw/UNH-2025.htm", start="item", end="item"),
}

PAGE_FURNITURE = re.compile(
    r"^(table of contents|risk factors|item\s*1a\.?\s*risk factors|"
    r"\d+\s+(honeywell|mcdonald|the home depot|american express|johnson|ni[e]ke|unitedhealth|home depot).*|"
    r"fiscal \d{4} form 10-k|.*annual report \d{1,3}|.*form 10-k \d{1,3}|"
    r"honeywell international inc\.?\s*\d{1,3}|\d{1,3}\s*)$", re.I)
EXEC_OFFICERS = re.compile(r"^(information about our executive officers|executive officers)$", re.I)
PAGE_NO = re.compile(r"^\d{1,3}$")


def spans(lines, start_rule, end_rule):
    starts, ends = [], []
    if start_rule == "item":
        starts = [i for i, l in enumerate(lines) if re.match(r"^item\s*1a\b", l, re.I)]
        ends = [i for i, l in enumerate(lines) if re.match(r"^item\s*1b\b", l, re.I)]
    elif start_rule == "risk factors":
        # body heading, not the table-of-contents entry: skip the first 200 lines
        cands = [i for i, l in enumerate(lines) if re.fullmatch(r"risk factors", l.strip(), re.I)]
        early = [i for i in cands if i > 200]
        starts = early[:1]
    if end_rule == "unresolved":
        # Honeywell does not label Item 1B in the body before the MD&A; the
        # section is followed on the next page by the Item 7A heading, so both
        # candidates are collected and the earliest one wins.
        ends = [i for i, l in enumerate(lines) if re.match(r"^unresolved staff comments", l.strip(), re.I)]
        ends += [i for i, l in enumerate(lines) if EXEC_OFFICERS.match(l.strip())]
        ends += [i for i, l in enumerate(lines) if re.match(r"^quantitative and qualitative", l.strip(), re.I)]
        ends.sort()
    elif end_rule == "next item":
        ends = [i for i, l in enumerate(lines) if re.match(r"^(legal proceedings|item\s*1b\b|unresolved staff comments)", l.strip(), re.I)]
    keep = []
    for s in starts:
        e = next((x for x in ends if x > s), None)
        if e is not None and e - s > 20:
            keep.append((s, e))
    return starts, ends, keep


def clean(body):
    out = []
    for line in body:
        if not line or PAGE_NO.fullmatch(line):
            continue
        if PAGE_FURNITURE.match(line):
            continue
        out.append(line)
    return out


def extract(name):
    spec = DOCS[name]
    tree, raw, enc = load(spec["raw"])
    f = facts(tree)
    lines = item1a_lines(tree)
    starts, ends, keep = spans(lines, spec["start"], spec["end"])
    if len(keep) != 1:
        raise ValueError(f"{name}: ambiguous Item 1A span {keep} (starts {starts}, ends {ends})")
    s, e = keep[0]
    body = clean(lines[s:e])
    return dict(document=name, raw=spec["raw"], enc=enc, facts=f, lines=lines,
                start=s, end=e, body=body, next_heading=lines[e])


def main(names):
    for name in names:
        r = extract(name)
        body = r["body"]
        text = "\n".join(body) + "\n"
        target = PACKET / "recovered" / f"{name}.txt"
        target.write_text(text, encoding="utf-8")
        print(name, "| words", len(text.split()), "| lines", len(body),
              "| start", r["start"], "| end", r["end"], "| next", r["next_heading"][:60])
        print("   opening:", body[0][:150])
        print("   closing:", body[-1][:150])
        print("   sha256:", hashlib.sha256(text.encode()).hexdigest())


if __name__ == "__main__":
    main(sys.argv[1:])