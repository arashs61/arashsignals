'use strict';
(function(root){
 const endpoint='/api/prospective-evaluation',node=id=>document.querySelector(id);
 let language='fa',summary=null,selectedKey='',busy=false,loading=false,initialized=false,refreshTimer=null;
 let disposed=false,pageGeneration=0,loadError='',olderReports=[],olderCursor=null,olderLoaded=false,loadingOlder=false;
 const controllers=new Set(),t=(fa,en)=>language==='en'?en:fa;
 const numeric=value=>(typeof value==='number'||typeof value==='string'&&value.trim()!=='')&&Number.isFinite(Number(value))?Number(value):null;
 const metric=(value,suffix='')=>numeric(value)===null?'—':numeric(value).toFixed(2)+suffix;
 const count=value=>numeric(value)!==null&&numeric(value)>=0?String(Math.floor(numeric(value))):'—';
 const percent=value=>numeric(value)!==null&&numeric(value)>=0&&numeric(value)<=100?metric(value,'%'):'—';
 const frame=value=>value==='D'?'1D':/^\d+$/.test(String(value))?String(value)+'m':'—';
 function utc(value){const n=numeric(value);if(n===null)return '—';const date=new Date(n*1000);return Number.isNaN(date.getTime())?'—':date.toISOString().slice(0,19).replace('T',' ')+' UTC';}
 const key=context=>JSON.stringify([context?.symbol||'',context?.timeframe||'']);
 const label=context=>String(context?.symbol||'—')+' · '+frame(context?.timeframe);
 function reason(code){
  const known={
   analysis_required:t('تحلیل تازهٔ این بازار هنوز آماده نیست.','Fresh analysis for this market is not ready.'),
   stale_analysis:t('تحلیل موجود قدیمی است؛ آماده‌سازی تحلیل را درخواست کنید.','Existing analysis is stale; request analysis preparation.'),
   untrusted_source:t('منبع فعلی شرایط ارزیابی معتبر را ندارد.','The current source does not meet evaluation requirements.'),
   structure_not_confirmed:t('جهت قیمت مشخص شده، اما شرط ورود هنوز برقرار نیست؛ شکست سطح یا ادامهٔ حرکت پس از بازگشت به میانگین تأیید نشده است.','Price has a directional bias, but the entry trigger has not passed: a level break or continuation after a moving-average retest is unconfirmed.'),
   untrusted_market_data:t('دادهٔ مستقیم و تازه تأیید نشده؛ اتصال منابع قیمت باید بررسی شود.','Fresh direct market data is unverified; price-feed connectivity needs review.'),
   structural_stop_too_wide:t('فاصلهٔ حد ضرر پشت ساختار بازار بیش از حد زیاد است؛ نقطهٔ ورود نزدیک‌تری لازم است.','The stop beyond market structure is too far away; a closer entry is required.'),
   ambiguous_direction:t('هیچ‌کدام از جهت‌های خرید و فروش برتری کافی ندارند.','Neither long nor short has a sufficient directional advantage.'),
   higher_timeframes_incomplete:t('تاریخچهٔ حداقل یکی از بازه‌های تأیید کافی نیست؛ دریافت تاریخچهٔ بیشتر دوباره بررسی می‌شود.','At least one confirmation timeframe has insufficient history; deeper history will be checked again.'),
   higher_timeframes_not_aligned:t('روند بازه‌های بالاتر هم‌جهت نیست؛ تأیید ورود صادر نشده است.','Higher timeframe trends disagree; entry is not approved.'),
   local_trend_incomplete:t('روند این بازه هنوز تأیید نشده؛ کندل بستهٔ بعدی دوباره بررسی می‌شود.','The local trend is unconfirmed; the next closed candle will be checked.'),
   abnormal_signal_candle:t('کندل سیگنال نوسان غیرعادی دارد؛ ورود تأیید نشده است.','The signal candle has unusual volatility; entry is not approved.'),
   insufficient_room:t('تا مانع قیمتی بعدی فضای کافی برای هدف وجود ندارد.','There is not enough room to the next price barrier for the target.'),
   ranging_market:t('قیمت در محدودهٔ Range است؛ ورود روندی تأیید نشده است.','The market is ranging; a trend entry is unconfirmed.'),
   cost_too_high_for_stop:t('هزینهٔ معامله نسبت به فاصلهٔ حد ضرر بیش از حد زیاد است.','Trading costs are too high relative to the stop distance.'),
   trend_overextended:t('قیمت از محدودهٔ مناسب ورود دور شده؛ فرصت تازه‌ای لازم است.','Price has moved beyond the suitable entry area; a fresh setup is required.'),
   quality_votes_insufficient:t('تعداد تأییدهای فنی برای ورود کافی نیست.','There are not enough technical confirmations for entry.'),
   score_or_edge_insufficient:t('امتیاز یا برتری جهت این سناریو به حد لازم برای ورود نرسیده است.','The scenario score or directional edge has not met the entry threshold.'),
   early_level_not_reached:t('قیمت هنوز در محدودهٔ ورود زودهنگام کنار سطح تأییدشده نیست.','Price is outside the early-entry zone near the confirmed pivot.'),
   hybrid_cross_not_recent:t('عبور تازه از خط روند برای مسیر ترکیبی ثبت نشده است.','No recent Supertrend crossing is available for the hybrid route.'),
   signal_body_not_confirmed:t('بدنه یا محل بسته‌شدن کندل با جهت ورود هماهنگ نیست.','The candle body or closing location does not confirm the entry direction.'),
   ai_model_unavailable:t('مدل داخلی آماده نیست؛ تاریخچهٔ آموزشی و نصب کتابخانه‌های مدل باید بررسی شود.','The internal model is unavailable; training history and model dependencies need review.'),
   ai_direction_disagreement:t('مدل داخلی با جهت فنی مخالف است؛ ورود تأیید نشده است.','The internal model disagrees with the technical direction; entry is not approved.'),
   ai_validation_gate:t('مدل آزمون کیفیت را نگذرانده؛ نتیجهٔ فعلی نمی‌تواند ورود را تأیید کند.','The model failed its quality gate; its current result cannot confirm entry.'),
   ai_quality_target_unproven:t('مدل هنوز آزمون دقت لازم را نگذرانده؛ ورود تأیید نشده است.','The model has not passed the required accuracy check; entry is not approved.'),
   meta_model_rejected:t('نتایج آزمایشی مشابه ضعیف بوده‌اند؛ بررسی حافظهٔ تطبیقی این ورود را تأیید نکرد.','Similar paper outcomes were weak; the adaptive review did not approve this entry.'),
   adaptive_forward_performance_gate:t('نتایج آزمایشی مشابه ضعیف بوده‌اند؛ Performance Gate ورود تازه را متوقف کرد.','Similar paper outcomes were weak; the performance gate blocked new entry.'),
   ai_decision_not_enabled:t('بازبینی AI لازم است، اما سرویس بیرونی فعال نیست؛ ورود تازه صادر نمی‌شود.','AI review is required, but the external service is disabled; no new entry is issued.'),
   ai_decision_rejected:t('بازبین AI این موقعیت را برای ورود انتخاب نکرد.','The AI reviewer did not select this entry.'),
   ai_decision_busy:t('بازبینی AI در صف است؛ تحلیل دوباره تلاش می‌کند.','AI review is busy; analysis will retry.'),
   ai_decision_unavailable:t('پاسخ معتبر بازبین AI دریافت نشد؛ دسترسی و اعتبار API باید بررسی شود.','No valid AI review response was received; API access and credit need review.'),
   ai_decision_daily_limit:t('سقف روزانهٔ درخواست‌های بازبینی AI تکمیل شده؛ درخواست جدید تا روز بعد UTC متوقف است.','The daily AI-review request limit was reached; new requests are paused until the next UTC day.'),
   ai_decision_stale:t('هنگام پاسخ بازبین AI کندل جدید شروع شد؛ تحلیل تازه لازم است.','A new candle started during AI review; fresh analysis is required.'),
   ai_decision_invalid_plan:t('سطوح انتخاب‌شدهٔ ورود معتبر نبودند؛ سیگنال صادر نشد.','The selected entry levels were invalid; no signal was issued.'),
   liquidity_evidence_incomplete:t('نقدشوندگی یا Spread همان منبع تحلیل تأیید نشد؛ ورود تازه متوقف است.','Liquidity or spread could not be verified for the analysis venue; new entry is blocked.'),
   intelligence_evidence_incomplete:t('تأیید مدل یا پوشش خبر کامل نیست؛ ورود تازه تأیید نشده است.','Model approval or news coverage is incomplete; new entry is unapproved.'),
   news_risk_alert:t('عنوان خبری مرتبط با ریسک دیده شده؛ ورود تازه متوقف است.','A relevant risk headline blocked new entry.'),
   macro_event_pause:t('خبر اقتصادی تازه منتشر شده؛ ورود تازه موقتاً متوقف است.','A fresh macro headline temporarily blocks new entry.'),
   news_coverage_unavailable:t('خبر تازه از منابع بررسی‌شده دریافت نشد؛ ورود تازه تا بازیابی پوشش متوقف است.','Fresh news coverage is unavailable; new entry is blocked until coverage recovers.'),
   analysis_queued:t('تحلیل در صف پردازش سرور است؛ نتیجه پس از تکمیل نمایش داده می‌شود.','Analysis is queued on the server; the result will appear when complete.'),
   analysis_failed:t('تحلیل این بار کامل نشد؛ سرور دوباره تلاش می‌کند.','Analysis did not complete; the server will retry.'),
   analysis_capacity:t('ظرفیت بازارهای تحت بررسی پر است؛ یکی از بازارهای حساب باید حذف شود.','The monitored-market limit was reached; remove a market in account settings.'),
   inconsistent_data_sources:t('منابع بازه‌ها هماهنگ نیستند؛ موتور در حال بررسی منبع مشترک است.','Timeframe sources are inconsistent; the engine is checking a shared source.'),
   daily_signal_limit:t('سقف سیگنال تأییدشدهٔ امروز برای این بازار و بازه تکمیل شده است.','The daily confirmed-signal limit for this market and timeframe was reached.'),
   not_enough_candles:t('تعداد کندل‌های بسته برای تحلیل کافی نیست؛ تاریخچهٔ کامل‌تری لازم است.','There are too few closed candles for analysis; more history is required.'),
   market_data_unavailable:t('دادهٔ بازار دریافت نشد؛ دریافت خودکار دوباره تلاش می‌کند.','Market data could not be loaded; automatic fetching will retry.'),
   confirmation_data_unavailable:t('دادهٔ بازه‌های تأیید دریافت نشد؛ اتصال دوباره لازم است.','Confirmation timeframe data is unavailable; feed connectivity must recover.'),
   stale_market_data:t('آخرین کندل بیش از حد قدیمی است؛ دادهٔ تازه لازم است.','The latest candle is too old; fresh data is required.'),
   last_closed_candle_is_too_old:t('آخرین کندل بسته بیش از حد قدیمی است؛ دادهٔ تازه لازم است.','The latest closed candle is too old; fresh data is required.'),
   invalid_engine_configuration:t('تنظیم هزینهٔ رفت‌وبرگشت موتور معتبر نیست؛ مدیر باید آن را اصلاح کند.','The engine round-trip cost setting is invalid; the administrator must correct it.'),
   invalid_round_trip_cost:t('هزینهٔ رفت‌وبرگشت موتور معتبر نیست؛ ورود تازه متوقف است.','The engine round-trip cost is invalid; new entry is blocked.'),
   awaiting_server_confirmation:t('تأیید موتور سرور برای این تصمیم هنوز دریافت نشده است.','Server confirmation for this decision has not arrived yet.'),
   configuration_changed:t('منبع یا قواعد تغییر کرده؛ ثبت جدید در این دوره متوقف است.','Source or rules changed; new recording in this cohort is paused.'),
   source_changed:t('منبع تغییر کرده؛ ثبت جدید متوقف است.','Source changed; new recording is paused.'),
   invalid_market:t('این بازار یا بازه برای این ارزیابی مجاز نیست.','This market or timeframe is not allowed for this evaluation.'),
   study_already_active:t('برای این بازار و بازه ارزیابی فعالی داریم.','An evaluation is already active for this market and timeframe.'),
   cohort_not_found:t('این دوره پیدا نشد؛ وضعیت را تازه کنید.','Cohort not found; refresh the status.'),
   invalid_action:t('این عملیات پشتیبانی نمی‌شود.','This action is not supported.'),
   unauthorized:t('دوباره وارد حساب شوید.','Sign in again.'),
   forbidden:t('شروع و توقف ارزیابی فقط برای مدیر سایت فعال است.','Starting and stopping evaluations require site administrator access.'),
   not_closed:t('نتیجه هنوز بسته نشده است.','The outcome has not closed yet.'),
   nonexact_source:t('منبع دقیق تأیید نشده','Exact source unverified'),
   ambiguous_exit:t('ترتیب خروج مبهم','Exit order ambiguous'),
   ambiguous_outcome:t('نتیجه مبهم','Ambiguous outcome'),
   invalid_fill_geometry:t('ورود یا سطوح نامعتبر','Invalid entry or levels'),
   invalid_geometry:t('ورود یا سطوح نامعتبر','Invalid entry or levels'),
   missing_cost:t('هزینه ثبت‌شده موجود نیست','Recorded cost missing'),
   invalid_net_result:t('نتیجه خالص معتبر نیست','Net result invalid'),
   shadow_signal:t('طرح تأییدنشده','Unconfirmed plan'),
   server_shadow:t('طرح تأییدنشده','Unconfirmed plan'),
   manual_trade:t('ثبت دستی','Manual record'),
   legacy_signal:t('سابقه پیش از شروع','Record from before the start'),
   before_start:t('پیش از زمان شروع','Before the start'),
   context_mismatch:t('منبع یا قواعد با دوره متفاوت است','Source or rules differ from this cohort'),
   missing_decision:t('تصمیم معتبر ثبت نشده','Valid decision not recorded'),
   prospective_context_changed:t('منبع یا قواعد تغییر کرده؛ ثبت جدید در این دوره متوقف است.','Source or rules changed; new recording in this cohort is paused.'),
   no_new_confirmed_signal:t('سیگنال نهایی تازه‌ای تأیید نشد','No new final signal was approved'),
   existing_plan_before_observation:t('طرح پیش از مشاهدهٔ این دوره صادر شده','Plan was issued before this cohort’s observation'),
   signal_policy_mismatch:t('قواعد سیگنال با دوره یکسان نیست','Signal rules differ from the cohort'),
   signal_source_mismatch:t('منبع سیگنال با دوره یکسان نیست','Signal source differs from the cohort'),
   signal_cost_mismatch:t('هزینه سیگنال با فرض دوره یکسان نیست','Signal cost differs from the cohort assumption'),
   plan_expired_before_prospective_entry:t('پیش از ورود آزمایشی منقضی شده','Expired before prospective paper entry'),
   existing_prospective_plan:t('معاملهٔ آزمایشی قبلی هنوز در جریان است','An earlier paper plan is still in progress'),
   final_ai_approval_missing:t('تأیید نهایی بازبین موجود نیست','Final reviewer approval missing'),
   untrusted_final_data:t('داده تصمیم نهایی معتبر نیست','Final decision data untrusted'),
   prospective_history_gap:t('تاریخچه پس از تصمیم شکاف دارد','History after the decision has gaps'),
   historical_archive_changed:t('داده مصرف‌شدهٔ این نتیجه تغییر کرده','Previously consumed outcome data changed'),
   frozen_plan_integrity_failed:t('اعتبار سطوح ثبت‌شده تأیید نشد','Frozen plan integrity unverified'),
   invalid_study_payload:t('درخواست با تنظیمات ارزیابی سازگار نیست؛ وضعیت را تازه کنید.','Request does not match the evaluation settings; refresh the status.'),
   study_capacity:t('ظرفیت ارزیابی‌های سرور پر است؛ وضعیت را تازه کنید.','Server evaluation capacity is full; refresh the status.'),
   invalid_prospective_cursor:t('فهرست ارزیابی‌های قدیمی تغییر کرده است. وضعیت را تازه کنید.','The list of older evaluations changed. Refresh the status.'),
   insufficient_samples:t('نتایج بستهٔ کافی نداریم','Not enough closed outcomes'),
   timeout:t('پاسخ سرور دیر رسید؛ وضعیت را تازه کنید. این پیام ارزیابی را متوقف نمی‌کند.','Server response timed out. Refresh the status; this message does not stop evaluation.'),
   offline:t('ارتباط با سرور برقرار نشد؛ وضعیت را تازه کنید.','Server connection unavailable; refresh the status.')
  };
  return Object.prototype.hasOwnProperty.call(known,code)?known[code]:t('وضعیت نیاز به بررسی دارد؛ شواهد معتبر کافی نداریم.','This state needs review; sufficient valid evidence is unavailable.');
 }
 function stateLabel(status){return status==='ACTIVE'?t('در حال ثبت تصمیم‌های تازه','Recording new decisions'):status==='PAUSED'?t('ثبت جدید متوقف؛ تنظیمات تغییر کرده','New recording paused; configuration changed'):status==='STOPPED'?t('ثبت جدید پایان یافته','New recording stopped'):t('وضعیت نامشخص','Status unavailable');}
 function interval(value){const lo=numeric(Array.isArray(value)?value[0]:value?.lower),hi=numeric(Array.isArray(value)?value[1]:value?.upper);return lo===null||hi===null||lo>hi?'—':metric(lo,'R')+' → '+metric(hi,'R');}
 function element(tag,text,className){const el=document.createElement(tag);if(text!==undefined)el.textContent=String(text);if(className)el.className=className;return el;}
 function cards(host,rows){host.replaceChildren();for(const [title,value]of rows){const card=element('article');card.append(element('small',title),element('b',value));host.append(card);}}
 function message(text,error=false){const el=node('#prospectiveMessage');el.textContent=text;el.className=error?'error':'muted';}
 function current(){const value=node('#prospectiveContext').value;return /^\d+$/.test(value)?summary?.current_contexts?.[Number(value)]||null:null;}
 function activeFor(item){return (summary?.cohorts||[]).some(cohort=>cohort.status==='ACTIVE'&&key(cohort.context)===key(item));}
 function controls(){
  const item=current(),manage=summary?.can_manage===true&&!loadError,active=item&&activeFor(item);
  node('#prospectiveContext').disabled=busy||!item;
  node('#startProspective').disabled=busy||loading||!manage||!item||item.available!==true||active;
  node('#prepareProspective').disabled=busy||loading||!manage||!item||item.available===true||item.reason==='invalid_market';
  node('#refreshProspective').disabled=busy||loading;
  const older=node('#olderProspective');older.hidden=!olderCursor;older.disabled=busy||loading||loadingOlder;
  document.querySelectorAll('#prospectiveCohorts [data-stop-cohort]').forEach(button=>button.disabled=busy||loading||!manage);
 }
 function configurationRows(context){
  const c=context||{};
  return [[t('بازار و بازه','Market & timeframe'),label(c)],
   [t('منبع قیمت','Price source'),String(c.provider||c.exact_source||'—')],
   [t('هزینه فرضی ثبت‌شده','Declared paper cost'),metric(c.cost_bps,' bps')]];
 }
 function renderCurrent(){
  const item=current();selectedKey=item?key(item):'';
  node('#prospectiveContextNote').textContent=!item?t('وضعیت بازارهای مجاز هنوز موجود نیست.','Allowed-market status is unavailable.')
   :activeFor(item)?t('برای این بازار ارزیابی فعال داریم؛ نتایج آن را پایین ببینید.','This market has an active evaluation; review its results below.')
   :item.available===true?t('تنظیمات زیر هنگام شروع ثابت می‌شوند؛ نتایج پیش از شروع وارد این دوره نمی‌شوند.','The settings below will be frozen at the start; earlier outcomes cannot enter this cohort.')
   :reason(item.reason||'analysis_required');
  if(summary&&summary.can_manage!==true)node('#prospectiveContextNote').textContent+=' '+reason('forbidden');
  cards(node('#prospectiveCurrentConfig'),item?configurationRows({...item.context,symbol:item.symbol,timeframe:item.timeframe}):[]);
  node('#prospectiveCurrentDetails').replaceChildren();if(item?.context)node('#prospectiveCurrentDetails').append(configDetails(item.context));controls();
 }
 function configDetails(context,report){
  const details=element('details',undefined,'prospectiveDetails');details.append(element('summary',report?t('قوانین ثابت‌شده و زمان‌ها','Frozen rules & timestamps'):t('قوانینی که هنگام شروع ثبت می‌شوند','Rules to be recorded at the start')));
  const rows=[...configurationRows(context)];if(report)rows.push([t('شروع ثبت','Recording start'),utc(report.activated_at)],[t('اولین زمان برنامه‌ریزی‌شده','First scheduled time'),utc(report.scheduled_start)],
   [t('پایان ثبت جدید','New recording stopped'),utc(report.stopped_at)]);
  const fields={source_id:t('هویت منبع','Source identity'),policy_id:t('نسخه قواعد','Rule version'),policy_fingerprint:t('نسخه قواعد','Rule version'),engine_version:t('نسخه موتور','Engine version'),
   model_version:t('نسخه روش مدل','Model recipe version'),configuration_id:t('نسخه تنظیمات','Configuration version'),recipe_id:t('روش تصمیم نهایی','Final decision recipe'),ml_version:t('نسخه مدل جهت','Direction-model version'),ml_enabled:t('فیلتر مدل جهت','Direction-model filter'),adaptive_enabled:t('حافظه تطبیقی','Adaptive memory')};
  for(const [field,title]of Object.entries(fields))if(context?.[field]!==undefined)rows.push([title,typeof context[field]==='boolean'?(context[field]?t('فعال','On'):t('غیرفعال','Off')):String(context[field])]);
  const dl=element('dl');for(const [title,value]of rows)dl.append(element('dt',title),element('dd',value));details.append(dl);
  details.append(element('p',t('روش و تنظیمات ثابت‌اند؛ مدل جهت می‌تواند طبق همین روش با داده‌های تازه بازآموزی شود. ورود آزمایشی از اولین کندل پس از ثبت تصمیم نهایی سنجیده می‌شود.','The recipe and configuration are fixed; the direction model may be refitted on new data under that same recipe. Paper entry is assessed from the first bar after the final decision was recorded.'),'muted'));return details;
 }
 function breakdown(counts){return Object.entries(counts&&typeof counts==='object'?counts:{}).filter(([,value])=>numeric(value)!==null&&numeric(value)>0).map(([code,value])=>reason(code)+' '+count(value)).join(' · ')||t('موردی ثبت نشده','None recorded');}
 function renderCohort(report){
  const article=element('article',undefined,'prospectiveCohort'),context=report.context||{},trades=report.trades||{},metrics=report.metrics||{},coverage=report.decision_coverage||{},decisions=report.decisions||{};
  article.append(element('h3',label(context)+' · '+stateLabel(report.status)));
  article.append(element('p',t('در حال جمع‌آوری و بررسی شواهد؛ آمادهٔ معاملهٔ واقعی نیست.','Evidence is being collected and assessed; not ready for live trading.'),'prospectiveState'));
  article.append(element('p',t('شروع: ','Started: ')+utc(report.activated_at)+' · '+String(context.provider||'—')+' · '+t('هزینه فرضی: ','Assumed cost: ')+metric(context.cost_bps,' bps'),'muted'));
  if(report.status==='PAUSED')article.append(element('p',reason(report.pause_reason||'configuration_changed'),'error'));
  article.append(configDetails(context,report));
  const host=element('div',undefined,'reportCards'),closed=numeric(trades.closed),qualified=numeric(trades.qualified_closed),qualifiedCoverage=closed!==null&&closed>0&&qualified!==null?100*qualified/closed:null;
  const samples=numeric(metrics.samples)??qualified,stat=value=>samples!==null&&samples>0?value:null;
  cards(host,[[t('تصمیم‌های پذیرفته‌شده','Accepted decisions'),count(decisions.accepted)],[t('در انتظار ورود / باز','Pending entry / open'),count(trades.pending)+' / '+count(trades.open)],
   [t('نتایج بسته / قابل ارزیابی','Closed / qualified outcomes'),count(trades.closed)+' / '+count(trades.qualified_closed)],
   [t('پوشش نتایج بسته','Closed-outcome coverage'),percent(qualifiedCoverage)],[t('جمع خالص','Total net'),metric(stat(metrics.net_r),'R')],
   [t('میانگین خالص هر نتیجه','Mean net per outcome'),metric(stat(metrics.expectancy_r),'R')],[t('Profit Factor','Profit factor'),metric(stat(metrics.profit_factor))],
   [t('Max Drawdown','Maximum drawdown'),metric(stat(metrics.max_drawdown_r),'R')],[t('بازهٔ اطمینان تقریبی ۹۵٪ میانگین','Approximate 95% interval for mean'),interval(stat(metrics.expectancy_interval_95_r))],
   [t('Win Rate نتایج قابل ارزیابی','Qualified-outcome win rate'),percent(stat(metrics.win_rate))]]);article.append(host);
  article.append(element('p',metrics.sample_state==='insufficient_for_interval'?t('برای برآورد بازهٔ اطمینان، حداقل ۳۰ نتیجهٔ قابل ارزیابی لازم است؛ اکنون ','At least 30 qualified outcomes are required for an interval estimate; currently ')+count(samples)
   :metrics.sample_state==='initial_prospective_evidence'?t('شواهد اولیهٔ آینده‌نگر موجود است؛ بازهٔ اطمینان تقریبی و توصیفی است و سودآوری آینده را تأیید نمی‌کند.','Initial prospective evidence is available. The interval is approximate and descriptive; it does not verify future profitability.')
   :t('شواهد آماری هنوز کامل نیست؛ عددهای موجود فقط توصیف همین نتایج ثبت‌شده‌اند.','Statistical evidence is incomplete; available figures describe only these recorded outcomes.'),'muted'));
  article.append(element('p',t('پوشش زمان‌های تصمیم: ','Decision-time coverage: ')+percent(coverage.percent)+' · '+t('انتظار / ثبت‌شده / ازدست‌رفته: ','Expected / observed / missed: ')+count(coverage.expected_buckets)+' / '+count(coverage.observed_buckets)+' / '+count(coverage.missing_buckets),'muted'));
  const rejectedReasons=Object.fromEntries(Object.entries(decisions.reason_counts||{}).filter(([code])=>code!=='final_plan_observed'));
  article.append(element('p',t('تلاش‌های تصمیم ثبت‌شده: ','Recorded decision attempts: ')+count(decisions.attempts),'muted'));
  article.append(element('p',t('تصمیم‌های ردشده: ','Rejected decisions: ')+count(decisions.rejected)+' · '+breakdown(rejectedReasons)));
  article.append(element('p',t('نتایج بستهٔ کنارگذاشته‌شده: ','Excluded closed outcomes: ')+count(trades.excluded_closed)+' · '+t('کل موارد کنارگذاشته‌شده: ','All excluded terminal outcomes: ')+count(trades.excluded_terminal)+' · '+breakdown(trades.exclusion_reason_counts)));
  article.append(element('p',t('منقضی بدون ورود / نامعتبر: ','Expired without entry / invalidated: ')+count(trades.expired)+' / '+count(trades.invalidated)+' · '+t('فقط نتایج بستهٔ قابل ارزیابی پس از هزینه در آمار سود وارد می‌شوند. بازهٔ اطمینان، تضمین سود یا احتمال برد معاملهٔ بعدی نیست.','Profit statistics use only qualified closed outcomes after costs. The confidence interval is neither a profit guarantee nor the next trade’s win probability.'),'muted'));
  if(numeric(trades.waiting_for_archive)>0)article.append(element('p',t('منتظر کندل بستهٔ آرشیو: ','Waiting for closed archived candles: ')+count(trades.waiting_for_archive),'muted'));
  if(report.stress_metrics&&typeof report.stress_metrics==='object'){
   const stress=report.stress_metrics,details=element('details',undefined,'prospectiveDetails'),metricsHost=element('div',undefined,'reportCards'),stressHasSamples=numeric(stress.samples)>0;
   details.append(element('summary',t('آزمون فشار هزینهٔ فرضی','Assumed-cost stress test')));
   details.append(element('p',t('ضریب هزینه: ','Cost multiplier: ')+metric(stress.cost_multiplier)+' · '+t('همان نتایج با هزینه بیشتر؛ شبیه‌سازی است و هزینه واقعی کارگزار نیست.','The same outcomes with higher costs; this is a simulation, not actual broker costs.')));
   cards(metricsHost,[[t('نتایج قابل ارزیابی','Qualified outcomes'),count(stress.samples)],[t('میانگین خالص','Mean net'),metric(stressHasSamples?stress.expectancy_r:null,'R')],
    [t('Profit Factor','Profit factor'),metric(stressHasSamples?stress.profit_factor:null)],[t('Max Drawdown','Maximum drawdown'),metric(stressHasSamples?stress.max_drawdown_r:null,'R')]]);details.append(metricsHost);article.append(details);
  }
  if(report.status==='ACTIVE'||report.status==='PAUSED'){
   const actions=element('div',undefined,'researchActions'),stop=element('button',t('توقف ثبت تصمیم‌های تازه','Stop recording new decisions'));stop.type='button';stop.dataset.stopCohort=String(report.id||'');stop.disabled=busy||summary?.can_manage!==true;
   stop.onclick=()=>perform('stop',report);actions.append(stop);article.append(actions);
  }
  return article;
 }
 function render(){
  if(!summary&&!loadError)return;const select=node('#prospectiveContext');select.replaceChildren();const contexts=summary?.current_contexts||[];
  let chosen=contexts.findIndex(item=>selectedKey&&key(item)===selectedKey);if(chosen<0)chosen=contexts.findIndex(item=>item.symbol==='BINANCE:ETHUSDT'&&item.timeframe==='30');if(chosen<0&&contexts.length)chosen=0;
  for(const [index,item]of contexts.entries()){const option=element('option',label(item));option.value=String(index);select.append(option);}
  if(!contexts.length){const option=element('option',t('وضعیت بازار موجود نیست','Market status unavailable'));option.value='';option.disabled=true;select.append(option);}select.value=chosen>=0?String(chosen):'';
  renderCurrent();renderCohorts();
 }
 function renderCohorts(){
  const host=node('#prospectiveCohorts');host.replaceChildren();
  const byId=new Map();
  for(const report of [...(summary?.cohorts||[]),...olderReports])if(report?.id&&!byId.has(report.id))byId.set(report.id,report);
  const cohorts=[...byId.values()];
  if(summary&&!cohorts.length)host.append(element('p',t('ارزیابی آینده‌نگر هنوز شروع نشده است؛ نتیجه‌ای برای آن گزارش نمی‌شود.','Prospective evaluation has not started; no outcomes are reported for it.'),'muted'));
  for(const report of cohorts)if(report&&typeof report==='object')host.append(renderCohort(report));controls();
 }
 function requestError(code){return Object.assign(new Error(reason(code)),{code});}
 async function request(options={},url=endpoint){
  const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),15000);controllers.add(controller);
  try{
   const response=await fetch(url,{cache:'no-store',...options,signal:controller.signal}).catch(error=>{
    throw requestError(controller.signal.aborted||error?.name==='AbortError'?'timeout':'offline');
   });
   if(response.status===401){location.href='/login';throw requestError('unauthorized');}
   if(response.status===403)throw requestError('forbidden');
   const data=await response.json().catch(error=>{
    throw requestError(controller.signal.aborted||error?.name==='AbortError'?'timeout':'offline');
   });
   if(!response.ok||data?.ok===false)throw requestError(data?.reason||data?.error||'unknown');
   return data;
  }
  finally{clearTimeout(timer);controllers.delete(controller);}
 }
 const validCursor=value=>typeof value==='string'&&/^[a-f0-9]{32}$/.test(value)?value:null;
 async function refresh(){
  if(loading||disposed)return false;
  const page=pageGeneration;loading=true;controls();
  try{
   const data=await request();if(page!==pageGeneration||disposed)return false;
   if(!Array.isArray(data?.current_contexts)||!Array.isArray(data?.cohorts))throw requestError('unknown');
   if(loadError)message('');
   loadError='';summary=data;
   if(!olderLoaded&&!loadingOlder)olderCursor=validCursor(data.next_before_id);
   render();return true;
  }catch(error){
   if(page===pageGeneration&&!disposed){loadError=error.code||'unknown';render();message(reason(loadError),true);}
   return false;
  }finally{if(page===pageGeneration&&!disposed){loading=false;controls();}}
 }
 async function loadOlder(){
  if(!olderCursor||loadingOlder||loading||busy||disposed)return;
  const page=pageGeneration,cursor=olderCursor;
  loadingOlder=true;controls();
  try{
   const data=await request({},endpoint+'?before_id='+encodeURIComponent(cursor));
   if(page!==pageGeneration||disposed)return;
   if(!Array.isArray(data?.cohorts))throw requestError('unknown');
   olderReports.push(...data.cohorts);olderLoaded=true;
   olderCursor=data.next_before_id===cursor?null:validCursor(data.next_before_id);
   if(!loadError)message('');
   renderCohorts();
  }catch(error){
   if(page!==pageGeneration||disposed)return;
   if(error.code==='invalid_prospective_cursor'){olderLoaded=false;olderReports=[];olderCursor=null;}
   message(reason(error.code||'unknown'),true);
  }finally{if(page===pageGeneration&&!disposed){loadingOlder=false;controls();}}
 }
 async function perform(action,report){
  if(busy||loading||disposed||loadError||summary?.can_manage!==true)return;const page=pageGeneration,item=current();let body;
  if(action==='stop'){if(!report?.id||!['ACTIVE','PAUSED'].includes(report.status))return;body={action,id:report.id};}
  else if(action==='start'||action==='prepare'){
   if(!item||action==='start'&&(item.available!==true||activeFor(item))||action==='prepare'&&item.available===true)return;
   body={action,symbol:item.symbol,timeframe:item.timeframe};
  }else return;
  busy=true;controls();
  try{
   const data=await request({method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
   if(disposed||page!==pageGeneration)return;
   if(action==='stop'&&data?.cohort?.id===report.id){
    olderReports=olderReports.map(item=>item.id===report.id?data.cohort:item);
   }
   if(!await refresh())return;
   message(action==='start'?t('ارزیابی ثبت شد؛ فقط تصمیم‌های تازه با قوانین ثابت سنجیده می‌شوند.','Evaluation recorded; only new decisions under the frozen rules will be assessed.')
    :action==='prepare'?t('آماده‌سازی پس‌زمینه درخواست شد؛ پس از آماده‌شدن تحلیل، وضعیت را تازه کنید. ارزیابی هنوز خودکار شروع نشده است.','Background preparation requested. Refresh after analysis is ready; evaluation has not started automatically.')
    :t('ثبت تصمیم‌های تازه متوقف شد؛ نتایج این دوره به ارزیابی تازه منتقل نمی‌شوند.','Recording of new decisions stopped; this cohort’s outcomes are not transferred to a new evaluation.'));
  }catch(error){if(page===pageGeneration&&!disposed)message(error.message,true);}
  finally{if(page===pageGeneration&&!disposed){busy=false;controls();}}
 }
 function setLanguage(value){language=value==='en'?'en':'fa';if(initialized){render();if(loadError)message(reason(loadError),true);}}
 function initialize(value){
  if(initialized||!node('#prospectiveEvaluation'))return;initialized=true;setLanguage(value);
  node('#prospectiveForm').onsubmit=event=>{event.preventDefault();perform('start');};node('#prospectiveContext').onchange=renderCurrent;
  node('#prepareProspective').onclick=()=>perform('prepare');node('#refreshProspective').onclick=()=>refresh();
  node('#olderProspective').onclick=loadOlder;
  const refreshVisible=()=>{if(!document.hidden&&!busy&&!loadingOlder)refresh();};
  refreshTimer=setInterval(refreshVisible,30000);
  document.addEventListener('visibilitychange',refreshVisible);
  root.addEventListener('pagehide',()=>{disposed=true;pageGeneration++;loading=false;loadingOlder=false;busy=false;
   clearInterval(refreshTimer);for(const controller of controllers)controller.abort();});
  root.addEventListener('pageshow',event=>{if(event.persisted){disposed=false;refreshTimer=setInterval(refreshVisible,30000);refreshVisible();}});
  return refresh();
 }
 const api={initialize,setLanguage,refresh,perform,numeric,metric,percent,utc,interval,reason,stateLabel,renderCohort};
 if(typeof module==='object'&&module.exports)module.exports=api;else root.ArashProspectiveEvaluation=api;
})(typeof window!=='undefined'?window:globalThis);
