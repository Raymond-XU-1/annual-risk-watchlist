"""Fetch and extract the Item 1A cases missing from the analyzer dataset.

Cases: GOOGL and AMZN FY2021-2025 (not in the analyzer dataset), DIS-2022 and
MRK-2023 (raw 10-K absent locally). DIS-2023 is re-extracted from the local raw
10-K already present in the analyzer dataset.

Outputs:
  batch/local_djia_raw/{TICKER}-{FY}.htm     raw primary document
  batch/local_sections/{TICKER}-{FY}.txt     extracted Item 1A (project format)
"""
import json
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "pilot"))
from verify import item_1a  # noqa: E402
from djia_build import DJIA_CIK, real_filing_dates  # noqa: E402

UA = {"User-Agent": __import__("os").environ.get("SEC_USER_AGENT", "")}
RAW = HERE / "local_djia_raw"
OUT = HERE / "local_sections"

NEED = ["GOOGL-2021", "GOOGL-2022", "GOOGL-2023", "GOOGL-2024", "GOOGL-2025",
        "AMZN-2021", "AMZN-2022", "AMZN-2023", "AMZN-2024", "AMZN-2025",
        "DIS-2022", "DIS-2023", "MRK-2023"]
# (ticker, fy) -> (local raw htm, period end) already available in the analyzer dataset
LOCAL_RAW = {}


def download(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=180) as response:
        target.write_bytes(response.read())


def section_fallback(raw):
    """Extract the Item 1A body without the dei fact check (for HTML without inline XBRL)."""
    import re
    from lxml import html as lx
    raw_text = raw.read_bytes()
    try:
        raw_text.decode("utf-8")
        encoding = "utf-8"
    except UnicodeDecodeError:
        encoding = "windows-1252"
    tree = lx.fromstring(raw_text, parser=lx.HTMLParser(encoding=encoding))
    for el in tree.xpath('//script|//style|//*[local-name()="ix:header"]'):
        el.drop_tree()
    for el in tree.xpath("//div|//p|//tr|//br"):
        el.tail = "\n" + (el.tail or "")
    lines = [" ".join(l.split()) for l in tree.text_content().splitlines() if l.strip()]
    starts = [i for i, l in enumerate(lines) if re.match(r"^item\s*1a\b", l, re.I)]
    ends = [i for i, l in enumerate(lines) if re.match(r"^item\s*1b\b", l, re.I)]
    for start in starts:
        end = next((i for i in ends if i > start), None)
        if end is not None and end - start > 20:
            return " ".join(lines[start:end])
    raise ValueError("Section fallback could not isolate Item 1A")


def main():
    RAW.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    for key in NEED:
        ticker, fy = key.split("-")
        cik = DJIA_CIK[ticker]
        raw = RAW / f"{ticker}-{fy}.htm"
        text_path = OUT / f"{ticker}-{fy}.txt"
        period_end = None
        if key in LOCAL_RAW:
            raw = Path(LOCAL_RAW[key][0])
            period_end = LOCAL_RAW[key][1]
        if period_end is None:
            dates = real_filing_dates(cik)
            if fy not in dates:
                print(f"SKIP {key}: no primary 10-K in submissions")
                continue
            filed, accession, doc = dates[fy]
            period_end = _submissions_doc(cik, accession)
            if not raw.exists():
                url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}"
                print(f"download {key}: {accession} filed {filed} period_end {period_end}")
                download(url, raw)
                time.sleep(0.2)
        filing = dict(ticker=ticker, period_end=period_end, cik=cik)
        try:
            text = item_1a(raw, filing)
            if len(text.split()) < 300:
                raise ValueError("suspiciously short Item 1A")
            text_path.write_text(text.rstrip() + "\n")
            print(f"extracted {key}: {len(text.split())} words -> {text_path}")
        except Exception as exc:  # noqa: BLE001
            try:
                text = section_fallback(raw)
                if len(text.split()) < 300:
                    raise ValueError("suspiciously short fallback")
                text_path.write_text(text.rstrip() + "\n")
                print(f"extracted {key} (fallback): {len(text.split())} words -> {text_path}")
            except Exception as exc2:  # noqa: BLE001
                print(f"FAILED {key}: {exc} / fallback {exc2}")


def _submissions_doc(cik, accession):
    """Return the reportDate for a specific accession, or None."""
    import urllib.request
    try:
        data = json.load(urllib.request.urlopen(urllib.request.Request(
            f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json", headers=UA), timeout=60))
        recent = data["filings"]["recent"]
        for i, acc in enumerate(recent["accessionNumber"]):
            if acc == accession:
                return recent["reportDate"][i]
        for f in data["filings"].get("files", []):
            page = json.load(urllib.request.urlopen(urllib.request.Request(
                "https://data.sec.gov/Archives/" + f["name"], headers=UA), timeout=60))
            for i, acc in enumerate(page["accessionNumber"]):
                if acc == accession:
                    return page["reportDate"][i]
    except Exception:  # noqa: BLE001
        return None
    return None


def _period_from_filename(name, fy):
    import re
    m = re.search(r"(\d{4})(\d{2})(\d{2})", str(name))
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return f"{fy}-12-31"


if __name__ == "__main__":
    if "@" not in UA["User-Agent"]: raise SystemExit("Set SEC_USER_AGENT with a real contact before downloading")
    main()