"""Sentence-level difference between two sections, independent of line wrapping.

Prints sentences present in the later section but absent from the earlier one
(with the preceding sentence as context), and sentences removed in the later
section. Normalisation is whitespace plus case/punctuation-insensitive, so
re-wrapped or re-flowed text is not reported as new. Page furniture lines are
dropped first.

Usage: python3 -B batch/hold_closure_20261119/tools/sent_diff.py PRIOR LATER [MAX]
"""
import re
import sys
from pathlib import Path

SENT = re.compile(r"(?<=[.!?])\s+")
SKIP = re.compile(r"^(\d{1,3}|table of contents|fiscal \d{4} form 10-k|.*annual report \d{1,3}|.*form 10-k \d{1,3})$", re.I)


def key(s):
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def sents(path):
    lines = []
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = " ".join(raw.split())
        if not line or SKIP.match(line):
            continue
        lines.append(line)
    text = " ".join(lines)
    return [s.strip() for s in SENT.split(text) if s.strip()]


def main(prior, later, maxout="20"):
    a, b = sents(prior), sents(later)
    ka = {key(s) for s in a}
    kb = {key(s) for s in b}
    new = [(i, s) for i, s in enumerate(b) if key(s) not in ka]
    gone = [(i, s) for i, s in enumerate(a) if key(s) not in kb]
    print(f"prior sentences {len(a)}; later sentences {len(b)}; new in later {len(new)}; removed {len(gone)}")
    print("\n== NEW IN LATER (with preceding sentence as context)")
    for i, s in new[: int(maxout)]:
        ctx = b[i - 1][-120:] if i else ""
        print(f"- [{i}] {s[:420]}")
        if ctx:
            print(f"    (prev: ...{ctx})")
    print("\n== REMOVED IN LATER")
    for i, s in gone[: int(maxout)]:
        print(f"- [{i}] {s[:300]}")


if __name__ == "__main__":
    main(*sys.argv[1:])