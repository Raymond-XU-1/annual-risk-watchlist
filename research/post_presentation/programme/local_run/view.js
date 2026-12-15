// Local AI sensitivity reading. All displayed measurements come from verified model outputs.
function localRecord(x){
 return `<p>Original &nbsp;${status(x.original)} &nbsp; Prior check &nbsp;${status(x.prior)} &nbsp; Local check &nbsp;${status(x.local)}</p>
 <p>${esc(x.reading_note||x.limit)}</p>
 <p class="sub">${x.local==='yes'?esc(stages[x.local_stage])+' / '+esc(drivers[x.local_driver])+' / '+(x.local_amount?'Amount disclosed':'No explicit amount')+'. ':''}Monitor ${esc(x.metric)}.</p>
 ${x.quotes.map(q=>citations(q,false)).join('')}
 ${links([link(x.notes,'Local assessment'),link(x.file,'Verbatim text pairs')])}`
}
function localChecks(){
 const f=D.local,m=f.meta,folder=lab+'local_run/',out=folder+'output/',a=f.agreement.find(v=>v.panel==='packet'&&v.left==='original'&&v.right==='local');
 const one=f.readings.find(r=>r.ticker===view.localTicker);
 const ids={original:'Original',prior:'Prior check',local:'Local check'};
 return `<section><div class="eyebrow">Local AI recheck &nbsp; / &nbsp; 13 December</div><h2>Where did the readings disagree?</h2>
 <p>${a.matches} of ${a.n} local decisions matched the original (κ = ${n(a.kappa)}). Cisco and Disney differed. The ${m.anchors} quotations across the packet all matched their sources. A text match verifies the wording only.</p>
 <p class="sub">This check used ten issuer FY2026 pairs plus Home Depot’s FY2025 filing as a calendar control. The prior check below included these eleven and five more. Both checks used AI with prior project context. No new WorkSwarm run or independent human ratings are claimed.</p>
 ${table(['Case','Original','Prior check','Local check','Local stage','Driver','Quotes'],f.readings.map(x=>[D.cases[x.case]?caseLink(x.case,x.ticker):'HD (control)',status(x.original),status(x.prior),status(x.local),x.local_stage||'—',esc(x.local_driver||'—'),x.anchors]))}
 ${detail('Pairwise agreement and coding on joint positives',table(['Sample','Pair','Matches','κ','Stage','Amount','Driver'],f.agreement.map(x=>[x.panel==='packet'?'All 11':'Issuer FY2026',ids[x.left]+' / '+ids[x.right],x.matches+' / '+x.n,n(x.kappa),...[x.stage_matches,x.amount_matches,x.driver_matches].map(z=>z+' / '+x.joint_yes)]))+'<p>κ measures agreement beyond the rate expected from the two label distributions. The last three columns use only pairs both readings coded Yes.</p>')}
 <div class="controls">${pick('localTicker','Inspect one local check',Object.fromEntries(f.readings.map(x=>[x.ticker,x.case])),view.localTicker)}</div>
 <div id="localEvidence"><h3>${esc(one.case)}</h3>${localRecord(one)}</div>
 ${links([shortcut('down','refresh','Test consensus on downside volatility').replace('#forecasts/down/refresh','#forecasts/down/refresh/FY26'),link(folder+'README.md','Interpretation'),link(out+'readings.csv','Decision table'),link(out+'matrices.csv','Confusion matrices'),link(folder+'coding.csv','Event coding')])}</section>`
}
function localForecast(t,w){
 const f=D.local,root=lab+'local_run/',dir=root+'output/';
 const z=f.scores.filter(x=>x.task===t&&x.window===w),names={price:'Market data',mix:'Price blend',rolling:'Rolling mean'};
 const active=z.some(v=>v.anchor===view.localBase)?view.localBase:'price';
 const all=z.filter(x=>x.anchor===active);
 const ref=all[0],q=all.find(x=>x.method==='unanimous'),dec=t.startsWith('spike')?5:3;
 const title={original:'Original',prior:'Prior check',local:'Local check',mean:'Average of three',unanimous:'Decision consensus',strict:'Full coding consensus'};
 const same=f.sameCount.find(x=>x.task===t&&x.window===w&&x.anchor===active&&x.method==='unanimous');
 const dataset=f.forecasts.filter(x=>x.task===t&&x.window===w&&x.anchor===active);
 const opt=Object.fromEntries(Object.entries(names).filter(([k])=>z.some(v=>v.anchor===k)));
 return `<section id="localSensitivity"><div class="eyebrow">FY2026 &nbsp; / &nbsp; Sensitivity to AI judgments</div>
 <h2>Does agreement help the forecast?</h2>
 <p>${tasks[t]} &nbsp; / &nbsp; ${when[w]} &nbsp; / &nbsp; ${q.n} observations. Each row compares with the same baseline at the same date. ${t==='relative'?'The original short rule uses the quotations and a pre-filing VIX threshold of 20.':'The event correction uses stage, amount, driver and review status.'}</p>
 <div class="controls">${pick('localBase','Baseline for this test',opt,active)}</div>
 ${table(['Reading rule',q.metric==='Brier'?'Brier':'MAE (pp)','Gain','Win / loss / tie','Gain omitting one issuer'],[[names[active],n(ref.reference,dec),'—','—','—'],...all.map(x=>[title[x.method],n(x.loss,dec),pct(x.gain_pct),[x.wins,x.n-x.wins-x.ties,x.ties].join(' / '),n(x.drop_one_low,2)+'% to '+n(x.drop_one_high,2)+'%'])],1+all.findIndex(x=>x.method==='unanimous'))}
 <p class="sub">Decision consensus averages the three forecasts only when all filing labels agree. A split retains the baseline. Full coding consensus also requires agreement on stage, monetary amount flag and drivers. All three readings reflect related project work.</p>
 <div class="call">${same.eligible} of ${q.n} filings met the label rule. In a follow-up check, ${same.at_least_as_good} of ${same.matched_count} ways of applying the same average correction to that many filings did at least as well. The outcomes form ${q.blocks} overlapping date groups. The two-sided sign-flip result across groups is ${n(q.two_sided_block_flip)}. These are exploratory checks.</div>
 ${detail('Compare all price baselines',table(['Baseline','Loss without events','Original loss','Consensus loss','Consensus gain'],Object.keys(opt).map(k=>{const a=z.find(v=>v.anchor===k&&v.method==='unanimous');return [names[k],n(a.reference,dec),n(z.find(v=>v.anchor===k&&v.method==='original').loss,dec),n(a.loss,dec),pct(a.gain_pct)]})))}
 ${detail('Inspect each case and the effect of agreement','<p class="sub">Forecasts and outcomes in '+unit(t).toLowerCase()+'. Positive loss saved means lower error.</p>'+table(['Issuer','Decision','Baseline','Consensus','Outcome','Loss saved'],dataset.map(x=>{const loss=y=>t.startsWith('spike')?(y-x.actual)**2:100*Math.abs(y-x.actual);return [caseLink(x.case,x.ticker),x.decision_match==='1'?'Agree':'Split',n(100*x.reference),n(100*x.unanimous),n(100*x.actual),n(loss(x.reference)-loss(x.unanimous),dec)]})))}
 ${t==='down'&&w==='refresh'?detail('Does the rolling result hold against simpler forecasts?',table(['Price history','MAE (pp)','Consensus gain'],f.controls.map((x,i)=>[['21 days','63 days','Mean of 21 and 63 days','Mean with decision consensus'][i],n(x.mae),i===3?'—':pct(x.consensus_change_pct)]))+'<p>All four rows use prices through day 21. The last row applies events to the rolling mean on the four unanimous filings. NVIDIA and Microsoft improve. Walmart and Nike worsen. The other three are unchanged.</p>'):''}
 ${links(['<a href="#robustness">Compare cohorts</a>','<a href="#checks">Inspect the three readings</a>',link(dir+'scores.csv','All settings'),link(dir+'matched_cases.csv','Case forecasts'),link(dir+'deletions.csv','Omission tests'),link(root+'diagnostics/apply_same_count.csv','Equal coverage comparison')])}</section>`
}


function localOverview(){
 const a=D.local.scores.filter(x=>x.task==='down'&&x.window==='refresh'&&x.anchor==='rolling');
 const q=a.find(x=>x.method==='unanimous');
 return `<section><div class="eyebrow">Local recheck &nbsp; / &nbsp; FY2026</div>
 <h2>Can agreement help an analyst decide when to use the text?</h2>
 <p>On day 21, start with a simple average of 21- and 63-day downside volatility. Use event evidence only when the three AI readings agree on the filing decision. For the seven complete observations, the error for days 22–63 fell from ${n(q.reference)} to ${n(q.loss)} percentage points, a ${n(q.gain_pct,2)}% improvement.</p>
 <p class="sub">Two cases improved, two worsened and three kept the baseline. The seven outcomes cover only two groups of overlapping dates. The <a href="#consensus">later external test</a> found higher error than prices on 55 companies. This exploratory result concerns downside risk. The original first-month test above still weakened.</p>
 ${links(['<a href="#robustness">Test the rule on earlier cases</a>','<a href="#forecasts/down/refresh/FY26">Inspect the seven forecasts</a>','<a href="#checks">Compare the eleven readings</a>',link(lab+'local_run/README.md','Review notes')])}</section>`
}
