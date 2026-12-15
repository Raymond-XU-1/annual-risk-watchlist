"""Rebuild normalized sections from the manifest's original HTML primary documents."""
import argparse
import json
from datetime import date
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0,str(ROOT/"pilot"))
sys.path.insert(0,str(ROOT/"workswarm"))
from verify import item_1a
from prepare_inputs import extract


def rebuild(folder, names):
    records = json.loads((HERE/"filings.json").read_text())
    msft = {r["url"]:r for r in json.loads((ROOT/"workswarm/inputs/sources.json").read_text())}
    for key in names or records:
        row = records[key]
        filename = row['url'].rsplit('/',1)[-1]
        raw = folder/filename
        if row['url'] in msft:
            text = extract(raw,msft[row['url']])
        else:
            compact = filename.rsplit('-',1)[-1].split('.')[0]
            period = date(int(compact[:4]),int(compact[4:6]),int(compact[6:8]))
            filing = dict(ticker=row["ticker"],period_end=period.isoformat(),cik=row['url'].split('/')[6])
            text = item_1a(raw,filing)
        output = ROOT/row['text']
        output.parent.mkdir(exist_ok=True,parents=True)
        with NamedTemporaryFile("w",dir=output.parent,encoding="utf-8",delete=False) as tmp:
            tmp.write(text.rstrip()+"\n")
        Path(tmp.name).replace(output)
        print(key,filename)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html_folder",type=Path)
    cli.add_argument("filing_ids",nargs="*")
    args=cli.parse_args()
    rebuild(args.html_folder,args.filing_ids)
