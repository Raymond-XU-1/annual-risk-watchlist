// A separate, read-only sub-study of the forecasting strand.
function consensus(){
 const d=D.consensus,base=lab+'consensus/',out=base+'results/';
 const groups={External:'External test',Feb:'February 2026',Offcycle:'June–September 2026',Historical:'Earlier external dates',NewDates:'New 2025 dates',Repaired:'Recovered sections'};
 const notes={
 External:'The 55 companies already had a single event reading and a known outcome. These cases test the rule on new judgments.',
 Feb:'All 30 outcomes overlap in one market period. Every day-21 VIX observation was at least 20.',
 Offcycle:'The 25 later issuers form one connected group. All day-21 VIX observations were below 20.',
 Historical:'Twelve earlier pairs broaden the date range. Two pairs had only 12 mature training cases and were excluded under the 15-case minimum.',
 NewDates:'Nine retrospective filing dates were absent from earlier scoring tables. The companies and parts of their market histories were already known.',
 Repaired:'Five pairs had prices in earlier tests. Recovering Item 1A added their first event forecasts.'};
 const models={base:'Prices only',always:'Always use evidence',selective:'Use evidence on agreement',inverse:'Use only on a split',yes_only:'Use only on unanimous Yes'};
 const g=view.ccGroup,q=d.summary.filter(x=>x.group===g),show=q.slice(0,3);
 const by=s=>d.summary.find(x=>x.group===s&&x.model==='selective');
 const best=show.reduce((a,b)=>a.mae<b.mae?a:b),s=by(g),ref=d.comparisons.find(x=>x.group===g&&x.reference==='always');
 const sub=d.subgroups.filter(r=>r.group===g),candidates=d.votes.filter(x=>x.sample===g||(['Feb','Offcycle'].includes(g)&&x.sample==='External'&&((g==='Feb')===x.filed.startsWith('2026-02'))));
 const c=candidates.find(z=>z.case===view.ccCase)||candidates[0],f=d.predictions.find(t=>t.case===c.case);
 const tab=rows=>table(['Method','MAE ↓','MAE reduction¹','Better','Worse','Tied'],rows.map(x=>[models[x.model],n(x.mae),x.model==='base'?'Reference':pct(x.gain),n(x.wins,0),n(x.losses,0),n(x.ties,0)]),rows.indexOf(best));
 const labels={lead:'First reading',alpha:'Blind reading A',beta:'Blind reading B'};
 const endings={draw10:'Drawdown ≥ 10%',loss5:'One-day loss ≥ 5%',either:'Either threshold'};
 const risks=d.adverse.filter(x=>x.group===g&&x.endpoint===view.ccRisk).slice(0,3);
 const comp=(x)=>d.within_period.find(z=>z.group===g&&z.endpoint===x.endpoint&&z.model===x.model);
 const scoreText=x=>x.gain===null?'—':pct(x.gain);
 const src=d.docs[c.case];
 const rows=d.quotes.filter(x=>x.case===c.case);
 const references={rolling:'Rolling prices',published_price:'Price regression',vix_model:'Prices and VIX',text:'Prices, VIX and filing text'};
 const extra=g==='External'?detail('Does the starting forecast matter? Eight exploratory comparisons',`<div id="ccBenchmarks">
 <p>For the same 55 companies, compare each forecast with its own event adjustment. The agreement rule improved on adjusting every case in <b>${d.benchmarks.filter(x=>+x.gain_vs_always_pct>0).length} of 8</b> comparisons. It beat the starting forecast in <b>${d.benchmarks.filter(x=>+x.gain_vs_reference_pct>0).length} of 8</b>.</p>
 <p>Would simply halving every adjustment work as well? The agreement rule beat a fixed 50% adjustment in <b>${d.benchmarks.filter(x=>+x.gain_vs_half_pct>0).length} of 8</b> comparisons. The half adjustment averages the two forecasts without using the votes.</p>
 ${['down','total'].map(k=>'<h3>'+tasks[k]+'</h3>'+table(['Starting forecast','Original MAE','Full adjustment','Half adjustment','On agreement','Gain vs original'],d.benchmarks.filter(x=>x.target===k).map(x=>[references[x.reference],n(x.reference_mae_pp),n(x.always_mae_pp),n(x.half_mae_pp),n(x.consensus_mae_pp),pct(+x.gain_vs_reference_pct)]))).join('')}
 <p class="sub">The first row for downside volatility reproduces the primary test. Each row uses its archived adjustment. The price regression improved on average for both targets, with higher errors in February and lower errors in the later cohort. The eight comparisons share two market periods. None reached statistical significance.</p>
 ${links([link(lab+'validation/consensus_benchmarks.csv','All eight comparisons and issuer checks')])}</div>`):'';
 return intro('03 &nbsp; / &nbsp; Evidence-Guided Volatility Forecasting','When should a filing change the forecast?','At the close of day 21, the model forecasts downside volatility over days 22–63. Three matching decisions activate the original event adjustment. A split keeps the price estimate.')+
 `<div class="controls">${pick('ccGroup','Test sample',groups,g)}<p class="sub" style="flex:3 1 320px;margin:0">${notes[g]}</p></div>
 <div id="ccHeadline" class="grid">${show.map(x=>box(models[x.model],n(x.mae),x===best?'Lowest mean error of the three methods':x.model==='base'?'Mean of 21- and 63-day risk':x.model==='always'?'Adjust every forecast':s.active+' of '+s.n+' forecasts adjusted',x===best?'dark':'')).join('')}</div>
 <section id="ccResults"><div class="eyebrow">Consensus-Based Forecasting &nbsp; / &nbsp; ${s.n} pairs</div>
 <h2>${s.active} unanimous decisions and ${s.n-s.active} splits</h2>
 ${tab(show)}
 <small>¹ Positive percentages indicate lower MAE relative to prices. Errors are in annualized percentage points. Better, worse and tied compare each case with prices.</small>
 <p>Compared with adjusting every case, the agreement rule ${ref.gain>=0?'reduced':'increased'} MAE by <strong>${n(Math.abs(ref.gain),2)}%</strong>. Compared with prices alone, it ${s.gain>=0?'reduced':'increased'} MAE by <strong>${n(Math.abs(s.gain),2)}%</strong>.</p>
 <div class="call">${s.groups} connected outcome period${s.groups===1?'':'s'}. The two-sided sign test by period gives p = ${n(s.block_p)} against prices. ${g==='External'?'Both primary comparisons have a Holm-adjusted p-value of 1.00.':'This subgroup is descriptive.'} The readings come from the same model family.</div>
 ${detail('Alternative rules and split decisions',tab(q.slice(3))+table(['Decisions','Pairs','Prices','Always adjust','Change vs prices'],sub.filter(x=>['Agree','Split'].includes(x.subset)&&x.model==='always').map(x=>[x.subset,x.n,n(x.mae_ref),n(x.mae),scoreText(x)]))+'<p>Agreement means matching filing labels, including unanimous No or Review. It does not guarantee that all readers selected the same passage or cause.</p>')}
 ${extra}
 </section>
 <section><div class="eyebrow">Comparison across dates</div><h2>Does the finding carry over?</h2>
 ${table(['Sample','Pairs','Prices','Always adjust','Agreement','Gain vs prices'],['External','Historical','NewDates','Repaired'].map(h=>{let r=by(h);return [groups[h],r.n,n(r.mae_ref),n(d.summary.find(x=>x.group===h&&x.model==='always').mae),n(r.mae),pct(r.gain)]}),['External','Historical','NewDates','Repaired'].indexOf(g))}
 <p class="sub">The four rows cover 79 scored pairs. They share dates and issuers. The original seven FY2026 Dow cases and ten historical Dow cases appear in the <a href="#robustness">earlier tests</a>.</p></section>
 <section id="ccDetail"><div class="eyebrow">Source review &nbsp; / &nbsp; ${esc(c.case)}</div><h2>What did each reader find?</h2>
 <div class="controls">${pick('ccCase','Filing pair',Object.fromEntries(candidates.map(x=>[x.case,x.ticker+' / '+x.filed])),c.case)}<p style="flex:2 1 300px;margin:0">${['lead','alpha','beta'].map(k=>status(c[k])).join(' &nbsp; ')} &nbsp; ${!f?'Outside training rule':c.unanimous?'Adjustment applied':'Price estimate retained'}</p></div>
 ${f?table(['Forecast close','Target starts','Target ends','Prices','Agreement rule','Observed'],[[f.asof,f.start,f.end,n(f.base*100),n(f.selective*100),n(f.actual*100)]]) : '<p>Only 12 prior outcomes had matured. The minimum was 15.</p>'}
 ${rows.map(x=>detail(labels[x.reader]+' &nbsp; '+status(x.decision),`<p>${esc(x.reason)}</p><p><b>${c.prior}</b> &nbsp; “${esc(x.earlier_anchor)}”</p><p><b>${c.filed}</b> &nbsp; “${esc(x.later_anchor)}”</p>`)).join('')}
 ${links([link(src[0],'Earlier 10-K'),link(src[1],'Later 10-K'),D.cases[c.case]&&caseLink(c.case,'Original record'),link(out+'quotes.csv','Evidence ledger')])}
 </section>
 <div class="duo"><article><div class="eyebrow">Market conditions</div><h2>VIX at the forecast date</h2>
 ${table(['VIX','N','Prices','Agreement','Gain'],sub.filter(x=>x.subset.endsWith(' 20')&&x.model==='selective').map(x=>[esc(x.subset),x.n,n(x.mae_ref),n(x.mae),scoreText(x)]))}
 <p class="sub">In the main 55, all high-VIX observations are from February and all low-VIX observations are later. Time and issuer mix could explain this contrast. Empty cells mean no cases.</p>
 ${links([link(out+'subgroups.csv','All three thresholds')])}</article>
 <article id="ccTail"><div class="eyebrow">Extreme losses</div><h2>Who ranked highest?</h2>${pick('ccRisk','Risk threshold',endings,view.ccRisk)}
 ${table(['Method','AUC','Within period','Top hits'],risks.map(x=>[models[x.model],n(x.auc),n(comp(x).blocked_auc),x.hits+' / '+x.capacity]))}
 <p class="sub">${risks[0].positives} of ${s.n} cases crossed the threshold. Higher AUC means better ranking. Within-period AUC compares only cases in the same connected period. Top hits use the highest-risk fifth of the sample.</p></article></div>
 <section><div class="eyebrow">Reserved cases</div><h2>Which outcomes are still pending?</h2>
 ${table(['Filing','Decisions','Rule','Day 21','Day 63'],d.forward.map(x=>[esc(x.case),[x.lead,x.alpha,x.beta].join(' / '),x.apply?'Adjust':'Keep prices',x.day21,x.day63]))}
 <p class="sub">Scheduled closes only. These future observations are excluded from the accuracy tables. The human review form has no submitted results in this snapshot.</p>
 ${links([link(base+'README.md','Methods and findings'),link(base+'PLAN.md','Locked design'),link(out+'predictions.csv','Case scores'),link(out+'adverse.csv','Tail checks'),link(out+'random_activation.csv','Placebos'),link(base+'private/Review 12 filings.html','Private review form')])}</section>`
}
