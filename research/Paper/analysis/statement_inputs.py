"""Read comparative amounts from locally supplied statements, in chronological order."""
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def pair(path, name):
    rows=(ROOT/path).read_text(encoding='utf-8-sig').splitlines()
    line=next(s for s in rows if s.startswith(name+' |'))
    amounts=re.findall(r'\(?[0-9][0-9,]*\)?',line)
    if len(amounts)<2:raise ValueError('Missing comparative column for '+name)
    return tuple(int(x.replace(',','').replace('(','-').replace(')','')) for x in amounts[1::-1])


def apple():
    seven='analyst/local_inputs/AAPL-2025-item7.txt'
    eight='analyst/local_inputs/AAPL-2025-item8.txt'
    return [pair(eight,k) for k in ('Products','Services')]+[pair(seven,k) for k in ('Products','Services')]+[
        pair(eight,k) for k in ('Total net sales','Gross margin','Operating income')]


def home_depot():
    return [pair('post_presentation/fresh_run/inputs/HD-2022-2023/2023-8.txt',k) for k in
            ('Net sales','Gross profit','Selling, general and administrative','Depreciation and amortization','Operating income')]
