'use strict';
const D=JSON.parse(document.getElementById('records').textContent);
const $=id=>document.getElementById(id);
const panels={overview:'Overview',filings:'Filing explorer',queue:'Analyst queue',forecasts:'Forecasts',checks:'Checks & calendar',robustness:'2B robustness',consensus:'Consensus test'};
const cohorts={Dow:'Historical Dow',FY26:'Dow FY2026',Feb:'February external',Offcycle:'Later external'};
const models={simple:'Simple rule',price:'Market data only',mix:'Price blend',labels:'Price + decisions',legacy:'Price + original quote features',stage_only:'Price + stage',severity:'Price + stage and amount',types:'Price + event types',combined:'Price + event evidence',by_type:'Price + stage by type',text:'Price + text changes',text_plus:'Price + text and events',strict:'Remove weak events',half:'Half simple, half fitted',low_penalty:'Lower penalty',high_penalty:'Higher penalty',omit_issuer:'Exclude same issuer',embargo:'30 extra days of delay',mix_plus:'Blend + event evidence',legacy_calm:'Original rule if VIX < 20',combined_calm:'Event evidence if VIX < 20'};
const tasks={total:'Total volatility',down:'Downside volatility',relative:'Change relative to SPY',idio:'Residual volatility',idio126:'Residual, 126-day beta',spike150:'Spike ≥ 1.5×',spike125:'Spike ≥ 1.25×',spike200:'Spike ≥ 2×'};
const when={first:'Days 1–21 at filing',later:'Days 22–63 at filing',refresh:'Days 22–63 on day 21'};
const stages=['No confirmed stage','Binding status change','Operating impact','Financial impact'];
const drivers={policy:'Policy and regulation',legal:'Legal',operations:'Operations and supply',commercial:'Commercial and financing',macro:'Macroeconomic',technology:'Technology'};
const types={score:'Disclosure score',price:'Prior volatility',volume_rank:'Changed sentences',fifo:'Arrival order',original:'Earlier text rule',longest:'Longest first',shortest:'Shortest first'};
const group={prior49:cohorts.Dow,FY2026:cohorts.FY26,external:'External history',new_dates:'Later dates',calendar:'Calendar controls'};
const names={A:'Prices',B:'Text',C_content_20:'Heading changes',D_evidence_20:'Event evidence',price_drift:'Prices',calibrated_B:'Text',calibrated_D_evidence_20:'Event evidence'};
const pre='post_presentation/',lab=pre+'programme/',ext=pre+'risk_extensions/output/',trans=pre+'forecast_transfer/output/';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const n=(x,dec=3)=>x===null||x===''||x===undefined?'—':Number(x).toFixed(dec);
const pct=x=>'<b class="'+(x>=0?'positive':'negative')+'">'+(x>0?'+':'')+n(x,2)+'%</b>';
const integer=x=>Number(x).toLocaleString('en-US');
const status=x=>'<span class="status '+esc(x)+'">'+esc(x)+'</span>';
function link(h,t){return '<a href="'+esc(h)+'" target="_blank" rel="noopener noreferrer">'+esc(t)+'</a>'}
function links(a){return '<div class="linkline">'+a.filter(Boolean).join('')+'</div>'}
function intro(tag,head,description){return `<div class="eyebrow">${tag}</div><h1>${head}</h1><p class="lead">${description}</p>`}
function box(tag,head,info,cl=''){return `<article class="${cl}"><div class="eyebrow">${tag}</div><div class="num">${head}</div><div class="sub">${info}</div></article>`}
const detail=(t,s,open=false)=>'<details'+(open?' open':'')+'><summary>'+t+'</summary>'+s+'</details>';
function table(head,z,sel=-1){return '<div class="scroll"><table><thead><tr>'+head.map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+z.map((r,i)=>'<tr'+(i===sel?' class="focus"':'')+'>'+r.map(t=>'<td>'+t+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function pick(id,title,options,active){return `<label>${title}<select id="${id}">${Object.entries(options).map(([k,v])=>`<option value="${esc(k)}" ${k===active?'selected':''}>${esc(v)}</option>`).join('')}</select></label>`}
const caseLink=(k,text)=>'<a href="#filings/'+encodeURIComponent(k)+(current==='forecasts'?'/'+view.t+'/'+view.win:'')+'">'+esc(text??k)+'</a>';
const shortcut=(t,w,text)=>'<a href="#forecasts/'+t+'/'+w+'">'+esc(text)+'</a>';
const byCase=k=>Object.values(D.cases).filter(x=>x.cohort===k).sort((a,b)=>a.ticker.localeCompare(b.ticker)||b.filed.localeCompare(a.filed));
const view={ccGroup:'External',ccCase:'',ccRisk:'either',g:'Dow',k:'AAPL-2024-2025',win:'refresh',t:'down',co:'FY26',caseT:'total',caseW:'later',policy:'score',budget:'slots_and_words',show:false,review:'PG',localTicker:'CSCO',localBase:'rolling',robustBase:'rolling',robustGroup:'Dow',robustTarget:'down',model:'combined'};
const score=(g,t,w,m)=>D.scores.find(r=>r.cohort===g&&r.task===t&&r.window===w&&r.model===m);
function overview(){
 const ti=D.timing.slice(0,4),q=m=>D.triage.find(x=>x.method===m&&x.mode==='slots_and_words');
 const plot=ti.map((r,i)=>{
    const y=53+i*48,x=193+(r.blend-5)*57,u=193+(r.filed_blend-5)*57;
    return `<g font-size="15"><text x="0" y="${y+5}">${group[r.group]}</text><text x="151" fill="#52656c" y="${y+5}">${r.n}</text><path stroke="#8caea4" stroke-width="3" d="M${x} ${y}H${u}"/><circle cx="${x}" cy="${y}" r="6" fill="#007160"/><circle cx="${u}" cy="${y}" r="5" stroke-width="2" stroke="#5c747e" fill="white"/><text font-weight="650" fill="#00685c" x="648" text-anchor="end" y="${y+5}">${n(r.timing_gain,2)}%</text></g>`
 }).join('');
 return intro('10-K research   /   Financial risk monitoring','Can 10-K disclosures improve risk forecasts?','An agent pairs earlier warnings with newly reported consequences. The forecast tests separate the value of that evidence from the value of another month of market data.')+
 `<div class="grid">${box('01 &nbsp; AI-Assisted Financial Risk Assessment','73 of 186','Filing pairs with a newly confirmed consequence across four samples.'+links([caseLink('AAPL-2024-2025','Inspect Apple’s evidence →')]),'dark')}
 ${box('02 &nbsp; Intelligent Risk-Based Filing Prioritization',q('score').yes+' vs '+q('price').yes,'Positive cases in 20 reviews using disclosure changes versus prior volatility.'+links(['<a href="#queue">Replay the queue →</a>']))}
 ${box('03 &nbsp; Evidence-Guided Volatility Forecasting',n(ti[2].timing_gain,2)+'%','Lower error after a day-21 price update on 143 external cases.'+links([shortcut('total','refresh','Compare forecasts →')]))}</div>
 <div class="split"><article><div class="eyebrow">Market information</div><h2>A month of prices helped the forecast</h2>
 <p class="sub">Both forecasts target the same stock and days 22–63. Lower mean absolute error (MAE) is better.</p>
 <svg viewBox="0 0 656 250" class="chart" role="img" aria-label="The updated price model has lower average error in each sample. Exact values follow."><g fill="#173c42" font-family="system-ui,sans-serif">
 <g fill="#49646c" font-size="13"><text x="0" y="15">Sample</text><text x="151" y="15">N</text><text x="193" y="15">MAE in annualized percentage points</text><text x="648" text-anchor="end" y="15">Reduction</text></g>
 ${[5,6,7,8,9,10,11].map((a,i)=>`<path d="M${193+i*57} 28v187" stroke="#e0e8e4"/><text x="${193+i*57}" text-anchor="middle" y="237" font-size="13">${a}</text>`).join('')}${plot}</g></svg>
 <small>○ &nbsp;At filing &nbsp;&nbsp; <span class="positive">● &nbsp;Updated on day 21</span></small>
 <p class="rule">The 10.95% improvement on external history shrinks to ${n(ti[2].same_day_gain,2)}% against a simple average with the same information date. Both comparisons use price data alone.</p>
 ${detail('Inspect the timing comparison',timingTable())}</article>
 <article><div class="eyebrow">Filing evidence</div><h2>Did the signal hold up on new filings?</h2><p class="sub">Change in MAE after applying the original event rule when pre-filing VIX was below 20. The target is the first month’s change in volatility relative to SPY.</p>
 ${table(['Sample','Pairs','MAE gain'],Object.keys(cohorts).map(k=>{let s=score(k,'relative','first','legacy_calm');return [cohorts[k],s.n,pct(s.gain_pct)]}))}
 <div class="call">The historical 4.97% gain did not repeat consistently. Use the quotations for investigation. Treat predictive value as exploratory.</div>
 ${links([shortcut('relative','first','Inspect the original rule'),shortcut('down','refresh','Test downside risk')])}</article></div>
 <section><div class="eyebrow">New &nbsp; / &nbsp; Consensus-Based Forecasting</div><h2>Should all three readers have to agree?</h2>
 <p>In 55 external companies, adjusting on agreement reduced average error by 0.91% compared with always adjusting. Prices alone still had the lowest average error. Nine additional 2025 filings gave a different ordering.</p>
 ${links(['<a href="#consensus">Inspect the external test and all three readings →</a>'])}</section>
 ${localOverview()}
 <section><h2>Which cases enter each study?</h2>${table(['Evidence sample','Pairs','Days 1–21','Days 22–63','Day 21 update'],Object.keys(cohorts).map(k=>[caseLink(byCase(k)[0].case,cohorts[k]),byCase(k).length,D.nCases[k].first,D.nCases[k].later,D.nCases[k].refresh]))}
 <p>The original roster holds 30 Dow companies fixed as of 16 November 2026. Five annual records per company produce 120 comparisons. A 728-day gap removes one Johnson &amp; Johnson pair. The first 70 eligible pairs supply earlier examples. The remaining 49 cover all 30 companies.</p>
 <p class="sub">The other 67 pairs were held out of training. The combined 186 pairs cover 87 issuers. The external history for price forecasts overlaps these groups. Several days 22–63 windows remain open.</p>
 ${links(['<a href="#checks">Inspect the calendar and exclusions</a>',link(pre+'djia30_review/REVIEW.md','Roster audit'),link(lab+'COURSE_CHECK.md','Course checklist')])}</section>`
}
function timingTable(){
 return table(['Sample','N','At filing','Day 21','Gain','Simple mean','Gain vs mean'],D.timing.map(r=>[group[r.group],r.n,n(r.filed_blend),n(r.blend),pct(r.timing_gain),n(r.simple_mean),pct(r.same_day_gain)]))+
 '<p class="sub">The blend combines ridge, robust regression and historical volatility. The same-day alternative averages the latest 21- and 63-day volatility. Calendar controls use non-filing dates. These groups overlap the evidence study. Keep their denominators separate.</p>'
}
function citations(v,open){
 return detail(status(v.decision)+' &nbsp; '+esc(v.risk),`<p>${esc(v.reason_en)}</p>
 ${v.coding?`<p class="sub">${drivers[v.coding.driver]} / ${stages[v.coding.stage]} &nbsp; ${v.coding.amount==='1'?'Currency amount cited':''} ${v.coding.weak==='1'?'• Weak match in strict check':''}</p><p>${esc(v.coding.rationale)}</p>`:''}
 <div class="pair"><div class="eyebrow">Prior Item 1A</div><blockquote>${esc(v.earlier_anchor)}</blockquote><div class="eyebrow">Later Item 1A</div><blockquote>${esc(v.later_anchor)}</blockquote></div>`,open)
}
function watch(k){
 const a=D.watch[k];let keys=Object.keys(a.metrics[0]);
 const label={fy:'Issuer FY',gross_margin_pct:'Gross margin (%)',operating_margin_pct:'Operating margin (%)',provision_usd_m:'Provision ($m)',net_chargeoffs_usd_m:'Net charge-offs ($m)'};
 return `<section><div class="eyebrow">WorkSwarm / Analyst follow-up</div><h2>What did management and the statements add?</h2><p class="sub">Separate review of Items 7 and 8. This evidence supports the analyst’s question. The event features use only the paired Item 1A passages.</p>
 ${table(keys.map(t=>label[t]||t),a.metrics.map(x=>keys.map(t=>esc(x[t]))))}
 ${a.items.map((v,i)=>detail(esc(v.risk),`<p>${esc(v.assessment)}</p>${v.check_anchor?`<small>${esc(v.check_source)}</small><blockquote>${esc(v.check_anchor)}</blockquote>`:''}<p><strong>Monitor</strong> &nbsp;${esc(v.metric)}</p><p><strong>Ask management</strong> &nbsp;${esc(v.next_question)}</p>`,!i)).join('')}
 ${links([a.baseline&&link(a.baseline,'First reading'),link(a.link,'Full review')])}</section>`
}
function windows(t){return t==='relative'?{first:when.first}:when}
const unit=t=>t.startsWith('spike')?'Probability (%)':'Annualized percentage points';
function individual(r){
 const t=view.caseT,w=view.caseW;
 const scope=D.forecasts.filter(a=>a.case===r.case);
 if(!scope.length)return '<h2>Historical context</h2><p>This case belongs to the initial 70 pairs. It supplied earlier information where eligible and has no scored forecast in the final evaluation.</p>';
 const a=scope.find(x=>x.window===w&&x.task===t);
 const controls='<div class="controls">'+pick('caseT','Target',tasks,t)+pick('caseW','Forecast',windows(t),w)+'</div>';
 if(!a)return '<h2>Forecast record</h2>'+controls+'<p>The day 21 update was unavailable at the cutoff. No value has been imputed.</p>';
 const prob=t.startsWith('spike'),keys=['price','labels','severity','types','combined','mix','mix_plus'];
 if(t==='relative')keys.push('legacy_calm');
 const rolling=D.rolling.find(x=>x.case===a.case&&x.task===t&&w==='refresh');
 const values=keys.map(key=>[models[key],a[key]]);
 if(rolling)values.push(['Rolling mean',rolling.price],['Mean + event evidence',rolling.combined]);
 return `<div class="eyebrow">Matched case</div><h2>Forecast record</h2>${controls}
 <div class="rowline"><span>Forecast date</span><strong>${a.origin}</strong></div><div class="rowline"><span>Observed outcome</span><strong>${a.actual===''?'Pending':(prob?(+a.actual?'Spike':'No spike'):n(+a.actual*100))}</strong></div>
 <p class="sub">${unit(t)}. ${a.start||'Not started'} to ${a.end||'pending'}. ${a.beta?'Pre-filing beta '+n(a.beta):''}</p>
 ${table(['Model','Forecast',prob?'Brier':'Abs. error'],values.map(([s,v])=>[s,n(v*100),a.actual===''?'—':n(prob?(+v-a.actual)**2:Math.abs(+v-a.actual)*100)]))}
 <p class="sub">The outcome appears only once the whole window has closed. Model comparisons use the same target and forecast date.</p>${links([shortcut(t,w,'See group benchmarks').replace('#forecasts/'+t+'/'+w,'#forecasts/'+t+'/'+w+'/'+r.cohort)])}`
}
function filings(){
 const c=D.cases[view.k],items=c.passages.slice().sort((a,b)=>['yes','review','no'].indexOf(a.decision)-['yes','review','no'].indexOf(b.decision));
 const second=D.readings.find(x=>x.case===c.case),extra=D.local.readings.find(x=>x.case===c.case);
 return intro('01 &nbsp; / &nbsp; Filing explorer','Which risk actually affected the company?','Check the words in both filings. The analyst can then decide which financial metric deserves follow-up.')+
 `<div class="controls">${pick('g','Evidence sample',cohorts,view.g)}${pick('k','Company and later filing',Object.fromEntries(byCase(view.g).map(z=>[z.case,z.ticker+'  /  '+z.filed])),view.k)}</div>
 <div class="split"><article><div class="eyebrow">${c.ticker} &nbsp; / &nbsp; ${c.sources[0].filed} to ${c.filed}</div><h2>${status(c.label)} &nbsp;${c.label==='review'?'Evidence remains ambiguous':c.label==='no'?'No qualifying new consequence':stages[c.stage]}</h2>
 <p class="sub">${c.label==='yes'?c.n_positive+(c.n_positive==='1'?' confirmed event. ':' confirmed events. ')+Object.keys(drivers).filter(k=>+c[k]).map(k=>drivers[k]).join(', ')+'. The stage reflects the strongest evidence.':'A negative or unresolved decision can still contain important risks.'}</p>
 ${links(c.sources.flatMap((v,i)=>[link(v.link,(i?'Later':'Prior')+' 10-K'+(v.fy?' FY'+v.fy:'')),v.text&&link(v.text,(i?'Later':'Prior')+' text')]))}
 <p class="sub">Record key &nbsp;${esc(c.case)}. The key may use archive years. Use the filing dates above to identify each report.</p>
 ${items.map((x,i)=>citations(x,!i)).join('')}
 ${links([c.reviewLink&&link(c.reviewLink,'Original assessment'),second&&link(second.review,'Second AI reading')])}</article>
 <article>${individual(c)}</article></div>
 ${D.consensus.votes.some(r=>r.case===c.case)?'<section><a href="#consensus/'+encodeURIComponent(c.case)+'">Compare all three readings and the downside forecast →</a></section>':''}
 ${second?'<div class="call">Second reading &nbsp;'+status(second.second)+' &nbsp;'+esc(second.issues||'The filing decisions agree.')+' Monitor '+esc(second.metric)+'.</div>':''}
 ${extra?'<section>'+detail('Compare all three AI readings and inspect local quotations',localRecord(extra))+'</section>':''}
 ${c.watch?watch(c.watch):''}
 <section>${detail('How to interpret these passages','<p>Yes requires a newly confirmed consequence of a previously possible risk. No means the screen found no qualifying instance. Review preserves uncertainty. Quotation checks establish textual identity. Deciding whether the consequence is new still requires judgment.</p><p>The February and later external groups use a targeted reading. They have less coverage than a full filing review. This view links to SEC sources for those cases.</p>')}
 ${detail('Additional pilot watchlists',links(Object.entries(D.watch).filter(([k])=>k.endsWith('2021')).map(([k,v])=>link(v.link,k))))}</section>`
}

