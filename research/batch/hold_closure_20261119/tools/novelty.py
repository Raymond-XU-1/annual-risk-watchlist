"""Surface later-year passages that are largely new relative to the earlier text.

For every line of the later section, compute the share of its sentences that do
not occur anywhere in the earlier section (normalised text). Lines with a high
novelty share are the places where a newly realised consequence could appear.
Read-only.

Usage: python3 -B batch/hold_closure_20261119/tools/novelty.py PRIOR LATER [THRESHOLD]
"""
import re
import sys
from pathlib import Path

SENT = re.compile(r"(?<=[.!?])\s+")


def key(s):
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def main(prior, later, threshold="0.5"):
    th = float(threshold)
    prior_sents = set()
    for line in Path(prior).read_text(encoding="utf-8-sig").splitlines():
        for s in SENT.split(line):
            k = key(s)
            if k:
                prior_sents.add(k)
    rows = []
    for n, raw in enumerate(Path(later).read_text(encoding="utf-8-sig").splitlines(), 1):
        line = " ".join(raw.split())
        if len(line) < 120 or re.fullmatch(r"\d{1,3}", line):
            continue
        sents = [s for s in SENT.split(line) if len(key(s).split()) >= 4]
        if not sents:
            continue
        novel = [s for s in sents if key(s) not in prior_sents]
        share = len(novel) / len(sents)
        if share >= th:
            rows.append((n, share, line, novel))
    print(f"lines inspected; novel lines {len(rows)}")
    for n, share, line, novel in rows:
        print(f"\nL{n} novelty={share:.2f}")
        print("  FULL:", line[:600])
        if len(novel) != len(SENT.split(line)):
            print("  NEW SENTENCES:")
            for s in novel:
                print("   -", s[:400])


if __name__ == "__main__":
    main(*sys.argv[1:])