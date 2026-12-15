"""Independent arithmetic using annual consolidated amounts, USD millions.
Statement rows appear in the primary filings linked in the research draft.
Run with --project to check the statement extracts stored in the private archive.
"""
import argparse,re
from pathlib import Path
from decimal import Decimal as D
from replay import require
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'Paper/analysis'))
import statement_inputs

def check(file,table):
    lines=file.read_text(encoding="utf-8-sig").splitlines()
    for field,values in table.items():
        line=next(x for x in lines if x.startswith(field+" |"))
        nums=re.findall(r"\(?[0-9][0-9,]*\)?",line)
        actual=tuple(int(x.replace(",","").replace("(","-").replace(")","")) for x in nums[:2])
        require(actual==values[::-1],field+" mismatch")

def main(project=None):
    if project:
        statement_inputs.ROOT=project
        APPLE=dict(zip(('Total net sales','Gross margin','Operating income'),statement_inputs.apple()[4:]))
        HD={k:statement_inputs.pair('post_presentation/independent_run/inputs/HD-2021-2022/2022-8.txt',k)
            for k in ('Net earnings','Net cash provided by operating activities','Changes in merchandise inventories',
                      'Changes in accounts payable and accrued expenses')}
        check(project/"analyst/local_inputs/AAPL-2025-item8.txt",APPLE)
        check(project/"post_presentation/independent_run/inputs/HD-2021-2022/2022-8.txt",HD)
        print("Statement checks passed for Apple FY2024/25 and Home Depot FY2021/22.")
    for k in ("Gross margin","Operating income"):
        rates=[D(100)*v/D(s) for v,s in zip(APPLE[k],APPLE["Total net sales"])]
        print("Apple",k,*(f"{v:.2f}%" for v in rates),f"Change {rates[1]-rates[0]:+.2f} pp")
    for k,(a,b) in HD.items():
        print("Home Depot",k,a,b,"Change",b-a,"USD millions")
    gap=[x-y for x,y in zip(HD["Net cash provided by operating activities"],HD["Net earnings"])]
    print("Operating cash less earnings",gap,"Change",gap[1]-gap[0],"USD millions")
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project",type=Path,required=True)
    main(p.parse_args().project)
