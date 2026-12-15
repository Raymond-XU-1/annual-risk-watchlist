"""Shared line captions and their order across two extracted sections (read-only).

A candidate shared caption is a whitespace-normalised line that occurs exactly
once in each text and has at least 8 words. Heading-like candidates are one
sentence of at most 45 words ending with a full stop. Order is compared only on
these exact shared strings, per rubric R9.

Usage:
  python3 -B batch/hold_closure_20261119/tools/shared_order.py PRIOR_TEXT LATER_TEXT [--headings-only]
"""
import re
import sys
from collections import Counter
from pathlib import Path


def load(path):
    lines = [l.strip() for l in Path(path).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    norm = [" ".join(l.split()) for l in lines]
    counts = Counter(norm)
    return lines, norm, counts


def heading_like(text):
    words = text.split()
    if len(words) < 6 or len(words) > 45:
        return False
    if not text.rstrip().endswith("."):
        return False
    if text.count(". ") > 0:
        return False
    if not text[0].isupper():
        return False
    if re.match(r"^(item|table of contents|see |for a|the preceding|additional information)", text, re.I):
        return False
    return True


def main(prior, later, headings_only=False):
    la, na, ca = load(prior)
    lb, nb, cb = load(later)
    rows = []
    for i, (line, norm) in enumerate(zip(la, na), 1):
        if ca[norm] != 1 or cb.get(norm) != 1:
            continue
        if len(norm.split()) < 8:
            continue
        hl = heading_like(norm)
        if headings_only and not hl:
            continue
        rows.append((i, nb.index(norm) + 1, hl, norm))
    rows.sort()
    print(f"shared unique lines: {len(rows)} (heading-like {sum(1 for r in rows if r[2])})")
    for i, j, hl, norm in rows:
        print(f"{i:5d} -> {j:5d} {'H' if hl else '.'}  {norm[:150]}")
    # reversals among heading-like pairs only
    heads = [r for r in rows if r[2]]
    rev = [(a, b) for a in heads for b in heads if a[0] < b[0] and a[1] > b[1]]
    print(f"\nheading-like pairs: {len(heads)}; relative-order reversals: {len(rev)}")
    for a, b in rev:
        print("  REVERSAL", a[0], a[1], a[3][:70], "||", b[0], b[1], b[3][:70])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(*args, headings_only="--headings-only" in sys.argv)