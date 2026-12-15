"""Compare heading-like caption lines between two extracted sections (read-only).

Captions are single-sentence lines of 6-60 words ending in a full stop. Output:
shared captions (with line numbers on both sides, order compared), captions only
in the earlier text, and captions only in the later text.

Usage: python3 -B batch/hold_closure_20261119/tools/diff_captions.py PRIOR LATER
"""
import re
import sys
from pathlib import Path

SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u201c\"(])")


def caps(path):
    out = []
    for n, raw in enumerate(Path(path).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = " ".join(raw.split())
        if len(line) < 35 or not line.endswith(".") or not line[0].isupper():
            continue
        if len(SENT.split(line)) != 1:
            continue
        words = len(line.split())
        if 6 <= words <= 60:
            out.append((n, line))
    return out


def main(prior, later):
    a, b = caps(prior), caps(later)
    ka = {t: n for n, t in a}
    kb = {t: n for n, t in b}
    shared = [(ka[t], kb[t], t) for t in ka if t in kb]
    shared.sort()
    print(f"prior captions {len(a)}; later captions {len(b)}; shared exact {len(shared)}")
    print("\n-- SHARED (prior line -> later line)")
    for i, j, t in shared:
        print(f"{i:5d} -> {j:5d}  {t[:150]}")
    rev = [(x, y) for x in shared for y in shared if x[0] < y[0] and x[1] > y[1]]
    print(f"order reversals among shared captions: {len(rev)}")
    for x, y in rev:
        print("  REVERSAL", x[0], x[1], x[2][:70], "||", y[0], y[1], y[2][:70])
    print("\n-- ONLY EARLIER (removed or reworded)")
    for n, t in a:
        if t not in kb:
            print(f"{n:5d}  {t[:150]}")
    print("\n-- ONLY LATER (added or reworded)")
    for n, t in b:
        if t not in ka:
            print(f"{n:5d}  {t[:150]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])