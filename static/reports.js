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
let reportLang='fa',reportOffset=0,historyGeneration=0,detailGeneration=0,latestHistory=null,latestReport=null,savedRuns=[],activeJobId='',polling=false;
const $=id=>document.querySelector(id),tr=(fa,en)=>reportLang==='en'?en:fa;
const finite=n=>(typeof n==='number'||typeof n==='string'&&n.trim()!=='')&&Number.isFinite(Number(n));
const price=n=>!finite(n)?'—':Number(n).toLocaleString('en-US',{maximumFractionDigits:8});
const metric=(n,suffix='')=>!finite(n)?'—':Number(n).toFixed(2)+suffix;
const count=n=>finite(n)&&Number(n)>=0?Math.floor(Number(n)):0;
function utc(value){
 if(!value)return '—';
 const n=typeof value==='number'?value*1000:String(value).replace(' ','T')+(/Z$|[+-]\d\d:\d\d$/.test(String(value))?'':'Z');
 const d=new Date(n);return Number.isNaN(d.getTime())?'—':d.toISOString().slice(0,19).replace('T',' ')+' UTC';
}
function sourceLabel(source){return ({server_native:tr('سیگنال تأییدشده','Confirmed signal'),server_shadow:tr('طرح تأییدنشده','Unconfirmed plan'),tradingview_webhook:tr('هشدار بیرونی','External alert')})[source]||source||'—';}
function statusLabel(state){return ({PENDING_ENTRY:tr('در انتظار ورود آزمایشی','Waiting for paper entry'),OPEN:tr('باز','Open'),PARTIAL:tr('باز؛ خروج بخشی ثبت شد','Open; partial exit recorded'),TARGET_COMPLETE:tr('تمام شد؛ سه هدف','Finished; all targets'),STOPPED:tr('تمام شد؛ حد ضرر','Finished; stop'),TIME_EXIT:tr('تمام شد؛ پایان زمان','Finished; time limit'),EXPIRED:tr('بدون ورود؛ منقضی','Expired; no entry'),INVALIDATED:tr('بدون ورود؛ نامعتبر','Invalidated; no entry')})[state]||state||'—';}
function strategyLabel(settings){return settings?.research_only?tr('پژوهشی IFVG؛ وارد موتور زنده نشده','IFVG research; not in the live engine'):tr('موتور اصلی سایت','Main site engine');}
function exclusionLabel(reason){const names={
 legacy_tracking_timing_unverified:tr('زمان‌بندی پیگیری قدیمی تأیید نشده','Legacy tracking timing unverified'),
 nonexact_source:tr('منبع قیمت تأیید نشده','Unverified price source'),
 ambiguous_exit:tr('ترتیب خروج مبهم','Ambiguous exit order'),
 missing_cost:tr('هزینه ثبت نشده','Cost not recorded'),
 invalid_fill_geometry:tr('قیمت ورود نامعتبر','Invalid entry fill'),
 invalid_net_result:tr('نتیجه خالص ناقص','Incomplete net result'),
 not_closed:tr('نتیجه هنوز بسته نیست','Outcome not closed')
};return Object.prototype.hasOwnProperty.call(names,reason)?names[reason]:tr('شرایط ارزیابی کامل نیست','Evaluation requirements incomplete');}
function exclusionExplanation(reason){const descriptions={
 legacy_tracking_timing_unverified:tr('نسخهٔ قدیمی ممکن بود ورود را قبل از ثبت واقعی طرح و خروج را با کندل باز محاسبه کند. سابقه حفظ شده، اما این نتیجه مدرک سودآوری معتبر نیست.','The old tracker could place entry before actual publication and settle using a forming candle. The history is preserved, but this outcome is excluded from verified performance statistics.'),
 nonexact_source:tr('کیفیت منبع قیمت برای این نتیجه تأیید نشده است.','The price source was not verified for this outcome.'),
 ambiguous_exit:tr('حد ضرر و هدف در یک کندل لمس شدند؛ ترتیب واقعی خروج معلوم نیست.','Stop and target were touched in one candle; their actual order is unknown.'),
 missing_cost:tr('هزینه این ثبت موجود نیست؛ برای گذشته هزینه صفر یا هزینه امروز فرض نمی‌کنیم.','This record has no stored cost. Historical costs are not assumed to be zero or replaced with today’s costs.'),
 invalid_fill_geometry:tr('قیمت ورود ثبت‌شده، حد ضرر و هدف‌ها با یک ورود معتبر سازگار نیستند.','The recorded entry fill, stop and targets do not describe a valid entry.'),
 invalid_net_result:tr('داده کافی و معتبر برای محاسبه نتیجه خالص وجود ندارد.','Valid data needed to calculate a net result is missing.'),
 not_closed:tr('فقط نتیجه بسته‌شده در Win Rate و میانگین نتیجه محاسبه می‌شود.','Only closed outcomes enter win-rate and expectancy calculations.')
};return Object.prototype.hasOwnProperty.call(descriptions,reason)?descriptions[reason]:tr('این ثبت همه شرایط ارزیابی نتیجه را ندارد.','This record does not meet all outcome-evaluation requirements.');}
function qualificationReasons(row){
 const reasons=Array.isArray(row.exclusion_reasons)?row.exclusion_reasons:row.exclusion_reason?[row.exclusion_reason]:[];
 if(reasons.length)return [...new Set(reasons)];
 if(!['TARGET_COMPLETE','STOPPED','TIME_EXIT'].includes(row.tracking_status||row.status))return ['not_closed'];
 return [];
}
function qualificationText(row){
 const reasons=qualificationReasons(row);
 if(reasons.length)return reasons.map(exclusionLabel).join(' · ');
 return row.qualified_for_metrics===true||row.eligible===true?tr('در آمار نتایج','Included in outcome statistics'):tr('ارزیابی مشخص نیست','Evaluation not available');
}
function qualificationDetail(row){
 const details=document.createElement('details'),summary=document.createElement('summary'),text=document.createElement('p');
 summary.textContent=qualificationText(row);const reasons=qualificationReasons(row);
 text.textContent=reasons.length?reasons.map(exclusionExplanation).join(' '):row.qualified_for_metrics===true||row.eligible===true
  ?(row.net_r_basis==='recorded_net_pnl_without_risk_basis'?tr('سود یا زیان خالص ثبت شده در Win Rate محاسبه می‌شود؛ اندازه ریسک برای محاسبه R موجود نیست.','Recorded net P/L enters the win rate; the risk amount needed for R is unavailable.')
   :tr('نتیجه بسته با منبع معتبر، خروج روشن و هزینه ثبت‌شده در آمار محاسبه می‌شود.','This closed outcome has a verified source, clear exit and recorded costs, and enters the statistics.'))
  :tr('اطلاعات ارزیابی این ثبت دریافت نشده است.','Evaluation details for this record are unavailable.');
 details.append(summary,text);return details;
}
function exclusionBreakdown(group){
 const reasons=Object.entries(group.exclusion_reason_counts||{}).filter(([,n])=>count(n)>0).sort((a,b)=>count(b[1])-count(a[1]));
 if(reasons.length)return tr('دلایل حذف: ','Exclusions: ')+reasons.map(([reason,n])=>`${exclusionLabel(reason)} ${count(n)}`).join(' · ');
 const excluded=count(group.excluded_closed)+count(group.unpriced_closed);
 return excluded?tr(`${excluded} نتیجه خارج از آمار؛ جزئیات دلیل موجود نیست.`,`${excluded} outcomes excluded; reason details unavailable.`):tr('نتیجه بسته حذف‌شده نداریم.','No closed outcomes excluded.');
}
function cohortSummary(group){
 const closed=count(group.closed),evaluated=count(group.evaluated_closed),coverage=finite(group.qualification_coverage)?group.qualification_coverage:closed?100*evaluated/closed:null;
 return [tr(`${evaluated} از ${closed} نتیجه بسته قابل ارزیابی`,`${evaluated} of ${closed} closed outcomes evaluated`),
  tr(`پوشش ${metric(coverage,'%')}؛ ${count(group.net_r_count)} نتیجه با R؛ ${count(group.open_now)} باز / ${count(group.pending_now)} منتظر. Win Rate ${metric(group.win_rate,'%')}؛ میانگین ${metric(group.expectancy_r,'R')}؛ افت ${metric(group.max_drawdown_r,'R')}.`,`Coverage ${metric(coverage,'%')}; ${count(group.net_r_count)} outcomes with R; ${count(group.open_now)} open / ${count(group.pending_now)} waiting. Win rate ${metric(group.win_rate,'%')}; mean ${metric(group.expectancy_r,'R')}; drawdown ${metric(group.max_drawdown_r,'R')}.`)
   +' '+exclusionBreakdown(group)+' '+tr('منبع: ','Source: ')+(group.provider||'—')];
}
function cellTable(host,headers,rows,empty=tr('هنوز رکوردی در این محدوده نداریم.','No records in this range.')){
 host.replaceChildren();tableScrollControls(host);if(!rows.length){const p=document.createElement('p');p.textContent=empty;host.append(p);return;}
 const table=document.createElement('table'),thead=document.createElement('thead'),hr=document.createElement('tr'),body=document.createElement('tbody');
 headers.forEach(label=>{const el=document.createElement('th');el.textContent=label;hr.append(el);});thead.append(hr);
 rows.forEach(values=>{const row=document.createElement('tr');values.forEach(value=>{const cell=document.createElement('td');if(value&&typeof value==='object'&&value.nodeType)cell.append(value);else cell.textContent=value??'—';row.append(cell);});body.append(row);});table.append(thead,body);host.append(table);
}
function tableScrollControls(host){
 if(!host.parentElement||!host.setAttribute)return;
 host.tabIndex=0;host.setAttribute('role','region');host.setAttribute('aria-label',tr('جدول گزارش؛ قابل پیمایش افقی','Report table; horizontally scrollable'));
 let tools=host.previousElementSibling;
 if(!tools?.classList.contains('reportScrollTools')){
  tools=document.createElement('div');tools.className='reportScrollTools';
  const hint=document.createElement('span'),left=document.createElement('button'),right=document.createElement('button');
  left.type=right.type='button';left.textContent='←';right.textContent='→';left.dataset.scrollDirection='left';right.dataset.scrollDirection='right';
  left.onclick=()=>host.scrollBy({left:-Math.max(220,host.clientWidth*.7),behavior:'smooth'});
  right.onclick=()=>host.scrollBy({left:Math.max(220,host.clientWidth*.7),behavior:'smooth'});
  tools.append(hint,left,right);host.before(tools);
  const resize=()=>{const wide=host.scrollWidth>host.clientWidth+1;tools.hidden=!wide;left.disabled=right.disabled=!wide;};
  if(typeof ResizeObserver!=='undefined'){const observer=new ResizeObserver(resize);observer.observe(host);host._scrollObserver=observer;}
  host.addEventListener('scroll',resize);host._updateScrollTools=resize;
 }
 tools.querySelector('span').textContent=tr('برای دیدن تمام ستون‌ها از فلش‌ها، اسکرول افقی یا کشیدن با لمس استفاده کنید.','See every column with the arrows, horizontal scrolling or a touch swipe.');
 tools.querySelector('[data-scroll-direction=left]').setAttribute('aria-label',tr('حرکت جدول به چپ','Scroll table left'));
 tools.querySelector('[data-scroll-direction=right]').setAttribute('aria-label',tr('حرکت جدول به راست','Scroll table right'));
 if(typeof requestAnimationFrame==='function')requestAnimationFrame(()=>host._updateScrollTools());
}
function cards(host,rows){host.replaceChildren();rows.forEach(([label,value,detail])=>{const a=document.createElement('article'),small=document.createElement('small'),b=document.createElement('b');small.textContent=label;b.textContent=value;a.append(small,b);if(detail){const p=document.createElement('small');p.textContent=detail;a.append(p);}host.append(a);});}
function button(label,handler){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=handler;return b;}
async function api(url,options={}){
 const control=new AbortController(),timer=setTimeout(()=>control.abort(),15000);
 try{
  const response=await fetch(url,{cache:'no-store',...options,signal:control.signal});
  if(response.status===401){location.href='/login';const e=new Error(tr('دوباره وارد حساب شوید.','Sign in again.'));e.code='unauthorized';e.apiError=true;throw e;}
  const data=await response.json();
  if(!response.ok){
   const message=url.startsWith('/api/backtests')||data.error==='invalid_report_filter'?window.ArashGuidance.historyError(data.error,data.details,reportLang):tr('گزارش دریافت نشد؛ دسترسی حساب و اتصال سرور را بررسی کنید.','Report unavailable. Check account access and server connectivity.');
   const e=new Error(message);e.code=data.error;e.apiError=true;throw e;
  }
  return data;
 }catch(e){
  if(e.apiError)throw e;
  throw new Error(e.name==='AbortError'?tr('پاسخ سرور دیر رسید؛ دکمه بازیابی وضعیت را بزنید. آزمون سرور خودکار لغو نشده است.','Server response timed out. Recover the status; the server test was not automatically cancelled.'):tr('ارتباط با سرور قطع شد؛ دوباره گزارش را دریافت یا وضعیت آزمون را بازیابی کنید.','Connection lost. Reload the report or recover the test status.'));
 }finally{clearTimeout(timer);}
}

