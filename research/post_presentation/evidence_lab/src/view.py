"""Generate a private static evidence log. No web requests, scripts or external resources on load."""
from html import escape
from pathlib import Path
from read_pairs import table
import sys
style="""
*{box-sizing:border-box} body{margin:0;background:#f5f6f4;font:16px/1.55 -apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;color:#192d39} main,header>div{width:min(1070px,92%);margin:auto}header{padding:45px 0 38px;background:#0d293a;color:#fff}header small{letter-spacing:.12em;color:#a3e0d5;font-weight:700}h1,h2{font-family:Georgia,serif;font-weight:400;line-height:1.15}h1{font-size:clamp(29px,4.1vw,50px);margin:15px 0}p{margin:10px 0}header p{max-width:840px;color:#d1e4ed}h2{font-size:29px;margin:34px 0 14px}a{color:#006c69;text-underline-offset:3px}nav{padding:18px 0;display:flex;gap:25px;flex-wrap:wrap}nav a{font-size:14px;font-weight:600}.intro,.note{max-width:89ch}details{background:white;border:1px solid #d8dfde;margin:9px 0;border-radius:9px;overflow:hidden}summary{cursor:pointer;padding:15px 18px}summary:hover,details[open] summary{background:#edf5f3}.row{display:inline-grid;grid-template-columns:1fr 1fr 1.1fr .8fr;gap:8px;width:95%;vertical-align:middle;align-items:center;font-size:15px}.row strong{font-size:17px}.row span:last-child{text-align:right;color:#34645a;font-weight:600}.pad{padding:4px 24px 20px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:25px}blockquote{font:17px/1.55 Georgia,serif;margin:8px 0 12px;border-left:2px solid #90bfb4;padding:0 13px;overflow-wrap:anywhere}p small,.grid small,footer{font-size:14px;color:#4b5f69}.tag{color:#44606f;font-size:14px}.partial .row span:last-child{color:#80531b}.unresolved .row span:last-child{color:#677882}.box{padding:18px 22px;border-left:4px solid #058272;background:#e7f2ee;margin:20px 0}footer{margin:36px 0 52px;border-top:1px solid #d4dcde;padding-top:17px}
@media(max-width:720px){.row{grid-template-columns:1fr 1fr;font-size:13px;width:91%;gap:4px}.row span:nth-child(2n){text-align:right}.pad{padding:4px 14px 16px}.grid{grid-template-columns:1fr;gap:4px}summary{padding:12px 10px}nav{gap:13px}header{padding:24px 0}}
"""
def build(project,folder):
    time=table(folder/'output/public_timing.csv')
    idx={r['case']:r for r in table(project/'batch/results/programme_cases.csv')}
    docs={r['document']:r for r in table(folder/'inputs/sources.csv')}
    votes={r['case']:r for r in table(folder/'output/judgments.csv')}
    shown=[('same event','Same event','A dated public source describes at least one of the later Item 1A events. The date measures the minimum lead in calendar days. A filing may still add useful annual detail.'),
           ('partial','Partial evidence','A related driver, period or scheduled change was already public. The document does not establish the full consequence.'),
           ('unresolved','Unresolved','The search did not verify an earlier disclosure of the specific event. Its first public date remains unknown.')]
    html=['''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>10-K event timing | IEDA4000H</title><style>'''+style+'''</style>
<body><header><div><small>IEDA4000H &nbsp; / &nbsp; PRIVATE RESEARCH REVIEW</small>
<h1>When did the risk become public?</h1>
<p>Of the 20 later filings flagged Yes, 11 had an earlier public record of the same event. The median documented lead was 107 days. Finding a change in an annual report and dating the first public announcement are two different tasks.</p></div></header><main>
<nav><a href="#g0">11 same events</a><a href="#g1">4 partial matches</a><a href="#g2">5 unresolved</a><a href="output/public_timing.csv">Source register</a></nav>
<p class="intro">Open a comparison to inspect the original AI evidence, follow the annual filings and check what the earlier source establishes. Year pairs identify archived files. Filing dates are shown separately.</p>
<div class="box"><strong>What changed in the forecast?</strong> On these 11 comparisons, short-term average absolute error fell from 6.832 to 6.312 annualized percentage points after adding event evidence. Across the other 38 filings it rose from 4.655 to 4.764. This retrospective split was made after seeing the results. The remaining group includes No and Review decisions. <a href="output/timing_sensitivity.csv">Check all groups</a></div>''']
    ids=[]
    def link(path,text):
        assert path.startswith('https://')
        return f'<a href="{escape(path)}" target="_blank" rel="noreferrer">{escape(text)}</a>'
    for j,(name,head,note) in enumerate(shown):
        part=[r for r in time if r['match']==name]
        assert len(part)==[11,4,5][j]
        html.append(f'<h2 id="g{j}">{head} ({len(part)})</h2><p class="note">{note}</p>')
        for row in part:
            k=row['case']; ids.append(k)
            symbol,a,b=k.split('-')
            month=row['annual_filed']
            fn=project/idx[k]['review_folder']/'candidates.csv'
            anchors=[r for r in table(fn) if r['decision']=='yes']
            assert anchors
            dt=('Public by '+row['public_by']) if row['public_by'] else 'No date verified'
            gap=(row['calendar_days_at_least']+' days earlier') if row['public_by'] else 'Open question'
            visible=' open' if symbol=='NVDA' else ''
            html.append(f"""<details class="{name.split()[0]}"{visible}><summary><span class="row"><strong>{escape(symbol)} <span class="tag">{a}–{b}</span></strong><span>Filed {month}</span><span>{dt}</span><span>{gap}</span></span></summary>
<div class="pad"><p>{escape(row['scope'])}</p>""")
            if row['earlier_source']:
                tools=[link(row['earlier_source'],'Earlier public record')]
                if row['earlier_filing_index']:tools.append(link(row['earlier_filing_index'],'Verify filing date'))
                html.append('<p>'+' &nbsp; / &nbsp; '.join(tools)+'</p>')
            if k in votes:
                html.append('<p><small>Three AI judgments in sequence &nbsp; '+' &rarr; '.join(votes[k][t].title() for t in ('first','second','third'))+'</small></p>')
            for r in anchors:
                html.append('<p><strong>'+escape(r['risk'])+'</strong></p><div class="grid">')
                for key,year in [('earlier_anchor',a),('later_anchor',b)]:
                    document=docs[symbol+'-'+year]
                    tag=link(document['url'],'Item 1A filed '+document['filed'])
                    html.append('<div><small>'+tag+'</small><blockquote>'+escape(r[key])+'</blockquote></div>')
                html.append('</div>')
            html.append('</div></details>')
    assert len(set(ids))==20
    html.append('''<footer>All original judgments remain intact. A source match documents an event, without establishing how investors reacted. Date checks were manual. Sources can be opened online. The comparison works offline. The price and text models have no access to these date classifications.<br><a href="output/exception_review.csv">Potential missed cases</a> &nbsp; / &nbsp; <a href="output/budget_checks.csv">Capacity tests</a> &nbsp; / &nbsp; <a href="README.md">Method and limitations</a></footer></main></body></html>''')
    (folder/'Event timing.html').write_text('\n'.join(html),encoding='utf8')
if __name__=='__main__':build(Path(sys.argv[1]),Path(sys.argv[2]))

