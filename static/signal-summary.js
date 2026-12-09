/* One identity and lifecycle for the signal card and chart. No trading rules here. */
(function(root){
'use strict';
// The browser loads the guide before app.js; Node regression tests use the same
// pure verifier directly. Neither path requests data or changes a stored plan.
const localGuide=typeof module==='object'&&module.exports&&typeof require==='function'?require('./trade-guide.js'):null;
const ended=new Set(['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED']);
function trackingRecovery(tracking,lang='fa'){
 if(tracking?.last_error!=='tracking_history_unavailable'||ended.has(tracking.status))return '';
 return lang==='en'?'Closed-candle tracking history is incomplete. The original plan, Entry, SL and targets remain fixed. TP and exit verification await data recovery; missing data does not close the plan.':'تاریخچهٔ کندل‌های بسته برای پیگیری کامل نیست. طرح، Entry، SL و هدف‌های اولیه حفظ شده‌اند. ثبت TP و خروج منتظر بازیابی داده است؛ نبود داده، پایان طرح نیست.';
}
function timestamp(value){
 if(value===null||value===undefined||value==='')return 0;
 if(typeof value==='number'||/^\d+(\.\d+)?$/.test(String(value)))return Number(value)<1e12?Number(value)*1000:Number(value);
 let text=String(value).trim().replace(' ','T');if(!/(Z|[+-]\d\d:?\d\d)$/i.test(text))text+='Z';
 const ms=Date.parse(text);return Number.isFinite(ms)?ms:0;
}
function finiteNumber(value){return value!==null&&value!==undefined&&value!==''&&typeof value!=='boolean'&&Number.isFinite(Number(value))?Number(value):null;}
function planPrice(value){const number=finiteNumber(value);return number!==null&&number>0?number.toLocaleString('en-US',{maximumFractionDigits:8}):'—';}
function previewGeometryAllowed(engine){
 if(engine?.paper_geometry)return engine.paper_geometry.allowed===true;
 const detail=engine?.candidate?.entry_diagnostics?.stop_policy;
 return detail?.within_limit===true&&detail?.uses_closed_bars===true;
}
function boundPrices(binding,signal){
 if(!binding||!signal)return false;
 const symbol=String(signal.source_symbol||signal.symbol||'').toUpperCase();
 return symbol===String(binding.symbol||'').toUpperCase()&&String(signal.timeframe)===String(binding.timeframe)&&binding.side===signal.side&&
  ['entry','stop','tp1','tp2','tp3'].every(k=>finiteNumber(binding[k])>0&&finiteNumber(signal[k])>0&&Math.abs(Number(binding[k])-Number(signal[k]))<=Math.max(1,Number(signal[k]))*1e-10);
}
function stopReferenceSummary(detail,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa;
 if(detail?.policy!=='structure_buffer_v3'||finiteNumber(detail.entry_atr)<=0||!Number.isInteger(detail.local_window_bars))return '';
 const labels={recent_break_or_retest:t('Break / Retest تازه','recent Break / Retest'),confirmed_pivot:t('Pivot تأییدشدهٔ اخیر','recent confirmed Pivot'),local_extreme:t('کف/سقف پنجرهٔ اخیر','recent window low/high')};
 const age=finiteNumber(detail.reference_age_bars),eventAge=finiteNumber(detail.reference_event_age_bars);
 return t(`مرجع SL: ${labels[detail.reference_kind]||'—'}؛ پنجره ${detail.local_window_bars} کندل؛ ATR هنگام تحلیل ${planPrice(detail.entry_atr)}.`,`SL reference: ${labels[detail.reference_kind]||'—'}; window ${detail.local_window_bars} bars; ATR at analysis ${planPrice(detail.entry_atr)}.`)+
  (age!==null?t(` سن کندل مرجع: ${age} کندل.`,` Reference candle age: ${age} bars.`):'')+
  (detail.reference_kind==='recent_break_or_retest'&&eventAge!==null?t(` آخرین تأیید: ${eventAge} کندل قبل.`,` Latest confirmation: ${eventAge} bars ago.`):'');
}
function targetHorizonSummary(report,signal,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,b=report?.plan_binding;
 if(!boundPrices(b,signal)||timestamp(b.signal_time)<=0||timestamp(b.signal_time)!==timestamp(signal.signal_time)||timestamp(b.as_of)!==timestamp(b.signal_time))return '';
 if(!['descriptive','insufficient'].includes(report.status)||!Number.isInteger(report.window_count)||report.window_count<1)return t('تاریخچهٔ کامل برای بررسی فاصلهٔ تارگت‌ها موجود نیست.','Complete history for target-distance review is unavailable.');
 const hours=Number(report.horizon_seconds)/3600,n=report.window_count;
 if(!Number.isFinite(hours)||hours<=0||!Array.isArray(report.targets)||report.targets.length!==3)return '';
 const counts=report.targets.map(row=>`TP${row.target}: ${row.hit_before_stop_count}/${n}`).join(' · ');
 const beyond=report.targets.filter(row=>row.relation_to_observed_favorable_range==='beyond_observed_maximum').map(row=>`TP${row.target}`).join('/');
 return t(`مقایسهٔ توصیفی فاصله‌ها در ${n} پنجرهٔ جداگانهٔ ${hours.toFixed(1)} ساعته از گذشتهٔ همین منبع؛ لمس هدف پیش از SL: ${counts}.`,`Descriptive spacing comparison in ${n} separate ${hours.toFixed(1)}-hour past windows from this source; target touched before SL: ${counts}.`)+
  (beyond?t(` فاصلهٔ ${beyond} از بیشترین حرکت هم‌جهت مشاهده‌شده در این نمونه هم بیشتر است.`,` ${beyond} distance exceeds the largest favorable excursion observed in this sample.`):'')+
  (report.status==='insufficient'?t(' تعداد پنجره‌ها برای گزارش کامل کافی نیست.',' Too few windows for a complete descriptive report.'):'')+
  t(' این پنجره‌ها سیگنال‌های گذشته نیستند؛ شمارش بالا احتمال سود یا تأیید رسیدن به TP نیست.',' These windows are not historical signals; the counts are neither win probabilities nor confirmation that a TP will be reached.');
}
function spacingSummary(input,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,s=input.signal||{},e=input.engine||{},c=e.candidate||{};
 const result={visible:false,originalTitle:'',originalDetail:'',freshTitle:'',freshDetail:'',blocked:false};
 const entry=finiteNumber(s.entry),stop=finiteNumber(s.stop),targets=[s.tp1,s.tp2,s.tp3].map(finiteNumber);
 const recorded=Boolean(input.issued||s.scenario_id),fmt=n=>Number(n).toFixed(2);
 if(recorded&&entry>0&&stop>0&&targets.every(n=>n>0)){
  result.originalTitle=t('فاصله‌های طرح ثبت‌شده','Recorded plan distances');
  const risk=Math.abs(entry-stop);
  result.originalDetail=t(`Entry تا SL: ${fmt(risk)} (${fmt(100*risk/entry)}٪). فاصله تا TP1/TP2/TP3: `,`Entry to SL: ${fmt(risk)} (${fmt(100*risk/entry)}%). Distance to TP1/TP2/TP3: `)+targets.map(n=>`${fmt(Math.abs(n-entry))} (${fmt(100*Math.abs(n-entry)/entry)}%)`).join(' · ');
  result.originalDetail+=' '+t('این‌ها سطح‌های اولیهٔ همین طرح هستند و با تحلیل تازه جابه‌جا نمی‌شوند.','These are this plan’s original levels; fresh analysis does not move them.');
  let recordedPolicy=s.policy_json||{};try{if(typeof recordedPolicy==='string')recordedPolicy=JSON.parse(recordedPolicy);}catch(_){recordedPolicy={};}
  if(recordedPolicy?.stop_policy==='structure_buffer_v2')result.originalDetail+=' '+t('این طرح پیش از اصلاح مرجع SL ثبت شده است؛ روش جدید به سطح‌های قبلی اعمال نمی‌شود.','This plan predates the SL reference correction; the new method does not reprice earlier levels.');
  let payload=s.ai_payload||{};try{if(typeof payload==='string')payload=JSON.parse(payload);}catch(_){payload={};}
  const frozen=payload?.paper_geometry;
  const evidence=payload?.geometry_evidence,referenceBound=evidence&&boundPrices({...evidence,...evidence.prices},s)&&timestamp(evidence.as_of)>0&&timestamp(evidence.as_of)===timestamp(s.signal_time);
  if(frozen?.allowed===true&&finiteNumber(frozen.distance_atr)>0&&finiteNumber(frozen.max_distance_atr)>0)
   result.originalDetail+=' '+t(`فاصلهٔ تأییدشده هنگام ثبت: ${fmt(frozen.distance_atr)} ATR از سقف ${fmt(frozen.max_distance_atr)} ATR.`,`Verified distance at registration: ${fmt(frozen.distance_atr)} ATR of a ${fmt(frozen.max_distance_atr)} ATR cap.`);
  else if(referenceBound&&evidence.stop?.policy==='structure_buffer_v3'&&finiteNumber(evidence.stop.entry_atr)>0)
   result.originalDetail+=' '+t(`فاصله در ATR زمان ثبت: ${fmt(Math.abs(entry-stop)/Number(evidence.stop.entry_atr))} ATR.`,`Distance using recorded ATR: ${fmt(Math.abs(entry-stop)/Number(evidence.stop.entry_atr))} ATR.`);
  else result.originalDetail+=' '+t('شاهد ATR زمان ثبت در این رکورد موجود نیست؛ از تحلیل فعلی برای قضاوت آن استفاده نمی‌شود.','ATR evidence at registration is unavailable; current analysis does not establish it.');
  if(referenceBound)result.originalDetail+=' '+stopReferenceSummary(evidence.stop,lang);
  const past=targetHorizonSummary(payload?.target_horizon,s,lang);if(past)result.originalDetail+=' '+past;
  result.visible=true;
 }
 const symbol=String(s.source_symbol||s.symbol||'').toUpperCase(),frame=String(s.timeframe||'');
 const same=(!symbol||!c.symbol||symbol===String(c.symbol).toUpperCase())&&(!frame||!c.timeframe||frame===String(c.timeframe));
 if(input.current?.analysisFresh===true&&same){
  const geometry=e.paper_geometry,detail=c.entry_diagnostics?.stop_policy;
  const rejected=geometry?geometry.allowed===false:detail?.within_limit===false;
  if(rejected){
   const distance=finiteNumber(geometry?.distance_atr??detail?.distance_atr),cap=finiteNumber(geometry?.max_distance_atr??detail?.max_distance_atr);
   result.blocked=true;result.visible=true;result.freshTitle=t('فاصلهٔ نامعتبر در تحلیل تازه','Invalid spacing in fresh analysis');
   const shownDistance=distance>cap&&distance-cap<.01?distance.toFixed(4):fmt(distance);
   result.freshDetail=distance>0&&cap>0&&distance>cap?t(`تحلیل تازه: فاصلهٔ SL برابر ${shownDistance} ATR و بیشتر از سقف ${fmt(cap)} ATR است. سناریوی تازه ثبت نمی‌شود و خطوط آن نمایش داده نمی‌شوند.`,`Fresh analysis: SL distance is ${shownDistance} ATR, above the ${fmt(cap)} ATR cap. No new scenario or provisional levels are published.`):t('تحلیل تازه: شاهد معتبر برای فاصلهٔ SL و TPها نداریم؛ سناریوی تازه و خطوط آن نمایش داده نمی‌شوند.','Fresh analysis: verified SL/target spacing evidence is unavailable; no new scenario or provisional levels are published.');
   if(recorded)result.freshDetail+=' '+t('سطوح روی چارت متعلق به طرح ثبت‌شدهٔ بالا هستند.','The chart levels belong to the recorded plan above.');
  }
  const reference=stopReferenceSummary(detail,lang),horizon=targetHorizonSummary(e.target_horizon,c,lang);
  if(reference||horizon){
   result.visible=true;
   const frame=/^\d+$/.test(String(c.timeframe))?`${c.timeframe}m`:String(c.timeframe);
   if(!result.freshTitle)result.freshTitle=t(`فاصله‌های تحلیل تازه ${c.side} · ${frame}`,`Fresh analysis spacing ${c.side} · ${frame}`);
   result.freshDetail+=(result.freshDetail?' ':'')+[reference,horizon].filter(Boolean).join(' ');
  }
 }
 return result;
}
function completionReason(tracking,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa;
 const reasons={
  tp3_hit:t('TP3 ثبت شد؛ هر سه هدف همین طرح تمام شدند.','TP3 recorded; this plan completed all three targets.'),
  maximum_holding_bars:t('سقف نگهداری همین طرح تمام شد؛ بخش باقی‌مانده در Close کندل خروج ثبت شد.','This plan reached its holding limit; the remainder exited at the tracked candle close.'),
  stop_gap:t('قیمت از SL عبور کرد؛ خروج در قیمت بازشدن بدتر ثبت شد.','Price gapped through SL; exit used the worse opening price.'),
  stop_before_target_when_intrabar_order_unknown:t('SL و هدف در یک کندل لمس شدند؛ SL مقدم ثبت شد.','SL and target touched in one candle; SL took precedence.'),
  stop_hit:t('SL اولیهٔ همین طرح ثبت شد.','This plan reached its original SL.'),
  next_open_outside_entry_zone:t('Open کندل ورود بیرون از محدودهٔ معتبر بود؛ معاملهٔ شبیه‌سازی باز نشد.','The next candle opened outside the valid entry range; no paper trade opened.'),
  entry_window_expired:t('مهلت ورود بدون ورود شبیه‌سازی تمام شد.','The entry window expired without a paper entry.')};
 if(reasons[tracking.close_reason])return reasons[tracking.close_reason];
 const states={TARGET_COMPLETE:t('پیگیری هر سه هدف تمام شد.','Tracking completed all three targets.'),STOPPED:t('پیگیری با SL پایان یافت.','Tracking ended at SL.'),TIME_EXIT:t('پیگیری با پایان زمان نگهداری بسته شد.','Tracking ended at the holding time limit.'),EXPIRED:t('مهلت ورود تمام شد؛ معامله‌ای باز نشد.','Entry expired; no trade opened.'),INVALIDATED:t('ورود معتبر نشد؛ معامله‌ای باز نشد.','Entry was invalid; no trade opened.')};
 return states[tracking.status]||'';
}
function planProgress(signal,tracking={},frameSeconds=0,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,s=signal||{},tr=tracking||{},terminal=ended.has(tr.status);
 const filled=['OPEN','PARTIAL','TARGET_COMPLETE','STOPPED','TIME_EXIT'].includes(tr.status);
 const rawStage=finiteNumber(tr.target_stage),stage=rawStage!==null&&Number.isInteger(rawStage)&&rawStage>=0&&rawStage<=3?rawStage:0;
 const weights=[.4,.35,.25],targetClosed=weights.slice(0,filled?stage:0).reduce((a,b)=>a+b,0);
 const closedFraction=terminal&&filled?1:targetClosed,closedPercent=Math.round(closedFraction*100),remainingPercent=filled?100-closedPercent:0;
 const fill=finiteNumber(tr.entry_fill),stop=finiteNumber(s.stop),targets=[s.tp1,s.tp2,s.tp3].map(finiteNumber),side=s.side;
 const validFill=fill!==null&&fill>0&&stop!==null&&stop>0&&targets.every(p=>p!==null&&p>0)&&
  (side==='LONG'?stop<fill&&fill<targets[0]&&targets[0]<=targets[1]&&targets[1]<=targets[2]:side==='SHORT'&&stop>fill&&fill>targets[0]&&targets[0]>=targets[1]&&targets[1]>=targets[2]);
 // Target events determine partial exits. Live price is deliberately not an input.
 const partialGrossR=filled&&stage>0&&validFill?weights.slice(0,stage).reduce((value,weight,i)=>value+weight*(side==='LONG'?targets[i]-fill:fill-targets[i])/Math.abs(fill-stop),0):null;
 const limit=finiteNumber(tr.max_hold_bars)??finiteNumber(s.max_hold_bars),held=finiteNumber(tr.bars_held);
 const validBars=limit!==null&&Number.isInteger(limit)&&limit>0&&held!==null&&Number.isInteger(held)&&held>=0;
 const barsLeft=validBars?terminal?0:Math.max(0,limit-held):null,seconds=finiteNumber(frameSeconds);
 const remainingSeconds=barsLeft!==null&&seconds!==null&&seconds>0?barsLeft*seconds:null;
 const nextTarget=filled&&!terminal&&stage<3?`TP${stage+1}`:null;
 const targetText=[1,2,3].map((n,i)=>`TP${n}: ${planPrice(targets[i])} ${filled&&stage>=n?'✓':nextTarget===`TP${n}`?t('(هدف بعدی)','(next target)'):''}`.trim()).join(' · ');
 let partial=filled?t(`خروج ثبت‌شده: ${closedPercent}٪ · باقی‌مانده: ${remainingPercent}٪.`,`Recorded exits: ${closedPercent}% · Remaining: ${remainingPercent}%.`):t('هنوز ورود شبیه‌سازی ثبت نشده است.','No paper entry has been recorded yet.');
 if(partialGrossR!==null&&!terminal)partial+=' '+t(`سود نظری بخش خارج‌شده: ${partialGrossR.toFixed(2)}R، پیش از هزینه؛ نتیجهٔ نهایی نیست و Win Rate را تغییر نمی‌دهد.`,`Theoretical realized gross return: ${partialGrossR.toFixed(2)}R before costs; not a final result and does not change Win Rate.`);
 else if(filled&&!terminal&&stage>0)partial+=' '+t('Fill معتبر برای محاسبهٔ R موجود نیست؛ سود عددی نمایش داده نمی‌شود.','A valid Fill is unavailable for R; no numerical profit is shown.');
 if(terminal&&filled){const gross=finiteNumber(tr.gross_r);if(gross!==null)partial+=' '+t(`نتیجهٔ ناخالص ثبت‌شده: ${gross.toFixed(2)}R؛ خالص و اعتبار آماری در گزارش نتایج است.`,`Recorded gross outcome: ${gross.toFixed(2)}R; see results for net return and statistical eligibility.`);}
 let holding=validBars?t(`نگهداری: ${held} از ${limit} کندل · ${barsLeft} کندل باقی‌مانده.`,`Holding: ${held} of ${limit} bars · ${barsLeft} bars remaining.`):t('سقف نگهداری یا شمارندهٔ کندل این طرح موجود نیست.','The holding limit or tracked bar count is unavailable.');
 if(!terminal&&remainingSeconds!==null&&filled){const minutes=Math.ceil(remainingSeconds/60),hours=Math.floor(minutes/60);holding+=' '+t(`حدود ${hours} ساعت و ${minutes%60} دقیقه بر مبنای کندل‌های پیگیری؛ با تأخیر داده، زمان واقعی ممکن است متفاوت باشد.`,`About ${hours}h ${minutes%60}m based on tracked bars; delayed data can change the actual remaining time.`);}
 return {closedPercent,remainingPercent,partialGrossR,nextTarget,barsLeft,remainingSeconds,
  originalEntry:t(`Entry اولیه: ${planPrice(s.entry)} · SL اولیه: ${planPrice(s.stop)}؛ تا پایان همین طرح ثابت‌اند.`,`Original Entry: ${planPrice(s.entry)} · Original SL: ${planPrice(s.stop)}; fixed until this plan ends.`),
  fill:t(`Fill شبیه‌سازی: ${filled&&fill!==null&&fill>0?planPrice(fill):'—'}؛ مستقل از Entry اولیه و بدون دریافت اجرای کارگزار.`,`Paper Fill: ${filled&&fill!==null&&fill>0?planPrice(fill):'—'}; separate from original Entry, with no broker execution received.`),
  targets:targetText,partial,holding,completion:terminal?completionReason(tr,lang):''};
}
function previousPlan(previous,lang='fa'){
 const s=previous?.signal,tr=previous?.tracking;
 if(!s||!tr||!ended.has(tr.status))return null;
 const t=(fa,en)=>lang==='en'?en:fa,reference=`${s.signal_source==='server_shadow'?'P#':'#'}${s.id}`;
 const net=finiteNumber(previous.outcome?.net_r),qualification=previous.outcome?.qualification;
 const eligible=qualification?.eligible===true||qualification?.qualified_for_metrics===true;
 let result=completionReason(tr,lang);
 if(net!==null)result+=' '+t(`خالص ثبت‌شده: ${net.toFixed(2)}R.`,`Recorded net: ${net.toFixed(2)}R.`);
 if(qualification&&!eligible)result+=' '+t('خارج از آمار معتبر Win Rate؛ جزئیات در گزارش نتایج است.','Excluded from verified Win Rate; see results for the eligibility details.');
 return {title:t(`طرح قبلی ${reference} پایان یافته است؛ شمارهٔ تازه، طرح جداگانه است.`,`Previous plan ${reference} has ended; a new ID is a separate plan.`),
  levels:`Entry: ${planPrice(s.entry)} · SL: ${planPrice(s.stop)} · TP1: ${planPrice(s.tp1)} · TP2: ${planPrice(s.tp2)} · TP3: ${planPrice(s.tp3)}`,
  result,reference};
}
const planProviders={
 BINANCE:'Binance',BYBIT:'Bybit',OKX:'OKX',KUCOIN:'KuCoin',KRAKEN:'Kraken',
 COINBASE:'Coinbase',TWELVEDATA:'Twelve Data',OANDA:'OANDA'
};
function planProvider(value){
 const token=String(value||'').trim().toUpperCase().replace(/\s*·\s*پشتیبان مستقیم$/,'');
 if(Object.hasOwn(planProviders,token))return token;
 const labels={'BINANCE SPOT':'BINANCE','BYBIT SPOT':'BYBIT','OKX SPOT':'OKX','KUCOIN SPOT':'KUCOIN',
  'KRAKEN SPOT':'KRAKEN','COINBASE EXCHANGE':'COINBASE','TWELVE DATA':'TWELVEDATA','OANDA V20':'OANDA'};
 return Object.hasOwn(labels,token)?labels[token]:'';
}
function paperLifecycle(input,lang='fa'){
 const s=input.signal||{},tr=input.tracking||{},id=Number(s.scenario_id),t=(fa,en)=>lang==='en'?en:fa;
 if(input.issued || !Number.isSafeInteger(id) || id<=0)return null;
 const reference=`P#${id}`,symbol=String(s.source_symbol||s.symbol||'').toUpperCase(),frame=v=>String(v||'').toUpperCase().replace(/M$/,'').replace(/^1D$/,'D');
 const recordMatches=(!input.symbol||String(input.symbol).toUpperCase()===symbol)
  && (!input.timeframe||frame(input.timeframe)===frame(s.timeframe))
  && (tr.signal_id==null||Number(tr.signal_id)===id)
  && (!s.signal_source||s.signal_source==='server_shadow');
 const originalProvider=planProvider(s.data_provider),chartProvider=planProvider(input.provider);
 const providerMatches=!input.provider||!s.data_provider
  || String(input.provider).toUpperCase()===String(s.data_provider).toUpperCase()
  || Boolean(originalProvider&&originalProvider===chartProvider);
 const sourceMatches=!input.source_id||!s.source_id||input.source_id===s.source_id;
 const contextMatches=recordMatches&&providerMatches&&sourceMatches;
 const sourceRevisionChanged=providerMatches&&!sourceMatches;
 const trackerMatchesOriginal=Boolean(originalProvider&&planProvider(tr.provider)===originalProvider
  && Number(tr.signal_id)===id&&(!tr.source_id||!s.source_id||tr.source_id===s.source_id));
 const terminal=ended.has(tr.status),checked=timestamp(tr.updated_at),now=Number(input.now)||Date.now();
 const trackerStale=Boolean(input.stale||tr.last_error||!terminal&&(!checked||checked>now+5000||now-checked>120000));
 const stage=finiteNumber(tr.target_stage),validStage=Number.isInteger(stage)&&stage>=0&&stage<=3;
 const filled=['OPEN','PARTIAL','TARGET_COMPLETE','STOPPED','TIME_EXIT'].includes(tr.status);
 const guide=(root.ArashTradeGuide||localGuide)?.describe({signal:s,tracking:tr,issued:false,now},lang);
 // A claimed target_stage is not an event. Use the guide's exact chronological
 // Fill, TP, stop and terminal checks so both views attribute identical exits.
 const eventsVerified=Boolean(guide&&guide.geometryValid&&(!filled||guide.entry.filled)
  && guide.progress.targetStage===stage&&(!terminal||guide.terminal.ended));
 const recordedEvents=recordMatches&&input.valid===true
  && validStage&&eventsVerified&&(tr.status!=='TARGET_COMPLETE'||stage===3)
  && (tr.exact_source===true||tr.exact_source===1)&&tr.tracking_protocol==='observed_closed_bars_v1';
 const verified=contextMatches&&Boolean(input.connected)&&!trackerStale&&recordedEvents;
 const originalFeedVerified=recordMatches&&!contextMatches&&!sourceRevisionChanged&&trackerMatchesOriginal
  && !trackerStale&&recordedEvents;
 const stale=trackerStale||(!input.connected&&!originalFeedVerified);
 const unknownProvider=t('نامشخص','unknown');
 const originalLabel=planProviders[originalProvider]||unknownProvider,chartLabel=planProviders[chartProvider]||unknownProvider;
 const contextNote=recordMatches&&!contextMatches?(sourceRevisionChanged
  ? t(`شناسهٔ منبع ${originalLabel} از زمان ثبت طرح تغییر کرده است. سطوح اولیهٔ طرح محفوظ‌اند.`,`The ${originalLabel} feed identity has changed since registration. The original plan levels are preserved.`)
  : t(`منبع ثبت و پیگیری طرح ${originalLabel} است. کندل‌های چارت از ${chartLabel} می‌آیند. سطوح اولیهٔ طرح محفوظ‌اند.`,`The plan was recorded for ${originalLabel}. Chart candles come from ${chartLabel}. The original plan levels are preserved.`)):'';
 const out={reference,recordMatches,contextMatches,verified,originalFeedVerified,contextNote,stale,
  closedEventsVerified:terminal&&recordedEvents&&!tr.last_error&&(contextMatches||originalFeedVerified),
  phase:terminal?'closed':['OPEN','PARTIAL'].includes(tr.status)?'active':tr.status==='PENDING_ENTRY'?'pending':'unknown',
  title:t(`طرح ثبت‌شده ${reference} · پیگیری خودکار`, `Recorded plan ${reference} · System tracking`),
  status:t('وضعیت پیگیری تأیید نشده','Tracking status is unverified'),detail:'',progress:null,
  historicalApproval:t('وضعیت هنگام ثبت: ورود این طرح تأیید نشده بود.','At registration: entry for this plan was not approved.')};
 if(!recordMatches){out.title=t(`طرح ${reference} متعلق به زمینهٔ فعلی نیست`,`Plan ${reference} does not match the current context`);out.detail=t('نماد، تایم‌فریم یا شناسهٔ طرح و پیگیری هم‌خوان نیست.','Market, timeframe, or plan and tracking identity differs.');return out;}
 if(!verified&&!originalFeedVerified){
  const recovery=trackingRecovery(tr,lang);
  out.status=recovery?t('در انتظار بازیابی کندل‌های پیگیری؛ طرح حفظ شده','Awaiting tracking-candle recovery; plan retained'):t('آخرین ثبت؛ تأیید تازهٔ پیگیری نداریم','Last record; no fresh verified tracking');
  out.detail=[contextNote,recovery||t('برای تأیید تازهٔ پیگیری و هدف‌ها، شواهد کافی در دسترس نیست.','Fresh tracking and target progress lack sufficient evidence.')].filter(Boolean).join(' ');
  return out;
 }
 const progress=planProgress(s,tr,input.frameSeconds,lang);out.progress=progress;
 if(terminal){
  out.title=t(`نتیجهٔ طرح ${reference} · پیگیری خودکار`,`Plan outcome ${reference} · System tracking`);
  out.status=completionReason(tr,lang);out.detail=[out.status,progress.partial].filter(Boolean).join(' ');
 }else if(['OPEN','PARTIAL'].includes(tr.status)){
  if(progress.nextTarget&&stage>0){
   out.title=t(`طرح ${reference}؛ TP${stage} ثبت شد، پیگیری ${progress.nextTarget}`,`Plan ${reference}: TP${stage} recorded, tracking ${progress.nextTarget}`);
   out.status=t(`TP${stage} ثبت شده؛ طرح هنوز باز است`,`TP${stage} recorded; plan remains open`);
  }else{out.title=t(`طرح ${reference} باز است؛ پیگیری اهداف`,`Plan ${reference} is open; tracking targets`);out.status=t('ورود شبیه‌سازی ثبت شده؛ هنوز هدفی ثبت نشده','Simulated entry recorded; no target recorded yet');}
  out.detail=[out.status,progress.partial,progress.holding].join(' ');
 }else if(tr.status==='PENDING_ENTRY'){out.status=t('در انتظار ورود شبیه‌سازی','Waiting for simulated entry');out.detail=t('هنوز Fill ثبت نشده است؛ سطوح اولیه برای پیگیری محفوظ‌اند.','No Fill is recorded yet; original levels remain fixed for tracking.');}
 if(originalFeedVerified)out.detail=[contextNote,t('وضعیت زیر از ثبت پیگیری همان منبع آمده است.','This status comes from the original feed’s tracking record.'),out.detail].filter(Boolean).join(' ');
 return out;
}
function entryWindow(input,lang='fa'){
 const en=lang==='en',t=(a,b)=>en?b:a,s=input.signal||{},tracking=input.tracking||{};
 const now=Number(input.now)||Date.now(),issued=Boolean(input.issued),expiry=timestamp(s.expires_at);
 const start=timestamp(s.signal_time||s.anchored_at),seconds=Number(input.frameSeconds)||0;
 const ruleEnd=start>0&&seconds>0?start+seconds*2000:0;
 const deadline=expiry&&ruleEnd?Math.min(expiry,ruleEnd):expiry||ruleEnd;
 const closed=ended.has(tracking.status),remaining=deadline?Math.max(0,Math.ceil((deadline-now)/1000)):0;
 const clock=remaining>0?[Math.floor(remaining/3600),Math.floor(remaining%3600/60),remaining%60].map(n=>String(n).padStart(2,'0')).join(':'):'00:00';
 const result={state:'unconfirmed',label:t('ورود تأیید نشده','Entry unconfirmed'),clock:'—',deadline:issued?deadline:0,remainingSeconds:issued?remaining:0,
  detail:t('این طرح هنوز سیگنال ورود نیست؛ علت در جمع‌بندی و صفحهٔ تحلیل آمده است.','This plan is not an entry signal. See the summary and analysis page for the reason.')};
 if(!issued){
  if(!input.valid)result.label=t('هنوز سیگنال ورود نداریم','No entry signal yet');
  if(s.scenario_id){result.label=t('ورود این طرح هنگام ثبت تأیید نشد','Entry was not approved when this plan was recorded');result.detail=recordedModelNote(s,lang)+' '+t('این وضعیت متعلق به زمان ثبت همین طرح است. نتیجهٔ پیگیری و شرایط ورود تازه جدا بررسی می‌شوند.','This describes this plan at registration. Its tracked outcome and current new-entry conditions are reviewed separately.');}
  if(closed)result.detail+=' '+t('پیگیری این طرح تمام شده است؛ نتیجه در سابقه است.','Tracking has ended; the outcome is in history.');
  if(tracking.status==='PENDING_ENTRY'&&tracking.last_error==='entry_history_unavailable')result.detail+=' '+t('تاریخچهٔ کندل ورود کامل نیست؛ طرح و Entry قبلی حفظ شده‌اند تا داده بازیابی شود. نبود داده، پایان طرح نیست.','Entry-candle history is incomplete; the original plan and Entry remain fixed until recovery. Missing data does not end the plan.');
  return result;
 }
 result.clock=deadline?clock:'—';
 if(closed){result.state='ended';result.label=t('این فرصت ورود پایان یافته است','This entry opportunity has ended');result.clock='00:00';result.remainingSeconds=0;result.detail=t('نتیجهٔ نهایی در سابقه ثبت شده است؛ منتظر سیگنال تازه باشید.','The final outcome is in history. Wait for a new signal.');}
 else if(deadline&&now>=deadline){result.state='expired';result.label=t('مهلت ورود تمام شد','Entry window expired');result.detail=t('ورود تازه از این سیگنال انجام ندهید. این پیام به معنی بسته‌شدن معامله‌ای که قبلاً باز کرده‌اید نیست.','Do not make a new entry from this signal. This does not close a position you already opened.');}
 else if(input.timing?.state==='late'){result.state='missed';result.label=t('قیمت از محدودهٔ ورود گذشته است','Price has left the entry range');result.detail=t('برای ورود تازه دیر شده است؛ فرصت بعدی را بررسی کنید. معاملهٔ قبلی خودکار بسته نمی‌شود.','This entry is late. Review the next opportunity; an existing position is not closed automatically.');}
 else if(!deadline){result.state='unknown';result.label=t('زمان معتبر ورود مشخص نیست','Entry deadline unavailable');result.detail=t('بدون زمان معتبر، ورود تازه قابل تأیید نیست.','A new entry cannot be confirmed without a valid deadline.');}
 else if(!input.connected||input.stale){result.state='paused';result.label=t('زمان باقی است؛ دادهٔ تازه تأیید نشده','Time remains; fresh data is unverified');result.detail=t('تا دریافت وضعیت تازه، ورود قابل تأیید نیست.','Entry cannot be confirmed until fresh status is received.');}
 else if(input.newEntryAllowed&&['buy','sell'].includes(input.current?.state)){result.state='available';result.label=t('مهلت ورود باز است','Entry window is open');result.detail=t('این شمارنده فقط اعتبار زمانی همین سیگنال را نشان می‌دهد؛ قیمت فعلی و حجم را هم بررسی کنید.','This countdown shows this signal’s time limit. Also check the current price and position size.');}
 else {result.state='blocked';result.label=t('زمان باقی است؛ ورود فعلاً تأیید نیست','Time remains; entry is currently unconfirmed');result.detail=t('زمان به‌تنهایی مجوز ورود نیست؛ شرط کامل‌نشده را در جمع‌بندی بخوانید.','Time remaining alone does not authorize entry. Read the outstanding condition in the summary.');}
 return result;
}
function approvalEvidence(input={},lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,engine=input.engine||{},current=input.current||{},items=[];
 if(current.analysisFresh!==true)return {fresh:false,items:[t('تحلیل تازه برای این بازار تأیید نشده؛ دلیل‌های قبلی مجوز ورود تازه نیستند.','Fresh analysis for this market is not verified; previous reasons do not authorize a new entry.')]};
 const technical=String(input.technicalReason||input.reasonText||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,600);
 if(engine.technical_ready===false&&technical)items.push(technical);
 const gates=engine.ml?.gates||engine.internal_model?.gates||{};
 if(gates.confidence===false)items.push(t('قدرت جهت مدل به حد لازم نرسیده است؛ این عدد احتمال سود معامله نیست.','Model confidence is below the required threshold; it is not trade win probability.'));
 if(gates.validation===false)items.push(t('مدل آزمون کیفیت (Validation) را نگذرانده است؛ دقت آن برای این کاربرد تأیید نیست.','The model did not pass its quality audit (Validation); its accuracy for this use is unverified.'));
 if(engine.reason==='ai_decision_unavailable'){
  const detail=String(input.reasonText||'').replace(/[\u0000-\u001f\u007f]/g,' ').trim().slice(0,600);
  if(detail&&!items.includes(detail))items.push(detail);
  else if(!detail)items.push(t('بازبین AI پاسخ معتبر نداد؛ این وضعیت به‌تنهایی نتیجهٔ بازار را مشخص نمی‌کند.','The AI reviewer returned no valid response; that alone does not determine the market outcome.'));
 }
 if(!items.length)items.push(t('دلیل مشخصی برای تأیید یا رد ورود در این Snapshot ثبت نشده؛ این وضعیت به‌تنهایی مجوز ورود نیست.','No specific entry approval or blocker was recorded in this snapshot; that alone does not authorize entry.'));
 return {fresh:true,items};
}
function describe(input,lang='fa'){
 const en=lang==='en',t=(fa,eng)=>en?eng:fa,s=input.signal||{},tr=input.tracking||{},current=input.current||{};
 const now=Number(input.now)||Date.now(),issued=Boolean(input.issued),valid=Boolean(input.valid);
 const scenarioId=Number(s.scenario_id),paper=Number.isSafeInteger(scenarioId)&&scenarioId>0,recorded=issued||paper;
 const side=s.side==='LONG'?t('خرید','BUY'):s.side==='SHORT'?t('فروش','SELL'):t('نامشخص','Unclear');
 const date=value=>{const ms=timestamp(value);return ms?new Date(ms).toLocaleString(en?'en-GB':'fa-IR',{timeZone:'Asia/Tehran',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'—';};
 const issuedAt=timestamp(s.created_at)||timestamp(s.signal_time),expiry=timestamp(s.expires_at),checked=timestamp(tr.updated_at);
 const stale=recorded&&!ended.has(tr.status)&&Boolean(tr.last_error||!input.connected||!checked||now-checked>120000);
 const phase=!recorded?'scenario':ended.has(tr.status)?'closed':['OPEN','PARTIAL'].includes(tr.status)?'active':tr.status==='PENDING_ENTRY'?'pending':'unknown';
 const labels={PENDING_ENTRY:t('در انتظار ورود آزمایشی','Waiting for paper entry'),OPEN:t('باز است؛ خروج ثبت نشده','Open; no exit recorded'),PARTIAL:t(`باز است؛ ${Number(tr.target_stage)||1} هدف ثبت شده`,`Open; ${Number(tr.target_stage)||1} target(s) recorded`),TARGET_COMPLETE:t('پایان یافت؛ هر سه هدف ثبت شد','Finished; all three targets recorded'),STOPPED:t('پایان یافت؛ حد ضرر ثبت شد','Finished; stop recorded'),TIME_EXIT:t('پایان یافت؛ زمان نگهداری تمام شد','Finished; holding limit reached'),EXPIRED:t('منقضی شد؛ معامله‌ای باز نشد','Expired; no trade opened'),INVALIDATED:t('لغو شد؛ ورود معتبر نبود','Cancelled; entry was invalid')};
 const result={phase,stale,closed:phase==='closed',title:issued?t(`سیگنال ${side} — شماره ${s.id}`,`${side} signal — #${s.id}`):valid?t(`سناریوی ${side}؛ هنوز سیگنال ورود نیست`,`${side} scenario; not an entry signal`):t('هنوز سیگنال ورود نداریم','No entry signal yet'),
  status:recorded?(labels[tr.status]||t('وضعیت پیگیری مشخص نیست','Tracking status unknown')):t('تأیید نشده','Unconfirmed'),
  issuedAt:recorded?date(issuedAt):'—',entryAt:recorded?date(tr.entry_hit_at):'—',endAt:recorded?date(tr.closed_at):'—',
  deadline:recorded?date(expiry):'—',checkedAt:recorded?date(checked):'—',
  analysisAt:input.engine?.last_closed_time?date((Number(input.engine.last_closed_time)+(Number(input.frameSeconds)||0))*1000):'—',
  timeLabel:t('همهٔ زمان‌ها به وقت تهران هستند. ورود و خروج بر اساس کندل پیگیری‌اند؛ انقضا در زمان مهلت ثبت می‌شود.','All times use Tehran time. Entry and exit identify tracking candles; expiry uses the entry deadline.'),
  action:current.title||t('منتظر تحلیل بمانید','Wait for analysis'),explanation:current.detail||'',
  window:'',trackingNote:t('وضعیت بالا از پیگیری خودکار سایت است؛ وضعیت واقعی حساب کارگزار را دریافت نمی‌کنیم.','The status comes from automatic site tracking. Actual broker positions are not received.'),
  technical:'',model:'',external:'',chartNote:'',reference:issued?`#${s.id}`:paper?`P#${s.scenario_id}`:t('سناریوی جاری','Developing scenario'),
  approvalEvidence:approvalEvidence({...input,current},lang)};
 if(recorded&&tr.status==='PENDING_ENTRY'&&tr.last_error==='entry_history_unavailable')result.status=t('در انتظار بازیابی کندل ورود؛ طرح حفظ شده','Awaiting entry-candle recovery; plan retained');
 if(issued){
  if(phase==='closed'){
   result.window=t('این موقعیت برای ورود تازه تمام شده است.','This opportunity has ended for new entries.');
   result.action=t('از این سیگنال قدیمی وارد معامله نشوید؛ منتظر سیگنال تازه باشید.','Do not enter from this old signal; wait for a new signal.');
   result.explanation=t('خطوط چارت و قیمت‌های زیر مربوط به همین سیگنال پایان‌یافته‌اند و برای مرور نتیجه باقی می‌مانند.','The chart lines and prices below belong to this finished signal and remain for reviewing its outcome.');
  }else if(expiry && now>=expiry){
   result.window=t('مهلت ورود تمام شده است.','The entry deadline has passed.');
   result.action=phase==='active'?t('ورود تازه انجام ندهید؛ معاملهٔ قبلی هنوز نتیجهٔ پایان ندارد.','Do not make a new entry; the existing trade has no recorded final outcome.'):t('ورود تازه انجام ندهید؛ منتظر نهایی‌شدن پیگیری باشید.','Do not make a new entry; wait for tracking to settle.');
  }else if(expiry){
   const minutes=Math.max(1,Math.ceil((expiry-now)/60000));
   result.window=t(`حدود ${minutes} دقیقه تا پایان مهلت زمانی؛ مجاز بودن ورود را در جمع‌بندی بخوانید.`,`About ${minutes} minutes until the time limit; see the combined assessment for entry eligibility.`);
  }else result.window=t('مهلت ورود ثبت نشده؛ ورود تازه قابل تأیید نیست.','No entry deadline is recorded; new-entry eligibility is unknown.');
  if(phase==='active'&&Number(tr.target_stage)>0)result.explanation+=' '+t('رسیدن به هدف، فقط خروج بخشی از همین معامله است؛ ورود و حد ضرر و هدف‌های اولیه عوض نمی‌شوند.','A target hit is a partial exit of this same trade; entry, stop and original targets do not move.');
  if(stale){
   result.status=t(`آخرین وضعیت: ${result.status}؛ تأیید تازه نداریم`,`Last known: ${result.status}; no fresh confirmation`);
   result.action=t('وضعیت تازه تأیید نشده؛ اگر معامله باز دارید، آن را در کارگزار بررسی کنید.','Current status is unverified. If you have an open position, check it with your broker.');
   result.explanation=t('دریافت داده یا پیگیری عقب افتاده است. تمام‌شدن مهلت ورود به معنی بسته‌شدن معامله نیست.','Market data or tracking is delayed. An entry deadline does not close a trade.');
  }
 }else result.window=t('تا ثبت سیگنال تأییدشده، مهلت ورود نداریم.','There is no entry window until a confirmed signal is recorded.');
 if(paper){
  result.title=phase==='closed'?t(`نتیجهٔ طرح ${side} P#${s.scenario_id} · پیگیری خودکار`,`${side} plan outcome P#${s.scenario_id} · System tracking`):t(`طرح ${side} P#${s.scenario_id} · پیگیری خودکار`,`${side} plan P#${s.scenario_id} · System tracking`);
  result.status=t('پیگیری خودکار: ','System tracking: ')+result.status;
  result.action=t('این طرح برای سنجش نتیجه ثبت شده؛ علت وضعیت ورود هنگام ثبت در کادر بالا آمده است.','This plan measures an outcome; the panel above explains entry eligibility at registration.');
  result.window=phase==='closed'?t('پیگیری این سناریو تمام شده است.','Tracking of this scenario has finished.'):t('سطوح اولیه تا پایان پیگیری ثابت می‌مانند.','Original levels stay fixed until tracking ends.');
  result.explanation=t('پیگیری سیستمی یعنی ثبت نتیجه با شبیه‌سازی؛ سفارش واقعی ارسال نشده است. جهت و سطوح همین طرح ثابت‌اند. TP1 خروج ۴۰٪ همین طرح را ثبت می‌کند. شرایط ورود تازه و علت‌های فعلی در جمع‌بندی موتور آمده‌اند.','System tracking means simulated outcome tracking; no real order was sent. This plan keeps its original direction and levels. TP1 records a 40% exit from this plan. The engine summary explains fresh entry conditions and current blockers.');
  if(Object.prototype.hasOwnProperty.call(tr,'tracking_protocol')&&tr.tracking_protocol!=='observed_closed_bars_v1')result.trackingNote+=' '+t('ثبت قدیمی: زمان‌بندی ورود و خروج برای آمار معتبر تأیید نشده؛ نتیجهٔ ثبت‌شده حفظ شده و خارج از Win Rate معتبر است.','Legacy record: entry and exit timing is unverified for performance statistics. Its stored outcome is preserved and excluded from verified Win Rate.');
  if(input.technicalReason&&current.analysisFresh)result.explanation+=' '+t('شرط ناقص در تحلیل فعلی: ','Outstanding condition in the current analysis: ')+input.technicalReason;
  if(stale)result.status=t('شبیه‌سازی؛ پیگیری تازه تأیید نشده: ','Simulation; tracking is stale: ')+(labels[tr.status]||'—');
 }else if(!issued){
  result.explanation+=' '+t('این تحلیل هنوز ثبت نشده و ممکن است با کندل بعد تغییر کند؛ معامله یا نتیجهٔ ثبت‌شده‌ای نیست.','This analysis is not recorded and may change with the next candle; it is not a recorded trade or outcome.');
 }
 const recovery=recorded?trackingRecovery(tr,lang):'';
 if(recovery){result.status=t('در انتظار بازیابی کندل‌های پیگیری؛ طرح حفظ شده','Awaiting tracking-candle recovery; plan retained');result.explanation+=' '+recovery;result.trackingNote+=' '+recovery;}
 if(input.engine){
  const e=input.engine;
  result.technical=!current.analysisFresh?t('موتور فنی: نتیجهٔ تازهٔ قابل تأیید نداریم.','Technical engine: no verifiable fresh result is available.'):e.technical_ready===true?t('موتور فنی: شرط‌های فنی ورود تازه برقرار است.','Technical engine: the technical conditions for a new entry are met.'):
   e.technical_ready===false?t(`موتور فنی: ورود تازه کامل نیست. ${input.technicalReason||''}`,`Technical engine: new-entry conditions are incomplete. ${input.technicalReason||''}`):t('موتور فنی: نتیجهٔ تازهٔ کامل در دسترس نیست.','Technical engine: a complete fresh result is unavailable.');
 }
 result.model=t(`مدل جهت قیمت: ${current.forecast||'در انتظار محاسبه'}.`, `Internal model: ${current.forecast||'waiting for calculation'}.`);
 if(current.horizon&&current.horizon!=='—')result.model+=' '+t(`بازهٔ پیش‌بینی: ${current.horizon}.`,`Forecast horizon: ${current.horizon}.`);
 if(issued&&phase!=='closed'&&current.modelApproved && current.modelSide!==s.side)
  result.model+=' '+t('این پیش‌بینی تازه با جهت سیگنال ثبت‌شده مخالف است؛ جهت معاملهٔ قبلی خودکار عوض نمی‌شود.','This new forecast opposes the saved signal; the original trade does not reverse automatically.');
 if(input.externalOff)result.external=t('بازبین بیرونی خاموش است. تأیید مدل داخلی در صدور سیگنال نقش دارد.','The external reviewer is off. Internal model approval is part of signal issuance.');
 else if(input.review){
  const labels={APPROVE:t('با طرح موافق است','agrees with the plan'),CAUTION:t('احتیاط را پیشنهاد می‌کند','advises caution'),REJECT:t('با طرح مخالف است','disagrees with the plan')};
  const opinion=labels[input.review.decision]||t('نظر قطعی نداده','has no definitive opinion');
  result.external=t(`بازبین بیرونی برای همین طرح ${opinion}.`,`The external reviewer ${opinion} for this plan.`);
  if(input.review.reason)result.external+=' '+String(input.review.reason).slice(0,600);
  result.external+=' '+t('این نظر، پایان معامله یا تغییر خودکار جهت نیست.','This opinion does not close the trade or reverse it automatically.');
 }else result.external=input.externalState==='pending'?t('بازبین بیرونی: منتظر پاسخ همین طرح هستیم.','External reviewer: awaiting a response for this plan.'):
  input.externalState==='error'?t('بازبین بیرونی پاسخ معتبر نداد؛ این خطا به معنی رد یا پایان معامله نیست.','The external reviewer did not return a valid response; that does not reject or close the trade.'):
  input.externalState==='idle'&&current.analysisFresh===true&&input.engine?.technical_ready!==true?t('بازبینی نهایی تا کامل‌شدن شرط‌های ورود ارسال نمی‌شود.','Final entry review is not requested until entry conditions are complete.'):
  t('بازبین بیرونی: برای این طرح پاسخی دریافت نشده است.','External reviewer: no response received for this plan.');
 const decision=input.engine?.external_decision;
  if(decision && ['APPROVE','CAUTION','REJECT'].includes(decision.decision)){
   const stale=input.engine.reason==='ai_decision_stale',approved=decision.decision==='APPROVE' && input.engine.state==='ready' && input.engine.reason==='ready';
   const verdict=stale?t('پاسخ مربوط به کندل قبلی است؛ ورود تازه تأیید نشده','response belongs to an earlier candle; new entry is unconfirmed'):
    approved?t('طرح ورود تازه را انتخاب کرده است','selected a new-entry plan'):
    decision.decision==='APPROVE'?t('قبلاً طرحی را انتخاب کرده؛ ورود تازه تأیید نشده','previously selected a plan; new entry is unconfirmed'):
    decision.decision==='REJECT'?t('ورود تازه را رد کرده است','rejected new entry'):t('احتیاط را انتخاب کرده؛ ورود تأیید نشده','chose caution; entry is unconfirmed');
   result.external=t(`بازبین نهایی برای تحلیل تازهٔ این بازار: ${verdict}.`,`Final selector for fresh analysis of this market: ${verdict}.`);
   if(typeof decision.reason==='string' && decision.reason.trim())result.external+=' '+decision.reason.slice(0,600);
  }
 else if(input.externalOff)result.external=t('انتخاب‌گر AI خاموش است؛ تا فعال‌سازی مدیر سیگنال جدید صادر نمی‌شود.','AI selector is off; new signals require admin activation.');
 const shown=input.linesVisible;
 result.chartNote=!shown?(issued?t('خطوط این سیگنال پنهان‌اند؛ دکمهٔ نمایش را بزنید.','This signal’s levels are hidden; use Show signal.'):
  t('خطوط این طرح پنهان‌اند؛ برای نمایش، «طرح ثبت‌شدهٔ جاری» را انتخاب کنید. طرح‌های ثبت‌شده از منوی خطوط قابل نمایش هستند.','This plan’s levels are hidden; select Current recorded plan to show them. Recorded-plan review is available in the levels menu.')):
  issued?t(`خطوط همین سیگنال ${side} ${result.reference} · ثبت: ${result.issuedAt} تهران · ${result.status}`,`Levels for this ${side} signal ${result.reference} · Issued: ${result.issuedAt} Tehran · ${result.status}`):paper?t(`سطوح ثابت ${result.reference} · ${result.issuedAt} تهران · ${result.status}`,`Fixed levels ${result.reference} · ${result.issuedAt} Tehran · ${result.status}`):t('خطوط تحلیل جاری؛ ثبت نشده و قابل تغییر است؛ سیگنال ورود نیست.','Developing analysis levels: not recorded, subject to change, not an entry signal.');
 if(shown&&recorded&&valid){
  const price=Number(s.entry).toLocaleString('en-US',{maximumFractionDigits:8});
  result.chartNote+=' '+t(`Entry ثبت‌شده: ${price}. نقطه در قیمت Entry و کندل زمان ثبت است؛ قیمت کف کندل تأیید یا معاملهٔ واقعی نیست. هر شماره، طرح جداگانه‌ای است.`,`Recorded Entry: ${price}. The dot marks that price in the registration candle, not the confirmation candle low or an actual fill. Each ID is a separate plan.`);
 }
 if(!valid&&!issued)result.chartNote=t('هنوز سیگنال یا سناریویی با قیمت‌های کامل نداریم؛ فقط کندل‌های بازار نمایش داده می‌شوند.','There is no signal or complete scenario yet; only market candles are displayed.');
 result.spacing=spacingSummary(input,lang);
 if(result.spacing.blocked)result.chartNote+=' '+result.spacing.freshDetail;
 result.entryWindow=entryWindow({...input,stale},lang);
 result.deadline=result.entryWindow.deadline?date(result.entryWindow.deadline):'—';
 result.progress=recorded?planProgress(s,tr,input.frameSeconds,lang):null;
 if(paper){
  const lifecycle=paperLifecycle(input,lang);result.paperLifecycle=lifecycle;
  const trackingVerified=lifecycle.verified||lifecycle.originalFeedVerified;
  result.stale=lifecycle.stale;
  result.title=lifecycle.title;result.status=t('پیگیری خودکار: ','System tracking: ')+lifecycle.status;
  result.action=trackingVerified?lifecycle.phase==='active'?t('پیگیری اهداف باقی‌ماندهٔ همین طرح','Track the remaining targets of this plan'):t('نتیجهٔ همین طرح را در سابقه ببینید','Review this plan’s recorded outcome'):t('منتظر تأیید دادهٔ پیگیری همین طرح بمانید','Wait for verified tracking data for this plan');
  result.explanation=lifecycle.detail;
  result.historicalAssessment={scope:'registration',
   title:t(`ارزیابی مدل هنگام ثبت طرح ${lifecycle.reference}`,`Model assessment at registration of plan ${lifecycle.reference}`),
   detail:[lifecycle.historicalApproval,result.entryWindow.detail].filter(Boolean).join(' ')};
  result.progress=lifecycle.progress;
  result.freshEntry={title:current.newEntry?.title||t('ورود تازه در تحلیل فعلی','New entry in the current analysis'),
   detail:current.newEntry?.detail||current.detail||'',allowed:false};
  result.explanation=[t('علت اولیهٔ رد در سابقهٔ زمان ثبت می‌ماند؛ تحلیل تازه و نتیجهٔ پیگیری جداگانه بررسی می‌شوند.','The original rejection remains a registration-time record; fresh analysis and tracked outcome are reviewed separately.'),
   lifecycle.detail,...(result.approvalEvidence.fresh?result.approvalEvidence.items:[])].filter(Boolean).join(' ');
  if(!lifecycle.contextMatches)result.chartNote=lifecycle.contextNote||lifecycle.detail;
 }
 const previous=input.previousPlan;
 result.previousPlan=previous&&Number(previous.signal?.id)!==Number(s.scenario_id||s.id)?previousPlan(previous,lang):null;
 const matchingRecord=issued?(tr.signal_id==null||Number(tr.signal_id)===Number(s.id)):result.paperLifecycle?.recordMatches;
 if(recorded&&matchingRecord){
  const showTracking=issued||Boolean(result.paperLifecycle?.verified||result.paperLifecycle?.originalFeedVerified||result.paperLifecycle?.closedEventsVerified);
  const status=result.paperLifecycle?.contextNote&&!showTracking
   ?result.paperLifecycle.status:labels[tr.status]||t('وضعیت پیگیری مشخص نیست','Tracking status unknown');
  result.recordedPlan={reference:result.reference,phase,status,
   registeredAt:result.issuedAt,closedAt:result.endAt,showTracking,
   readOnly:phase==='closed'||phase==='unknown'||result.stale||!showTracking||(!issued&&(phase==='pending'||Boolean(result.paperLifecycle?.contextNote)))};
 }
 return result;
}
function chartRange(base,signal,include){
 if(!include||!signal)return base;
 const values=[signal.entry,signal.stop,signal.tp1,signal.tp2,signal.tp3].map(Number).filter(v=>Number.isFinite(v)&&v>0);
 if(!values.length)return base;
 if(base?.priceRange)values.push(base.priceRange.minValue,base.priceRange.maxValue);
 return {...(base||{}),priceRange:{minValue:Math.min(...values),maxValue:Math.max(...values)}};
}
function recordedModelNote(signal,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa;
 let model=signal.ai_payload;
 if(typeof model==='string'){try{model=JSON.parse(model);}catch{model=null;}}
 if(!model||typeof model!=='object')return t('جزئیات مدل در زمان ثبت این طرح موجود نیست؛ تحلیل تازه جایگزین سابقه نمی‌شود.','The recorded model assessment is unavailable; fresh analysis does not replace history.');
 const side=model.signal,parts=[];
 if(['LONG','SHORT'].includes(side))parts.push(t(`مدل داخلی هنگام ثبت: ${side==='LONG'?'خرید':'فروش'}${side!==signal.side?'؛ مخالف جهت این طرح':''}.`,`Internal model at registration: ${side==='LONG'?'BUY':'SELL'}${side!==signal.side?'; opposed this plan’s direction':''}.`));
 else if(side==='WAIT')parts.push(t('مدل داخلی هنگام ثبت: WAIT.','Internal model at registration: WAIT.'));
 const confidence=Number(model.confidence),threshold=Number(model.min_confidence??model.validation?.min_confidence);
 if(model.confidence!=null&&Number.isFinite(confidence)&&confidence>=0&&confidence<=1)parts.push(t(`Confidence جهت مدل: ${(confidence*100).toFixed(1)}٪${Number.isFinite(threshold)&&threshold>0&&threshold<=1?`؛ حد لازم ${(threshold*100).toFixed(1)}٪`:''}؛ این درصد، احتمال سود معامله نیست.`,`Model direction Confidence: ${(confidence*100).toFixed(1)}%${Number.isFinite(threshold)&&threshold>0&&threshold<=1?`; required ${(threshold*100).toFixed(1)}%`:''}; this is not trade win probability.`));
 if(model.gates?.confidence===false)parts.push(t('Confidence مدل به حد لازم نرسیده بود.','Model Confidence was below the required threshold.'));
 if(model.gates?.validation===false)parts.push(t('Validation مدل تأیید نشده بود.','Model Validation had not passed.'));
 if(model.gates?.regime===false)parts.push(t('Market Regime مورد تأیید مدل نبود.','The model did not approve the Market Regime.'));
 if(!parts.length)parts.push(t('علت کامل تأیید نشدن در سابقهٔ این طرح موجود نیست.','The full reason for withholding approval is unavailable in this plan’s record.'));
 return parts.join(' ');
}
function markerTime(signal,candles,frameSeconds=0){
 // A setup exists only after confirmation closes AND the server records it.
 // anchored_at is the confirmation candle OPEN, never the publication time.
 const available=Math.max(timestamp(signal?.signal_time),timestamp(signal?.created_at))/1000;
 if(!Number.isFinite(available)||available<=0)return null;
 const frame=String(signal?.timeframe||'');
 const seconds=Number(frameSeconds)||(/^(D|1D)$/i.test(frame)?86400:/^\d+(m)?$/.test(frame)?parseInt(frame,10)*60:0);
 const bar=candles.find(bar=>Number(bar.time)<=available&&available<Number(bar.time)+seconds);
 return bar?Number(bar.time):null;
}
function entryMarker(signal,candles,frameSeconds=0){
 const time=markerTime(signal,candles,frameSeconds),value=Number(signal?.entry);
 return time!==null&&Number.isFinite(value)&&value>0?{time,value}:null;
}
function focusRange(signal,candles,frameSeconds=0){
 const time=markerTime(signal,candles,frameSeconds);if(time===null)return null;
 const index=candles.findIndex(bar=>Number(bar.time)===time);
 return {from:Math.max(-2,index-18),to:Math.min(candles.length+5,Math.max(index+25,index+Number(signal.max_hold_bars||0)))};
}
const api={describe,approvalEvidence,entryWindow,timestamp,chartRange,markerTime,entryMarker,focusRange,recordedModelNote,planProgress,previousPlan,completionReason,spacingSummary,previewGeometryAllowed,stopReferenceSummary,targetHorizonSummary,paperLifecycle};
if(typeof module==='object'&&module.exports)module.exports=api;
root.ArashSignalSummary=api;
})(typeof window!=='undefined'?window:globalThis);
