"""Build the local five-year inventory from separately acquired SEC documents."""
import csv
import json
import re
import time
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UA = {"User-Agent": __import__("os").environ.get("SEC_USER_AGENT", "")}

# DJIA-30 composition frozen as of 2026-11-16 (official S&P DJI list; GOOGL joined 2026-06-29).
DJIA_CIK = {
    "MMM": "66740", "GOOGL": "1652044", "AXP": "4962", "AMGN": "318154", "AMZN": "1018724",
    "AAPL": "320193", "BA": "12927", "CAT": "18230", "CVX": "93410", "CSCO": "858877",
    "KO": "21344", "DIS": "1744489", "GS": "886982", "HD": "354950", "HON": "773840",
    "IBM": "51143", "JNJ": "200406", "JPM": "19617", "MCD": "63908", "MRK": "310158",
    "MSFT": "789019", "NKE": "320187", "NVDA": "1045810", "PG": "80424", "CRM": "1108524",
    "SHW": "89800", "TRV": "86312", "UNH": "731766", "V": "1403161", "WMT": "104169",
}
YEAR = "2026-11-16"
YEARS = ["2021", "2022", "2023", "2024", "2025"]

ANALYZER = Path(__import__("os").environ.get("WATCHLIST_SEC", "local_sec"))
PRICES = ROOT / "research/local_inputs"


def get_json(url):
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def _scan_10k(recent, out):
    for i, form in enumerate(recent["form"]):
        if form != "10-K":
            continue
        fy = recent["reportDate"][i][:4]
        if fy not in out:
            out[fy] = (recent["filingDate"][i], recent["accessionNumber"][i],
                       recent["primaryDocument"][i])


def browse_10k_filings(cik, count=60):
    """Fallback: recent 10-K filings via the EDGAR browse feed {accession: (filed, accession)}."""
    import xml.etree.ElementTree as ET
    ns = "{http://www.w3.org/2005/Atom}"
    url = (f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={int(cik)}"
           f"&type=10-K&dateb=&owner=include&count={count}&output=atom")
    request = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read()
    root = ET.fromstring(raw)
    out = {}
    for entry in root.iter(ns + "entry"):
        content = entry.find(ns + "content")
        if content is None:
            continue
        acc_el = content.find(ns + "accession-number")
        date_el = content.find(ns + "filing-date")
        if acc_el is None or date_el is None:
            continue
        out[acc_el.text.strip()] = (date_el.text.strip(), acc_el.text.strip())
    return out


def real_filing_dates(cik):
    """Return {fy: (filed_date, accession, primary_doc)} for the primary 10-K per fiscal year.
    Scans SEC submissions 'recent' then paginated files pages (newest first); for extreme
    filers (GS, JPM) it skips pagination and uses the EDGAR browse feed. Browse fallback
    maps FY = filing year - 1, valid for calendar-year-end issuers."""
    NEED_FY = ("2021", "2022", "2023", "2024", "2025")
    out = {}
    main = f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"
    data = get_json(main)
    _scan_10k(data["filings"]["recent"], out)
    if all(fy in out for fy in NEED_FY):
        return out
    files = data["filings"].get("files", [])
    if len(files) <= 12:
        for f in files[:8]:
            try:
                page = get_json("https://data.sec.gov/submissions/" + f["name"])
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
                continue
            recent = page["filings"]["recent"] if "filings" in page else page
            _scan_10k(recent, out)
            time.sleep(0.1)
            if all(fy in out for fy in NEED_FY):
                return out
    if not all(fy in out for fy in NEED_FY):
        for acc, (filed, _acc) in browse_10k_filings(cik).items():
            fy_est = str(int(filed[:4]) - 1)
            if fy_est in NEED_FY and fy_est not in out:
                out[fy_est] = (filed, acc, "")
    return out


def build():
    out = HERE / "djia_universe.json"
    previous = json.loads(out.read_text()) if out.is_file() else {}
    manifest = {}
    coverage = []
    for ticker, cik in DJIA_CIK.items():
        try:
            dates = real_filing_dates(cik)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Could not refresh filing dates for {ticker}") from exc
        for fy in YEARS:
            key = f"{ticker}-{fy}"
            analyzer_dir = ANALYZER / cik
            local_txt = analyzer_dir / f"{cik}_{fy}_Item1A_full.txt" if analyzer_dir.exists() else None
            fetched_txt = HERE / "local_sections" / f"{ticker}-{fy}.txt"
            if local_txt is not None and local_txt.exists():
                text_path = local_txt
                text_source = "analyzer"
            elif fetched_txt.exists():
                text_path = fetched_txt
                text_source = "sec_extract"
            else:
                text_path = None
                text_source = ""
            has_txt = text_path is not None
            record = dict(
                ticker=ticker, cik=cik, fy=fy, filed="", url="", accession="",
                text=str(text_path) if has_txt else "",
                text_source=text_source,
                price=str(PRICES / f"{ticker}.csv") if (PRICES / f"{ticker}.csv").exists() else "",
            )
            if fy in dates:
                filed, accession, doc = dates[fy]
                record["filed"] = filed
                record["accession"] = accession
                record["url"] = (f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/"
                                 f"{accession.replace('-', '')}/{doc}")
            # Keep the checked project extract when refreshing the same SEC filing.
            saved = previous.get(key, {})
            saved_text = saved.get("text")
            if saved.get("accession") and not record["accession"]:
                raise ValueError(f"Missing current accession for previously resolved {key}")
            if (record["accession"] and saved.get("accession") == record["accession"] and
                saved_text and (ROOT / saved_text).is_file() and
                saved.get("text_source") in {"project_copy", "sec_extract"}):
                for field in ("text", "text_source", "provenance"):
                    if field in saved:
                        record[field] = saved[field]
                has_txt = True
            manifest[key] = record
            status = "ok" if has_txt and record["filed"] else ("missing" if not has_txt else "no_filing_date")
            coverage.append(dict(ticker=ticker, cik=cik, fy=fy, item1a="Y" if has_txt else "N",
                                 filed=record["filed"], price="Y" if record["price"] else "N",
                                 status=status))
    out = HERE / "djia_universe.json"
    out.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    cov = HERE / "results" / "djia_coverage.csv"
    cov.parent.mkdir(exist_ok=True)
    with cov.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(coverage[0].keys()))
        writer.writeheader()
        writer.writerows(coverage)
    ok = sum(1 for r in coverage if r["item1a"] == "Y")
    missing = [f"{r['ticker']}-{r['fy']}" for r in coverage if r["item1a"] == "N"]
    no_date = [f"{r['ticker']}-{r['fy']}" for r in coverage if r["item1a"] == "Y" and not r["filed"]]
    print(f"Manifest: {len(manifest)} records; Item1A present: {ok}/150; filed-date missing: {len(no_date)}")
    print("Item1A missing:", missing)
    print(f"Coverage -> {cov}")


if __name__ == "__main__":
    if "@" not in UA["User-Agent"]: raise SystemExit("Set SEC_USER_AGENT with a real contact before downloading")
    build()