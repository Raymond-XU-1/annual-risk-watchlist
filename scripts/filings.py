"""Prepare a local directory from public filing references. Download only on explicit request."""
import argparse
import csv
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.request import Request,build_opener,HTTPRedirectHandler

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'research/post_presentation/forecast_transfer/src'))
from archive import extract,ix


class Direct(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def acquire(url):
    contact=os.environ.get('SEC_USER_AGENT','')
    if not re.fullmatch(r'[ -~]{5,150}',contact) or '@' not in contact:
        raise ValueError('Set SEC_USER_AGENT to your application name and a valid contact email')
    time.sleep(0.6)
    with build_opener(Direct()).open(Request(url,headers={'User-Agent':contact}),timeout=40) as response:
        data=response.read(60_000_001)
    if len(data)>60_000_000 or b'<html' not in data.lower():
        raise ValueError('Check the primary filing file')
    return data


def prepare(raw, item, url):
    body=raw.read_text(encoding='utf-8-sig',errors='replace')
    section,start,stop=extract(body,int(url.split('/')[6]))
    if not section:raise ValueError('Inspect section boundaries and extract this filing manually')
    # Some filings wrap just the month and day in another inline XBRL tag.
    # Collect all child text from the period fact, including the tail with the year.
    from lxml import html
    tree=html.fromstring(body.encode('utf-8'), parser=html.HTMLParser(encoding='utf-8',no_network=True))
    periods=[' '.join(node.text_content().split()) for node in
             tree.xpath('//*[@name="dei:DocumentPeriodEndDate"]')]
    if not periods:
        periods=ix(body,'DocumentPeriodEndDate')
    if len(set(periods)) != 1 or not re.search(r'\b(?:19|20)\d{2}\b',periods[0]):
        raise ValueError('Missing or conflicting fiscal period. Check the filing manually.')
    if not periods:raise ValueError('Inspect the fiscal period manually')
    return section,periods[0],start,stop


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--sample',choices=('dow','external','subsequent'),default='dow')
    cli.add_argument('--fetch',action='store_true')
    cli.add_argument('--prefix',default='')
    args=cli.parse_args()
    items=json.loads((BASE/'examples/filing_links.json').read_text())[args.sample]
    root=args.folder.resolve()
    root.mkdir(exist_ok=True,parents=True)
    result=[]
    for key,url in sorted(items.items()):
        if not key.startswith(args.prefix):continue
        if not re.fullmatch(r'https://www\.sec\.gov/Archives/edgar/data/\d+/\d{18}/[a-zA-Z0-9._-]+',url) or '..' in url:
            raise ValueError('Invalid SEC URL')
        if not re.fullmatch(r'[A-Z0-9.-]+',key) or '..' in key:raise ValueError('Invalid document key')
        raw=root/(key+'.htm')
        if args.fetch and not raw.exists():
            body=acquire(url)
            with raw.open('xb') as f:f.write(body)
        record=dict(document=key,url=url,period='',opening='',ending='',status='supply local HTML')
        if raw.is_file():
            try:
                section,period,start,stop=prepare(raw,key,url)
                dest=root/(key+'.txt')
                if not dest.exists():
                    with dest.open('x',encoding='utf-8') as f:f.write(section)
                record.update(period=period,opening=start,ending=stop,status='inspect boundaries and filing date')
            except ValueError as exc:record['status']=str(exc)
        result.append(record)
    if not result:raise ValueError('No matching references')
    with (root/(args.sample+'-inspection.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=result[0].keys())
        w.writeheader()
        w.writerows(result)
    print('Listed',len(result),'references. Inspect both boundaries, accession, filing and period dates before using any section.')


if __name__=='__main__':
    main()
