function queue(){
 const rules={slots_and_words:'Slots and reading volume',slots_only:'Review slots only',words_only:'Reading volume only'};
 const list=Object.keys(types).map(m=>D.triage.find(x=>x.mode===view.budget&&x.method===m)),m=list.find(x=>x.method===view.policy);
 return intro('02 &nbsp; / &nbsp; Analyst queue','Which filings would you read first?','Replay 49 historical filings in order of arrival. Each stays available for seven calendar days. Capacity grows with the number of reports and words already received.')+
 `<div class="controls">${pick('budget','40% capacity',rules,view.budget)}${pick('policy','Selection rule',types,view.policy)}
 <button id="reveal">${view.show?'Hide decisions':'Reveal decisions'}</button></div>
 <div class="grid">${box('Assigned',m.selected+' of 49','The queue is evaluated on the historical Dow cases.','dark')}${box('Words in both years',integer(m.words_used),m.word_cap?'Cumulative cap of '+integer(m.word_cap)+' words.':'No separate word cap.')}${box('Confirmed consequences',view.show?m.yes+' of '+m.selected:'Hidden',view.show?m.unresolved+' unresolved selections. The sample has 20 positives.':'Review the assignments before revealing outcomes.')}</div>
 <div class="split"><article><h2>${types[view.policy]}</h2><p class="sub">The disclosure score ranks changes in assertions, consequences, amounts, earlier warnings and the concentration of evidence. Labels are used to evaluate the selection.</p>
 ${table(['File','Received','Assigned','Words',...(view.show?['Decision']:[])],m.picks.slice().sort((a,b)=>a.assigned.localeCompare(b.assigned)).map(x=>[view.show?caseLink(x.case,x.case.split('-')[0]):esc(x.case.split('-')[0]),x.filed,x.assigned,integer(x.words),...(view.show?[status(x.label)]:[])]))}
 </article><article><h2>Compare rules</h2>
 ${view.show?table(['Method','Files','Yes','Hit rate'],list.map(x=>[types[x.method],x.selected,x.yes,n(+x.precision*100,1)+'%']),list.indexOf(m)):'<p>Select “Reveal decisions” to view the share of selected filings with a Yes decision under each rule and open the original evidence.</p>'}
 <div class="call">${view.show?'Under a slot limit alone, the disclosure score and changed sentences each find 15 positives. The word budget changes which cases fit.':'The same number of filings can take very different amounts of time to read. The word count approximates that cost.'}</div>
 <p>Hit rate is the fraction of selected files with a positive AI assessment. It measures how well the queue retrieves those judgments. Actual analyst time and subsequent investment returns were not measured.</p>
 ${links([link(pre+'volatility_review/output/corrected_cost/budget_checks.csv','All budgets'),link(pre+'decision_study/Risk Desk.html','Detailed replay')])}</article></div>`
}
function method(k){return models[k]||'Stage for '+drivers[k.slice(5)]}
function forecast(){
 const t=view.t,w=view.win,g=view.co,spike=t.startsWith('spike'),a=score(g,t,w,view.model);
 const title={relative:'Stock volatility change less the change in SPY volatility, both from the prior 63 sessions.',down:'Annualized root mean square of negative daily log returns, with positive days counted as zero. This measures downside variation.',total:'Annualized standard deviation of daily stock log returns. The baseline excludes the filing day.',idio:'Annualized volatility of stock returns after subtracting beta times the SPY return. Beta uses 63 pre-filing days.',idio126:'Residual volatility with beta estimated over 126 pre-filing days.'};
 const metric=spike?'Brier loss':'MAE (pp)',precision=spike?4:3;
 const main=['price','text','labels','severity','types','combined','mix','mix_plus'];
 if(t==='relative')main.push('legacy_calm');
 if(!main.includes(a.model))main.push(a.model);
 const z=D.forecasts.filter(x=>x.task===t&&x.window===w&&D.cases[x.case].cohort===g&&x.actual!=='');
 const specific=D.family.find(v=>v.task===t&&v.window===w&&v.cohort===g&&v.model===a.model);
 const s=D.stress.filter(x=>x.task===t&&w==='refresh');
 const alt=D.alt.filter(x=>x.task===t&&x.window===w);
 const evidence=(m,k=g)=>score(k,t,w,m);
 const h=`<div class="controls">${pick('t','Target',tasks,t)}${pick('win','Information date',windows(t),w)}${pick('co','Sample',cohorts,g)}${pick('model','Model to inspect',Object.fromEntries(D.models.map(x=>[x,method(x)])),view.model)}</div>`;
 let rows=Object.keys(cohorts).map(c=>{
    const base=evidence('price',c),x=evidence(view.model,c);
    return [cohorts[c],x.n,n(base.model_loss,precision),n(x.model_loss,precision),pct(x.gain_pct),x.wins+' / '+x.losses+' / '+x.ties,n(x.squared_error_skill)];
 });
 return intro('03 &nbsp; / &nbsp; Forecast tests','Does filing evidence reduce the error?','Keep the sample, target and forecast date fixed. A positive gain means a reduction in average forecast loss. It says nothing about the direction of volatility.')+h+
 `<section><div class="eyebrow">${when[w]} &nbsp; / &nbsp; ${tasks[t]}</div><h2>${method(view.model)}</h2><p class="sub">${title[t]||'Probability that future total volatility meets or exceeds '+n(Number(t.slice(5))/100,2)+' times the pre-filing level.'} ${spike?'The Brier score is mean squared probability error.':'MAE is the mean absolute error in annualized percentage points.'}</p>
 ${table(['Sample','N','Price '+metric,'Model '+metric,'Gain','Wins / losses / ties','Squared-error skill'],rows,Object.keys(cohorts).indexOf(g))}
 <small>Skill is one minus the selected model’s squared error divided by the price benchmark’s squared error. All observations in each row are matched.</small></section>
 <div class="duo"><article><div class="eyebrow">${cohorts[g]} &nbsp; / &nbsp; ${a.n} pairs</div><h2>Compare inputs</h2>
 ${table(['Method',metric,'Gain vs price'],main.map(k=>[method(k),n(evidence(k).model_loss,precision),pct(evidence(k).gain_pct)]),main.indexOf(a.model))}
 <p class="sub">The combined evidence model uses the unresolved flag, consequence stage, explicit amount and six driver indicators. “Blend + event evidence” uses a different price anchor. Compare that row with the blend itself when isolating the effect of evidence.</p>
 ${detail('What are the price models?','<p>The total-volatility model for days 22–63 uses a fitted price regression. Its blend averages ridge, robust and historical forecasts. The first-month relative test uses the difference between 126- and 63-day stock versus SPY spreads as the main price rule. Other targets use fitted price models and a blend with a simple estimate.</p>')}
 </article><article><div class="eyebrow">Reliability</div><h2>How sensitive is it?</h2>
 ${specific?`<p>Omitting one issuer at a time gives a gain between ${pct(specific.firm_min_gain)} and ${pct(specific.firm_max_gain)}. The largest change comes from ${esc(specific.firm_influence)}.</p><p>95% issuer bootstrap interval for the change in loss &nbsp; [${n(specific.firm_delta_lo,4)}, ${n(specific.firm_delta_hi,4)}]. Negative values favor evidence.</p>`:'<p>This exact choice is outside the 36 paired comparisons with a multiple-testing adjustment.</p>'}
 <div class="call">No test in the 36-comparison family cleared the 5% Holm threshold. The extra model and cohort choices are exploratory.</div>
 ${alt.length?detail('Substitute the second AI reading',table(['Group','Original gain','Second gain'],alt.map(x=>[cohorts[x.cohort],pct(x.old_gain),pct(x.recode_gain)]))+'<small>Combined evidence over price regression. Only the recoded features change.</small>',true):''}
 ${links([link(ext+'family.csv','36 comparisons'),link(ext+'scores.csv','Full scores'),link(pre+'risk_extensions/METHODS.md','Methods')])}</article></div>
 ${g==='FY26'?localForecast(t,w):''}
 ${s.length?`<section><div class="eyebrow">Alternative price benchmark &nbsp; / &nbsp; Day 21</div><h2>Does evidence beat a simple rolling average?</h2>
 <p>The baseline averages the latest 21- and 63-session measures. Both readings apply the same event model to that baseline. The leave-one-out range drops one evaluation case at a time.</p>
 ${table(['Sample','N','Rolling MAE','With evidence','Original gain','Leave-one-out gain','2nd reading gain'],s.map(x=>[cohorts[x.cohort],x.n,n(x.price),n(x.original),pct(x.original_gain),n(x.minimum_gain,2)+'% to '+n(x.maximum_gain,2)+'%',pct(x.recode_gain)]),s.findIndex(x=>x.cohort===g))}
 ${t==='down'?'<div class="call">Only seven FY2026 observations have matured. The original gain reverses when NVIDIA is omitted. The second reading changes CRM and PG. Reader two missed relevant evidence for PG, so the alternative remains a sensitivity test.</div>':''}
 ${links([link(lab+'review/stress/rolling.csv','Influential cases'),link(lab+'review/stress/predictions.csv','Paired predictions')])}</section>`:''}
 ${t==='total'?'<section><h2>Timing alone for days 22–63</h2>'+timingTable()+links([link(trans+'Forecasts.html','Price study')])+'</section>':''}
 <section>${detail('Inspect all '+a.n+' matched forecasts for '+cohorts[g],'<small>'+unit(t)+'. Forecasts are issued at the close of the information date. The outcome starts later.</small>'+table(['Issuer','Forecast date','End','Price','Selected','Actual','Selected loss'],z.map(x=>[caseLink(x.case,D.cases[x.case].ticker),x.origin,x.end,n(x.price*100),n(x[view.model]*100),spike?(+x.actual?'Spike':'No spike'):n(x.actual*100),n(spike?(x[view.model]-x.actual)**2:100*Math.abs(x[view.model]-x.actual),precision)])))}
 ${links([link(ext+'Risk_forecasts.html','Extended diagnostics'),link(ext+'forecasts.csv','Case data'),link(ext+'sensitivity.csv','Sensitivity checks')])}</section>`
}
function checks(){
 const v=D.readings.find(x=>x.ticker===view.review);
 return intro('04 &nbsp; / &nbsp; Validation','What has been checked?','The calculation checks, two AI rechecks and upcoming market observations answer different questions. The original decisions and model outputs remain frozen.')+
 `<div class="grid">${box('File comparisons',D.audit.files+' passed','The maximum numerical discrepancy was '+Number(D.audit.max_diff).toExponential(2)+'.','dark')}${box('Prior AI check','14 of 16','Cohen’s κ = '+n(D.kappa)+'. The second pass checked 54 verbatim passages.')}${box('Open windows','9 across 6 issuers','No additional window had closed at the US data cutoff. The first scheduled close is 16 December.')}</div>
 ${localChecks()}
 <section><h2>Prior AI check of 16 pairs</h2><p>All ten new FY2026 pairs, five historical cases and one Home Depot fiscal-calendar control. A second AI reading was frozen before joining it with the original answers. The reviewer had prior project context. This is a selected sample with no human accuracy estimate.</p>
 <div class="controls">${pick('review','Inspect one of 16 pairs',Object.fromEntries(D.readings.map(x=>[x.ticker,x.case+' / '+(x.agree==='1'?'Agreement':'Different assessments')])),view.review)}</div>
 <div class="duo"><div><h3>${esc(v.case)}</h3><p>Original &nbsp;${status(v.original)} &nbsp;&nbsp; Second &nbsp;${status(v.second)}</p>
 <p>${esc(v.issues||'Both readings reached the same filing decision.')}</p><p class="sub">Monitor &nbsp;${esc(v.metric)}</p>
 ${links([D.cases[v.case]&&caseLink(v.case,'View original record'),link(v.review,'Second reading')])}</div><div>${v.quotes.map(x=>citations(x,false)).join('')}</div></div>
 ${detail('All decisions',table(['Pair','Group','Original','Second','Exact quotes'],D.readings.map(x=>[link(x.review,x.case),cohorts[x.cohort]||'Control',status(x.original),status(x.second),x.anchors])))}
 ${links([link(lab+'review/comparison/comparison.csv','Decision comparison'),link(lab+'review/plan.md','Protocol'),link(lab+'review/Private second reading.html','Blank private reader'),link(lab+'review/comparison/sensitivity.csv','Prediction sensitivity')])}</section>
 <section><h2>Unfinished observation windows</h2><p class="sub">The closing dates follow the scheduled NYSE calendar. The price-only study also covers ATO. One stock and horizon counts once, even when several models have issued forecasts.</p>
 ${table(['Issuer','Filing','Trading days','Observed','Remaining','Scheduled close','Coverage'],D.pending.map(x=>[D.cases[x.ticker+'@'+x.filed]?caseLink(x.ticker+'@'+x.filed,x.ticker):esc(x.ticker),x.filed,x.window,n(x.sessions,0),n(x.remaining,0),x.scheduled_close,x.scope]))}
 ${links([link(lab+'windows/calendar.csv','All windows'),link(lab+'windows/transfer.csv','Price forecasts'),link(lab+'windows/extensions.csv','Extension forecasts'),link('https://www.nyse.com/trade/hours-calendars','Trading calendar')])}</section>
 <section><h2>Source and version checks</h2>
 <p>Each eligible historical pair uses the verified section manifest. Restored files replace earlier paths on 21 eligible pairs. All 738 historical passages and 42 FY2026 passages match. Archived external screens were checked separately.</p>
 ${table(['Excluded record','Reason'],D.excluded.map(x=>[link(x.link,x.case),esc(x.why)]))}
 ${detail('Why the presentation has different numbers','<p>The November slides used 25 qualifying companies and a different evaluation design. The current 30-company analysis has a longer initial training period, corrected source files and a later evaluation start. The presentation figures remain separately reproducible.</p>'+table(['November test','Inputs','Pairs','MAE'],D.November.map(x=>[x.window==='22_63'?'Days 22–63 level':'Days 1–21 relative',names[x.model],x.n,n(x.mae)]))+links([link('November Filing Risk Review.html','November case viewer'),link('November Results Overview.html','November overview')]))}
 ${links([link(lab+'validation/checks.json','Checks'),link(lab+'validation/replays.csv','Files compared'),link(lab+'validation/source_paths.csv','Source repairs'),link(pre+'decision_study/RUN_EVIDENCE.md','WorkSwarm execution'),link(lab+'COURSE_CHECK.md','Course checklist'),link('HANDOFF.md','Handoff')])}</section>`
}
function route(){
 let [p,k,w,h]=location.hash.slice(1).split('/').map(decodeURIComponent);
 if(!Object.hasOwn(panels,p))p='overview';
 if(p==='filings'&&Object.hasOwn(D.cases,k)){view.k=k;view.g=D.cases[k].cohort;view.caseT=Object.hasOwn(tasks,w)?w:'total';view.caseW=Object.hasOwn(windows(view.caseT),h)?h:'later'}
 if(p==='forecasts'&&Object.hasOwn(tasks,k)&&Object.hasOwn(windows(k),w)){view.t=k;view.win=w;if(Object.hasOwn(cohorts,h))view.co=h;view.model=k==='relative'?'legacy_calm':'combined'}
 if(p==='consensus'&&k){
   const c=D.consensus.votes.find(r=>r.case===k);
   if(c){view.ccCase=k;view.ccGroup=c.sample}
 }
 if(p==='queue')view.show=false;
 document.querySelector('nav').innerHTML=Object.entries(panels).map(([a,b])=>'<a class="'+(a===p?'on':'')+'" href="#'+a+'">'+b+'</a>').join('');
 current=p;paint();window.scrollTo(0,0)
}
function paint(){
 const html={overview,filings,queue,forecasts:forecast,checks,robustness,consensus}[current]();
 $('content').innerHTML=html;
 document.title=panels[current]+' | Filing Risk Review';
 for(const el of document.querySelectorAll('select'))el.onchange=()=>{
    const k=el.id;view[k]=el.value;
    if(k==='ccGroup'){view.ccCase='';history.replaceState(null,'','#consensus')}
    if(k==='ccCase')history.replaceState(null,'','#consensus/'+encodeURIComponent(view.ccCase));
    if(k==='g')view.k=byCase(view.g)[0].case;
    if(k==='g'||k==='k')history.replaceState(null,'','#filings/'+encodeURIComponent(view.k));
    if(k==='t'&&view.t==='relative')view.win='first';
    if(k==='caseT'&&view.caseT==='relative')view.caseW='first';
    if(k==='win'||k==='t'){view.model=view.t==='relative'?'legacy_calm':'combined';history.replaceState(null,'','#forecasts/'+view.t+'/'+view.win)}
    paint();$(k)?.focus({preventScroll:true})
 };
 if($('reveal'))$('reveal').onclick=()=>{view.show=!view.show;paint()};
}
let current='overview';
window.addEventListener('hashchange',route);route();