function showError(id,error){const el=$(id);el.className='error';el.textContent=error.message||tr('درخواست انجام نشد؛ دوباره تلاش کنید.','Request failed. Try again.');}
function historyQuery(){const q=new URLSearchParams({limit:'25',offset:String(reportOffset)});[['symbol','#historySymbol'],['timeframe','#historyFrame'],['source','#historySource'],['from','#historyFrom'],['to','#historyTo']].forEach(([key,id])=>{const value=$(id).value.trim();if(value)q.set(key,key==='symbol'?value.toUpperCase():value);});return q;}
async function loadHistoryReport(){
 const generation=++historyGeneration;$('#historyMessage').textContent=tr('در حال دریافت گزارش…','Loading report…');
 try{const data=await api('/api/history?'+historyQuery());if(generation!==historyGeneration)return;latestHistory=data;renderHistory(data);$('#historyMessage').textContent='';}catch(e){if(generation===historyGeneration)showError('#historyMessage',e);}
}
function renderHistory(data){
 const page=data.page||{},groups=data.automatic_performance||[],scope=data.scope||{};
 const ownAccount=window.ArashWorkspace?.path()==='/account-history';
 $('#historyScope').textContent=(ownAccount?tr(`${page.real_total||0} نتیجهٔ حساب با این فیلترها.`,`${page.real_total||0} account results match these filters.`):tr(`${page.automatic_total||0} ثبت با پیگیری شبیه‌سازی‌شده با این فیلترها.`,`${page.automatic_total||0} simulated tracking records match these filters.`))+tr(' آمار مستقل از صفحه‌بندی است.',' Statistics are independent of pagination.')+(scope.truncated?tr(` آمار فقط ${scope.stats_limit} رکورد اخیر هر بخش را پوشش می‌دهد؛ بازه تاریخ را محدود کنید.`,` Statistics cover only the latest ${scope.stats_limit} records per section; narrow the date range.`):'');
 cards($('#paperSummary'),groups.map(g=>[`${g.symbol} · ${g.timeframe}m · ${sourceLabel(g.signal_source)}`,...cohortSummary(g)]));
 $('#historyScope').textContent+=ownAccount?tr(' نتایج، ثبت دستی کاربر هستند و با گزارش کارگزار تطبیق نشده‌اند.',' Results are manually recorded by the user and have not been reconciled with broker statements.'):tr(' Win Rate فقط از نتایج بستهٔ قابل ارزیابی پس از هزینه است؛ نتیجه مبهم یا هزینه نامعلوم در آن نیست.',' Win rate uses only evaluable closed outcomes after costs; ambiguous exits and unknown costs are excluded.');
 cellTable($('#paperTable'),[tr('شماره / نوع','ID / type'),tr('نماد / بازه','Market / frame'),tr('جهت','Side'),tr('وضعیت','Status'),'Entry','SL','TP1 / TP2 / TP3',tr('زمان صدور','Issued'),tr('خالص R','Net R'),tr('ارزیابی نتیجه','Outcome evaluation'),tr('جزئیات','Details')],(data.automatic_history||[]).map(r=>[`${r.signal_source==='server_shadow'?'P#':'#'}${r.id} · ${sourceLabel(r.signal_source)}`,`${r.source_symbol||r.symbol} / ${r.timeframe}m`,r.side==='LONG'?'BUY':'SELL',statusLabel(r.tracking_status),price(r.entry),price(r.stop),[r.tp1,r.tp2,r.tp3].map(price).join(' / '),utc(r.signal_time),r.qualified_for_metrics===true||r.eligible===true?metric(r.net_r,'R'):'—',qualificationDetail(r),button(tr('سطوح و رویدادها','Levels & events'),()=>openDetail(r.id))]));
 const total=window.ArashWorkspace?.path()==='/account-history'?(page.real_total||0):(page.automatic_total||0);$('#previousPage').disabled=reportOffset===0;$('#nextPage').disabled=reportOffset+25>=total;$('#pageNumber').textContent=tr(`صفحه ${Math.floor(reportOffset/25)+1} از ${Math.max(1,Math.ceil(total/25))}`,`Page ${Math.floor(reportOffset/25)+1} of ${Math.max(1,Math.ceil(total/25))}`);
 cards($('#actualSummary'),(data.performance||[]).map(g=>[`${g.symbol} / ${g.timeframe}m`,metric(g.net_pnl),tr(`${g.total} نتیجه کامل؛ Win Rate ${metric(g.win_rate,'%')}؛ میانگین ${metric(g.expectancy)}؛ افت ${metric(g.max_drawdown)}. ثبت دستی؛ تطبیق کارگزار ندارد.`,`${g.total} complete results; win rate ${metric(g.win_rate,'%')}; mean ${metric(g.expectancy)}; drawdown ${metric(g.max_drawdown)}. Manual records; not broker-verified.`)]));
 cellTable($('#actualTable'),[tr('شماره','ID'),tr('نماد / بازه','Market / frame'),tr('جهت','Side'),'Entry / SL',tr('نتیجه ثبت‌شده','Recorded result'),tr('سود/زیان خالص حساب','Account net P/L'),tr('زمان ثبت','Recorded at')],(data.history||[]).map(r=>[r.id,`${r.symbol} / ${r.timeframe}m`,r.side==='LONG'?'BUY':'SELL',`${price(r.entry)} / ${price(r.stop)}`,r.outcome,r.data_complete?metric(r.pnl):tr('ناقص؛ خارج از آمار','Incomplete; excluded'),utc(r.created_at)]));
 $('#actualPage').textContent=tr('این بخش نتیجه ثبت‌شدهٔ خود شماست؛ با گزارش کارگزار تطبیق نشده و برچسب آموزش مدل نیست.','These are your manually recorded outcomes; they are not broker-verified or model-training labels.')+(data.incomplete_count?' '+tr(`${data.incomplete_count} نتیجه ناقص از آمار حساب کنار گذاشته شد.`,`${data.incomplete_count} incomplete account results excluded.`):'');
}
async function openDetail(id){
 const generation=++detailGeneration;
 try{const d=await api('/api/history/detail?id='+encodeURIComponent(id));if(generation!==detailGeneration)return;const s=d.signal,t=d.tracking||{};$('#detailTitle').textContent=`${sourceLabel(s.signal_source)} #${s.id} · ${s.symbol} / ${s.timeframe}m`;
 $('#detailStatus').textContent=statusLabel(t.status)+' · '+tr('ثبت: ','Recorded: ')+utc(s.created_at)+' · '+tr('پایان: ','Ended: ')+utc(t.closed_at)+' · '+qualificationText({...s,...t,...d.qualification});
 cards($('#detailLevels'),[['Entry',price(s.entry)],['SL',price(s.stop)],['TP1',price(s.tp1)],['TP2',price(s.tp2)],['TP3',price(s.tp3)],[tr('ورود شبیه‌سازی‌شده','Simulated fill'),t.entry_fill>0?price(t.entry_fill):'—']]);
 cellTable($('#detailEvents'),[tr('رویداد','Event'),tr('زمان کندل UTC','Candle time UTC'),tr('قیمت','Price')],d.events.map(e=>[e.event_type,utc(e.event_time),price(e.price)]),tr('هنوز رویداد ورود یا خروجی ثبت نشده است.','No entry or exit event recorded yet.'));$('#tradeDetail').showModal();
 }catch(e){if(generation===detailGeneration)showError('#historyMessage',e);}
}
function backtestPayload(){return {symbol:$('#backtestSymbol').value.trim().toUpperCase(),timeframe:$('#backtestFrame').value,strategy:$('#backtestStrategy').value,bars:Number($('#backtestBars').value),fee_bps:Number($('#backtestFeeBps').value),spread_bps:Number($('#backtestSpreadBps').value),slippage_bps:Number($('#backtestSlippageBps').value),max_trades_per_day:Number($('#backtestDailyLimit').value),use_ml:$('#backtestUseMl').checked,use_adaptive:$('#backtestUseAdaptive').checked};}
function setBusy(busy){$('#runBacktest').disabled=busy;$('#backtestInputs').disabled=busy;$('#cancelBacktest').hidden=!busy;$('#backtestProgress').hidden=!busy;}
function errorForJob(data){return new Error(data.status==='CANCELLED'?tr('آزمون لغو شد؛ گزارشی به‌عنوان کامل ذخیره نشد.','Test cancelled; no completed report was saved.'):window.ArashGuidance.historyError(data.error,data.details,reportLang));}
async function followJob(initial){
 if(polling)return;polling=true;activeJobId=initial.job_id;setBusy(true);$('#resumeBacktest').hidden=true;let data=initial;
 try{
  while(['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(data.status)){
   const request=data.request||initial.request||{};$('#backtestProgress').value=data.progress||0;$('#backtestMessage').className='';$('#backtestMessage').textContent=`${request.symbol||''} / ${request.timeframe||''} · `+tr(`${data.status==='QUEUED'?'در صف':data.status==='CANCEL_REQUESTED'?'در حال لغو':'در حال آزمون'}: ${data.progress||0}٪. بستن یا تازه‌سازی صفحه، آزمون را متوقف نمی‌کند.`,`${data.status==='QUEUED'?'Queued':data.status==='CANCEL_REQUESTED'?'Cancelling':'Testing'}: ${data.progress||0}%. Closing or reloading the page does not stop the test.`);
   await new Promise(resolve=>setTimeout(resolve,1500));data=await api('/api/backtests?job_id='+encodeURIComponent(activeJobId));
  }
  if(data.status!=='SUCCEEDED')throw errorForJob(data);
  renderBacktestReport(data.report);$('#backtestMessage').className='success';$('#backtestMessage').textContent=tr(`گزارش ${data.report.run_id} ذخیره شد.`,`Report ${data.report.run_id} saved.`);activeJobId='';try{await loadBacktestRuns(false);}catch(_){$('#backtestMessage').textContent+=tr(' گزارش ذخیره شده، اما تازه‌سازی فهرست قبلی انجام نشد.',' The report is saved, but the previous-report list could not refresh.');}
 }catch(e){showError('#backtestMessage',e);$('#resumeBacktest').hidden=!['QUEUED','RUNNING','CANCEL_REQUESTED'].includes(data.status);}
 finally{polling=false;setBusy(false);}
}
async function runHistoricalBacktest(){
 if(polling)return;setBusy(true);$('#backtestMessage').textContent=tr('درخواست آزمون ثبت می‌شود…','Submitting test…');
 try{const data=await api('/api/backtests',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(backtestPayload())});await followJob(data);}
 catch(e){setBusy(false);showError('#backtestMessage',e);$('#resumeBacktest').hidden=false;}
}
function renderBacktestReport(report){
 latestReport=report;const s=report.summary||{},cfg=report.settings||{},h=report.history||cfg.history||{};
 $('#backtestResult').hidden=false;$('#backtestTitle').textContent=`#${report.run_id||report.id} · ${report.symbol} / ${report.timeframe}m · ${strategyLabel(cfg)}`;
 cards($('#backtestMetrics'),[[tr('معاملات بسته','Closed trades'),s.closed||0],[tr('Win Rate پس از هزینه','Win rate after costs'),metric(s.win_rate,'%')],[tr('میانگین هر معامله','Mean per trade'),metric(s.expectancy_r,'R')],[tr('مجموع خالص','Total net'),metric(s.net_r,'R')],[tr('Max Drawdown','Max drawdown'),metric(s.max_drawdown_r,'R')],[tr('لمس هدف و حد ضرر در یک کندل','Same-candle target & stop'),s.ambiguous_closed||0]]);
 const notes=[tr(`${h.received_bars??report.bars} کندل؛ ${cfg.minimum_training_bars} آماده‌سازی و ${cfg.test_bars} آزمون.`,`${h.received_bars??report.bars} bars; ${cfg.minimum_training_bars} warmup and ${cfg.test_bars} test bars.`),`${utc(cfg.from_time)} → ${utc(cfg.to_time)}`,tr(`هزینه رفت‌وبرگشت: ${metric(cfg.round_trip_cost_bps/100,'%')}؛ معاملات باز در پایان: ${s.open_at_end||0}.`,`Round-trip cost: ${metric(cfg.round_trip_cost_bps/100,'%')}; open at end: ${s.open_at_end||0}.`),tr('خروج‌ها ۴۰٪، ۳۵٪، ۲۵٪؛ TP1 پایان کل معامله نیست. نتایج مبهم در این آزمون با تقدم حد ضرر محاسبه می‌شوند.','Exits: 40%, 35%, 25%; TP1 does not finish the whole trade. Ambiguous bars use stop-first outcomes in this test.')];
 notes.push(cfg.research_only?tr('این گزارش پژوهشی است و عملکرد موتور یا مدل AI زنده را اثبات نمی‌کند.','This research report does not validate the live engine or AI model.'):cfg.use_ml?tr('مدل داخلی در بازپخش فعال بود؛ بازبین بیرونی بازسازی نشده است.','Internal ML was replayed; the external reviewer was not.'):tr('مدل داخلی خاموش بود؛ این نتیجه آزمون روش همراه AI نیست.','Internal ML was off; this does not evaluate the ML-enabled strategy.'));
 notes.push(tr('خبرهای تاریخی در این آزمون بازپخش نمی‌شوند؛ این گزارش عملکرد کامل سیاست زندهٔ خبر و مدل را اثبات نمی‌کند.','Historical news is not replayed; this report does not validate the full live news/model policy.'));
 if(h.partial)notes.push(tr('تاریخچه کمتر از درخواست بود؛ فقط همین بازه آزموده شد.','Less history than requested was returned; only this period was tested.'));
 if(!s.closed){const top=Object.entries(s.technical_reasons||{}).sort((a,b)=>b[1]-a[1])[0];notes.push(s.signals?tr('ورود شبیه‌سازی شد اما نتیجه بسته نداریم.','Entries were simulated, but no closed outcome exists.'):tr('در این بازه ورود مطابق قواعد پیدا نشد.','No entry matching the rules was found in this period.'));if(top)notes.push(tr('رایج‌ترین علت: ','Most common reason: ')+window.ArashGuidance.reason(top[0],reportLang)+` (${top[1]})`);}
 notes.push(tr(`رد مدل ${s.ml_rejected||0}؛ مدل آماده نبود ${s.ml_unavailable||0}؛ داده تأیید ناکافی ${s.confirmation_skips||0}.`,`ML rejections ${s.ml_rejected||0}; ML unavailable ${s.ml_unavailable||0}; missing confirmation data ${s.confirmation_skips||0}.`));$('#backtestNote').textContent=notes.join(' ');
 cellTable($('#backtestTrades'),[tr('زمان تصمیم','Decision time'),tr('جهت','Side'),'Entry / Fill','SL','TP1 / TP2 / TP3',tr('نتیجه','Result'),tr('زمان پایان','End time'),tr('خالص','Net')],(report.trades||[]).map(r=>[utc(r.signal_time),r.side==='LONG'?'BUY':'SELL',`${price(r.entry)} / ${price(r.entry_fill)}`,price(r.stop),[r.tp1,r.tp2,r.tp3].map(price).join(' / '),statusLabel(r.status)+(r.ambiguous?tr(' · مبهم',' · ambiguous'):''),utc(r.closed_at),metric(r.net_r,'R')]));
}
function renderRuns(){cellTable($('#savedRuns'),[tr('شماره','ID'),tr('نماد / بازه','Market / frame'),tr('روش','Strategy'),tr('بسته','Closed'),tr('Win Rate','Win rate'),tr('زمان اجرا','Run time'),''],savedRuns.map(r=>[r.id,`${r.symbol} / ${r.timeframe}m`,strategyLabel(r.settings),r.summary?.closed||0,metric(r.summary?.win_rate,'%'),utc(r.created_at),button(tr('نمایش','Open'),async()=>{try{const data=await api('/api/backtests?id='+r.id);renderBacktestReport(data.run);$('#backtestResult').scrollIntoView({behavior:'smooth',block:'start'});}catch(e){showError('#backtestMessage',e);}})]));}
async function loadBacktestRuns(recover=true){
 const data=await api('/api/backtests');savedRuns=data.runs||[];renderRuns();
 if(recover&&data.active_job&&!polling){await followJob(data.active_job);}else if(recover&&!polling&&data.last_job&&['FAILED','CANCELLED'].includes(data.last_job.status)){showError('#backtestMessage',errorForJob(data.last_job));}
}
function strategyChanged(){const research=$('#backtestStrategy').value!=='main';['#backtestUseMl','#backtestUseAdaptive'].forEach(id=>{$(id).disabled=research;if(research)$(id).checked=false;});$('#strategyNote').textContent=research?tr('این آزمون پژوهشی مستقل است؛ ML، حافظه تطبیقی و روند بازه‌های بالاتر در آن دخالت ندارند.','Independent research test: no ML, adaptive memory or higher-timeframe gates.'):tr('برای مقایسه با سایت، هزینه، سقف روزانه و فیلتر مدل را مطابق تنظیمات مدیر بگذارید.','To compare with the site, match administrator costs, daily cap and model settings.');}
function translate(){document.documentElement.lang=reportLang;document.documentElement.dir=reportLang==='fa'?'rtl':'ltr';document.querySelectorAll('[data-fa][data-en]').forEach(el=>el.textContent=el.dataset[reportLang]);$('#reportLanguage').textContent=reportLang==='fa'?'English':'فارسی';document.title=tr('گزارش معاملات | Arash AI','Trade reports | Arash AI');if(latestHistory)renderHistory(latestHistory);if(latestReport)renderBacktestReport(latestReport);renderRuns();strategyChanged();document.dispatchEvent(new CustomEvent('arash-language-change'));}
function ensureTradeResearchLink(){
 if($('#tradeResearchLink'))return;const host=$('#sectionNavigation')||$('.reportTabs');if(!host)return;
 const link=document.createElement('a');link.id='tradeResearchLink';link.dataset.fa='پژوهش مدل معامله';link.dataset.en='Trade model research';link.textContent=tr(link.dataset.fa,link.dataset.en);
 const address=()=>'/model-research?'+new URLSearchParams({symbol:$('#historySymbol')?.value||$('#backtestSymbol')?.value||'',timeframe:$('#historyFrame')?.value||$('#backtestFrame')?.value||'30'});
 link.href=address();link.addEventListener('click',()=>link.href=address());host.append(link);
}
async function initializeReports(){
 reportLang=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';const params=new URLSearchParams(location.search);
 const symbol=params.get('symbol')||params.get('market')||'',frame=params.get('timeframe')||'30';
 ['#historyFrame','#backtestFrame'].forEach(id=>{window.ArashTimeframes.signal_timeframes.forEach(tf=>{const opt=document.createElement('option');opt.value=tf;opt.textContent=tf==='D'?'1D':tf+'m';$(id).append(opt);});});
 if(/^[A-Z0-9_]+:[A-Z0-9._-]{3,35}$/.test(symbol)){$('#historySymbol').value=symbol;$('#backtestSymbol').value=symbol;}
 if([...$('#backtestFrame').options].some(o=>o.value===frame)){$('#backtestFrame').value=frame;if(symbol)$('#historyFrame').value=frame;}
 $('#dashboardLink').href='/dashboard?'+new URLSearchParams({market:$('#backtestSymbol').value,timeframe:frame});
 $('#historyFilters').onsubmit=e=>{e.preventDefault();reportOffset=0;loadHistoryReport();};$('#previousPage').onclick=()=>{reportOffset=Math.max(0,reportOffset-25);loadHistoryReport();};$('#nextPage').onclick=()=>{reportOffset+=25;loadHistoryReport();};
 $('#backtestForm').onsubmit=e=>{e.preventDefault();runHistoricalBacktest();};$('#backtestStrategy').onchange=strategyChanged;
 $('#cancelBacktest').onclick=async()=>{if(!activeJobId)return;$('#cancelBacktest').disabled=true;try{await api('/api/backtests?job_id='+encodeURIComponent(activeJobId),{method:'DELETE'});}catch(e){showError('#backtestMessage',e);}finally{$('#cancelBacktest').disabled=false;}};
 $('#resumeBacktest').onclick=()=>loadBacktestRuns(true).catch(e=>showError('#backtestMessage',e));$('#closeDetail').onclick=()=>$('#tradeDetail').close();$('#tradeDetail').addEventListener('close',()=>{detailGeneration++;});
 $('#reportLanguage').onclick=()=>{reportLang=reportLang==='fa'?'en':'fa';(globalThis.ArashStorage?.local || localStorage).setItem('arash-language',reportLang);translate();};window.ArashWorkspace?.installReportPages();ensureTradeResearchLink();translate();
 const page=window.ArashWorkspace?.path()||'/reports';
 if(['/reports','/account-history'].includes(page))loadHistoryReport();
 if(page==='/backtests')loadBacktestRuns(true).catch(e=>showError('#backtestMessage',e));
 if(page!=='/account-history')return;
 try{const data=await api('/api/trades/open'),t=data.trade;$('#openTrade').textContent=t?tr(`ثبت دستی باز دارید: ${t.symbol} / ${t.timeframe} · ${t.side} · ورود ${price(t.entry)}. نتیجه واقعی آن را در صفحهٔ «ثبت معامله و نتیجهٔ من» ثبت کنید.`,`Open manual record: ${t.symbol} / ${t.timeframe} · ${t.side} · entry ${price(t.entry)}. Record its actual outcome on the Log my trade & result page.`):tr('ثبت دستی باز ندارید.','No open manual trade record.');}catch(e){showError('#openTrade',e);}
}
if(typeof module==='object'&&module.exports)module.exports={utc,metric,price,statusLabel,exclusionLabel,qualificationText,cohortSummary,exclusionBreakdown};else initializeReports();
