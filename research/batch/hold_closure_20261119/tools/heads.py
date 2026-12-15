"""List heading-like lines in an extracted Item 1A section (read-only).

A line qualifies when it is a single sentence, ends with a full stop, has 6 to
60 words and does not start a cross-reference. Summary bullets and body captions
both qualify; the caller distinguishes them by position.

Usage: python3 -B batch/hold_closure_20261119/tools/heads.py PATH [MINLINE]
"""
import re
import sys
from pathlib import Path

SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u201c\"(])")


def main(path, minline="0"):
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    for n, raw in enumerate(lines, 1):
        line = " ".join(raw.split())
        if n < int(minline) or not line or re.match(r"^\d{1,3}$", line):
            continue
        if len(line) < 35 or not line.endswith(".") or not line[0].isupper():
            continue
        if len(SENT.split(line)) != 1:
            continue
        words = len(line.split())
        if not 6 <= words <= 60:
            continue
        print(f"{n:5d} {words:3d}w {line[:200]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "0")