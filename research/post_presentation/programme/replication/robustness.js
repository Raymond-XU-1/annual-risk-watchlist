// Time-ordered sensitivity checks, displayed separately from original results.
function robustness(){
 const study=D.replication,root=lab+'replication/',data=root+'results/',challenge=root+'challenge/';
 const group={Dow:'Historical evaluation',FY26:'FY2026 evaluation',Development:'Earlier development'};
 const variants={rolling:'Rolling mean',regression:'Price regression',blend:'Price blend',multi_vix:'Multi-period model with VIX',other_issuer:'Remove same issuer',embargo:'30-day training delay',smoother_20:'Ridge penalty 20',smoother_240:'Ridge penalty 240'};
 const target={total:'Total volatility',down:'Downside volatility'};
 const labels={timing:'Day 21 vs filing',same_date:'Day 21 vs rolling mean',event:'Add event evidence',increment:'Add events to text'};
 const a=study.gates.filter(v=>v.variant===view.robustBase);
 const cases=study.cases.filter(v=>v.sample===view.robustGroup);
 const controls=study.allocations.filter(v=>v.sample===view.robustGroup);
 const controlNames={any:'Same number of cases',block:'Also match time group',decision:'Also match original decision',block_and_decision:'Match both'};
 const cohorts2={Dow:'Historical Dow',FY26:'Dow FY2026',Feb:'External February',Offcycle:'External later',External:'Both external screens',Events:'All event pairs',History:'Earlier text only',Text:'All verified pairs'};
 const pair=(g,k)=>study.aggregate.find(x=>x.sample===g&&x.test===k&&x.task===view.robustTarget);
 const setting=study.comparisons.filter(x=>x.task===view.robustTarget);
 const timing=study.aggregate.find(x=>x.sample==='Text'&&x.task==='total'&&x.test==='published_timing');
 const cutoff=study.gates.filter(x=>x.variant==='rolling');
 return intro('05 &nbsp; / &nbsp; Section 2B','When does agreement help?','At day 21, estimate downside volatility for trading days 22–63. Apply the original event correction only when all three filing decisions agree. Keep the price estimate when they differ.')+
 `<div class="grid">${cutoff.map((x,i)=>box(group[x.sample],(x.mae_gain>0?'+':'')+n(x.mae_gain,2)+'%','Rolling baseline. '+x.n+' pairs, '+x.blocks+' time groups. '+x.wins+' improved, '+(+x.n-x.wins-x.ties)+' worsened, '+x.ties+' unchanged.',i===0?'dark':'')).join('')}</div>
 <section><div class="eyebrow">Decision agreement &nbsp; / &nbsp; Downside risk</div><h2>Check the result against another baseline</h2>
 <p>All eight settings reduce average error in each later group. The earlier sample gives mixed results. The readings share project context. Agreement does not establish accuracy.</p>
 <div class="controls">${pick('robustBase','Baseline or stress test',variants,view.robustBase)}</div>
 <div id="gateComparison">${table(['Sample','Pairs','Base MAE','With agreement','Gain','Omit one issuer','Block sign-flip p'],a.map(x=>[group[x.sample],x.n,n(x.baseline_mae),n(x.model_mae),pct(x.mae_gain),n(x.firm_min,2)+'% to '+n(x.firm_max,2)+'%',n(x.block_flip,2)]))}</div>
 <p class="sub">MAE is in annualized percentage points. A positive gain means lower error. The multi-period comparison applies to the two later samples. Changes to training and penalties use the rolling baseline. The original penalty was 80.</p>
 ${detail('Compare the eight settings side by side',table(['Setting','Historical','FY2026','Development'],Object.entries(variants).map(([k,v])=>[v,...Object.keys(group).map(g=>{const r=study.gates.find(x=>x.variant===k&&x.sample===g);return r?pct(r.mae_gain):'—'})])))}
 ${detail('Check other loss measures',table(['Sample','RMSE before','RMSE after','Squared-error skill','QLIKE gain','Double-cost gain'],a.map(x=>[group[x.sample],n(x.base_rmse),n(x.model_rmse),n(x.squared_skill),pct(x.qlike_gain),pct(x.two_cost_gain)]))+'<p>Squared-error skill measures the reduction in total squared error relative to the price baseline. QLIKE compares variances. Double-cost loss weights an underestimate twice as heavily as an overestimate of the same size.</p>')}
 ${links([link(challenge+'tests.csv','All stress checks'),link(challenge+'exposure.csv','Remove a time group'),link(data+'gate_omissions.csv','Remove an issuer')])}</section>
 <section><div class="eyebrow">Rolling baseline only</div><h2>Could the market calendar explain the result?</h2><p>The decision rule changes forecasts on only part of each sample. Try every other way of changing the same number. Then preserve the mix of overlapping periods and original labels. Fewer feasible alternatives make it harder to isolate agreement.</p>
 <div class="controls">${pick('robustGroup','Inspect the sample',group,view.robustGroup)}</div>
 <div id="matchedControls">${table(['Constraint','Eligible allocations','As good or better','Mean saving (pp)','Observed saving (pp)'],controls.map(x=>[controlNames[x.control],x.choices,x.tied_or_better,n(x.average_saving_pp),n(x.observed_saving_pp)]))}</div>
 <div class="call">For the ten historical cases, 4 of 252 unrestricted allocations did at least as well. Matching time groups and original decisions reduces the comparison to four allocations, all tied. This exercise cannot isolate a causal benefit from agreement.</div>
 ${detail('Inspect decisions and savings by company',table(['Filing','Original / two checks','Apply','Baseline','With rule','Actual','Error saved (pp)'],cases.map(x=>[caseLink(x.case,x.case),esc(x.votes),x.apply==='1'?'Yes':'No',n(x.baseline*100),n(x.gate*100),n(x.actual*100),n(x.saved_pp)]))+'<p>All values use the rolling baseline. Cases are grouped by the later filing. Some tickers recur. The earlier group is for development checks only.</p>',true)}
 ${links([link(challenge+'allocations.csv','Allocation counts'),link(challenge+'cases.csv','Case details'),link(challenge+'omitted.csv','Early exclusions')])}</section>
 <section><div class="eyebrow">Broader transfer test &nbsp; / &nbsp; One reading per filing</div><h2>What transfers beyond the Dow?</h2>
 <p>This earlier comparison used the first event assessment on each of 55 external companies. The <a href="#consensus">new external test</a> adds two independent AI readings per pair.</p>
 <div class="controls">${pick('robustTarget','Forecast target',target,view.robustTarget)}</div>
 <div id="externalChecks">${table(['Comparison','N','Base MAE','New MAE','Gain','Blocks','Holm p'],setting.map(x=>[labels[x.test],x.n,n(x.baseline_mae),n(x.model_mae),pct(x.mae_gain),x.blocks,n(x.holm8,2)]))}</div>
 <small>Same outcome period in all rows. The first comparison updates the multi-period price model with VIX. The second benchmarks it against a rolling mean. The last two test the incremental value of event coding. No external test cleared the 5% threshold across eight comparisons.</small>
 ${detail('Check cohorts separately',table(['Sample','N','Update price model','Add general text','Add event evidence','Add events to text'],Object.entries(cohorts2).map(([k,v])=>[v,pair(k,'timing').n,...['timing','plain_text','event','increment'].map(s=>pair(k,s)?pct(pair(k,s).mae_gain):'—')]))+'<p>These samples overlap. An additional 108 historical filings have generic text features only. No event judgments were imputed.</p>')}
 <p class="rule">Across ${timing.n} verified pairs, the original price blend reduced total-volatility MAE from ${n(timing.baseline_mae)} to ${n(timing.model_mae)} after observing one month of market data. That ${n(timing.mae_gain,2)}% timing benefit involves prices alone.</p>
 ${links([link(data+'external_eight.csv','External comparisons'),link(data+'paired.csv','Full grid'),link(data+'placebos.csv','Within-month shuffles'),link(root+'README.md','Methods and limitations')])}</section>`
}

