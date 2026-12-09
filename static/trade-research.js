'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
'use strict';
const researchApi='/api/trade-research',$=id=>document.querySelector(id);
let researchLang='fa',researchSummary=null,datasets=[],latestResearchReport=null,selectedRunId='',selectedContextKey='',canManage=false;
let activeResearchJobId='',researchFollowing=false,researchFollowGeneration=0,researchSummaryGeneration=0,researchReportGeneration=0,researchActionBusy=false;
let researchSummaryRequest=null,researchSummaryError='',researchDisposed=false,researchPageGeneration=0;
const researchControllers=new Set(),tr=(fa,en)=>researchLang==='en'?en:fa;
const number=value=>(typeof value==='number'||typeof value==='string'&&value.trim()!=='')&&Number.isFinite(Number(value))?Number(value):null;
const metric=(value,suffix='')=>number(value)===null?'—':number(value).toFixed(2)+suffix;
const count=value=>number(value)!==null&&number(value)>=0?Math.floor(number(value)):0;
const countMetric=value=>number(value)!==null&&number(value)>=0?String(count(value)):'—';
const percent=value=>number(value)!==null&&number(value)>=0&&number(value)<=100?metric(value,'%'):'—';
const frameLabel=frame=>/^\d+$/.test(String(frame))?String(frame)+'m':String(frame||'—');
function date(value){
 const numeric=number(value),d=numeric!==null?new Date(numeric*1000):typeof value==='string'?new Date(value.replace(' ','T')+(/Z$|[+-]\d\d:\d\d$/.test(value)?'':'Z')):null;
 return d&&!Number.isNaN(d.getTime())?d.toISOString().slice(0,19).replace('T',' ')+' UTC':'—';
}
function sourceContext(value){
 const context=value&&typeof value==='object'?value:{};
 return Object.fromEntries(['symbol','timeframe','provider','source_id'].map(key=>[key,typeof context[key]==='string'?context[key]:'']));
}
const contextKey=context=>JSON.stringify(sourceContext(context));
const contextLabel=context=>{const c=sourceContext(context);return `${c.symbol||'—'} · ${frameLabel(c.timeframe)} · ${c.provider||'—'}`;};
function reason(code){
 const labels={
  not_requested:tr('در این اجرا درخواست نشده','Not requested in this run'),model_not_trained:tr('مدل آماده نیست','Model not ready'),
  no_audit_candidates:tr('در دورهٔ آزمون موقعیتی برای بررسی مدل وجود نداشت','No setups were available for the model to evaluate'),
  insufficient_mature_outcomes:tr('تعداد معاملات شبیه‌سازی‌شده با نتیجهٔ مشخص برای آموزش کافی نبود','Too few simulated trades had settled results for training'),
  insufficient_after_label_end_purge:tr('پس از حذف نتایج هم‌پوشان، نمونهٔ کافی باقی نماند','Too few results remained after excluding overlaps'),
  no_independent_eligible_audit:tr('در بخش پایانی آزمون، نتیجهٔ مستقل و قابل استفاده‌ای وجود نداشت','No eligible independent results in the final test period'),
  insufficient_independent_audit:tr('تعداد نتایج مستقل در بخش پایانی آزمون کافی نبود','Too few independent results in the final test period'),
  insufficient_admitted_audit:tr('مدل در بخش پایانی آزمون، معامله‌های کافی برای سنجش انتخاب نکرد','The model selected too few trades in the final test period'),
  model_evidence_unproven:tr('نتایج آزمون برای تأیید مدل کافی نبود','Test results did not meet model approval criteria'),
  net_expectancy_not_supported:tr('مثبت‌بودن میانگین نتیجه پس از هزینه با شواهد کافی تأیید نشد','The evidence did not establish a positive average after costs'),
  technical_baseline_improvement_unproven:tr('بهبود نسبت به روش فنی با شواهد کافی تأیید نشد','The evidence did not establish an improvement over the technical method'),
  unstable_chronological_blocks:tr('نتیجه در بخش‌های مختلف آزمون ثبات کافی نداشت','Results were not consistent enough across test periods'),
  drawdown_limit_failed:tr('افت از حد تعیین‌شده در آزمون بیشتر بود','Drawdown exceeded the test limit'),
  profit_factor_not_supported:tr('نسبت مجموع سودها به زیان‌ها به حد لازم نرسید','Total gains relative to total losses did not meet the test threshold'),
  probability_baseline_improvement_unproven:tr('برآورد احتمال سود از روش مرجع ساده بهتر نبود','Profit probability estimates did not beat the simple baseline'),
  audit_label_coverage_insufficient:tr('داده برای تعیین نتیجهٔ بخش زیادی از موقعیت‌های آزمون کافی نبود','Too many setups in the final test period lacked usable results'),
  direction_fit_limit:tr('بازپخش مدل جهت به سقف تعداد آموزش رسید','Direction-model replay reached its training limit'),
  direction_fit_timeout:tr('آموزش مدل جهت در مهلت مقرر کامل نشد','Direction-model training timed out'),
  direction_time_budget:tr('بازپخش مدل جهت در مهلت مقرر کامل نشد','Direction-model replay did not finish in time'),
  artifact_stale:tr('شواهد مدل قدیمی است','Model evidence is stale'),
  artifact_schema_mismatch:tr('مدل با تحلیل سازگار نیست','Model is incompatible with this analysis'),
  artifact_integrity_mismatch:tr('اعتبار مدل تأیید نشد','Model integrity unverified'),
  artifact_integrity_unavailable:tr('مدل ذخیره‌شده قابل بررسی نیست','Stored model cannot be verified'),
  context_mismatch:tr('بازار، بازه یا منبع مدل متفاوت است','Model market, timeframe or source differs'),
  research_native_confirmation_history_required:tr('تاریخچهٔ جداگانهٔ تایم‌فریم‌های تأیید از همین منبع کافی نیست','The same-source confirmation archive contains insufficient history'),
  research_confirmation_source_mismatch:tr('منبع آرشیو با منبع فعلی بازار مطابقت ندارد','The archive source differs from the current market data source'),
  historical_confirmation_archive_changed:tr('تاریخچهٔ تایم‌فریم‌های تأیید تغییر کرده است','The archived confirmation history has changed'),
  incompatible_aggregation:tr('آموزش قبلی به‌علت ناسازگاری بازه با تایم‌فریم‌های تأیید کامل نشد','The previous research run could not derive its confirmation timeframes'),
  evaluation_not_known_at_decision_time:tr('شواهد در زمان تصمیم موجود نبود','Evidence was unavailable at decision time'),
  unmatured_outcome:tr('نتیجه هنوز بسته نشده','Outcome not yet closed'),
  invalid_next_bar_entry:tr('ورود کندل بعد معتبر نبود','Next-bar entry invalid'),
  invalid_geometry:tr('ورود و سطوح معتبر نیست','Invalid entry and levels'),
  invalid_future_data:tr('داده نتیجه معتبر نیست','Outcome data invalid'),
  ambiguous_outcome:tr('ترتیب خروج مبهم است','Exit order ambiguous'),
  decision_history_gap:tr('تاریخچه زمان تصمیم ناقص است','Decision-time history has gaps'),
  outcome_history_gap:tr('تاریخچه نتیجه ناقص است','Outcome history has gaps'),
  entry_expired:tr('مهلت ورود تمام شد','Entry expired'),
  missing_or_invalid_cost:tr('هزینه موجود یا معتبر نیست','Cost missing or invalid')
 };
 if(Object.prototype.hasOwnProperty.call(labels,code))return labels[code];
 if(typeof code==='string'&&code.startsWith('missing_dependency:'))return tr('وابستگی مدل روی سرور آماده نیست','Model dependency unavailable on server');
 if(typeof code==='string'&&code.startsWith('insufficient_'))return tr('شواهد کافی برای تأیید نداریم','Insufficient evidence for approval');
 return tr('شواهد کافی یا معتبر برای این مرحله نداریم','Sufficient valid evidence is unavailable for this step');
}
function errorMessage(code){
 const messages={
  unauthorized:tr('دوباره وارد حساب شوید.','Sign in again.'),forbidden:tr('اجرای آموزش و ثبت مدل فقط برای مدیر سایت فعال است.','Training and model registration require site administrator access.'),
  explicit_research_cost_required:tr('هزینه فرضی آزمون را وارد کنید؛ هزینه تاریخی حدس زده نمی‌شود.','Enter an explicit assumed cost; historical costs are not inferred.'),
  invalid_research_cost:tr('هزینه باید عددی بین صفر تا ۶۰۰ bps باشد.','Cost must be a number between 0 and 600 bps.'),
  insufficient_archived_bars:tr('کندل ذخیره‌شده کافی نیست؛ آرشیو همین بازار را تکمیل کنید.','Not enough archived candles; extend this market’s archive.'),
  research_native_confirmation_history_required:tr('تاریخچهٔ جداگانهٔ تایم‌فریم‌های تأیید از همین منبع کافی نیست. آرشیو را تکمیل کنید و دوباره آموزش دهید.','Extend the same-source archive for the native confirmation candles and retry training.'),
  research_confirmation_source_mismatch:tr('آرشیو مربوط به منبع دیگری است. آرشیو همین بازار و منبع فعلی را انتخاب کنید.','Choose this market’s archive from the current data source.'),
  confirmation_archive_changed_before_training:tr('کندل‌های تأیید بعد از ثبت درخواست تغییر کردند. آموزش را دوباره اجرا کنید.','Confirmation candles changed after submission. Start the research again.'),
  historical_confirmation_archive_changed:tr('کندل‌های تأیید این آزمون تغییر کرده‌اند. مدل را روی آرشیو تازه دوباره آموزش دهید.','Confirmation candles have changed. Train the model again on the corrected archive.'),
  incompatible_aggregation:tr('آموزش قبلی به‌علت ناسازگاری بازه با تایم‌فریم‌های تأیید کامل نشد؛ سوابق آن حفظ شده است.','The previous research run could not derive its confirmation timeframes; its record has been retained.'),
  research_queue_full:tr('صف کار سرور پر است؛ وضعیت را بازیابی کنید و پس از پایان کارها دوباره تلاش کنید.','The server queue is full. Recover its status and retry after jobs finish.'),
  research_job_not_found:tr('این کار برای حساب شما پیدا نشد؛ وضعیت را بازیابی کنید.','Job not found for your account; recover the status.'),
  research_run_not_found:tr('گزارش ذخیره‌شده پیدا نشد؛ فهرست را تازه کنید.','Saved report not found; refresh the list.'),
  active_model_not_found:tr('برای این بازار و روش، مدل فعالی ثبت نشده است.','No active model is registered for this market and policy.'),
  artifact_not_approved:tr('مدل آزمون تأیید را نگذرانده و قابل ثبت برای پایش نیست.','The model did not pass approval and cannot be registered for monitoring.'),
  research_model_not_approved:tr('مدل آزمون تأیید را نگذرانده و قابل ثبت برای پایش نیست.','The model did not pass approval and cannot be registered for monitoring.'),
  artifact_stale:tr('شواهد مدل قدیمی است؛ آزمون تازه لازم است.','Model evidence is stale; run a fresh evaluation.'),
  historical_archive_changed:tr('تاریخچه این آزمون تغییر کرده است؛ مدل با آرشیو تازه دوباره بررسی شود.','This evaluation’s history changed; evaluate the model again against the current archive.'),
  artifact_context_mismatch:tr('مدل ذخیره‌شده با بازار، بازه یا منبع این گزارش مطابقت ندارد.','The stored model does not match this report’s market, timeframe or source.'),
  invalid_research_context:tr('منبع داده را از فهرست آرشیو انتخاب کنید.','Choose a data source from the archive list.'),
  context_not_canonical:tr('هویت منبع تغییر کرده است؛ فهرست آرشیو را تازه کنید.','Source identity changed; refresh the archive list.'),
  research_result_dataset_mismatch:tr('داده این آزمون با آرشیو انتخاب‌شده یکسان نیست؛ نتیجه تأیید نشد.','Evaluation data differs from the selected archive; the result was not accepted.'),
  worker_restart:tr('کار با راه‌اندازی دوبارهٔ سرور متوقف شد؛ در صورت نیاز دوباره آموزش را اجرا کنید.','Server restart interrupted the job; start training again if needed.'),
  report_integrity_unavailable:tr('گزارش ذخیره‌شده قابل تأیید نیست؛ از آن برای ثبت مدل استفاده نمی‌شود.','Saved report cannot be verified and cannot be used to register a model.'),
  timeout:tr('پاسخ سرور دیر رسید؛ وضعیت را بازیابی کنید. این پیام کار سرور را لغو نمی‌کند.','Server response timed out. Recover status; this message does not cancel server work.'),
  offline:tr('ارتباط با سرور برقرار نشد؛ دوباره وضعیت را بازیابی کنید.','Server connection unavailable; recover status again.')
 };
 if(Object.prototype.hasOwnProperty.call(messages,code))return messages[code];
 return tr('عملیات انجام نشد؛ وضعیت را بازیابی و داده، هزینه و شواهد مدل را بررسی کنید.','Operation failed. Recover status and check the data, costs and model evidence.');
}
function message(text,error=false){if(researchDisposed)return;const el=$('#researchMessage');el.textContent=text;el.className=error?'error':'muted';}
function requestError(code){return Object.assign(new Error(errorMessage(code)),{code});}
async function request(url,options={}){
 const control=new AbortController(),timer=setTimeout(()=>control.abort(),45000);researchControllers.add(control);
 try{
  const response=await fetch(url,{cache:'no-store',...options,signal:control.signal}).catch(error=>{
   throw requestError(control.signal.aborted||error?.name==='AbortError'?'timeout':'offline');
  });
  if(response.status===401){location.href='/login';throw requestError('unauthorized');}
  if(response.status===403)throw requestError('forbidden');
  const data=await response.json().catch(error=>{
   throw requestError(control.signal.aborted||error?.name==='AbortError'?'timeout':'offline');
  });
  if(!response.ok||data?.ok===false)throw requestError(data?.reason||data?.error||'request_failed');
  return data;
 }
 finally{clearTimeout(timer);researchControllers.delete(control);}
}
const post=body=>request(researchApi,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
function table(host,headers,rows){
 host.replaceChildren();if(!rows.length){const p=document.createElement('p');p.textContent=tr('هنوز گزارشی ذخیره نشده است.','No saved evaluation yet.');host.append(p);return;}
 const table=document.createElement('table'),thead=document.createElement('thead'),heading=document.createElement('tr'),body=document.createElement('tbody');
 for(const label of headers){const th=document.createElement('th');th.textContent=label;heading.append(th);}thead.append(heading);
 for(const cells of rows){const row=document.createElement('tr');for(const value of cells){const cell=document.createElement('td');if(value?.nodeType)cell.append(value);else cell.textContent=value??'—';row.append(cell);}body.append(row);}table.append(thead,body);host.append(table);
}
function cards(host,rows){host.replaceChildren();for(const [label,value] of rows){const node=document.createElement('article'),small=document.createElement('small'),b=document.createElement('b');small.textContent=label;b.textContent=value;node.append(small,b);host.append(node);}}
function button(text,handler){const node=document.createElement('button');node.type='button';node.textContent=text;node.onclick=handler;return node;}
function dataset(){const value=$('#researchDataset').value;return /^\d+$/.test(value)?datasets[Number(value)]:null;}
function updateControls(){
 const minimum=count(researchSummary?.limits?.minimum_bars)||260,hasData=count(dataset()?.bars)>=minimum,busy=researchActionBusy||Boolean(activeResearchJobId);
 const readyForAction=canManage&&!researchSummaryRequest&&!researchSummaryError&&!researchDisposed&&!busy;
 $('#researchInputs').disabled=researchActionBusy||Boolean(activeResearchJobId);
 $('#researchDirection').disabled=researchActionBusy||Boolean(activeResearchJobId);
 $('#trainResearch').disabled=!readyForAction||!hasData;
 $('#promoteResearch').disabled=!readyForAction||!selectedRunId||latestResearchReport?.example===true||latestResearchReport?.artifact?.approved!==true;
 $('#withdrawResearch').disabled=!readyForAction||latestResearchReport?.example===true||!latestResearchReport?.context;
 $('#restoreResearch').disabled=Boolean(researchSummaryRequest);
 $('#cancelResearch').hidden=!activeResearchJobId;$('#cancelResearch').disabled=!canManage||researchActionBusy;
}
function renderArchiveUnavailable(){
 if(researchSummary)return;
 const select=$('#researchDataset'),option=document.createElement('option');
 option.value='';option.disabled=true;
 option.textContent=tr('آرشیو بازار دریافت نشد','Market archives unavailable');
 select.replaceChildren(option);select.value='';
 $('#datasetNote').textContent=tr('برای دریافت دوبارهٔ فهرست، «بازیابی وضعیت و گزارش‌ها» را بزنید.','Use Recover status & reports to load the archive list again.');
}
function renderDatasets(){
 const select=$('#researchDataset');select.replaceChildren();
 const q=new URLSearchParams(location.search||''),requested=q.get('symbol')||q.get('market'),requestedFrame=q.get('timeframe');
 let chosen=datasets.findIndex(item=>selectedContextKey&&contextKey(item.context)===selectedContextKey);
 if(chosen<0&&requested)chosen=datasets.findIndex(item=>item.context?.symbol===requested&&(!requestedFrame||item.context?.timeframe===requestedFrame));
 if(chosen<0)chosen=datasets.findIndex(item=>/ETH/i.test(item.context?.symbol||'')&&String(item.context?.timeframe)==='30');
 if(chosen<0&&datasets.length)chosen=0;
 datasets.forEach((item,index)=>{const option=document.createElement('option');option.value=String(index);option.textContent=contextLabel(item.context)+tr(` · ${count(item.bars)} کندل`,` · ${count(item.bars)} bars`);select.append(option);});
 for(const frame of ['30','60'])if(!datasets.some(item=>/ETH/i.test(item.context?.symbol||'')&&item.context?.timeframe===frame)){
  const option=document.createElement('option');option.value='';option.disabled=true;option.textContent=`ETH · ${frame}m · `+tr('هنوز آرشیو موجود نیست','No archive yet');select.append(option);
 }
 select.value=chosen>=0?String(chosen):'';renderDataset();
}
function renderDataset(){
 const item=dataset(),minimum=count(researchSummary?.limits?.minimum_bars)||260;
 selectedContextKey=item?contextKey(item.context):'';
 $('#datasetNote').textContent=!item?tr('آرشیو بستهٔ قابل آموزش نداریم؛ ابتدا تاریخچه همین بازار را ذخیره کنید.','No closed training archive yet; save this market’s history first.')
  :count(item.bars)<minimum?tr(`حداقل ${minimum} کندل ذخیره‌شده لازم است؛ اکنون ${count(item.bars)} موجود است.`,`At least ${minimum} archived bars are required; ${count(item.bars)} are available.`)
  :tr('این آموزش فقط از آرشیو انتخاب‌شده استفاده می‌کند.','Training uses only the selected archive.')+' '+($('#researchDirection').checked
   ?tr('مقایسه با مدل جهت هم اجرا می‌شود؛ محاسبه محلی بیشتر است.','Direction-model comparison is included; extra local computation is required.')
   :tr('مدل جهت در این اجرا درخواست نمی‌شود.','Direction-model replay is not requested in this run.'));
 if(!canManage)$('#datasetNote').textContent+=' '+tr('اجرای آموزش و ثبت مدل برای مدیر سایت است.','Training and model registration require the site administrator.');
 cards($('#datasetCoverage'),item?[[tr('کندل بستهٔ ذخیره‌شده','Archived closed bars'),String(count(item.bars))],[tr('دورهٔ آرشیو UTC','Archive period UTC'),date(item.start)+' → '+date(item.end_exclusive)],[tr('شکاف در تاریخچه','History gaps'),String(count(item.gap_count))]]:[]);
 $('#datasetIdentity').textContent=item?tr('منبع: ','Source: ')+sourceContext(item.context).source_id+' · '+tr('نسخه داده: ','Dataset version: ')+String(item.fingerprint||(item.revision??'—')):'';
 updateControls();
}
function renderRuns(){
 const stored=Array.isArray(researchSummary?.runs)?researchSummary.runs:[],examples=Array.isArray(researchSummary?.examples)?researchSummary.examples:[];
 const runs=[...stored,...examples.map(item=>({...item,example:true}))];
 table($('#researchRuns'),[tr('نوع گزارش','Report type'),tr('بازار / منبع','Market / source'),tr('هزینه فرضی','Assumed cost'),tr('زمان اجرا','Run time'),tr('نتیجهٔ آزمون مدل','Model evaluation result'),''],runs.map(run=>[
  run.example===true?tr('نمونهٔ پژوهشی','Research example'):tr('آزمون ذخیره‌شده','Saved evaluation'),contextLabel(run.context),metric(run.round_trip_cost_bps??run.cost_bps,' bps'),date(run.created_at),run.approved===true?tr('معیارهای آزمون تاریخی را گذراند','Passed historical test criteria'):reason(run.reason),
  button(tr('نمایش گزارش','Open report'),()=>openReport(run.id||run.run_id,run.example===true).catch(error=>message(error.message,true)))]));
}
function completedSummary(variant){
 return variant?.status==='completed'&&variant.summary&&typeof variant.summary==='object'?variant.summary:null;
}
function benchmarkRows(benchmark){
 const labels={technical_only:tr('روش فنی','Technical method'),current_direction_ml:tr('روش فنی + مدل جهت','Technical + direction model'),trade_outcome_ml:tr('روش فنی + مدل نتیجهٔ معامله','Technical + trade outcome model')};
 return Object.entries(labels).map(([key,label])=>{
  const variant=benchmark?.variants?.[key],summary=completedSummary(variant);
  if(!summary)return [label,tr('اجرا نشد','Not run'),'—','—','—','—','—','—',reason(variant?.reason||'not_requested')];
  const closed=count(summary.independent_costed_trades)>0;
  return [label,tr('اجرا شد','Completed'),countMetric(summary.admitted_candidates),countMetric(summary.independent_costed_trades),
   closed?percent(summary.win_rate):'—',closed?metric(summary.expectancy_net_r,'R'):'—',closed?metric(summary.total_net_r,'R'):'—',closed?metric(summary.max_drawdown_r,'R'):'—',
   closed?tr('پس از کسر هزینهٔ فرضی','After assumed costs'):tr('نتیجهٔ بسته و قابل محاسبه موجود نیست','No closed results could be measured')];
 });
}
function benchmarkVerdict(benchmark,report){
 const baseline=completedSummary(benchmark.variants?.technical_only),outcome=benchmark.variants?.trade_outcome_ml,model=completedSummary(outcome);
 if(!model){
  const detail=reason(outcome?.reason||report.artifact?.reason||report.reason);
  return tr('مقایسهٔ مدل نتیجهٔ معامله آماده نیست. '+detail+'.','The trade outcome model could not be compared. '+detail+'.');
 }
 const modelTrades=count(model.independent_costed_trades),baselineTrades=count(baseline?.independent_costed_trades);
 if(number(model.independent_costed_trades)===0){
  return tr('مدل نتیجهٔ معامله در این آزمون هیچ معاملهٔ بسته و قابل محاسبه‌ای نداشت. برای همین میانگین نتیجهٔ دو روش قابل مقایسه نیست.','The trade outcome model had no closed trades with measurable results in this test, so the two averages cannot be compared.');
 }
 if(number(baseline?.independent_costed_trades)===0){
  return tr('روش فنی در این آزمون هیچ معاملهٔ بسته و قابل محاسبه‌ای نداشت. برای همین میانگین نتیجهٔ دو روش قابل مقایسه نیست.','The technical method had no closed trades with measurable results in this test, so the two averages cannot be compared.');
 }
 const modelMean=metric(model.expectancy_net_r,' R'),baselineMean=metric(baseline.expectancy_net_r,' R');
 const start=number(benchmark.evaluation_period?.start_decision_time),end=number(benchmark.evaluation_period?.end_decision_time);
 if(!modelTrades||!baselineTrades||benchmark.same_candidate_pool!==true||!start||!end||start>end||number(report.costs?.round_trip_cost_bps)===null||modelMean==='—'||baselineMean==='—'){
  return tr('دوره، هزینه یا دادهٔ لازم برای مقایسهٔ قابل استناد هر دو روش در این گزارش کامل نیست.','This report lacks a verified testing period, costs or results for a like-for-like comparison.');
 }
 return tr(
  `میانگین نتیجهٔ شبیه‌سازی‌شدهٔ هر معامله پس از هزینهٔ فرضی برای مدل نتیجه ${modelMean} در ${modelTrades} معامله و برای روش فنی ${baselineMean} در ${baselineTrades} معامله بود.`,
  `The simulated average per trade after assumed costs was ${modelMean} across ${modelTrades} trades for the trade outcome model and ${baselineMean} across ${baselineTrades} trades for the technical method.`);
}
function renderReport(report){
 if(!report||typeof report!=='object')return;
 latestResearchReport=report;selectedRunId=report.example===true?'':String(report.run_id||'');$('#researchReport').hidden=false;
 if(report.available===false&&report.reason==='report_integrity_unavailable'){$('#researchReport').hidden=true;message(errorMessage(report.reason),true);updateControls();return false;}
 $('#researchReportTitle').textContent=report.example===true?tr('نمونهٔ گزارش پژوهش','Research report example'):tr('نتیجهٔ آزمون روی گذشته','Historical test results');
 const c=report.context||{},coverage=report.coverage||{},cost=report.costs?.round_trip_cost_bps;
 $('#researchReportScope').textContent=contextLabel(c)+' · '+date(coverage.start)+' → '+date(coverage.end_exclusive)+' · '+tr('هزینه فرضی: ','Assumed cost: ')+metric(cost,' bps');
 const evidence=report.artifact?.evidence||{},audit=evidence.audit||{},admitted=audit.admitted||{};
 cards($('#researchMetrics'),[[tr('کندل‌های بررسی‌شده','Candles evaluated'),countMetric(coverage.bars)],[tr('موقعیت‌های فنی بررسی‌شده','Technical setups reviewed'),countMetric(report.candidate_count)],
  [tr('نتایج قابل استفاده در این پژوهش','Usable results in this study'),countMetric(report.eligible_labels)],[tr('نتایج مستقل در بخش پایانی آزمون','Independent results in the final test period'),countMetric(audit.independent_samples)],
  [tr('معامله‌های انتخاب مدل در بخش پایانی','Trades selected by the model in the final test period'),countMetric(admitted.samples)],
  [tr('میانگین نتیجهٔ خالص انتخاب‌های مدل','Average net result for model-selected trades'),count(admitted.samples)>0?metric(admitted.expectancy_r,'R'):'—'],
  [tr('بیشترین افت نتیجهٔ انتخاب‌های مدل','Largest drawdown for model-selected trades'),count(admitted.samples)>0?metric(admitted.max_drawdown_r,'R'):'—']]);
 const approved=report.artifact?.approved===true,failures=report.artifact?.evidence?.approval?.failures;
 const approvalReasons=Array.isArray(failures)&&failures.length?[...new Set(failures.map(reason))]:[reason(report.artifact?.reason||report.reason)];
 $('#researchApproval').textContent=report.example===true?tr('این نمونه برای آشنایی با گزارش است و قابلیت ثبت برای پایش ندارد.','This example illustrates the report and cannot be registered for monitoring.')
  :approved?tr('مدل معیارهای آزمون تاریخی را گذراند. مدیر می‌تواند آن را برای پایش ثبت کند. هر ورود تازه جداگانه بررسی می‌شود.','The model passed historical test criteria. An administrator can register it for monitoring. Each new entry is evaluated separately.')
  :tr('مدل هنوز قابل ثبت برای پایش نیست. ','The model cannot yet be registered for monitoring. ')+approvalReasons.join('. ')+'.';
 const exclusions=Object.entries(report.excluded_labels||{}).filter(([,n])=>count(n)>0);
 $('#researchExclusions').textContent=tr('وقفه‌های آرشیو ','Archive gaps ')+countMetric(coverage.gap_count)+' · '+tr('نتایج کنارگذاشته‌شده ','Excluded results ')+(exclusions.length?exclusions.map(([code,n])=>reason(code)+' ('+count(n)+')').join(' · '):tr('ثبت نشده','None recorded'));
 const benchmark=report.benchmark||{},period=benchmark.evaluation_period||{};
 const verdict=benchmarkVerdict(benchmark,report),verdictNode=$('#researchVerdict');
 if(verdictNode)verdictNode.textContent=verdict;
 const benchmarkPeriod=number(period.start_decision_time)>0&&number(period.end_decision_time)>0?date(period.start_decision_time)+' → '+date(period.end_decision_time)+' · ':'';
 $('#benchmarkScope').textContent=(verdictNode?'':verdict+' ')+benchmarkPeriod+tr('موقعیت‌های دوره ','Setups in this period ')+countMetric(benchmark.candidate_pool_count)+'. '+
  tr('درصد معاملات سودده بر اساس معامله‌های بستهٔ همان روش و دوره محاسبه می‌شود. نتایج از شبیه‌سازی روی کندل‌ها به دست آمده‌اند.','Win rate is the share of closed trades that were profitable for each method in this period. These results come from candle-based simulation.');
 table($('#researchComparison'),[tr('روش','Method'),tr('وضعیت آزمون','Test status'),tr('موقعیت انتخاب‌شده','Setups selected'),tr('معاملهٔ بسته','Closed trades'),tr('نرخ برد','Win rate'),tr('میانگین خالص (R)','Average net result (R)'),tr('نتیجهٔ خالص کل (R)','Total net result (R)'),tr('بیشترین افت (R)','Max drawdown (R)'),tr('توضیح','Details')],benchmarkRows(benchmark));
 window.ArashOutcomeResearch?.renderReport(report,researchLang);
 updateControls();
 return true;
}
async function openReport(id,example=false){
 if(!id)return;const generation=++researchReportGeneration,data=await request(researchApi+'?'+(example?'example_id=':'run_id=')+encodeURIComponent(id));
 if(generation!==researchReportGeneration)return;
 if(!data.report){const error=new Error(errorMessage('research_run_not_found'));error.code='research_run_not_found';throw error;}
 if(renderReport({...data.report,example:example||data.report.example===true}))$('#researchReport').scrollIntoView({behavior:'smooth',block:'start'});
}
function jobId(job){return typeof job?.id==='string'?job.id:typeof job?.job_id==='string'?job.job_id:'';}
function working(job){return ['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(job?.status);}
function renderJob(job){
 const progress=number(job.progress);$('#researchProgress').value=progress===null?0:Math.max(0,Math.min(100,progress));$('#researchProgress').hidden=false;
 const state=job.cancel_requested?tr('لغو درخواست شده','Cancellation requested'):job.status==='QUEUED'?tr('در صف','Queued'):tr('در حال آموزش و آزمون','Training & evaluating');
 message(contextLabel(job.context)+' · '+state+' · '+percent(progress===null?null:Math.max(0,Math.min(100,progress))));updateControls();
}
async function followJob(initial){
 if(researchFollowing)return;
 const generation=++researchFollowGeneration;researchFollowing=true;activeResearchJobId=jobId(initial);let job=initial;
 try{
  if(!activeResearchJobId)throw new Error(errorMessage('research_job_not_found'));
  for(let poll=0;working(job)&&poll<240;poll++){
   if(generation!==researchFollowGeneration)return;renderJob(job);
   await new Promise(resolve=>setTimeout(resolve,1500));if(generation!==researchFollowGeneration)return;
   const data=await request(researchApi+'?job_id='+encodeURIComponent(activeResearchJobId));job=data.job;
   if(!job)throw new Error(errorMessage('research_job_not_found'));
  }
  if(generation!==researchFollowGeneration)return;
  if(working(job)){message(tr('پایش صفحه به پایان رسید؛ وضعیت را بازیابی کنید. کار سرور خودکار لغو نشده است.','Page polling ended. Recover status; server work was not automatically cancelled.'));return;}
  activeResearchJobId='';$('#researchProgress').hidden=true;
  if(job.status==='COMPLETED'||job.status==='SUCCEEDED'){
   await loadSummary(false);if(job.run_id)await openReport(job.run_id);message(tr('آزمون تمام شد و گزارش ذخیره شد.','Evaluation finished and the report was saved.'));
  }else if(job.status==='CANCELLED'){
   await loadSummary(false);message(tr('آموزش لغو شد؛ گزارش کامل تازه‌ای ثبت نشد.','Training cancelled; no new completed report was saved.'));
  }else{await loadSummary(false);message(errorMessage(job.reason||'research_job_failed'),true);}
 }catch(error){if(generation===researchFollowGeneration)message(error.message,true);}
 finally{if(generation===researchFollowGeneration){researchFollowing=false;updateControls();}}
}
async function updateSummary(generation){
 try{
  const data=await request(researchApi);
  if(generation!==researchSummaryGeneration||researchDisposed)return;
  if(!Array.isArray(data?.datasets))throw requestError('request_failed');
  researchSummaryError='';researchSummary=data;datasets=data.datasets;canManage=data.can_manage===true;
  renderDatasets();renderRuns();return data;
 }catch(error){
  if(generation!==researchSummaryGeneration||researchDisposed)return;
  researchSummaryError=error.code||'request_failed';renderArchiveUnavailable();throw error;
 }finally{
  if(generation===researchSummaryGeneration){researchSummaryRequest=null;updateControls();}
 }
}
async function loadSummary(recover=true){
 if(researchDisposed)return;
 if(!researchSummaryRequest){
  researchSummaryRequest=updateSummary(++researchSummaryGeneration);updateControls();
 }
 const data=await researchSummaryRequest;
 if(!data||!recover||researchDisposed||researchFollowing)return data;
 const job=data.active_job||(Array.isArray(data.queued_jobs)?data.queued_jobs.find(working):null);
 if(job)await followJob(job);else{activeResearchJobId='';message('');updateControls();}
 return data;
}
function recoverSummary(){
 if(researchSummaryRequest||researchDisposed)return;
 message(tr('در حال بازیابی آرشیو و گزارش‌ها…','Loading archive and reports…'));
 return loadSummary(true).catch(error=>message(error.message,true));
}
async function trainResearch(){
 if(!canManage||researchActionBusy||activeResearchJobId||researchSummaryRequest||researchSummaryError||researchDisposed)return;
 const item=dataset(),cost=number($('#researchCost').value);
 if(!item||cost===null||cost<0||cost>600){message(errorMessage(cost===null||cost<0||cost>600?'invalid_research_cost':'insufficient_archived_bars'),true);return;}
 const page=researchPageGeneration;
 researchActionBusy=true;updateControls();message(tr('درخواست آموزش ثبت می‌شود…','Submitting training request…'));
 try{const data=await post({action:'train',context:sourceContext(item.context),round_trip_cost_bps:cost,direction_ml:$('#researchDirection').checked===true});
  if(page!==researchPageGeneration)return;researchActionBusy=false;await followJob(data.job);}
 catch(error){if(page===researchPageGeneration)message(error.message,true);}
 finally{if(page===researchPageGeneration){researchActionBusy=false;updateControls();}}
}
async function cancelResearch(){
 if(!canManage||researchActionBusy||!activeResearchJobId||researchDisposed)return;
 const page=researchPageGeneration;researchActionBusy=true;updateControls();
 try{const data=await request(researchApi+'?job_id='+encodeURIComponent(activeResearchJobId),{method:'DELETE'});
  if(page!==researchPageGeneration)return;researchActionBusy=false;
  if(!researchFollowing&&jobId(data.job||data))await followJob(data.job||data);else message(tr('درخواست لغو ثبت شد؛ منتظر وضعیت نهایی سرور باشید.','Cancellation requested; waiting for the server’s final status.'));}
 catch(error){if(page===researchPageGeneration)message(error.message,true);}
 finally{if(page===researchPageGeneration){researchActionBusy=false;updateControls();}}
}
async function modelAction(action){
 if(!canManage||researchActionBusy||activeResearchJobId||researchSummaryRequest||researchSummaryError||researchDisposed||latestResearchReport?.example===true||!latestResearchReport?.context)return;
 if(action==='promote'&&(!selectedRunId||latestResearchReport.artifact?.approved!==true))return;
 const page=researchPageGeneration;researchActionBusy=true;updateControls();
 try{await post(action==='promote'?{action,run_id:selectedRunId}:{action:'withdraw',context:latestResearchReport.context});
  if(page!==researchPageGeneration)return;await loadSummary(false);if(page!==researchPageGeneration)return;
  message(action==='promote'?tr('مدل برای پایش ثبت شد. شواهد مدل می‌تواند در ارزیابی طرح‌های تازه با بازار، بازه و منبع یکسان به کار برود.','The model was registered for monitoring. Its evidence can help assess new setups for the same market, timeframe and data source.')
   :tr('مدل این بازار از پایش فعال کنار گذاشته شد.','This market’s model was withdrawn from active monitoring.'));
 }catch(error){if(page===researchPageGeneration)message(error.message,true);}
 finally{if(page===researchPageGeneration){researchActionBusy=false;updateControls();}}
}
function translateResearch(){
 document.documentElement.lang=researchLang;document.documentElement.dir=researchLang==='fa'?'rtl':'ltr';document.title=tr('پژوهش مدل معامله | Arash AI','Trade model research | Arash AI');
 document.querySelectorAll('[data-fa][data-en]').forEach(node=>node.textContent=node.dataset[researchLang]);$('#researchLanguage').textContent=researchLang==='fa'?'English':'فارسی';
 if(researchSummary){renderDatasets();renderRuns();}if(latestResearchReport)renderReport(latestResearchReport);
 if(researchSummaryError){renderArchiveUnavailable();message(errorMessage(researchSummaryError),true);}
 $('#researchComparison').setAttribute('aria-label',tr('مقایسه مدل‌ها؛ قابل پیمایش افقی','Model comparison; horizontally scrollable'));
 $('#researchRuns').setAttribute('aria-label',tr('آزمون‌های ذخیره‌شده؛ قابل پیمایش افقی','Saved evaluations; horizontally scrollable'));
 window.ArashProspectiveEvaluation?.setLanguage(researchLang);
}
async function initializeResearch(){
 researchLang=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';translateResearch();
 window.ArashProspectiveEvaluation?.initialize(researchLang);
 $('#researchDataset').onchange=renderDataset;$('#researchDirection').onchange=renderDataset;$('#researchForm').onsubmit=event=>{event.preventDefault();trainResearch();};
 $('#restoreResearch').onclick=recoverSummary;$('#cancelResearch').onclick=cancelResearch;
 $('#promoteResearch').onclick=()=>modelAction('promote');$('#withdrawResearch').onclick=()=>modelAction('withdraw');
 $('#researchLanguage').onclick=()=>{researchLang=researchLang==='fa'?'en':'fa';(globalThis.ArashStorage?.local || localStorage).setItem('arash-language',researchLang);translateResearch();};
 window.addEventListener('pagehide',()=>{
  researchDisposed=true;researchPageGeneration++;researchFollowGeneration++;researchSummaryGeneration++;researchReportGeneration++;
  researchSummaryRequest=null;researchFollowing=false;researchActionBusy=false;
  for(const control of researchControllers)control.abort();
 });
 window.addEventListener('pageshow',event=>{if(event.persisted){researchDisposed=false;recoverSummary();}});
 await recoverSummary();
}
if(typeof module==='object'&&module.exports)module.exports={number,metric,percent,date,sourceContext,contextKey,reason,errorMessage,benchmarkRows};else initializeResearch();
