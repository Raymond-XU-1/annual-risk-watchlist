"""Exact shared risk captions and their relative order across two sections (read-only).

Line wrapping differs between filings, so captions are compared as normalised
sentences (whitespace collapsed, page-number-only lines removed). A caption
candidate is a single sentence of 6-45 words that ends in a full stop, occurs
exactly once on each side, and reads as a caption (not a cross-reference or a
page-furniture line). Order is compared only across these exact shared strings,
which is what rubric R9 requires.

Usage:
  python3 -B batch/hold_closure_20261119/tools/caption_order.py PRIOR_TEXT LATER_TEXT
"""
import re
import sys
from collections import Counter
from pathlib import Path

SKIP = re.compile(
    r"^(table of contents|item\s*\d|see |for (a|additional|further)|the preceding|"
    r"\d+$|fiscal \d{4} form|.*annual report \d+|.*form 10-k \d+)", re.I)
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u201c\"(])")


def sentences(path):
    out = []
    for lineno, raw in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = " ".join(raw.split())
        if not line or SKIP.match(line):
            continue
        for sent in SENT.split(line):
            sent = sent.strip()
            if sent:
                out.append((lineno, sent))
    return out


def caption_like(sent):
    words = sent.split()
    if not (6 <= len(words) <= 45):
        return False
    if not sent.endswith("."):
        return False
    if not sent[0].isupper():
        return False
    if re.match(r"^(see|for|in addition|further|additionally)\b", sent, re.I):
        return False
    return True


def main(prior, later):
    a, b = sentences(prior), sentences(later)
    ka = Counter(s for _, s in a)
    kb = Counter(s for _, s in b)
    rows = []
    for idx, (lineno, sent) in enumerate(a):
        if ka[sent] != 1 or kb.get(sent) != 1 or not caption_like(sent):
            continue
        jdx = next(i for i, (_, s) in enumerate(b) if s == sent)
        rows.append((lineno, b[jdx][0], idx, jdx, sent))
    rows.sort()
    print(f"prior sentences {len(a)}; later sentences {len(b)}; exact shared caption-like {len(rows)}")
    for lineno, blineno, idx, jdx, sent in rows:
        print(f"L{lineno:5d} -> L{blineno:5d}  [{idx:4d}/{jdx:4d}]  {sent[:140]}")
    rev = [(x, y) for x in rows for y in rows if x[2] < y[2] and x[3] > y[3]]
    print(f"\nexact shared caption pairs: {len(rows)}; relative-order reversals: {len(rev)}")
    for x, y in rev[:10]:
        print("  REVERSAL", x[4][:70], "||", y[4][:70])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])