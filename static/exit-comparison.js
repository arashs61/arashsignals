/* Paired exit research: the live three-target policy is never changed here. */
(function(root){
 'use strict';
 const endpoint='/api/exit-comparison';
 const numeric=value=>(typeof value==='number'||typeof value==='string'&&value.trim()!=='')&&Number.isFinite(Number(value))?Number(value):null;
 const count=value=>numeric(value)!==null&&numeric(value)>=0?Math.floor(numeric(value)):null;
 const metric=(value,suffix='')=>numeric(value)===null?'—':numeric(value).toFixed(2)+suffix;
 const contextKey=context=>JSON.stringify([context?.symbol||'',String(context?.timeframe||'')]);
 const contextLabel=context=>`${context?.symbol||'—'} · ${context?.timeframe==='D'?'1D':context?.timeframe?context.timeframe+'m':'—'}`;
 const text=(lang,fa,en)=>lang==='en'?en:fa;
 function utc(value){
  if(value===null||value===undefined||value==='')return '—';
  const date=new Date(numeric(value)!==null?numeric(value)*1000:String(value).replace(' ','T')+(/Z$|[+-]\d\d:\d\d$/.test(String(value))?'':'Z'));
  return Number.isNaN(date.getTime())?'—':date.toISOString().slice(0,19).replace('T',' ')+' UTC';
 }
 function variantLabel(id,lang){
  if(/^(two_target|two_targets|tp2_40_60|2tp|two_tp)$/.test(String(id)))return text(lang,'دو TP · خروج ۴۰٪ / ۶۰٪','2 TP · 40% / 60% exits');
  if(/^(three_target|three_targets|tp3_40_35_25|3tp|three_tp)$/.test(String(id)))return text(lang,'سه TP فعلی · خروج ۴۰٪ / ۳۵٪ / ۲۵٪','Current 3 TP · 40% / 35% / 25% exits');
  return String(id||'—');
 }
 function phaseLabel(phase,lang){return phase==='forward'?text(lang,'Forward تازه','New forward'):phase==='backtest'?text(lang,'Backtest تاریخی','Historical backtest'):text(lang,'گروه نامشخص','Unspecified cohort');}
 function exclusionLabel(code,lang){
  const labels={
   legacy_tracking_timing_unverified:['زمان ثبت یا ورود قدیمی تأیید نشده','Legacy publication or entry timing unverified'],
   nonexact_source:['منبع قیمت تأیید نشده','Unverified price source'],
   ambiguous_exit:['ترتیب خروج در کندل مبهم است','Ambiguous intrabar exit order'],
   missing_cost:['هزینه ثبت نشده','Stored costs missing'],
   not_closed:['نتیجهٔ معاملاتی بسته‌شده برای یک یا هر دو مسیر موجود نیست','A closed trade outcome is unavailable for one or both paths'],
   invalid_fill_geometry:['هندسه ورود و خروج نامعتبر','Invalid entry/exit geometry'],
   pre_activation:['ثبت قبل از شروع Forward','Recorded before forward activation'],
   history_incomplete:['تاریخچه کندل‌ها ناقص است','Candle history incomplete'],
   no_entry:['ورودی رخ نداده است','No entry occurred'],
   source_unverified:['منبع قیمت تأیید نشده','Unverified price source'],
   source_binding_unavailable:['اتصال ثبت به منبع اولیه مشخص نیست','Original source binding unavailable'],
   conflicting_candles:['نسخه‌های متناقض از یک کندل','Conflicting versions of a candle'],
   missing_tp2_event:['زمان برخورد به TP2 ثبت نشده','TP2 event time missing'],
   unknown_exit_weights:['درصد خروج اولیه مشخص نیست','Original exit weights unknown'],
   invalid_geometry:['هندسه ورود و خروج نامعتبر','Invalid entry/exit geometry'],
   invalid_recorded_plan:['ثبت گذشته کامل یا معتبر نیست','Recorded plan incomplete or invalid'],
   invalid_number:['زمان، قیمت یا هزینهٔ ثبت‌شده ناقص یا نامعتبر است','A stored timestamp, price or cost is incomplete or invalid'],
   invalid_net_result:['نتیجه خالص ناقص یا نامعتبر','Net outcome incomplete or invalid'],
   unverified_entry_timing:['زمان ورود با ثبت اولیه سازگار نیست','Entry timing does not match initial publication'],
   unverified_target_timing:['زمان هدف‌ها کامل یا معتبر نیست','Target event timing incomplete or invalid'],
   history_gap:['کندل پیوستهٔ لازم موجود نیست','Required contiguous candle history missing']
  };
  return Object.prototype.hasOwnProperty.call(labels,code)?labels[code][lang==='en'?1:0]:String(code||'—');
 }
 function variants(cohort){
  const source=cohort?.variants;
  return Array.isArray(source)?source.map(v=>[v.id||v.policy_id||'',v.summary||v]):Object.entries(source||{}).map(([id,v])=>[id,v?.summary||v||{}]);
 }
 function pairedCount(cohort){return count(cohort?.paired_eligible_n??cohort?.paired_n??cohort?.eligible_pairs);}
 function rows(cohort,lang='fa'){
  return variants(cohort).map(([id,v])=>{
   const n=count(v.n??v.closed??v.samples),hasSamples=n!==null&&n>0;
   const wins=count(v.wins),rate=hasSamples&&wins!==null&&wins<=n?100*wins/n:hasSamples&&numeric(v.win_rate)!==null&&Number(v.win_rate)>=0&&Number(v.win_rate)<=100?Number(v.win_rate):null;
   return [variantLabel(id,lang),n===null?'—':String(n),metric(rate,'%'),hasSamples?metric(v.net_r,'R'):'—',hasSamples?metric(v.expectancy_r,'R'):'—',hasSamples?metric(v.max_drawdown_r,'R'):'—',hasSamples?metric(v.profit_factor):'—',hasSamples&&count(v.tp2_then_reversal_n)!==null?String(count(v.tp2_then_reversal_n)):'—'];
  });
 }
 function evidenceNote(cohort,lang='fa'){
  const n=pairedCount(cohort),counts=variants(cohort).map(([,v])=>count(v.n??v.closed??v.samples));
  if(n===null)return text(lang,'تعداد نمونهٔ مشترک مشخص نیست؛ نتیجه قابل مقایسه نیست.','The shared sample count is unavailable; results cannot be compared.');
  if(n===0)return text(lang,'هنوز نتیجهٔ بسته و قابل ارزیابیِ مشترک نداریم؛ Win Rate و سود قابل محاسبه نیست.','No shared, closed, qualified outcome yet; win rate and return are unavailable.');
  if(counts.length!==2||counts.some(value=>value!==n))return text(lang,'تعداد نمونه‌های دو مسیر یکسان نیست؛ از این گروه برنده انتخاب نمی‌شود.','The two paths do not have the same sample count; no winner can be selected from this cohort.');
  if(n<30)return text(lang,`${n} نمونهٔ مشترک از حداقل ۳۰؛ برای انتخاب روش برتر کافی نیست.`,`${n} shared samples of a minimum 30; insufficient to choose a better exit policy.`);
  return text(lang,'حداقل تعداد نمونه فراهم شده است؛ این مقایسه به‌تنهایی برتری آینده را اثبات نمی‌کند و سیاست زنده را خودکار تغییر نمی‌دهد.','The minimum sample count is available. This comparison alone does not establish future superiority or automatically change the live policy.');
 }
 function exclusions(cohort,lang='fa'){
  const raw=cohort?.exclusion_reason_counts||cohort?.exclusions||{};
  const entries=Object.entries(raw).filter(([,value])=>count(value)>0);
  return entries.length?entries.map(([code,n])=>`${exclusionLabel(code,lang)}: ${count(n)}`).join(' · '):text(lang,'حذف از آمار گزارش نشده است.','No statistical exclusions reported.');
 }
 function cohorts(report){return Array.isArray(report?.cohorts)?report.cohorts:[];}
 function createController(options){
  let generation=0,disposed=false,active=null,currentReport=null,currentKey='',busy=false,canRun=false;
  const cache=new Map(),getContext=options.getContext;
  const current=(ticket,key)=>!disposed&&ticket===generation&&key===contextKey(getContext());
  function abort(){if(active)active.abort();active=null;}
  function begin(){abort();const context={...getContext()},key=contextKey(context),ticket=++generation;active=new AbortController();busy=true;options.busy?.(true);if(key!==currentKey){currentKey=key;currentReport=cache.get(key)||null;canRun=currentReport?.can_run_backtest===true;options.authorized?.(canRun);options.render?.(currentReport,context);}return {context,key,ticket,control:active};}
  async function request(url,settings,operation){
   const timer=setTimeout(()=>{operation.timedOut=true;operation.control.abort();},20000);
   try{
    const response=await options.fetch(url,{cache:'no-store',credentials:'same-origin',...settings,signal:operation.control.signal});
    let data;try{data=await response.json();}catch(_){throw new Error('invalid_response');}
    if(!response.ok){const error=new Error(response.status===401?'authentication_required':response.status===403?'administrator_required':data?.error||'request_failed');error.status=response.status;throw error;}
    return data;
   }finally{clearTimeout(timer);}
  }
  function accept(data,operation){
   const report=data.report||data;
   const responseContext=report.context||(report.symbol&&report.timeframe?{symbol:report.symbol,timeframe:report.timeframe}:null);
   if(responseContext&&contextKey(responseContext)!==operation.key)throw new Error('context_mismatch');
   if(!Array.isArray(report.cohorts))throw new Error('invalid_response');
   currentReport=report;currentKey=operation.key;cache.set(operation.key,report);canRun=report.can_run_backtest===true;options.render?.(report,operation.context);options.authorized?.(canRun);return report;
  }
  function fail(error,operation){if(current(operation.ticket,operation.key)&&(error.name!=='AbortError'||operation.timedOut)){if([401,403].includes(error.status)){canRun=false;options.authorized?.(false);}options.status?.({kind:'error',code:operation.timedOut?'request_timeout':error.message,retained:currentReport!==null,context:operation.context});}}
  function finish(operation){if(current(operation.ticket,operation.key)){active=null;busy=false;options.busy?.(false);}}
  async function refresh(){
   const operation=begin();options.status?.({kind:'loading',context:operation.context});
   try{const data=await request(endpoint+'?'+new URLSearchParams(operation.context),{},operation);if(!current(operation.ticket,operation.key))return null;const report=accept(data,operation);options.status?.({kind:'loaded',context:operation.context,report});return report;}
   catch(error){fail(error,operation);return null;}finally{finish(operation);}
  }
  async function run(){
   if(busy||!canRun||contextKey(getContext())!==currentKey||currentReport?.can_run_backtest!==true)return null;
   const operation=begin();options.status?.({kind:'submitting',context:operation.context});
   try{const data=await request(endpoint+'/backtest',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(operation.context)},operation);if(!current(operation.ticket,operation.key))return null;
    if(Array.isArray((data.report||data)?.cohorts))accept(data,operation);
    options.status?.({kind:'queued',context:operation.context,data});return data;
   }catch(error){fail(error,operation);return null;}finally{finish(operation);}
  }
  return {refresh,run,invalidate(){generation++;abort();busy=false;currentKey=contextKey(getContext());currentReport=cache.get(currentKey)||null;canRun=currentReport?.can_run_backtest===true;options.render?.(currentReport,getContext());options.authorized?.(canRun);options.busy?.(false);},dispose(){disposed=true;generation++;abort();},report:()=>currentReport,busy:()=>busy};
 }
 function mount(){
  const doc=root.document,host=doc?.getElementById('exitComparison');if(!host||host.dataset.mounted)return null;host.dataset.mounted='true';
  const node=id=>doc.getElementById(id),lang=()=>doc.documentElement.lang==='en'?'en':'fa';
  const context=()=>({symbol:node('exitComparisonSymbol').value.trim().toUpperCase(),timeframe:node('exitComparisonFrame').value});
  let report=null,shownContext=null,status=null,isBusy=false,canManage=false,pollTimer=null,pollCount=0,pollKey='';
  function el(tag,content,className){const item=doc.createElement(tag);if(content!==undefined)item.textContent=content;if(className)item.className=className;return item;}
  function draw(){
   const language=lang(),area=node('exitComparisonResults');area.replaceChildren();
   node('exitComparisonRun').disabled=isBusy||!canManage;node('exitComparisonRun').hidden=!canManage;
   node('exitComparisonRefresh').disabled=isBusy;
   if(!report){node('exitComparisonScope').textContent=shownContext?contextLabel(shownContext):'';return;}
   node('exitComparisonScope').textContent=contextLabel(shownContext)+' · '+text(language,'زمان گزارش: ','Report time: ')+utc(report.generated_at||report.updated_at)+' · '+text(language,'شروع Forward: ','Forward started: ')+utc(report.activated_at);
   if(report.report_truncated===true)node('exitComparisonScope').textContent+=' · '+text(language,`دامنهٔ محدود: آخرین ${count(report.report_limit)??'—'} ثبت از ${count(report.total_registered)??'—'}؛ آمار کل سابقه نیست.`,`Limited scope: latest ${count(report.report_limit)??'—'} of ${count(report.total_registered)??'—'} records; these are not whole-history statistics.`);
   for(const phase of ['backtest','forward']){
    const section=el('section',undefined,'exitComparisonPhase');section.append(el('h3',phaseLabel(phase,language)));
    const groups=cohorts(report).filter(cohort=>cohort.phase===phase);
    if(phase==='backtest'&&report.backtest?.state==='complete'){
     const counts=report.backtest.counts||{};
     section.append(el('p',text(language,`آخرین بررسی: ${count(counts.received)??'—'} ثبت؛ ${count(counts.eligible)??'—'} ثبت قابل بازسازی؛ ${count(counts.excluded)??'—'} حذف‌شده.`,`Latest review: ${count(counts.received)??'—'} records; ${count(counts.eligible)??'—'} reconstructable; ${count(counts.excluded)??'—'} excluded.`),'muted'));
     section.append(el('p',exclusions({exclusions:counts.exclusion_reasons||{}},language),'muted'));
    }
    if(!groups.length)section.append(el('p',phase==='backtest'?(report.backtest?.state==='complete'?text(language,'در این بررسی هیچ گروه تاریخی قابل مقایسه به دست نیامد. دلایل حذف در بالا آمده است.','This review produced no comparable historical cohort. Exclusion reasons appear above.'):text(language,'هنوز Backtest ذخیره‌شده‌ای برای این بازار نداریم.','No saved backtest for this market yet.')):text(language,'هنوز نمونهٔ Forward تازه ثبت نشده است. سوابق قبل از شروع به این بخش منتقل نمی‌شوند.','No new forward sample yet. Records from before activation are not imported into this section.'),'muted'));
    for(const cohort of groups){
     const group=el('article',undefined,'exitComparisonCohort');
     const ctx=cohort.context||cohort;
     const kind=ctx.signal_source==='server_native'?text(language,'سیگنال تأییدشده','Confirmed signal'):ctx.signal_source==='server_shadow'?text(language,'سناریوی تأییدنشده','Unconfirmed scenario'):text(language,'هشدار تریدینگ‌ویو','TradingView alert');
     group.append(el('h4',kind+' · '+text(language,'گروه ','Cohort ')+(groups.indexOf(cohort)+1)));
     const meta=[ctx.provider||ctx.source,ctx.model_version,ctx.cost_bps===null||ctx.cost_bps===undefined?null:text(language,'هزینه ','Cost ')+metric(ctx.cost_bps)+' bps'].filter(Boolean);
     if(meta.length)group.append(el('p',meta.join(' · '),'muted exitComparisonMeta'));
     group.append(el('p',text(language,`ثبت‌ها: ${count(cohort.registered_n)??'—'} · طرح‌های در حال پیگیری: ${count(cohort.open_n)??'—'}؛ فقط جفت‌های بسته و معتبر در جدول محاسبه می‌شوند.`,`Registered: ${count(cohort.registered_n)??'—'} · Plans still tracked: ${count(cohort.open_n)??'—'}; only qualified closed pairs enter the table.`),'muted exitComparisonMeta'));
     if(count(cohort.data_errors_n)>0)group.append(el('p',text(language,`${count(cohort.data_errors_n)} طرح در آخرین به‌روزرسانی خطای داده داشته‌اند؛ مسیر ناقص نتیجهٔ قطعی محسوب نمی‌شود.`,`${count(cohort.data_errors_n)} plans had a data error on their latest update; an incomplete path is not a settled outcome.`),'muted exitComparisonMeta'));
     group.append(el('p',evidenceNote(cohort,language),'exitComparisonEvidence'));
     const n=pairedCount(cohort),ci=cohort.paired_delta_ci95;
     if(n>0&&numeric(cohort.paired_mean_delta_r)!==null){
      const interval=Array.isArray(ci)&&ci.length===2&&ci.every(value=>numeric(value)!==null)?` [${metric(ci[0])}, ${metric(ci[1])}]R`:' —';
      group.append(el('p',text(language,'میانگین اختلاف 2TP منهای 3TP: ','Mean paired difference, 2 TP minus 3 TP: ')+metric(cohort.paired_mean_delta_r,'R')+' · CI95'+interval,'muted exitComparisonMeta'));
     }
     const wrap=el('div',undefined,'reportTable exitComparisonTable');wrap.tabIndex=0;wrap.setAttribute('role','region');wrap.setAttribute('aria-label',phaseLabel(phase,language)+' · '+text(language,'جدول مقایسه خروج؛ قابل پیمایش افقی','Exit comparison table; horizontally scrollable'));
     const table=el('table'),caption=el('caption',text(language,'دو روش خروج روی همان Entry، SL و مسیر قیمت','Two exit policies using the same entry, stop and price path'));
     const head=el('thead'),headRow=el('tr'),body=el('tbody');
     [text(language,'روش خروج','Exit policy'),text(language,'نمونه مشترک بسته','Shared closed samples'),'Win Rate',text(language,'مجموع Net R','Total net R'),'Expectancy',text(language,'Max Drawdown','Max drawdown'),'Profit Factor',text(language,'رسیدن به TP2 سپس برگشت','TP2 then reversal')].forEach(label=>{const cell=el('th',label);cell.scope='col';headRow.append(cell);});head.append(headRow);
     const values=rows(cohort,language);if(!values.length){const row=el('tr'),cell=el('td',text(language,'هنوز نتیجه قابل مقایسه نداریم.','No comparable result yet.'));cell.colSpan=8;row.append(cell);body.append(row);}
     values.forEach(values=>{const row=el('tr');values.forEach((value,index)=>{const cell=el(index?'td':'th',value);if(!index)cell.scope='row';else cell.dir='ltr';row.append(cell);});body.append(row);});table.append(caption,head,body);wrap.append(table);group.append(wrap);
     const details=el('details'),summary=el('summary',text(language,'نمونه‌های حذف‌شده و دامنهٔ مقایسه','Excluded samples and comparison scope'));
     details.append(summary,el('p',exclusions(cohort,language)),el('p',[cohort.cohort_id,ctx.source_id,ctx.recipe_id,ctx.policy_id].filter(Boolean).join(' · '),'exitComparisonMeta'));group.append(details);section.append(group);
     if(ctx.input_type==='recorded_events')details.append(el('p',text(language,'بازسازی خروج از رویدادهای ثبت‌شدهٔ معتبر است؛ تصمیم مدل، خبرهای تاریخی و ورود زودترِ مجدد را بازپخش نمی‌کند.','Exit reconstruction uses qualified recorded events; it does not replay model decisions, historical news or earlier re-entry.')));
     else if(ctx.input_type==='closed_ohlc')details.append(el('p',text(language,'هر دو مسیر از کندل‌های بستهٔ پس از ثبت Forward و همان ورود اولیه پیگیری می‌شوند.','Both paths follow closed candles recorded after forward activation and use the same original entry.')));
    }
    area.append(section);
   }
  }
  function drawStatus(){
   if(!status)return;const language=lang(),target=node('exitComparisonMessage');target.className=status.kind==='error'?'error':'muted';
   const messages={loading:text(language,'گزارش این بازار دریافت می‌شود…','Loading this market’s report…'),submitting:text(language,'درخواست مقایسه تاریخی ثبت می‌شود…','Submitting the historical comparison…'),queued:text(language,'درخواست Backtest ثبت شد. سیاست زنده تغییر نمی‌کند.','Backtest requested. The live policy is unchanged.'),loaded:text(language,'گزارش دریافت شد. گروه‌های تاریخی و Forward جدا هستند.','Report loaded. Historical and forward cohorts are separate.'),poll_limit:text(language,'بررسی خودکار وضعیت این صفحه پایان یافت؛ سرور ممکن است همچنان مشغول باشد. برای دریافت آخرین وضعیت، گزارش را تازه‌سازی کنید.','Automatic status polling on this page has ended; the server may still be working. Refresh the report for the latest status.')};
   if(status.kind==='error'){
    const errors={authentication_required:text(language,'نشست حساب پایان یافته؛ دوباره وارد شوید.','Your session has expired; sign in again.'),administrator_required:text(language,'اجرای آزمون فقط برای مدیر مجاز است.','Only an administrator can run this test.'),context_mismatch:text(language,'بازار پاسخ با انتخاب شما یکسان نیست؛ گزارش نمایش داده نشد.','The response does not match your selected market and was not displayed.'),invalid_response:text(language,'پاسخ گزارش کامل نیست.','The report response is incomplete.')};
    target.textContent=(Object.prototype.hasOwnProperty.call(errors,status.code)?errors[status.code]:text(language,'گزارش دریافت نشد؛ دوباره تازه‌سازی کنید.','Report unavailable; try refreshing again.'))+(status.retained?text(language,' آخرین گزارش موفق همین بازار حفظ شده و ممکن است قدیمی باشد.',' The last successful report for this market is retained and may be stale.'):'');
   }else{
    target.textContent=messages[status.kind]||'';
    const state=report?.backtest?.state;
    if(status.kind!=='poll_limit'&&(state==='queued'||state==='running'))target.textContent+=' '+text(language,state==='queued'?'Backtest در صف است؛ وضعیت خودکار بررسی می‌شود.':'Backtest در حال اجراست؛ وضعیت خودکار بررسی می‌شود.',state==='queued'?'Backtest queued; status refreshes automatically.':'Backtest running; status refreshes automatically.');
    if(state==='error'){target.className='error';target.textContent+=' '+text(language,'Backtest کامل نشده است؛ گزارش پیشین ممکن است باقی مانده باشد.','The backtest did not complete; a previous report may remain available.');}
   }
  }
  function schedule(){
   if(pollTimer!==null)root.clearTimeout(pollTimer);pollTimer=null;
   if(!['queued','running'].includes(report?.backtest?.state))return;
   const key=contextKey(context());if(pollKey!==key){pollKey=key;pollCount=0;}if(pollCount>=120){status={kind:'poll_limit'};drawStatus();return;}
   pollTimer=root.setTimeout(()=>{pollTimer=null;pollCount++;controller.refresh();},2500);
  }
  const controller=createController({getContext:context,fetch:(...args)=>root.fetch(...args),render:(value,ctx)=>{report=value;shownContext=ctx;draw();},status:value=>{status=value;drawStatus();if(['loaded','queued'].includes(value.kind))schedule();else if(value.kind==='error'&&pollTimer!==null){root.clearTimeout(pollTimer);pollTimer=null;}},busy:value=>{isBusy=value;draw();},authorized:value=>{canManage=value;draw();}});
  const valid=()=>/^[A-Z0-9_]+:[A-Z0-9._-]{3,35}$/.test(context().symbol)&&Boolean(context().timeframe);
  const refresh=()=>{if(pollTimer!==null)root.clearTimeout(pollTimer);pollTimer=null;pollCount=0;pollKey=contextKey(context());if(valid())controller.refresh();else{controller.invalidate();status={kind:'error',code:'invalid_context'};drawStatus();}};
  node('exitComparisonFilters').addEventListener('submit',event=>{event.preventDefault();refresh();});
  ['exitComparisonSymbol','exitComparisonFrame'].forEach(id=>node(id).addEventListener('change',refresh));
  node('exitComparisonRun').addEventListener('click',()=>{pollCount=0;controller.run();});
  doc.addEventListener('arash-language-change',()=>{draw();drawStatus();});
  root.addEventListener?.('pagehide',()=>{if(pollTimer!==null)root.clearTimeout(pollTimer);controller.dispose();},{once:true});
  const parameters=new URLSearchParams(root.location?.search||''),symbol=parameters.get('symbol')||parameters.get('market'),frame=parameters.get('timeframe');
  const options=root.ArashTimeframes?.signal_timeframes||['30','60','240','D'];const select=node('exitComparisonFrame');
  for(const value of options){const option=el('option',value==='D'?'1D':value+'m');option.value=value;select.append(option);}select.value=options.includes(frame)?frame:'60';
  if(symbol&&/^[A-Z0-9_]+:[A-Z0-9._-]{3,35}$/.test(symbol))node('exitComparisonSymbol').value=symbol;
  if(!root.location?.pathname||root.location.pathname==='/reports')refresh();
  return controller;
 }
 const api={numeric,count,metric,utc,contextKey,contextLabel,variantLabel,phaseLabel,exclusionLabel,rows,pairedCount,evidenceNote,exclusions,cohorts,createController,mount};
 if(typeof module==='object'&&module.exports)module.exports=api;else{root.ArashExitComparison=api;if(root.document?.readyState==='loading')root.document.addEventListener('DOMContentLoaded',mount,{once:true});else mount();}
})(typeof window==='undefined'?globalThis:window);
