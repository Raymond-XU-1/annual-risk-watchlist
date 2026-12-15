"""Compact, local study viewer. The values come from the case-level tables."""
from market import read
import json
def run(out):
    rows=read(out/'revision_cases.csv')
    data=[[r['group'],r['case'],r['ticker'],r['filing_date'],r['start_long'],r['end_main']]+[round(100*float(r[k]),9) for k in ('actual','filed','filed_blend','day21','roll63','simple_mean','market','updated','blend','half_roll')] for r in rows]
    info=[r for r in read(out/'vocabulary_scores.csv') if r['mode']=='lt20' and r['variant'] in ('original','split_no_amount')]
    page=r"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>10-K review | Volatility forecasts</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f8;color:#162c40;font:16px/1.48 system-ui,-apple-system,sans-serif}
main,header>div{max-width:1090px;margin:auto;padding:24px}header{color:white;background:#112b43;border-bottom:5px solid #07a997}h1{letter-spacing:-1px;font-size:clamp(25px,4vw,40px);margin:7px 0}
h2{font-size:22px;line-height:1.23;letter-spacing:-.3px;margin:6px 0 12px}h3{margin:24px 0 5px;font-size:17px}
aside,small{color:#506476;font-size:14px}header small{color:#a0f2e4;letter-spacing:.12em}p{margin:10px 0}a{color:#0a6874}
section{background:white;border:1px solid #dfe6e9;border-radius:12px;padding:20px 22px;margin-bottom:18px}
.flex{display:flex;gap:14px;flex-wrap:wrap;align-items:end;margin:12px 0 20px}
label{display:flex;flex-direction:column;gap:4px;font-size:13px;font-weight:600;max-width:100%}
select{font:inherit;background:white;border:1px solid #b1bdc9;border-radius:6px;padding:9px 28px 9px 9px;color:#12344f;max-width:100%}
#status{background:#e9f4f4;color:#124956;border-left:4px solid #078984;padding:15px;margin-bottom:19px}
.chartrow{display:grid;grid-template-columns:205px minmax(40px,1fr) 70px;align-items:center;gap:10px;font-size:14px;margin:8px 0}
.rail{background:#edf1f5;border-radius:2px;height:19px}.bar{height:100%;background:#94abbc;border-radius:2px}.bar.s{background:#294965}.bar.e{background:#058678}
.scroll{overflow-x:auto}table{font-size:14px;width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:8px;border-bottom:1px solid #dce5eb;text-align:right}th{font-size:12px;color:#4e6174;background:#f1f5f8}td:first-child,th:first-child{text-align:left}td{white-space:nowrap}.good{color:#007161}.bad{color:#ad4024}
summary{font-weight:600;cursor:pointer;color:#123c59}details{margin-top:14px}#casebox{max-height:395px;overflow:auto}#casebox th{position:sticky;top:0}.k{font-weight:650;letter-spacing:.11em;font-size:12px;color:#087971}
@media(max-width:630px){main,header>div{padding:13px}section{padding:14px}.chartrow{grid-template-columns:133px 1fr 45px;font-size:12px;gap:6px}}
</style>
<header><div><small>IEDA4000H &nbsp; / &nbsp; FORECAST VALIDATION &nbsp; / &nbsp; 11 DEC 2026</small>
<h1>When should an analyst revise a volatility forecast?</h1>
<p>Keep the target fixed. Change the information available to the analyst.</p></div></header>
<main><section><span class="k">01 &nbsp; STOCK VOLATILITY ON DAYS 22–63</span>
<h2>Compare forecasts for the same 42 trading sessions</h2>
<p>Each row is one company on one date. A lower mean absolute error (MAE) indicates a more accurate forecast. Values are annualized volatility percentage points.</p>
<div class="flex"><label>Sample<select id="sample"><option value="external">36 additional firms / 143 filings</option><option value="new_dates">25 later issuers / 25 filings</option><option value="prior49">Original Dow / 49 filings</option><option value="FY2026">Next Dow FY2026 / 7 filings</option><option value="calendar">36 firms / 72 calendar controls</option></select></label>
<label>Comparison<select id="pair"><option value="8,14">Blend at filing → blend on day 21</option>
<option value="7,13">Original model at filing → day 21</option>
<option value="10,13">Rolling 63 days → original update</option>
<option value="11,14">Simple mean → updated blend</option>
<option value="13,14">Original update → updated blend</option>
<option value="7,8">Original model → blend at filing</option></select></label>
<label>Omit<select id="omit"><option value="">None</option><option value="shock">9 April 2025 windows</option><option value="CAR">Avis Budget Group</option></select></label></div>
<div id="status" aria-live="polite"></div><div id="graph"></div><aside id="note"></aside>
<details><summary>How the models work</summary>
<p>The original model fits log stock volatility from historical stock and SPY prices. On day 21, it also sees first-month realized volatility, volatility in the last five days and first-month returns for both series. The market revision adds only the new SPY features to the original price inputs.</p>
<p>The blend gives equal weight to the original model, a robust regression on ratios using prior VIX and an estimate anchored in the stock’s historical monthly volatility. The simple mean averages the latest 21-day and 63-day volatility measured on day 21.</p></details>
<details><summary>Inspect individual forecasts and large misses</summary><aside>Sorted by the absolute change in error. A positive gain means the second forecast was closer.</aside><div class="scroll" id="casebox"></div></details></section>
<section><span class="k">02 &nbsp; CHANGE RELATIVE TO SPY ON DAYS 1–21</span><h2>Did the original agent rule transfer?</h2>
<p>Below a prior VIX of 20, apply the five-feature adjustment to the price forecast. For all other observations, keep the price forecast. These samples have different issuers or periods and remain separate.</p>
<div class="scroll" id="gate"></div>
<aside>The original gain did not persist in either extension. The additional 30 are filings made in February 2026. These are separate from the 25 later price-only tests. Their 6 Yes passages had zero hits under the original financial vocabulary. An expanded dictionary caught three. The revised rule is exploratory.</aside>
<details><summary>Inspect the follow-up vocabulary test</summary><p>This exploratory variant uses Yes, Review, financial terms including costs and operating terms. It drops the amount and adverse flags. It was devised after seeing transfer results.</p><div class="scroll" id="alt"></div></details></section>
<section><span class="k">03 &nbsp; WHAT IS STILL OPEN</span><h2>Six unfinished price windows are frozen</h2>
<p>Apple, Visa, Disney, Atmos Energy, Campbell’s and Becton Dickinson have pending outcomes. Only known forecasts are saved. The remaining sessions must occur before scoring.</p>
<p><a href="frozen_pending.csv">Frozen forecasts</a> &nbsp; / &nbsp; <a href="revision_contrasts.csv">All price comparisons</a> &nbsp; / &nbsp; <a href="agent_scores.csv">Text controls</a> &nbsp; / &nbsp; <a href="time_sensitivity.csv">Time blocks</a> &nbsp; / &nbsp; <a href="coverage.csv">Prediction intervals</a></p>
<small>Private retrospective research. The extra groups do not change the original Dow roster. No external company enters estimation. Time overlap limits independent evidence.</small></section></main>
<script>
const data=DATAHERE,ag=GATEHERE,$=id=>document.getElementById(id),ff=n=>Number(n).toFixed(3),sum=a=>a.reduce((x,y)=>x+y,0),mean=a=>sum(a)/a.length;
const names=['','','','','','','Actual','Original at filing','Blend at filing','First 21 days','Rolling 63 days','Simple mean, day 21','SPY revision, day 21','Original on day 21','Blend on day 21','Half rolling, half original'];
const labels={prior49:'Original Dow',FY2026:'Dow FY2026',screen30:'Additional February filings'};
const col=v=>'<span class="'+(v>=0?'good':'bad')+'">'+(v>0?'+':'')+v.toFixed(2)+'</span>';
function table(head,body){return '<table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+body.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'}
function show(){
let s=$('sample').value,[b,m]=$('pair').value.split(',').map(Number),o=$('omit').value;
let x=data.filter(r=>r[0]===s && !(o==='CAR' && r[2]==='CAR') && !(o==='shock' && r[4]<='2025-04-09' && r[5]>='2025-04-09'));
let err=(v,k)=>Math.abs(v[k]-v[6]),mae=k=>mean(x.map(v=>err(v,k))),a=mae(b),d=mae(m),gain=v=>err(v,b)-err(v,m),pct=100*(1-d/a);
let n=0,last='';for(let r of [...x].sort((i,j)=>i[4].localeCompare(j[4]))){if(r[4]>last)n++;if(r[5]>last)last=r[5]}
$('status').innerHTML='<b>'+ff(a)+' → '+ff(d)+' MAE</b> &nbsp; '+Math.abs(pct).toFixed(2)+'% '+(pct>0?'lower':'higher')+' error. The second method improved '+x.filter(v=>gain(v)>1e-8).length+' of '+x.length+' forecasts. '+n+' connected time '+(n===1?'window.':'windows.');
let yy=names.map((_,k)=>k).slice(7),max=Math.max(...yy.map(mae));
$('graph').innerHTML=yy.map(k=>'<div class="chartrow"><div>'+names[k]+'</div><div class="rail"><div class="bar '+(k===m?'e':k===b?'s':'')+'" style="width:'+100*mae(k)/max+'%"></div></div><b>'+ff(mae(k))+'</b></div>').join('');
$('note').textContent=(s==='calendar'?'June and September stress dates use prices only. ':s==='new_dates'?'One linked market period limits inference. ':s==='external'?'The first extension is concentrated in February filings and in two industry groups. ':'')+'Navy marks the baseline. Teal marks the comparison. A later price update cannot establish a benefit from filing text.';
$('casebox').innerHTML=table(['Ticker','Origin date','Target begins','Actual','Baseline','Alternative','Gain'],x.sort((i,j)=>Math.abs(gain(j))-Math.abs(gain(i))).map(v=>[v[2],v[3],v[4],ff(v[6]),ff(v[b]),ff(v[m]),col(gain(v))]));
}
for(let k of ['sample','pair','omit'])$(k).onchange=show;show();
for(let [key,method] of [['gate','original'],['alt','split_no_amount']])$(key).innerHTML=table(['Cohort','N','Price MAE','Agent MAE','Reduction (%)'],ag.filter(r=>r.variant===method).map(r=>[labels[r.cohort],r.n,ff(r.baseline),ff(r.mae),col(+r.gain_pct)]));
</script></html>"""
    (out/'Forecasts.html').write_text(page.replace('DATAHERE',json.dumps(data,separators=(',',':'))).replace('GATEHERE',json.dumps(info,separators=(',',':'))))

