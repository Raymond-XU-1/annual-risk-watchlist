"""Download adjusted daily closes for the DJIA-30 tickers missing price CSVs.

Mirrors the existing research/local_inputs format: date,adjusted_close ascending.
Source: Yahoo Finance adjusted daily closes (split and dividend adjusted) via yfinance.
Retrieval vintage is recorded in research/source_notes.md; raw prices stay local only.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "batch"))
OUT = ROOT / "research/local_inputs"
OUT.mkdir(exist_ok=True)

import json  # noqa: E402
import yfinance as yf  # noqa: E402
from djia_build import DJIA_CIK  # noqa: E402

START, END = "2020-01-01", "2026-11-13"
missing = [t for t, cik in DJIA_CIK.items() if not (OUT / f"{t}.csv").exists()]
print("fetching", len(missing), "tickers:", missing)

for ticker in missing:
    target = OUT / f"{ticker}.csv"
    if target.exists():
        continue
    try:
        df = yf.download(ticker, start=START, end=END, interval="1d",
                         auto_adjust=True, progress=False, threads=False)
        if df is None or df.empty:
            print(f"SKIP {ticker}: empty")
            continue
        close = df["Close"]
        if hasattr(close, "columns"):  # MultiIndex columns -> take the first column
            close = close.iloc[:, 0]
        close = close.dropna()
        rows = "\n".join(f"{d.date()},{v:.6f}" for d, v in close.items())
        target.write_text("date,adjusted_close\n" + rows + "\n")
        print(f"OK {ticker}: {len(close)} rows {close.index[0].date()}..{close.index[-1].date()}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL {ticker}: {exc}")

# Record the retrieval vintage in source_notes (append-only note stays local).
note = ROOT / "research/source_notes.md"
with note.open("a", encoding="utf-8") as f:
    f.write(f"\n- DJIA-30 expansion: adjusted daily closes retrieved via yfinance on 2026-11-16 "
            f"({', '.join(sorted(missing))}); raw CSVs kept under research/local_inputs.\n")
print("done")