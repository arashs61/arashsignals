
/* Source: /static/market-clock.js */
(() => {
  const sessions = [
    { id:'sydney', fa:'سیدنی', en:'Sydney', zone:'Australia/Sydney', start:8*60, end:17*60 },
    { id:'tokyo', fa:'توکیو', en:'Tokyo', zone:'Asia/Tokyo', start:9*60, end:18*60 },
    { id:'london', fa:'لندن', en:'London', zone:'Europe/London', start:8*60, end:17*60 },
    { id:'newyork', fa:'نیویورک', en:'New York', zone:'America/New_York', start:8*60, end:17*60 }
  ];
  const formatters = new Map();
  let schedule = null, scheduleKey = '';
  const lang = () => window.ArashI18n?.language?.() === 'en' ? 'en' : 'fa';
  const tr = (fa,en) => lang() === 'en' ? en : fa;
  const formatter = zone => {
    if (!formatters.has(zone)) formatters.set(zone,new Intl.DateTimeFormat('en-US',{timeZone:zone,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
    return formatters.get(zone);
  };
  function zoned(date,zone){
    const p=Object.fromEntries(formatter(zone).formatToParts(date).filter(x=>x.type!=='literal').map(x=>[x.type,x.value]));
    return { weekday:p.weekday, minute:Number(p.hour)*60+Number(p.minute) };
  }
  const weekdayOpen = day => !['Sat','Sun'].includes(day);
  const sessionOpen = (date,s) => { const z=zoned(date,s.zone); return weekdayOpen(z.weekday)&&z.minute>=s.start&&z.minute<s.end; };
  function fxOpen(date){
    const z=zoned(date,'America/New_York');
    if(z.weekday==='Sat') return false;
    if(z.weekday==='Sun') return z.minute>=17*60;
    if(z.weekday==='Fri') return z.minute<17*60;
    return true;
  }
  function usCashOpen(date){ const z=zoned(date,'America/New_York'); return weekdayOpen(z.weekday)&&z.minute>=570&&z.minute<960; }
  function nextChange(from,predicate,wantState=null){
    const initial=predicate(from), wanted=wantState===null?!initial:wantState;
    let low=new Date(from), high=null;
    for(let i=1;i<=8*24*4;i++){ const probe=new Date(from.getTime()+i*15*60000); if(predicate(probe)===wanted){high=probe;break;} low=probe; }
    if(!high) return null;
    while(high-low>60000){ const mid=new Date((high.getTime()+low.getTime())/2); if(predicate(mid)===wanted) high=mid; else low=mid; }
    return high;
  }
  function nextSessionStart(now,s){
    let cursor=now;
    if(sessionOpen(cursor,s)){ const close=nextChange(cursor,d=>sessionOpen(d,s),false); if(!close)return null; cursor=new Date(close.getTime()+60000); }
    return nextChange(cursor,d=>sessionOpen(d,s),true);
  }
  function assetClass(symbol=''){
    const s=symbol.toUpperCase();
    if(/BINANCE|BYBIT|COINBASE|USDT|BTC|ETH|SOL|XRP|DOGE|ADA|BNB/.test(s)) return 'crypto';
    if(/NASDAQ|NDX|SPX|SP500|DJI|DOW|US30|US100/.test(s)) return 'index';
    if(/XAU|XAG|WTI|BRENT|USOIL|UKOIL/.test(s)) return 'cfd';
    return 'fx';
  }
  function buildSchedule(now,ctx){
    const active=sessions.filter(s=>sessionOpen(now,s));
    const endings=active.map(s=>({s,at:nextChange(now,d=>sessionOpen(d,s),false)})).filter(x=>x.at);
    const starts=sessions.map(s=>({s,at:nextSessionStart(now,s)})).filter(x=>x.at).sort((a,b)=>a.at-b.at);
    const kind=assetClass(ctx.symbol), marketPredicate=kind==='index'?usCashOpen:fxOpen;
    const marketOpen=kind==='crypto'?true:marketPredicate(now);
    const marketTransition=kind==='crypto'?null:nextChange(now,marketPredicate,!marketOpen);
    return { active,endings,starts,kind,marketOpen,marketTransition };
  }
  const pad=n=>String(n).padStart(2,'0');
  function duration(ms){
    if(!Number.isFinite(ms)||ms<0)return '—';
    const total=Math.max(0,Math.floor(ms/1000)),d=Math.floor(total/86400),h=Math.floor(total%86400/3600),m=Math.floor(total%3600/60),s=total%60;
    return `${d?`${d}${tr('ر','d')} `:''}${pad(h)}:${pad(m)}:${pad(s)}`;
  }
  function candleRemaining(timeframe,now){
    const table={1:60,5:300,15:900,30:1800,45:2700,60:3600,120:7200,240:14400,480:28800,960:57600,D:86400,'2D':172800,'3D':259200,'4D':345600,'16D':1382400};
    const seconds=table[String(timeframe).toUpperCase()]||300, epoch=Math.floor(now.getTime()/1000);
    return (seconds-epoch%seconds)*1000;
  }
  function set(id,value,state=''){
    const el=document.getElementById(id); if(!el)return; el.textContent=value;
    const box=el.closest('.marketClockItem'); if(box){box.classList.remove('good','warn','bad');if(state)box.classList.add(state);}
  }
  function render(){
    const ctx=window.ArashMarketClockContext?.()||{symbol:'',timeframe:'5',lastDataAt:0,exact:false};
    const now=new Date(), key=`${ctx.symbol}|${Math.floor(now.getTime()/60000)}`;
    if(!schedule||scheduleKey!==key){schedule=buildSchedule(now,ctx);scheduleKey=key;}
    const local=new Intl.DateTimeFormat(lang()==='en'?'en-GB':'fa-IR',{hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(now);
    const utc=new Intl.DateTimeFormat('en-GB',{timeZone:'UTC',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(now);
    set('marketLocalTime',local); set('marketUtcTime',`${utc} UTC`);
    const names=schedule.active.map(s=>lang()==='en'?s.en:s.fa);
    const overlap=schedule.active.some(s=>s.id==='london')&&schedule.active.some(s=>s.id==='newyork');
    set('marketSessions',names.length?`${overlap?'⚡ ':''}${names.join(' + ')}`:tr('بین سشن‌های اصلی','Between major sessions'),names.length?'good':'warn');
    const ending=schedule.endings.sort((a,b)=>a.at-b.at)[0];
    set('sessionCloseCountdown',ending?`${duration(ending.at-now)} · ${lang()==='en'?ending.s.en:ending.s.fa}`:'—',ending?'good':'warn');
    const next=schedule.starts[0];
    set('nextSessionCountdown',next?`${lang()==='en'?next.s.en:next.s.fa} · ${duration(next.at-now)}`:'—');
    if(schedule.kind==='crypto') set('marketState',tr('بازار ۲۴/۷ باز','24/7 market open'),'good');
    else set('marketState',schedule.marketOpen?`${tr('باز · بسته‌شدن در','Open · closes in')} ${duration(schedule.marketTransition-now)}`:`${tr('بسته · بازشدن در','Closed · opens in')} ${duration(schedule.marketTransition-now)}`,schedule.marketOpen?'good':'bad');
    set('marketCandleClose',duration(candleRemaining(ctx.timeframe,now)));
    const age=ctx.lastDataAt?now.getTime()-ctx.lastDataAt:Infinity, stale=age>30000;
    const quoteAge=ctx.lastDataAt?`${duration(age)} ${tr('قبل','ago')}${ctx.exact?'':` · ${tr('نیازمند بررسی','needs review')}`}`:tr('هنوز دریافت نشده','Not received yet');
    set('marketQuoteAge',`${ctx.displayMode==='tradingview'?tr('دادهٔ تحلیل سایت: ','Site analysis data: '):''}${quoteAge}`,ctx.lastDataAt?(stale?'bad':ctx.exact?'good':'warn'):'bad');
    const note=document.getElementById('marketScheduleNote');
    if(note){
      const scheduleText=schedule.kind==='crypto'?tr('رمزارز ۲۴/۷ است؛ سشن‌ها فقط دوره‌های نقدشوندگی جهانی را نشان می‌دهند.','Crypto trades 24/7; sessions indicate global liquidity periods only.') : schedule.kind==='cfd'?tr('ساعات فلزات، نفت و CFD تقریبی است؛ ساعت دقیق توقف روزانه را در مشخصات کارگزار بررسی کنید.','Metals, oil and CFD hours are approximate; verify the daily pause with your broker.') : schedule.kind==='index'?tr('زمان شاخص بر اساس بازار نقدی آمریکا است؛ ساعات CFD کارگزار می‌تواند متفاوت باشد.','Index time follows the US cash market; broker CFD hours may differ.') : tr('زمان بازار ارز بر پایه هفته معاملاتی نیویورک محاسبه شده است.','FX hours follow the New York trading week.');
      const sourceText=ctx.displayMode==='tradingview'?tr('سن قیمت مربوط به آخرین دادهٔ تحلیل سایت است؛ تازگی و تأخیر چارت TradingView را داخل همان چارت ببینید.','Quote age refers to the latest site analysis data; check TradingView chart freshness and delays inside its chart.'):'';
      note.textContent=`${scheduleText} ${sourceText} ${tr('این نوار فقط راهنمای زمان و تازگی داده است و سیگنال خرید یا فروش محسوب نمی‌شود.','This bar only explains timing and data freshness; it is not a buy or sell signal.')}`;
    }
  }
  function openHelp(){
    if(window.ArashWorkspace){location.href=window.ArashWorkspace.link('/guide');return;}
    const dialog=document.getElementById('helpDialog');
    if(!dialog)return;
    if(!dialog.open) dialog.showModal();
    requestAnimationFrame(()=>document.getElementById('marketClockHelpSection')?.scrollIntoView({behavior:'smooth',block:'start'}));
  }
  function boot(){
    render();
    setInterval(render,1000);
    document.getElementById('marketClockHelp')?.addEventListener('click',openHelp);
    document.addEventListener('arash-language-change',()=>{scheduleKey='';render();});
  }
  document.readyState==='loading'?document.addEventListener('DOMContentLoaded',boot):boot();
})();

;

/* Source: /static/intelligence-ui.js */
/* Measured learning/operation state; never invents an intelligence score. */
(function(root){'use strict';
 const obj=x=>x&&typeof x==='object'&&!Array.isArray(x)?x:{};
 const present=x=>x!==null&&x!==undefined&&x!==''&&Number.isFinite(Number(x));
 function describe(lab,lang='fa'){
  const t=(fa,en)=>lang==='en'?en:fa,p=obj(lab?.intelligence),schedule=obj(lab?.schedule),quality=obj(lab?.runtime_quality),model=obj(p.model),learn=obj(p.learning),errors=obj(p.error_analysis),budget=obj(schedule.budget),today=obj(quality.utc_day);
  const fmt=(x,d=0)=>present(x)?Number(x).toLocaleString(lang==='en'?'en-GB':'fa-IR',{maximumFractionDigits:d}):'—';
  const pct=x=>present(x)?fmt(Number(x)*100,1)+'%':'—';
  const when=x=>present(x)&&Number(x)>0?new Intl.DateTimeFormat(lang==='en'?'en-GB':'fa-IR',{timeZone:'Asia/Tehran',dateStyle:'short',timeStyle:'short'}).format(new Date(Number(x)*1000)):'—';
  const states={model_quality_not_passed:t('مدل اجرا شده؛ کیفیت ورود تأیید نشده','Model is running; entry quality is not approved'),collecting_prospective_evidence:t('در حال تکمیل شواهد عملکرد','Collecting performance evidence'),evidence_ready_for_review:t('شواهد برای بررسی کیفیت آماده است','Evidence is ready for quality review'),review_scheduled:t('بررسی عددی در صف است','Numerical review is scheduled'),awaiting_authoritative_analysis:t('در انتظار تحلیل معتبر همین بازار','Waiting for trusted analysis for this market'),waiting_for_exact_observation:t('مشاهدهٔ معتبر تازه لازم است','A fresh exact observation is needed'),unavailable:t('گزارش وضعیت دریافت نشد','Status report is unavailable')};
  const failures={numeric_model_unavailable:t('مدل عددی محاسبه نشده','Numerical model unavailable'),direction_confidence_or_edge_below_policy:t('Confidence یا فاصلهٔ احتمال جهت‌ها کافی نیست','Direction Confidence or probability edge is insufficient'),held_out_validation_not_passed:t('Validation قبول نشده','Validation did not pass'),held_out_quality_target_not_supported:t('هدف کیفیت با نمونهٔ مستقل تأیید نشده','Independent samples do not support the quality target'),causal_baseline_not_beaten:t('برتری نسبت به Baseline تأیید نشده','Improvement over the Baseline is unproven'),regime_not_admitted:t('Market Regime پذیرفته نشده','Market Regime is not admitted'),insufficient_independent_audit:t('نمونهٔ مستقل Audit کافی نیست','Too few independent Audit samples'),insufficient_admitted_audit:t('نمونهٔ مستقل پذیرفته‌شده کافی نیست','Too few independently admitted samples'),net_expectancy_not_supported:t('Expectancy خالص تأیید نشده','Net Expectancy is unsupported'),unstable_chronological_blocks:t('نتیجه در دوره‌های زمانی پایدار نیست','Results are unstable across time periods'),technical_baseline_improvement_unproven:t('برتری نسبت به روش فنی ساده تأیید نشده','Improvement over the technical Baseline is unproven'),probability_baseline_improvement_unproven:t('احتمال‌ها از Baseline بهتر نشده‌اند','Probabilities have not beaten the Baseline'),profit_factor_not_supported:t('Profit Factor کافی نیست','Profit Factor is insufficient')};
  const named=values=>(Array.isArray(values)?values:[]).map(code=>failures[code]||t('شواهد کیفیت هنوز کامل نیست','Quality evidence remains incomplete')).filter((v,i,a)=>a.indexOf(v)===i);
  const reasons=named(model.quality_failures),target=obj(model.held_out_quality_target),refresh=obj(learn.refresh_eligibility),clusters=obj(errors.error_clusters);
  let status=states[p.state]||t('وضعیت مدل و یادگیری در حال آماده‌شدن است','Model and learning status is being prepared');
  if(p.review_stale||p.observation_stale)status+=t('؛ گزارش فعلی قدیمی است','; this report is stale');
  const modelText=Object.keys(model).length?t(`جهت مدل: ${model.signal||'—'}؛ Confidence ${pct(model.confidence)}؛ حد لازم ${pct(model.minimum_confidence)}. نمونهٔ جهت‌دار Audit: ${fmt(target.samples)} از حداقل ${fmt(target.minimum_samples)}.`,`Model direction: ${model.signal||'—'}; Confidence ${pct(model.confidence)}; required ${pct(model.minimum_confidence)}. Directional Audit samples: ${fmt(target.samples)} of at least ${fmt(target.minimum_samples)}.`):t('پس از تحلیل معتبر، وضعیت واقعی مدل اینجا ثبت می‌شود.','A trusted analysis will populate the model state here.');
  const trainingText=present(learn.dataset_bars)?t(`آرشیو آموزش: ${fmt(learn.dataset_bars)} کندل؛ ${learn.research_approved===true?'مدل پیشنهادی شروط پژوهشی را گذرانده؛ فعال‌سازی جداگانه بررسی می‌شود':'مدل پیشنهادی هنوز شروط پژوهشی را نگذرانده است'}.`,`Training archive: ${fmt(learn.dataset_bars)} candles; ${learn.research_approved===true?'the challenger passed research checks; activation is reviewed separately':'the challenger has not passed research checks yet'}.`):t('وضعیت آرشیو و آموزش هنوز گزارش نشده است.','Archive and training status has not been reported yet.');
  const attrition=obj(obj(model.audit_diagnostics).attrition);
  const auditText=present(attrition.audit_rows)?t(`از ${fmt(attrition.audit_rows)} ردیف Audit، ${fmt(attrition.independent_rows)} روی فاصلهٔ زمانی ارزیابی بودند؛ WAIT: ${fmt(attrition.excluded_wait)}، Confidence ناکافی: ${fmt(attrition.excluded_low_confidence)}، فاصلهٔ احتمال ناکافی: ${fmt(attrition.excluded_low_edge)}؛ واجد شرایط جهت‌دار: ${fmt(attrition.eligible_directional_predictions)}. این شمارنده با پنجرهٔ مدل دوباره محاسبه می‌شود و تعداد تجمعی Forward نیست.`,`Of ${fmt(attrition.audit_rows)} Audit rows, ${fmt(attrition.independent_rows)} were on the horizon-spaced schedule; WAIT: ${fmt(attrition.excluded_wait)}, low Confidence: ${fmt(attrition.excluded_low_confidence)}, low probability edge: ${fmt(attrition.excluded_low_edge)}; eligible directional forecasts: ${fmt(attrition.eligible_directional_predictions)}. This rolling count is recalculated and is not cumulative Forward evidence.`):'';
  const windowText=present(model.model_input_candles)?t(`ورودی واقعی مدل جهت: ${fmt(model.model_input_candles)} کندل؛ نمونهٔ آموزش قابل استفاده: ${fmt(model.training_samples)}. آرشیو پژوهشی و Audit مدل جهت جدا هستند.`,`Actual direction-model input: ${fmt(model.model_input_candles)} candles; usable training rows: ${fmt(model.training_samples)}. The research archive and direction-model Audit are separate.`):'';
  const researchReasons=named(learn.approval_failures).slice(0,4);
  const refreshText=refresh.eligible===true?t('دادهٔ لازم برای پژوهش تازه آماده است؛ اجرای بعدی تابع صف و سقف آموزش است.','Evidence for fresh research is ready; queue and training limits govern its next run.'):present(refresh.remaining_new_closed_bars)?t(`برای آموزش بعدی ${fmt(refresh.remaining_new_closed_bars)} کندل بستهٔ تازه لازم است. تغییر هر کندل، یک آموزش تکراری نمی‌سازد.`,`The next refresh needs ${fmt(refresh.remaining_new_closed_bars)} more closed bars. Each new candle does not launch a duplicate training job.`):t('شرط آموزش بعدی از تازگی داده و نتایج مشخص‌شده تعیین می‌شود.','New data and mature outcomes determine refresh eligibility.');
  const errorText=Number(errors.samples)>0?t(`خطاهای جهت از ${fmt(errors.samples)} پیش‌بینی با نتیجهٔ مشخص بررسی شده‌اند؛ جهت مخالف: ${fmt(clusters.directional_reversal)}؛ پیش‌بینی حرکت در بازار خنثی: ${fmt(clusters.direction_predicted_but_wait_realized)}.`,`Direction errors were reviewed across ${fmt(errors.samples)} realized forecasts: reversals ${fmt(clusters.directional_reversal)}; predicted movement when WAIT occurred ${fmt(clusters.direction_predicted_but_wait_realized)}.`):t('برای تشخیص خطا، منتظر مشخص‌شدن نتیجهٔ پیش‌بینی‌های ثبت‌شده هستیم.','Error analysis awaits realized outcomes for recorded forecasts.');
  const budgetText=present(budget.user_limit)?t(`مصرف امروز حساب: ${fmt(budget.user_used)} از ${fmt(budget.user_limit)}؛ باقی‌مانده ${fmt(budget.user_remaining)}. ${fmt(budget.priority_reserve)} درخواست برای بررسی‌های اولویت‌دار کنار گذاشته می‌شود.`,`Account use today: ${fmt(budget.user_used)} of ${fmt(budget.user_limit)}; ${fmt(budget.user_remaining)} remain. Routine pacing preserves ${fmt(budget.priority_reserve)} requests for priority reviews.`):t('وضعیت سهمیه هنوز دریافت نشده است.','Budget status is not available yet.');
  const next=t(`زمان بعدی بررسی سهمیه/نوبت: ${when(schedule.next_due_at)} تهران. بررسی ورود آماده و درخواست دستی در همان سقف اولویت دارند.`,`Next slot/budget check: ${when(schedule.next_due_at)} Tehran. Ready-entry and manual reviews take priority within the same caps.`);
  const runtimeText=present(today.runs)?t(`اجرای واقعی امروز در این بازار: ${fmt(today.states?.complete??0)} کامل، ${fmt(today.states?.error??0)} ناموفق؛ ${fmt(today.total_physical_calls)} درخواست واقعی. ${fmt(today.current_revision_runs)} اجرا با پروتکل فعلی.`,`Actual reviews today for this market: ${fmt(today.states?.complete??0)} complete, ${fmt(today.states?.error??0)} failed; ${fmt(today.total_physical_calls)} physical requests. ${fmt(today.current_revision_runs)} runs use the current protocol.`):t('آمار اجرای واقعی AI هنوز گزارش نشده است.','Actual AI execution metrics are not yet available.');
  const conditions=(Array.isArray(p.conditions)?p.conditions:[]).filter(c=>['numeric_probability_calibration_samples','confirmed_forward_closed_sample'].includes(c.code)).map(c=>({met:c.met===true,text:c.code==='numeric_probability_calibration_samples'?t(`Calibration جهت: ${fmt(c.current)} از ${fmt(c.minimum)} نمونه.`,`Direction Calibration: ${fmt(c.current)} of ${fmt(c.minimum)} samples.`):t(`Forward تأییدشده: ${fmt(c.current)} از ${fmt(c.minimum)} نتیجهٔ بسته برای ارزیابی.`,`Confirmed Forward: ${fmt(c.current)} of ${fmt(c.minimum)} closed outcomes for evaluation.`)}));
  return {title:t('وضعیت مدل، یادگیری و مصرف AI','Model, learning and AI operation'),status,modelText,reasons,auditText,windowText,trainingText,researchReasons,refreshText,errorText,budgetText,next,runtimeText,conditions,
   meaning:t('PAPER نوع پیگیری نتیجه است؛ به معنی خاموش‌بودن AI نیست. Confidence جهت، Win Rate معامله نیست. ناظر عددی خطاها را بررسی می‌کند؛ چهار نقش AI همان News، Research، Critic و Coordinator هستند.','PAPER describes outcome tracking; it does not mean AI is disabled. Direction Confidence is not trade Win Rate. A numerical supervisor reviews errors; the four AI roles remain News, Research, Critic and Coordinator.')};
 }
 const api={describe};root.ArashIntelligence=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/research-evidence.js */
/* Render measured research, separately from entry approval. No network or AI calls. */
(function(root){
 'use strict';
 function describe(value,language='fa',scope){
  const en=language==='en',t=(fa,eng)=>en?eng:fa,n=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(en?'en-US':'fa-IR',{maximumFractionDigits:5}):'—';
  const title=t('آزمایش مدل‌ها و اثر بررسی‌ها','Model experiments and review measurements');
  if(!value||scope&&(value.symbol!==scope.symbol||value.timeframe!==scope.frame))return {title,lines:[t('در انتظار گزارش همین ارز و تایم‌فریم.','Awaiting a report for this exact market and timeframe.')]};
  const lines=[t('این بخش نتیجهٔ پژوهش را نشان می‌دهد؛ مجوز ورود یا درصد سود تضمینی نیست.','Research evidence; this is not entry approval or a guaranteed profit percentage.')];
  const d=value.direction||{},o=value.outcome||{},c=value.calendar||{},g=value.gate_impact||{},a=g.context_ablation||{},news=value.news_semantics||{};
  if(d.available){
   const b=d.arms?.['5000']?.metrics||{},ch=d.arms?.['12000']?.metrics||{};
   lines.push(t(`آزمون تاریخی ۵۰۰۰ / ۱۲۰۰۰ کندل: Log Loss برابر ${n(b.log_loss)} / ${n(ch.log_loss)}؛ مقدار کمتر بهتر است. این معیار Win Rate معامله نیست.`,`Historical 5,000 / 12,000-bar test: Log Loss ${n(b.log_loss)} / ${n(ch.log_loss)}; lower is better. This is not trade Win Rate.`));
   lines.push(t(`پیش‌بینی جهت‌دار مستقل با شروط ثابت: ${n(b.independent_directional_predictions)} / ${n(ch.independent_directional_predictions)}. مدل اصلی خودکار عوض نشده است.`,`Independent directional forecasts passing fixed thresholds: ${n(b.independent_directional_predictions)} / ${n(ch.independent_directional_predictions)}. No automatic model replacement.`));
  }else lines.push(t('مقایسهٔ پنجرهٔ آموزش: برای منبع فعلی این بازار گزارش منطبق نداریم.','Training-window comparison: no matching experiment for the current market source.'));
  if(o.available){
   const b=o.baseline||{},ch=o.challenger||{},bm=b.selected_metrics||{},cm=ch.selected_metrics||{};
   lines.push(t(`مدل نتیجهٔ معامله، روی ${n(o.independent_audit_samples)} نمونهٔ مستقل Audit: Log Loss مدل فعلی ${n(b.log_loss)}، مدل پیشنهادی ${n(ch.log_loss)}.`,`Trade-outcome model on ${n(o.independent_audit_samples)} independent Audit samples: baseline Log Loss ${n(b.log_loss)}, challenger ${n(ch.log_loss)}.`));
   lines.push(t(`معاملات انتخاب‌شده با شرط ثابت: ${n(bm.samples)} / ${n(cm.samples)}؛ Win Rate: ${bm.samples?n(bm.win_rate*100)+'٪':'نامعلوم'} / ${cm.samples?n(cm.win_rate*100)+'٪':'نامعلوم'}. برتری و سوددهی برای اجرای واقعی تأیید نشده است.`,`Trades selected by fixed thresholds: ${n(bm.samples)} / ${n(cm.samples)}; Win Rate: ${bm.samples?n(bm.win_rate*100)+'%':'unknown'} / ${cm.samples?n(cm.win_rate*100)+'%':'unknown'}. Superiority and live profitability are unverified.`));
  }else lines.push(t('مدل پیشنهادی نتیجهٔ معامله: گزارش منطبق هنوز آماده نیست.','Trade-outcome challenger: a matching report is not ready yet.'));
  if(d.available||o.available)lines.push(t('دادهٔ تاریخی قبلاً بررسی شده؛ این نتایج تأیید مستقل تازه یا Forward نیستند.','This historical archive was previously inspected; these results are not fresh independent confirmation or Forward evidence.'));
  lines.push(c.available?t(`تقویم رسمی FOMC: ${(c.events||[]).map(e=>e.start_date+' تا '+e.end_date).join(' · ')}؛ ساعت انتشار در این منبع مشخص نیست.`,`Official FOMC calendar: ${(c.events||[]).map(e=>e.start_date+' to '+e.end_date).join(' · ')}; the release hour is unspecified in this source.`):t('تقویم FOMC: دادهٔ رسمی تازه در دسترس نیست؛ وضعیت نامعلوم است.','FOMC calendar: fresh official data unavailable; status is unknown.'));
  if(news.revision)lines.push(t(`تفکیک خبر و دارایی: ${n(news.direct_risks)} رخداد مستقیم، ${n(news.uncertain_relationships)} رابطهٔ نامشخص. این دسته‌بندی بر پایهٔ قواعد عنوان خبر است و جایگزین News Gate نشده است.`,`News/entity classification: ${n(news.direct_risks)} direct risks, ${n(news.uncertain_relationships)} uncertain relations. Headline rules; the native News Gate is unchanged.`));
  lines.push(t(`ثبت Forward اثر بررسی‌ها: ${n(g.frozen_observations)} طرح، ${n(g.qualified_closed_outcomes)} نتیجهٔ بسته‌شده و مستقل قابل استفاده. نبود نظر با مخالفت برابر نیست.`,`Prospective review measurements: ${n(g.frozen_observations)} frozen plans, ${n(g.qualified_closed_outcomes)} usable independent closed outcomes. Missing review does not mean rejection.`));
  if(g.groups)for(const [key,labelFa,labelEn] of [['technical','تحلیل فنی','Technical'],['model','مدل داخلی','Internal model'],['news','خبر','News'],['agents','ایجنت‌ها','Agents'],['final_selection','انتخاب نهایی','Final selection']]){
   const group=g.groups[key]||{};
   lines.push(t(`${labelFa}: عبور ${n(group.PASS?.observations)}، رد ${n(group.REJECT?.observations)}، نامعلوم ${n(group.UNKNOWN?.observations)}، اجرا نشده ${n(group.NOT_REACHED?.observations)}.`,`${labelEn}: pass ${n(group.PASS?.observations)}, reject ${n(group.REJECT?.observations)}, unknown ${n(group.UNKNOWN?.observations)}, not reached ${n(group.NOT_REACHED?.observations)}.`));
  }
  if(g.agent_role_groups)for(const [key,fa,enName] of [['news','ایجنت خبر','News agent'],['research','ایجنت پژوهش','Research agent'],['critic','ایجنت منتقد','Critic agent'],['coordinator','ایجنت هماهنگ‌کننده','Coordinator agent']]){
   const group=g.agent_role_groups[key]||{},p=group.PASS?.metrics||{},r=group.REJECT?.metrics||{};
   lines.push(t(`${fa}: نتیجه‌های مستقل همراه با موافقت ${n(p.samples)}، میانگین Net R ${n(p.expectancy_r)}؛ همراه با مخالفت ${n(r.samples)}، میانگین Net R ${n(r.expectancy_r)}. این مقایسه اثر علّی یا سود حساب نیست.`,`${enName}: independent supported outcomes ${n(p.samples)}, mean Net R ${n(p.expectancy_r)}; opposed outcomes ${n(r.samples)}, mean Net R ${n(r.expectancy_r)}. This is not causal impact or account profit.`));
  }
  lines.push(a.available?t(`آزمون Funding/OI روی Forward انجام شد؛ تغییر مجموع Net R در فرصت‌های مشترک: ${n(a.paired_opportunity_net_r_delta)}. این اختلاف اثبات سود آینده نیست.`,`Funding/OI Forward ablation completed; paired opportunity Net R delta: ${n(a.paired_opportunity_net_r_delta)}. This does not prove future profit.`):t(`آزمون Funding/OI: ${n(a.mature_complete_cases)} نتیجه با دادهٔ کامل؛ منتظر حداقل ۶۰ Train، ۲۰ Calibration و ۳۰ Audit در بازه‌های جدا هستیم.`,`Funding/OI ablation: ${n(a.mature_complete_cases)} mature complete cases; awaiting at least 60 Train, 20 Calibration and 30 Audit samples in separate periods.`));
  lines.push(t('BTC و Spread بدون ثبت معتبر زمان دریافت وارد آزمون نمی‌شوند. نظر دیرهنگام AI به ورود قبلی نسبت داده نمی‌شود.','BTC and Spread need valid receipt-time observations before inclusion. Late AI opinions are not credited with earlier entries.'));
  return {title,lines};
 }
 function render(container,value,language,scope){
  if(!container)return;const v=describe(value,language,scope),doc=container.ownerDocument;
  let details=container.querySelector('details');
  if(!details){details=doc.createElement('details');details.className='agentLabTrace';const summary=doc.createElement('summary'),body=doc.createElement('div');details.append(summary,body);container.append(details);}
  details.firstElementChild.textContent=v.title;const body=details.lastElementChild;body.replaceChildren();
  for(const line of v.lines){const p=doc.createElement('p');p.textContent=line;body.append(p);}
 }
 const api={describe,render};root.ArashResearch=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/hybrid-engine.js */
/* Read-only description of the current hybrid engine and matched experiments. */
(function(root){
'use strict';
const object=v=>v&&typeof v==='object'&&!Array.isArray(v)?v:{};
const finite=v=>typeof v==='number'&&Number.isFinite(v)?v:null;
const number=v=>finite(v)===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:3});
const count=v=>Number.isInteger(v)&&v>=0?v:null;
const percentage=v=>finite(v)!==null&&v>=0&&v<=1?number(100*v):'—';
function matchingResearch(context,scope,parent){
 const engine=object(scope.engine),frame=scope.timeframe||scope.frame;
 if(context.symbol!==scope.symbol||String(context.timeframe)!==String(frame))return false;
 const source=engine.source_id||parent.source_id,provider=engine.provider_key||parent.provider;
 if(source&&context.source_id!==source||provider&&context.provider!==provider)return false;
 return !['configuration_id','recipe_id'].some(key=>engine[key]&&context[key]&&engine[key]!==context[key]);
}
function describeEntryHistory(lines,lab,scope,parent,t){
 const report=object(lab.research_upgrades?.entry_path_comparison),context=object(report.context);
 if(!report.status||!matchingResearch(context,scope,parent))return;
 const budget=finite(scope.engine?.execution_costs?.model_budget_bps),cost=finite(report.round_trip_cost_bps);
 if(budget!==null&&cost!==budget)return;
 lines.push(t('مقایسهٔ مدل ورود با هدف TP پیش از SL و سود خالص، روی بخش زمانی جدا از دادهٔ آموزش انجام شده است. این Backtest قیمت‌محور روی آرشیو قبلاً بررسی‌شده است؛ Forward تازه یا عملکرد کامل سایت نیست.','Entry models targeting TP before SL and net profit were compared on a time period separate from fitting. This price-only Backtest uses an already-inspected archive; it is not fresh Forward or the full site policy.'));
 if(report.status!=='completed'){
  lines.push(t('مقایسهٔ مدل ورود کامل نشده است؛ نتیجهٔ نهایی یا برتری اعلام نمی‌شود.','The entry-model comparison is incomplete; no final result or superiority is reported.'));return;
 }
 lines.push(t('مدل پایهٔ مقایسه از خانوادهٔ مدل قبلی است و با برچسب‌های همین مطالعه دوباره آموزش می‌بیند؛ لزوماً همان نسخهٔ فعال سایت نیست.','The comparison baseline model uses the existing model family, retrained on this study’s labels; it is not necessarily the active production artifact.'));
 if(report.entry_execution_delay_bars===1)lines.push(t('ورود آزمون، Open یک کندل پس از زمان تصمیم است؛ Entry، SL و TP طرح ثابت می‌مانند.','Test entry uses the Open one candle after decision time; the plan’s Entry, SL and TP levels remain fixed.'));
 if(cost===null||cost<0){
  lines.push(t('هزینهٔ فرضی این مقایسه مشخص نیست؛ نتیجهٔ سود و زیان مدل‌های ورود نمایش داده نمی‌شود.','The comparison cost assumption is unknown; entry-model profit and loss results are withheld.'));return;
 }
 if(cost!==null)lines.push(t('هزینهٔ فرضی رفت‌وبرگشت مقایسهٔ ورود: ','Assumed round-trip cost in the entry comparison: ')+number(cost)+' bps');
 if(report.reason==='no_outer_candidates')lines.push(t('در بازهٔ جداشده، ستاپ قابل بررسی پیدا نشد؛ این وضعیت دقت صفر درصد نیست.','No candidate was available in the separate test period; this is not zero-percent accuracy.'));
 for(const [key,fa,en] of [['technical','ستاپ فنی','Technical setups'],['technical_execution','ستاپ فنی با کنترل قیمت ورود','Technical setups with execution-price checks'],['baseline','مدل پایهٔ مقایسه','Comparison baseline model'],['challenger','مدل TP/SL جدید','New TP/SL model'],['baseline_execution','مدل پایهٔ مقایسه با کنترل قیمت ورود','Comparison baseline model with execution-price checks'],['challenger_execution','مدل جدید با کنترل قیمت ورود','New model with execution-price checks']]){
  const arm=object(report.arms?.[key]),summary=object(arm.summary),n=count(summary.closed_costed_trades);
  if(!Object.keys(arm).length)continue;
  if(n!==null&&n>0)lines.push(t(`${fa}: ${number(n)} معاملهٔ بسته؛ Net ${number(summary.net_r)}R؛ Drawdown تحقق‌یافته ${number(summary.realized_max_drawdown_r)}R.`,`${en}: ${number(n)} closed trades; Net ${number(summary.net_r)}R; realized Drawdown ${number(summary.realized_max_drawdown_r)}R.`));
  else lines.push(t(`${fa}: معاملهٔ بستهٔ قابل‌ارزیابی انتخاب نشده؛ درصد برد یا سوددهی قابل اعلام نیست.`,`${en}: no qualified closed trades were selected; no trade win rate or profitability can be stated.`));
  lines.push(t(`باز: ${number(count(arm.open))}؛ بدون ورود: ${number(count(arm.no_fill))}؛ خارج از ارزیابی: ${number(count(arm.excluded))}. معاملهٔ باز یا بدون ورود، برد نیست.`,`Open: ${number(count(arm.open))}; no fill: ${number(count(arm.no_fill))}; excluded: ${number(count(arm.excluded))}. Open and no-fill outcomes are not wins.`));
 }
 const metrics=object(report.probability_metrics),pairs=count(metrics.paired_independent_samples);
 lines.push(t(`ارزیابی احتمال سود: ${number(pairs)} فرصت مستقل با پیش‌بینی قابل‌استفادهٔ هر دو مدل؛ این تعداد، تعداد معاملات انتخاب‌شده نیست.`,`Profit-probability evaluation: ${number(pairs)} independent opportunities with usable predictions from both models; this is not a count of selected trades.`));
 for(const [key,fa,en] of [['baseline','مدل پایهٔ مقایسه','Comparison baseline model'],['challenger','مدل جدید','New model']]){
  const coverage=object(report.prediction_coverage?.[key]),attempted=count(coverage.attempted),available=count(coverage.available);
  lines.push(t(`پوشش پیش‌بینی ${fa}: ${available!==null&&attempted!==null&&available<=attempted?number(available)+' / '+number(attempted):'—'}. نبود مدل، رد معامله نیست.`,`${en} prediction coverage: ${available!==null&&attempted!==null&&available<=attempted?number(available)+' / '+number(attempted):'—'}. An unavailable model is not a rejected trade.`));
  const arm=object(metrics.arms?.[key]);
  if(pairs!==null&&pairs>0&&count(arm.samples)===pairs)lines.push(t(`${fa}: Log Loss ${number(arm.log_loss)}؛ Brier ${number(arm.brier)}؛ خطای MAE برای Net R ${number(arm.expected_net_r_mae)}. این معیارها درصد برد معامله نیستند؛ مقدار کمتر بهتر است.`,`${en}: Log Loss ${number(arm.log_loss)}; Brier ${number(arm.brier)}; Net R MAE ${number(arm.expected_net_r_mae)}. These are not trade win rates; lower is better.`));
  if(pairs!==null&&pairs>0&&count(arm.tp1_samples)>0)lines.push(t(`احتمال TP1 پیش از SL، ${fa}: ${number(arm.tp1_samples)} نمونه؛ Brier ${number(arm.tp1_brier)}.`,`TP1-before-SL probability, ${en}: ${number(arm.tp1_samples)} samples; Brier ${number(arm.tp1_brier)}.`));
 }
 const base=object(report.arms?.baseline?.summary),challenger=object(report.arms?.challenger?.summary);
 if(report.comparative_summary_available===true&&count(base.closed_costed_trades)>0&&count(challenger.closed_costed_trades)>0&&finite(report.comparison?.net_r_delta)!==null){
  lines.push(t(`اختلاف Net R مدل جدید با مدل پایهٔ مقایسه در بازه‌های زمانی مشترک: ${number(report.comparison.net_r_delta)}R؛ با دو برابر هزینه: ${number(report.comparison.double_cost_net_r_delta)}R. این اختلاف، اثبات برتری آماری نیست.`,`New-minus-comparison-baseline model Net R over common calendar periods: ${number(report.comparison.net_r_delta)}R; with double costs: ${number(report.comparison.double_cost_net_r_delta)}R. This does not establish statistical superiority.`));
 }else lines.push(t('مقایسهٔ کامل سوددهی مدل‌ها قابل اعلام نیست؛ نبود معاملهٔ انتخاب‌شده به معنی دقت صفر یا تأیید مدل نیست.','A complete profitability comparison cannot be stated; no selected trades means neither zero accuracy nor model approval.'));
 lines.push(t('مدل TP/SL جدید و کنترل افت کیفیت قیمت ورود فعلاً در مقایسهٔ Shadow هستند؛ اثر کنترل ورود در تایم‌فریم‌ها یکسان نبوده است. Entry، SL و TP طرح‌های ثبت‌شده تغییر نمی‌کنند.','The new TP/SL model and entry-price quality checks remain in Shadow comparison; the execution filter has not helped uniformly across timeframes. Recorded Entry, SL and TP levels do not change.'));
}
function describeEntryForward(lines,p,t){
 const forward=object(p.entry_model_forward);
 if(!forward.revision)return;
 const pairs=count(forward.paired_eligible_n),minimum=count(forward.minimum_independent_pairs);
 lines.push(t(`Forward مدل‌های ورود: ${number(pairs)} جفت بستهٔ مستقل از حداقل ${number(minimum)}؛ فقط پیش‌بینی‌های ثبت‌شده پیش از ورود در این آزمون تازه شمرده می‌شوند.`,`Entry-model Forward: ${number(pairs)} independent closed pairs of at least ${number(minimum)}; only estimates frozen before entry count in this new test.`));
 lines.push(t('مدل پایهٔ این Forward از خانوادهٔ مدل قبلی و با آموزش ویژهٔ مقایسه است؛ با نسخهٔ فعال سایت یکسان فرض نمی‌شود.','This Forward uses the existing model family as its retrained comparison baseline; it is not assumed to be the active production artifact.'));
 lines.push(t(`پوشش پیش‌بینی هر دو مدل: ${percentage(forward.prediction_coverage)}${percentage(forward.prediction_coverage)==='—'?'':'٪'}؛ ${number(count(forward.paired_prediction_origins))} از ${number(count(forward.independent_origins))} فرصت مستقل. نبود پیش‌بینی، رد معامله محسوب نمی‌شود.`,`Both-model prediction coverage: ${percentage(forward.prediction_coverage)}${percentage(forward.prediction_coverage)==='—'?'':'%'}; ${number(count(forward.paired_prediction_origins))} of ${number(count(forward.independent_origins))} independent opportunities. Missing predictions are not rejected trades.`));
 lines.push(t(`در انتظار نتیجه: ${number(count(forward.pending_independent_origins))}؛ بدون ورود: ${number(count(forward.no_fill_independent_origins))}. این موارد برد یا باخت بسته‌شده نیستند.`,`Awaiting outcome: ${number(count(forward.pending_independent_origins))}; no fill: ${number(count(forward.no_fill_independent_origins))}. These are not closed wins or losses.`));
 if(forward.available!==true||pairs===null||pairs===0){
  lines.push(t('Forward منتظر فرصت تازه، پیش‌بینی قابل‌استفادهٔ هر دو مدل و نتیجهٔ بسته است. هنوز افزایش دقت یا سوددهی تأیید نشده است.','Forward is awaiting new opportunities, usable estimates from both models and closed outcomes. Improved accuracy or profitability has not been established.'));
 }else{
  let bothSelected=true;
  for(const [key,fa,en] of [['baseline','مدل پایهٔ مقایسه','Comparison baseline model'],['challenger','مدل جدید','New model']]){
   const arm=object(forward.arms?.[key]),selected=object(arm.selected_closed_trades),n=count(selected.samples),probability=object(arm.profit_probability),tp=object(arm.tp1_probability);
   if(n!==null&&n>0)lines.push(t(`Forward ${fa}: ${number(n)} معاملهٔ بستهٔ انتخاب‌شده؛ Net ${number(selected.net_r)}R.`,`Forward ${en}: ${number(n)} selected closed trades; Net ${number(selected.net_r)}R.`));
   else{bothSelected=false;lines.push(t(`Forward ${fa}: معاملهٔ بستهٔ انتخاب‌شده نداریم؛ درصد برد قابل محاسبه نیست.`,`Forward ${en}: no selected closed trades; a trade win rate cannot be calculated.`));}
   if(count(probability.samples)===pairs)lines.push(t(`احتمال سود ${fa}: ${number(probability.samples)} نمونه؛ Log Loss ${number(probability.log_loss)}؛ Brier ${number(probability.brier)}؛ خطای Net R ${number(arm.expected_net_r_mae)}.`,`Forward profit probability, ${en}: ${number(probability.samples)} samples; Log Loss ${number(probability.log_loss)}; Brier ${number(probability.brier)}; Net R MAE ${number(arm.expected_net_r_mae)}.`));
   if(count(tp.samples)>0)lines.push(t(`احتمال TP1 پیش از SL، ${fa}: ${number(tp.samples)} نمونه؛ Brier ${number(tp.brier)}.`,`Forward TP1-before-SL probability, ${en}: ${number(tp.samples)} samples; Brier ${number(tp.brier)}.`));
  }
  if(bothSelected&&finite(forward.paired_mean_delta_r)!==null)lines.push(t(`میانگین اختلاف مدل جدید با مدل پایهٔ مقایسه در فرصت‌های یکسان: ${number(forward.paired_mean_delta_r)}R؛ با دو برابر هزینه: ${number(forward.paired_double_cost_mean_delta_r)}R. این آمار Opportunity Proxy است؛ بازپخش کامل معاملات و موجودی حساب نیست.`,`Mean new-minus-comparison-baseline result on the same opportunities: ${number(forward.paired_mean_delta_r)}R; with double costs: ${number(forward.paired_double_cost_mean_delta_r)}R. This is an opportunity proxy, not a full strategy replay or account equity.`));
  lines.push(forward.sample_sufficient===true?t('حداقل تعداد نمونه کامل شده؛ بررسی مستقل کیفیت هنوز لازم است و مدل خودکار فعال نمی‌شود.','The minimum sample count has been reached; independent quality review is still required and the model is not activated automatically.'):t('نمونهٔ Forward هنوز برای تأیید کیفیت کافی نیست؛ افزایش دقت اثبات نشده است.','The Forward sample is still insufficient for quality approval; improved accuracy is unproven.'));
 }
 if(forward.metric_window_truncated===true)lines.push(t('این اعداد مربوط به پنجرهٔ محدود گزارش هستند؛ آمار تمام سوابق نیستند.','These metrics cover the bounded report window, not all historical records.'));
}
function describe(value,language='fa',scope={}){
 scope=object(scope);
 const en=language==='en',t=(fa,english)=>en?english:fa,lab=object(value),p=object(lab.performance);
 const result={title:t('تصمیم‌گیری و ارزیابی موتور ترکیبی','Hybrid decisions and evaluation'),lines:[]};
 result.lines.push(t('پیش‌بینی عددی: مدل‌های آموزش‌پذیر؛ خبر و بازبینی: ایجنت‌های AI؛ محاسبهٔ حجم و حدود ریسک: قواعد قطعی.','Numerical forecasts: trained models; news and review: AI agents; sizing and risk limits: deterministic rules.'));
 result.lines.push(t('سیاست فعال زمان خروج فعلاً سقف ثابت هر طرح است. مدل زمان خروج جدید در مقایسهٔ جدا بررسی می‌شود.','The active time-exit policy remains each plan’s fixed cap. The new holding model is evaluated in a separate comparison.'));
 const context=object(p.shadow_comparison?.context);
 const frame=scope.timeframe||scope.frame,engine=object(scope.engine);
 const mismatch=['source_id','configuration_id','recipe_id'].some(key=>engine[key]&&engine[key]!==context[key]);
 if(!scope.symbol||!frame||context.symbol!==scope.symbol||String(context.timeframe)!==String(frame)||mismatch){
  result.lines.push(t('برای بازار انتخاب‌شده گزارش منطبق آماده نیست.','No matching report is available for the selected market.'));return result;
 }
 const a=object(p.agent_pairing),h=object(p.holding_policy_forward);
 if(a.revision){
  result.lines.push(t(`مقایسهٔ ایجنت با طرح پایه روی فرصت یکسان: ${number(a.paired_eligible_n)} جفت بستهٔ مستقل؛ حداقل ${number(a.minimum_independent_pairs)}.`,`Agents versus the baseline at the same opportunity: ${number(a.paired_eligible_n)} independent closed pairs; minimum ${number(a.minimum_independent_pairs)}.`));
  result.lines.push(t(`پوشش بررسی به‌موقع ایجنت: ${finite(a.review_coverage)===null?'—':number(100*a.review_coverage)+'٪'}. نبود نظر، رد معامله محسوب نمی‌شود.`,`Timely agent-review coverage: ${finite(a.review_coverage)===null?'—':number(100*a.review_coverage)+'%'}. Missing review is not a rejected trade.`));
  if(a.paired_eligible_n>0){
   result.lines.push(t(`میانگین اختلاف Net R ایجنت با پایه: ${number(a.paired_mean_delta_r)}؛ با دو برابر هزینه: ${number(a.paired_double_cost_mean_delta_r)}.`,`Mean paired agent-minus-baseline Net R: ${number(a.paired_mean_delta_r)}; with double costs: ${number(a.paired_double_cost_mean_delta_r)}.`));
   result.lines.push(t(`Max Drawdown بر حسب R؛ پایه: ${number(a.arms?.baseline?.max_drawdown_r)}، انتخاب ایجنت: ${number(a.arms?.selected?.max_drawdown_r)}.`,`Max Drawdown in R; baseline: ${number(a.arms?.baseline?.max_drawdown_r)}, agent selection: ${number(a.arms?.selected?.max_drawdown_r)}.`));
  }
 }else result.lines.push(t('مقایسهٔ ایجنت‌ها منتظر ثبت فرصت تازه و بررسی به‌موقع است.','The agent comparison is awaiting a fresh opportunity and timely review.'));
 if(h.revision){
  result.lines.push(t(`آزمون زمان خروج: ${number(h.independent_origins)} فرصت مستقل ثبت شده است. فقط داده‌های آینده پس از نصب، Forward محسوب می‌شوند.`,`Holding-time test: ${number(h.independent_origins)} independent opportunities recorded. Only observations after installation count as Forward.`));
  result.lines.push(t(`خروج تطبیقی در آزمون: ${number(h.learned_shadow_selected)} انتخاب؛ بازگشت به سقف ثابت: ${number(h.fixed_fallback_selected)}. جفت‌های بسته: ${number(h.qualified_closed_pairs)} از حداقل ${number(h.minimum_pairs)}.`,`Adaptive shadow exits: ${number(h.learned_shadow_selected)} selections; fixed-cap fallback: ${number(h.fixed_fallback_selected)}. Closed pairs: ${number(h.qualified_closed_pairs)} of at least ${number(h.minimum_pairs)}.`));
  if(h.qualified_closed_pairs>0)result.lines.push(t(`میانگین اختلاف Net R زمان خروج با پایه: ${number(h.metrics?.paired_mean_delta_r)}؛ این شمارش شامل انتخاب‌های پایه در زمان نبود مدل هم هست.`,`Mean holding-policy-minus-baseline Net R: ${number(h.metrics?.paired_mean_delta_r)}; this also includes baseline fallbacks when a model was unavailable.`));
  const last=object(h.latest_selection);
  if(finite(last.original_max_hold_bars)!==null&&finite(last.proposed_max_hold_bars)!==null)result.lines.push(t(`آخرین پیشنهاد ثبت‌شدهٔ آزمون: ${number(last.proposed_max_hold_bars)} کندل از سقف ${number(last.original_max_hold_bars)}؛ روش فعال معامله تغییر نکرده است.`,`Latest frozen shadow proposal: ${number(last.proposed_max_hold_bars)} bars out of a ${number(last.original_max_hold_bars)}-bar cap; active trade management has not changed.`));
  result.lines.push(t('مدل زمان خروج فقط میان ۲۵٪، ۵۰٪، ۷۵٪ و ۱۰۰٪ سقف اولیه انتخاب می‌کند؛ Entry، SL، TPها و سهم خروج‌ها در این آزمون ثابت‌اند.','The holding model chooses among 25%, 50%, 75% and 100% of the original cap; Entry, SL, TPs and exit weights stay fixed in this experiment.'));
 }
 const l=object(lab.learning?.comparison?.lifecycle_backtest||lab.research_upgrades?.lifecycle),lc=object(l.context);
 if(lc.symbol===scope.symbol&&String(lc.timeframe)===String(frame)&&(!engine.source_id||lc.source_id===engine.source_id)){
  if(l.status==='completed'){
   result.lines.push(t('Backtest چرخهٔ معامله و ورود مجدد، روی آرشیو همان منبع انجام شده است. این آزمون تاریخی است؛ خبر و نظر تاریخی ایجنت‌ها بازسازی نشده‌اند.','The trade lifecycle and re-entry Backtest used this source’s archive. This is historical research; historical news and agent decisions were not reconstructed.'));
   const end=l.evaluation_period?.settlement_end;
   if(finite(end)!==null&&Number.isFinite(new Date(end*1000).getTime()))result.lines.push(t('انتهای دادهٔ آزمون: ','Test data ends: ')+new Date(end*1000).toISOString().replace('T',' ').replace('.000Z',' UTC'));
   if(finite(l.round_trip_cost_bps)!==null)result.lines.push(t('هزینهٔ فرضی رفت‌وبرگشت این آزمون: ','Assumed round-trip cost in this test: ')+number(l.round_trip_cost_bps)+' bps');
   for(const [key,fa,enName] of [['fixed_holding','سقف ثابت','Fixed cap'],['learned_holding','سقف انتخابی مدل','Model-selected cap']]){
    const arm=object(l.arms?.[key]),s=object(arm.summary);
    if(s.closed_costed_trades>0)result.lines.push(t(`${fa}: ${number(s.closed_costed_trades)} معاملهٔ بسته، Net ${number(s.net_r)}R، Drawdown تحقق‌یافته ${number(s.realized_max_drawdown_r)}R؛ باز ${number(arm.open)}، خارج از ارزیابی ${number(arm.excluded)}.`,`${enName}: ${number(s.closed_costed_trades)} closed trades, Net ${number(s.net_r)}R, realized Drawdown ${number(s.realized_max_drawdown_r)}R; open ${number(arm.open)}, excluded ${number(arm.excluded)}.`));
    else result.lines.push(t(`${fa}: معاملهٔ بستهٔ قابل‌ارزیابی نداریم؛ سود و دقت قابل محاسبه نیست.`,`${enName}: no qualified closed trades; profit and accuracy cannot be assessed.`));
   }
   if(l.comparative_summary_available===true)result.lines.push(t(`اختلاف خالص مدل با پایه در بازه‌های زمانی مشترک: ${number(l.comparison?.total_net_r_delta)}R؛ این اختلاف، اثبات برتری آماری نیست.`,`Model-minus-baseline net result over common calendar periods: ${number(l.comparison?.total_net_r_delta)}R; this does not establish statistical superiority.`));
   else result.lines.push(l.reason==='no_evaluation_candidates'?t('در بازهٔ آزمون، ستاپی با شروط فعلی پیدا نشد؛ این وضعیت درصد دقت صفر نیست.','No setup met the current conditions in the test period; this is not zero-percent accuracy.'):t('به‌دلیل نتیجه‌های باز یا خارج از ارزیابی، مقایسهٔ کامل قابل اعلام نیست.','A complete comparison is unavailable because outcomes remain open or excluded.'));
   const arm=object(l.arms?.learned_holding);
   result.lines.push(t(`انتخاب مدل: ${number(arm.learned_model_selections)}؛ استفاده از سقف ثابت هنگام نبود مدل قابل‌استفاده: ${number(arm.fixed_fallback_selections)}.`,`Model selections: ${number(arm.learned_model_selections)}; fixed-cap fallbacks when a usable model was unavailable: ${number(arm.fixed_fallback_selections)}.`));
   const review=object(l.entry_model_review);
   if(review.benchmark_status==='completed')result.lines.push(t(`مدل ورود در آزمون جداگانه: ${number(review.scored_candidates)} ستاپ ارزیابی‌شده؛ ${number(review.selected_closed_trades)} معاملهٔ بسته با شروط ثابت انتخاب شد. ${review.research_approved===true?'کیفیت پژوهشی عبور کرده؛ مجوز اجرای واقعی نیست.':'کیفیت لازم برای فعال‌سازی تأیید نشده است.'}`,`Separate entry-model test: ${number(review.scored_candidates)} scored setups; ${number(review.selected_closed_trades)} closed trades selected by fixed conditions. ${review.research_approved===true?'Research quality passed; this is not live execution permission.':'Quality required for activation has not passed.'}`));
  }else result.lines.push(t('آزمون چرخهٔ معامله کامل نشده است؛ نتیجهٔ مقایسه معتبر نیست.','The lifecycle test is incomplete; no valid comparative result is available.'));
 }
 describeEntryHistory(result.lines,lab,scope,context,t);
 describeEntryForward(result.lines,p,t);
 result.lines.push(t('نتایج این مقایسه‌ها بر اساس OHLC و هزینهٔ فرض‌شده‌اند؛ سود حساب بروکر یا درصد برد تضمینی نیستند. فعال‌سازی روش جدید به‌صورت خودکار انجام نمی‌شود.','These comparisons use OHLC and assumed costs; they are not broker-account profit or guaranteed win rates. New policies are not activated automatically.'));
 return result;
}
function render(host,value,language,scope){
 if(!host)return;const view=describe(value,language,scope),doc=host.ownerDocument;host.replaceChildren();
 const title=doc.createElement('h3');title.textContent=view.title;host.append(title);
 const details=doc.createElement('details'),summary=doc.createElement('summary');summary.textContent=language==='en'?'Measurements and comparison details':'اعداد و جزئیات مقایسه';details.append(summary);
 view.lines.forEach((line,i)=>{const p=doc.createElement('p');p.textContent=line;(i<2?host:details).append(p);});host.append(details);
}
const api={describe,render};root.ArashHybridEngine=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/agents.js */
/* Advisory agent evidence, isolated from deterministic entry authority. */
(function(root){'use strict';
 const intelligenceUI=root.ArashIntelligence||(typeof require==='function'?require('./intelligence-ui.js'):null);
 const ROLES=['news','research','critic','coordinator'];
 const SOURCE_HOSTS=new Set(['coindesk.com','www.coindesk.com','cointelegraph.com','www.cointelegraph.com','decrypt.co','www.decrypt.co','federalreserve.gov','www.federalreserve.gov','bls.gov','www.bls.gov','data-api.binance.vision','api.bybit.com','www.okx.com']);
 const object=value=>value&&typeof value==='object'&&!Array.isArray(value)?value:{};
 const string=(value,max=1800)=>typeof value==='string'?value.slice(0,max):'';
 const number=value=>Number.isFinite(Number(value))?Math.max(0,Number(value)):0;
 const roleNames={news:['خبرها','News'],research:['تحقیق و آموزش','Research and learning'],critic:['منتقد','Critic'],coordinator:['هماهنگ‌کننده','Coordinator']};
 const labels={waiting:['در انتظار','Waiting'],working:['در حال بررسی','Working'],pending:['در حال بررسی','Working'],complete:['بررسی کامل شد','Review complete'],support:['هم‌خوانی شواهد','Evidence agreement'],oppose:['اختلاف شواهد','Evidence disagreement'],uncertain:['شواهد ناکافی','Insufficient evidence'],not_completed:['بررسی کامل نشد','Not completed'],error:['بررسی ناموفق','Review failed'],limit:['سقف درخواست‌ها','Request limit'],busy:['بررسی دیگری در جریان است','Another review is running'],disabled:['غیرفعال','Disabled'],stale:['نتیجهٔ تحلیل قبلی','Earlier analysis result'],holding:['بررسی زمان‌بندی‌شده','Review scheduled'],scheduled:['نوبت بررسی','Review slot'],idle:['آمادهٔ بررسی','Ready for review'],blocked:['در انتظار داده معتبر','Waiting for valid data']};
 const reasons={
  provider_connection_failed:['اتصال به ارائه‌دهندهٔ AI برقرار نشد. نتیجهٔ تازه‌ای دریافت نشده است.','The AI provider could not be reached. No fresh result was received.'],
  provider_rate_or_quota_limit:['ارائه‌دهندهٔ AI محدودیت درخواست یا اعتبار را اعلام کرده است.','The AI provider reported a rate or credit limit.'],
  provider_authentication_failed:['کلید یا دسترسی ارائه‌دهندهٔ AI نیاز به بررسی دارد.','The AI provider key or access needs review.'],
  ai_user_day:['سقف مشترک روزانهٔ AI برای این حساب پر شده است.','This account’s shared daily AI allowance is exhausted.'],
  ai_central_day:['سقف مشترک روزانهٔ AI سایت پر شده است.','The site’s shared daily AI allowance is exhausted.'],
  ai_agent_day:['سقف روزانهٔ درخواست ایجنت‌ها پر شده است.','The daily agent request allowance is exhausted.'],
  agent_call_budget:['سقف درخواست‌های این بررسی رسید؛ نتیجه کامل نشده است.','This review reached its request budget before completion.'],
  agent_role_call_budget:['بررسی این ایجنت به سقف درخواست رسید و کامل نشد.','This agent reached its request budget before completion.'],
  analysis_input_changed:['داده یا تنظیمات تحلیل تغییر کرده؛ نتیجهٔ قبلی مربوط به وضعیت فعلی نیست.','Analysis data or settings changed. The earlier result does not describe the current state.'],
  analysis_required:['پس از آماده‌شدن تحلیل معتبر، بررسی ایجنت‌ها امکان‌پذیر است.','Agent review becomes available when valid analysis is ready.'],
  untrusted_market_data:['دادهٔ دقیق و معتبر بازار هنوز آماده نیست.','Exact, trusted market data is not ready.'],
  agent_lease_expired:['بررسی در مهلت تعیین‌شده کامل نشد؛ نتیجهٔ کامل نداریم.','The review did not finish within its time allowance.'],
  agent_tool_timeout:['یکی از منابع یا ابزارهای بررسی در مهلت مقرر پاسخ نداد.','An evidence tool did not respond within its time allowance.'],
  agent_tool_output_too_large:['شواهد دریافتی بیش از حد مجاز بود؛ بررسی کامل نشد.','An evidence response exceeded the allowed size; the review did not finish.'],
  agent_failed:['بررسی ایجنت‌ها کامل نشد؛ جزئیات فنی در سوابق بررسی ثبت شده است.','Agent review did not complete; the review history contains technical details.'],
  agent_auth_required:['برای مشاهده یا اجرای بررسی، دوباره وارد حساب شوید.','Sign in again to view or request a review.'],
  agent_forbidden:['حساب شما اجازهٔ این تغییر را ندارد.','Your account cannot make this change.'],
  agent_status_unavailable:['وضعیت ایجنت‌ها دریافت نشد؛ نتیجهٔ تازه‌ای نمایش داده نمی‌شود.','Agent status could not be retrieved. No fresh result is shown.'],
  agents_disabled:['بررسی ایجنت‌ها در تنظیمات سایت غیرفعال است.','Agent review is disabled in site settings.'],
  ai_disabled:['AI در تنظیمات سایت غیرفعال است.','AI is disabled in site settings.'],
  ai_unconfigured:['ارائه‌دهندهٔ AI هنوز تنظیم نشده است.','The AI provider is not configured.'],
  agent_ai_not_configured:['ارائه‌دهندهٔ AI یا کلید آن هنوز تنظیم نشده است.','The AI provider or its key is not configured.'],
  agent_lab_disabled:['بررسی ایجنت‌ها در تنظیمات سایت غیرفعال است.','Agent review is disabled in site settings.']
 };
 const scheduleReasons={
 schedule_shared_budget:['سهمیهٔ مشترک برای یک بررسی کامل کافی نیست؛ تحلیل عددی و پیگیری ادامه دارد.','Shared allowance cannot fit a complete review. Numerical analysis and tracking continue.'],
 schedule_priority_reserve:['سهمیه برای موقعیت آمادهٔ ورود و درخواست دستی حفظ شده است.','Allowance is preserved for ready-entry and manual reviews.'],
 schedule_routine_paced:['بررسی دوره‌ای در نوبت بعدی انجام می‌شود؛ هر کندل یک اجرای پولی تازه نمی‌سازد.','Routine review waits for the next slot. Each candle does not start a fresh paid review.'],
 schedule_watched_market_turn:['این نوبت متعلق به بازار دیگری از فهرست پایش است.','Another watched market has this review slot.'],
 schedule_run_in_progress:['یک بررسی در حال اجراست؛ نتیجهٔ آن ثبت خواهد شد.','A review is running; its result will be recorded.'],
 schedule_local_cooldown:['بررسی بعد از مکث کوتاه دوباره از نظر امکان اجرا بررسی می‌شود.','Review eligibility is checked again after a short cooldown.'],
 schedule_deadline_too_close:['زمان کافی برای بررسی همین کندل باقی نمانده؛ تحلیل بعدی بررسی می‌شود.','There is insufficient time to review this candle; the next analysis will be checked.']
 };
 Object.assign(reasons,scheduleReasons);
 reasons.agent_invalid_action=['پاسخ AI ساختار معتبر نداشت؛ نتیجهٔ کامل محسوب نشده است.','The AI action structure was invalid and was not accepted as a complete result.'];
 const learningReasons={insufficient_archived_bars:['کندل‌های ذخیره‌شده هنوز برای آموزش کافی نیستند.','There are not enough archived candles for training.'],research_training_in_progress:['آموزش تحقیقاتی در صف یا در حال اجراست.','Research training is queued or running.'],research_training_not_requested:['داده آماده است؛ آموزش تحقیقاتی هنوز اجرا نشده است.','Data is available; research training has not run yet.'],research_complete:['گزارش تحقیقاتی آماده است؛ Validation و مقایسه با Baseline باید بررسی شوند.','A research report is ready; Validation and the Baseline comparison must be reviewed.'],artifact_stale:['مدل تحقیقاتی قبلی منقضی شده؛ آموزش تازه لازم است.','The earlier research model expired; fresh training is needed.'],trusted_analysis_required:['آموزش منتظر دادهٔ معتبر همین بازار است.','Learning is waiting for trusted data for this market.']};
 learningReasons.history_collecting=['در حال جمع‌آوری کندل‌های قدیمی‌تر از منبع همین بازار؛ آموزش پس از تکمیل آرشیو شروع می‌شود.','Collecting older candles from this market’s exact source. Training starts when the archive is complete.'];
 learningReasons.exact_source_history_insufficient=['آرشیو همین منبع هنوز برای آموزش کافی نیست.','This exact source’s archive is not yet sufficient for training.'];
 learningReasons.insufficient_mature_outcomes=['گزارش آموزش آماده است، اما تعداد معامله‌های قابل ارزیابی کافی نیست؛ آرشیو در سقف تعیین‌شده گسترش می‌یابد.','The research report is ready, but too few mature trade outcomes are available. History expands within the declared limit.'];
 reasons.agent_required_first_tool=['ایجنت ابزار ضروری بررسی را اجرا نکرد؛ نتیجهٔ کامل نداریم.','The agent did not execute the required evidence tool; the review is incomplete.'];
 reasons.invalid_api_key=reasons.provider_authentication_failed;
 reasons.insufficient_quota=reasons.provider_rate_or_quota_limit;
 reasons.insufficient_balance=reasons.provider_rate_or_quota_limit;
 reasons.billing_not_active=reasons.provider_rate_or_quota_limit;
 reasons.permission_denied=reasons.provider_authentication_failed;
 reasons.unsupported_country_region_territory=['ارائه‌دهندهٔ AI دسترسی از منطقهٔ اتصال فعلی را نمی‌پذیرد؛ این خطا از آماده‌نبودن ستاپ نیست.','The AI provider does not support the current connection region; this is not an incomplete setup.'];
 reasons.insufficient_permissions=reasons.provider_authentication_failed;
 function safeSource(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&!u.port&&SOURCE_HOSTS.has(u.hostname)?u.href:null;}catch{return null;}}
 function timeLabel(value,lang){const stamp=Number(value);if(!Number.isFinite(stamp)||stamp<=0)return '—';try{return new Intl.DateTimeFormat(lang==='en'?'en-GB':'fa-IR',{timeZone:'Asia/Tehran',dateStyle:'short',timeStyle:'short'}).format(new Date(stamp*1000));}catch{return '—';}}
 function sourceLinks(value){const links=[],seen=new Set();function visit(v,depth){if(depth>7||!v||typeof v!=='object'||links.length>=12)return;if(Array.isArray(v)){v.slice(0,40).forEach(x=>visit(x,depth+1));return;}for(const [key,item] of Object.entries(v)){if(['source_url','url','final_url'].includes(key)){const url=safeSource(item);if(url&&!seen.has(url)){seen.add(url);links.push({url,title:string(v.title,240)||string(v.publisher,100)||new URL(url).hostname});}}else if(['artifacts','data','articles','sources','events'].includes(key))visit(item,depth+1);}}visit(value,0);return links;}
 function describePerformance(value,lang='fa'){
  const p=object(value),en=lang==='en',pick=(fa,eng)=>en?eng:fa,health=object(p.health),comparison=object(p.shadow_comparison),groups=object(comparison.groups),calibration=object(p.calibration);
  const fmt=(value,digits=3)=>value===null||value===undefined||!Number.isFinite(Number(value))?'—':Number(value).toLocaleString(en?'en-GB':'fa-IR',{maximumFractionDigits:digits});
  const actual=Array.isArray(p.actual_forward?.cohorts)?p.actual_forward.cohorts:[],latest=actual[0],reviews=Array.isArray(p.reviews)?p.reviews:[];
  let status=health.forward_state==='active'?pick('Forward فعال است.','Forward is active.'):health.forward_state==='paused_or_stopped'?pick('Forward متوقف است؛ دلیل توقف باید بررسی شود.','Forward is paused or stopped; its reason needs review.'):pick('در انتظار وضعیت Forward.','Waiting for Forward status.');
  if(health.tracker_stale===true)status+=pick(' گزارش پیگیری به‌روز نشده است.',' Tracking has not updated recently.');
  const missing=health.decision_coverage?.missing_buckets;
  if(Number.isInteger(missing)&&missing>0)status+=pick(` ${fmt(missing,0)} بازهٔ ثبت‌نشده.`,` ${fmt(missing,0)} missing observation bucket(s).`);
  const actualMetrics=object(latest?.metrics),actualSamples=actualMetrics.samples;
  const actualText=Number.isInteger(actualSamples)?pick(`Forward تأییدشدهٔ همین دوره: ${fmt(actualSamples,0)} معاملهٔ بسته؛ Win Rate: ${fmt(actualMetrics.win_rate)}٪؛ Net R: ${fmt(actualMetrics.net_r)}.`,`Confirmed Forward in this cohort: ${fmt(actualSamples,0)} closed trades; Win Rate: ${fmt(actualMetrics.win_rate)}%; Net R: ${fmt(actualMetrics.net_r)}.`):pick('نتیجهٔ معاملات تأییدشده هنوز برای این دوره گزارش نشده است.','Confirmed trade outcomes are not yet reported for this cohort.');
  const cards=['admitted','rejected'].map(key=>{const group=object(groups[key]),m=object(group.metrics),n=number(m.samples);return {title:key==='admitted'?pick('عبور در مشاهدهٔ اول','Passed at first observation'):pick('عدم عبور در مشاهدهٔ اول','Not passed at first observation'),detail:pick(`${fmt(group.observed_candidates??0,0)} ستاپ؛ ${fmt(n,0)} نتیجهٔ بسته؛ Net R: ${fmt(m.net_r)}؛ Expectancy: ${fmt(m.expectancy_r)}R.`,`${fmt(group.observed_candidates??0,0)} setups; ${fmt(n,0)} closed outcomes; Net R: ${fmt(m.net_r)}; Expectancy: ${fmt(m.expectancy_r)}R.`),note:m.sample_sufficient===true?pick('مقایسه توصیفی است.','Descriptive comparison.'):pick('نمونه برای نتیجه‌گیری کافی نیست.','Insufficient samples for conclusions.')};});
  const n=number(calibration.samples);let calibrationText=n?pick(`Calibration جهت: ${fmt(n,0)} پیش‌بینی با نتیجهٔ مشخص؛ Brier: ${fmt(calibration.brier_multiclass)}؛ Log loss: ${fmt(calibration.log_loss)}.`,`Direction Calibration: ${fmt(n,0)} realized forecasts; Brier: ${fmt(calibration.brier_multiclass)}; Log loss: ${fmt(calibration.log_loss)}.`):pick('Calibration منتظر بسته‌شدن کندل‌های آینده و مشخص‌شدن نتیجهٔ پیش‌بینی است.','Calibration waits for future candles to close and forecast labels to become known.');
  if(n&&calibration.sample_sufficient!==true)calibrationText+=pick(' تعداد نمونه هنوز کافی نیست.',' The sample remains insufficient.');
  const last=Math.max(Number(reviews[0]?.created_at)||0,Number(p.actual_forward?.last_review_at)||0);
  return {title:pick('ناظر عملکرد و مقایسهٔ آزمایشی','Performance Supervisor and PAPER comparison'),status,actualText,cards,calibrationText,
   lastReview:last?pick('آخرین بررسی ثبت‌شده: ','Last recorded review: ')+timeLabel(last,lang):pick('مرور پس از نتیجه‌های تازه و در بررسی روزانه ثبت می‌شود.','Reviews are recorded after fresh outcomes and at daily review.'),
   scope:pick('Shadow با Entry و هزینهٔ یکسان از اولین مشاهده پیگیری می‌شود؛ نتایج آن جدا از Win Rate سیگنال‌های تأییدشده است. گروه عدم عبور، ستاپ‌های در انتظار تکمیل بررسی را هم شامل می‌شود. این مقایسه، اثر قطعی فیلترها یا بازده یک سبد سرمایه را ثابت نمی‌کند.','Shadow uses the same entry and cost assumptions from the first observation. Its outcomes remain separate from confirmed-signal Win Rate. The not-passed group also includes pending checks. This comparison does not establish causal gate effects or portfolio returns.'),
   meaning:pick('Calibration احتمال جهت حرکت را می‌سنجد؛ Confidence ایجنت و احتمال سود معامله معیارهای دیگری‌اند.','Calibration evaluates direction probabilities; agent Confidence and trade-profit probability are different measures.')};
 }
 function describeLab(payload,lang='fa'){
  const en=lang==='en',pick=(fa,eng)=>en?eng:fa,lab=object(payload?.agent_lab||payload),run=object(lab.run),attempt=object(lab.attempt),settings=object(lab.settings),limits=object(lab.limits);
  const enabled=lab.enabled===true&&settings.enabled!==false,hasRun=Object.keys(run).length>0,current=hasRun&&lab.current===true;
  let state=string(run.state,40)||string(lab.status,40)||'idle',reason=string(run.reason,100);
  const earlierPending=['pending','busy'].includes(attempt.state)&&attempt.id===run.id&&['complete','error','stale','limit'].includes(run.state);
  if(!earlierPending&&['pending','busy','limit','error','blocked','disabled','stale','holding','scheduled'].includes(attempt.state)){state=attempt.state;reason=string(attempt.reason,100)||reason;}
  if(lab.enabled===false||settings.enabled===false){state='disabled';reason=reason||'agents_disabled';}
  else if(!lab.analysis_ready&&!hasRun&&state==='idle'){state='blocked';reason=reason||'analysis_required';}
  else if(hasRun&&!current&&!['pending','busy','limit','error','disabled','holding','scheduled'].includes(state)){state='stale';reason='analysis_input_changed';}
  if(!Object.hasOwn(labels,state))state='error';
  let detail=reasons[reason]?.[en?1:0]||'';
  const health=object(lab.provider_health),checked=Number(health.checked_at),finished=Number(run.completed_at||run.created_at);
  if(health.tested===true&&health.fresh===true&&health.current_ok===false&&reasons[health.error])detail+=(detail?' ':'')+reasons[health.error][en?1:0];
  if(health.tested===true&&health.fresh===true&&health.current_ok===true&&checked>finished&&['error','limit'].includes(run.state))detail+=' '+pick('تست ارتباط جدید موفق بوده است؛ اجرای ناموفق قبلی حفظ شده و هنوز بررسی تازهٔ همین تحلیل کامل نشده است.','A newer connection test succeeded; the earlier failed run is preserved and this analysis still has no completed fresh review.');
  if(!detail&&reason.startsWith('schedule_input_already_'))detail=pick('برای همین ورودی، بررسی یا تلاش قبلی ثبت شده است؛ درخواست تکراری هزینه ایجاد نمی‌کند.','A review or previous attempt is already recorded for this exact input. Duplicate requests do not create a fresh paid retry.');
  if(attempt.next_due_at)detail+=' '+pick('بررسی بعدی: ','Next check: ')+timeLabel(attempt.next_due_at,lang)+' '+pick('تهران','Tehran');
  if(!detail&&state==='pending')detail=pick('ایجنت‌ها شواهد همین تحلیل را با ابزارهای مجاز بررسی می‌کنند.','Agents are reviewing this analysis with permitted evidence tools.');
  if(!detail&&state==='complete')detail=pick('بررسی چهار ایجنت ثبت شده است؛ تصمیم ورود در جمع‌بندی موتور مشخص می‌شود.','The four-agent review is recorded. The engine summary determines entry status.');
  if(!detail&&state==='limit')detail=reasons.agent_call_budget[en?1:0];
  if(!detail&&state==='busy')detail=pick('پس از پایان بررسی جاری، وضعیت همین بازار را دوباره بررسی کنید.','Check this market again after the current review finishes.');
  if(!detail&&state==='error')detail=reasons.agent_failed[en?1:0];
  const agents=ROLES.map(role=>{const value=object(run.agents?.[role]);let status=string(value.state,40)||'waiting';if(status==='complete')status=['support','oppose','uncertain'].includes(value.assessment)?value.assessment:'uncertain';if(!Object.hasOwn(labels,status))status='not_completed';const tone=current&&state==='complete'&&status==='support'?'support':current&&status==='oppose'?'oppose':status==='working'?'working':'neutral';return {role,title:roleNames[role][en?1:0],state:status,label:labels[status][en?1:0],tone,summary:string(value.summary),toolCalls:number(value.tool_calls),llmCalls:number(value.llm_calls),reason:reasons[value.reason]?.[en?1:0]||''};});
  const trace=[];for(const row of (Array.isArray(run.trace)?run.trace:[]).slice(0,40)){if(!ROLES.includes(row?.role))continue;for(const item of (Array.isArray(row.observations)?row.observations:[]).slice(0,6)){const data=object(item.data);trace.push({role:roleNames[row.role][en?1:0],tool:string(item.tool,80),summary:string(data.summary,600),status:string(data.status,40),sources:sourceLinks(data)});}}
  const learning=object(lab.learning),dataset=object(learning.dataset),jobs=Array.isArray(learning.jobs)?learning.jobs:[],comparison=object(learning.comparison);
  let learningText=learningReasons[learning.reason]?.[en?1:0]||pick('نتیجهٔ آموزش تحقیقاتی هنوز آماده نیست.','Research learning results are not ready yet.');
  if(learning.research_approved===true)learningText=pick('مدل تحقیقاتی Validation را گذرانده؛ نتیجه همچنان در حالت PAPER ارزیابی می‌شود.','The research model passed Validation and continues to be evaluated in PAPER mode.');
  const bars=number(dataset.bars);if(bars)learningText+=pick(` ${bars} کندل ذخیره‌شده.`,` ${bars} archived candles.`);
  if(jobs.length)learningText+=pick(` ${jobs.length} کار آموزشی در صف یا اجرا.`,` ${jobs.length} training job(s) queued or running.`);
  const learned=object(lab.published_learning);
  if(learned.revision==='published_outcome_learner_v57_1'){
   const n=number(learned.largest_same_context_closed),minimum=number(learned.minimum_training_origins),active=number(learned.active_filters);
   learningText+=' '+pick(`بازخورد سیگنال‌های ثبت‌شده: ${n} نتیجهٔ معتبر در یک گروه از حداقل ${minimum} برای شروع آموزش؛ ${active} فیلتر یادگرفته‌شدهٔ فعال.`,`Published-signal feedback: ${n} qualified same-context outcomes of at least ${minimum} to start training; ${active} active learned filter(s).`);
   learningText+=' '+pick('نسخهٔ آموزش‌دیده پس از آزمون دادهٔ جدا و Forward فقط می‌تواند ریسک ورود را محدود کند.','A trained version may restrict entry risk only after held-out and Forward evaluation.');
   if(learned.state==='withdrawn')learningText+=' '+pick('فیلتر ریسک قبلی پس از مشکل شواهد یا افت عملکرد کنار گذاشته شده و فعلاً اعمال نمی‌شود.','The previous risk filter was withdrawn after an evidence problem or deterioration and is currently not applied.');
  }
  if(comparison.available===true)learningText+=pick(' مقایسهٔ Walk-forward، Baseline و Net Expectancy در گزارش تحقیقاتی آمده است.','The research report includes Walk-forward, Baseline and Net Expectancy comparisons.');
  const cohorts=Array.isArray(lab.forward?.cohorts)?lab.forward.cohorts:[];
  const active=cohorts.filter(c=>c.status==='ACTIVE'),paused=cohorts.filter(c=>['PAUSED','STOPPED'].includes(c.status));
  const forwardText=active.length?pick(`Forward آزمایشی: ${active.length} دوره فعال؛ نتیجه فقط از مشاهدات ثبت‌شده به‌دست می‌آید.`,`PAPER Forward: ${active.length} active cohort(s); results come from recorded observations.`):paused.length?pick('Forward قبلی متوقف است؛ دورهٔ فعال برای همین وضعیت گزارش نشده است.','Earlier Forward testing is paused or stopped. No active cohort is reported for this state.'):pick('هنوز دورهٔ Forward فعال برای همین بازار گزارش نشده است.','No active Forward cohort is reported for this market.');
  const maxCalls=number(limits.calls_per_full_run)||12,userDay=number(limits.shared_user_daily)||20,centralDay=number(limits.shared_central_daily)||100;
  return {state,title:labels[state][en?1:0],detail,current,hasRun,stale:hasRun&&!current,summary:string(run.summary),agents,trace,learningText,forwardText,
   identity:hasRun?`${string(run.symbol,100)||''} · ${string(run.timeframe,20)||''} · ${timeLabel(run.closed_candle_time,lang)} ${pick('تهران','Tehran')}`:'',
   meaning:pick('هم‌خوانی شواهد یعنی نظر ایجنت با شواهد سازگار است؛ مجوز ورود یا Win Rate نیست. شروط تکنیکال، مدل داخلی، خبر و ریسک در موتور کنترل می‌شوند.','Evidence agreement means an agent’s opinion agrees with its evidence. It is neither entry approval nor Win Rate. The engine enforces technical, internal-model, news and risk conditions.'),
   staleText:pick('این نتیجه مربوط به تحلیل قبلی است؛ برای تصمیم دربارهٔ وضعیت فعلی استفاده نشود.','This result belongs to earlier analysis. Do not use it to decide about the current state.'),
   budgetText:pick(`هر بررسی کامل حداکثر ${maxCalls} درخواست AI؛ سقف مشترک حساب ${userDay} و سایت ${centralDay} درخواست در روز.`,`Each full review uses at most ${maxCalls} AI requests. Shared daily limits: account ${userDay}, site ${centralDay}.`)+(Number(limits.temporary_bonus)>0?pick(` سهمیهٔ موقت امروز: ${limits.temporary_bonus} درخواست؛ پس از پایان روز سقف حساب ${limits.shared_user_daily_base} است.`,` Temporary allowance today: ${limits.temporary_bonus} requests; the account limit returns to ${limits.shared_user_daily_base} after this day.`):''),
   usedText:pick(`درخواست‌های این بررسی: ${number(run.total_llm_calls)} / ${number(run.max_llm_calls)||maxCalls}`,`Requests in this review: ${number(run.total_llm_calls)} / ${number(run.max_llm_calls)||maxCalls}`),
   canManage:lab.can_manage===true,canRun:enabled&&lab.analysis_ready===true&&!['pending','busy'].includes(state),settings:{enabled:settings.enabled===true,automatic:settings.automatic===true,dailyCalls:Math.min(100,number(settings.daily_calls))},pending:state==='pending'||state==='busy'};
 }

 function adaptResponse(value,previous,url,context){
  if(value&&typeof value.agent_lab==='object')return value;
  const prior=object(previous?.agent_lab);
  if(url==='/api/agents/analyze'&&value&&typeof value.agent_run==='object'){
   const run=object(value.agent_run),recorded=typeof run.id==='string'&&run.id.length>0;
   return {agent_lab:{...prior,run:recorded?run:prior.run,attempt:run,
    current:recorded&&run.input_digest===context?.digest&&(!context?.evidenceHash||run.evidence_hash===context.evidenceHash)}};
  }
  if(url==='/api/agents/settings'&&value&&typeof value.settings==='object')return {agent_lab:{...prior,settings:value.settings,enabled:value.settings.enabled===true,current:false}};
  return null;
 }

 const doc=root.document;let panel=null,nodes={},context=null,payload=null,generation=0,controller=null,timer=null,observer=null,posting=false,booted=false;
 const language=()=>{try{return (root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en'?'en':'fa';}catch{return 'fa';}};
 const tr=(fa,en)=>language()==='en'?en:fa;
 function make(tag,className,text){const node=doc.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;}
 function stopRequest(){generation++;if(controller)controller.abort();controller=null;if(timer){root.clearTimeout(timer);timer=null;}}
 function place(){if(!panel)return false;const anchor=doc.querySelector('#finalDecisionBox')||doc.querySelector('#internalModelAiReview');if(!anchor)return false;if(anchor.nextElementSibling!==panel)anchor.after(panel);return true;}
 function build(){if(!doc||panel)return !!panel;const anchor=doc.querySelector('#finalDecisionBox')||doc.querySelector('#internalModelAiReview');if(!anchor)return false;
  panel=make('section','panel agentLabPanel');panel.id='agentLabPanel';panel.setAttribute('aria-labelledby','agentLabTitle');
  const heading=make('div','agentLabHead'),titleBlock=make('div'),kicker=make('span','kicker');nodes.kicker=kicker;nodes.title=make('h2');nodes.title.id='agentLabTitle';nodes.market=make('p','agentLabMarket');titleBlock.append(kicker,nodes.title,nodes.market);
  nodes.badge=make('span','agentLabBadge');nodes.badge.setAttribute('role','status');nodes.badge.setAttribute('aria-live','polite');heading.append(titleBlock,nodes.badge);
  nodes.detail=make('p','agentLabDetail');nodes.stale=make('p','agentLabStale');nodes.stale.setAttribute('role','status');nodes.meaning=make('p','agentLabMeaning');nodes.summary=make('p','agentLabSummary');
  const actions=make('div','agentLabActions');nodes.inspect=make('button','agentLabInspect');nodes.inspect.type='button';nodes.inspect.addEventListener('click',()=>inspect());nodes.refresh=make('button','agentLabRefresh');nodes.refresh.type='button';nodes.refresh.addEventListener('click',()=>refresh());nodes.used=make('span','agentLabUsed');actions.append(nodes.inspect,nodes.refresh,nodes.used);
  nodes.cards=make('div','agentLabGrid');nodes.roleNodes={};for(const role of ROLES){const card=make('article','agentRoleCard'),head=make('div','agentRoleHead'),name=make('h3'),badge=make('span','agentRoleBadge'),body=make('p','agentRoleSummary'),tools=make('small','agentRoleTools');head.append(name,badge);card.append(head,body,tools);nodes.cards.append(card);nodes.roleNodes[role]={card,name,badge,body,tools};}
  const progress=make('div','agentLabLearning');nodes.learningTitle=make('h3');nodes.learning=make('p');nodes.forward=make('p');progress.append(nodes.learningTitle,nodes.learning,nodes.forward);
  nodes.intelligence=make('section','agentIntelligence');nodes.intelligenceTitle=make('h3');nodes.intelligenceStatus=make('b');nodes.intelligenceModel=make('p');nodes.intelligenceBudget=make('p');nodes.intelligenceDetails=make('details');nodes.intelligenceSummary=make('summary');nodes.intelligenceContent=make('div');nodes.intelligenceDetails.append(nodes.intelligenceSummary,nodes.intelligenceContent);nodes.intelligence.append(nodes.intelligenceTitle,nodes.intelligenceStatus,nodes.intelligenceModel,nodes.intelligenceBudget,nodes.intelligenceDetails);progress.append(nodes.intelligence);
  nodes.performance=make('section','agentPerformance');nodes.performanceTitle=make('h3');nodes.performanceStatus=make('p');nodes.performanceActual=make('p');nodes.performanceCards=make('div','agentPerformanceGrid');nodes.performanceScope=make('p');nodes.performanceCalibration=make('p');nodes.performanceMeaning=make('p');nodes.performanceReview=make('small');nodes.performance.append(nodes.performanceTitle,nodes.performanceStatus,nodes.performanceActual,nodes.performanceCards,nodes.performanceScope,nodes.performanceCalibration,nodes.performanceMeaning,nodes.performanceReview);progress.append(nodes.performance);nodes.research=make('section','agentPerformance');progress.append(nodes.research);nodes.hybrid=make('section','agentPerformance');progress.append(nodes.hybrid);
  nodes.trace=make('details','agentLabTrace');nodes.traceTitle=make('summary');nodes.traceList=make('div','agentTraceList');nodes.trace.append(nodes.traceTitle,nodes.traceList);
  nodes.settings=make('details','agentLabSettings');nodes.settingsTitle=make('summary');const form=make('form','agentLabSettingsForm');const enabledLabel=make('label'),autoLabel=make('label'),budgetLabel=make('label');nodes.enabled=make('input');nodes.enabled.type='checkbox';nodes.automatic=make('input');nodes.automatic.type='checkbox';nodes.daily=make('input');nodes.daily.type='number';nodes.daily.min='0';nodes.daily.max='100';nodes.daily.step='1';nodes.enabledText=make('span');nodes.autoText=make('span');nodes.dailyText=make('span');enabledLabel.append(nodes.enabled,nodes.enabledText);autoLabel.append(nodes.automatic,nodes.autoText);budgetLabel.append(nodes.dailyText,nodes.daily);nodes.save=make('button');nodes.save.type='submit';form.append(enabledLabel,autoLabel,budgetLabel,nodes.save);form.addEventListener('submit',event=>{event.preventDefault();saveSettings();});nodes.budget=make('p','agentLabBudget');nodes.settingsNote=make('p','agentLabSettingsNote');nodes.settings.append(nodes.settingsTitle,form,nodes.budget,nodes.settingsNote);
  nodes.message=make('p','agentLabMessage');nodes.message.setAttribute('role','status');panel.append(heading,nodes.detail,nodes.stale,nodes.meaning,nodes.summary,actions,nodes.cards,progress,nodes.trace,nodes.settings,nodes.message);anchor.after(panel);return true;
 }
 function currentPayload(){if(!payload)return {agent_lab:{analysis_ready:false,status:'idle'}};const lab=object(payload.agent_lab||payload),run=object(lab.run);if(context&&((run.input_digest&&context.digest&&run.input_digest!==context.digest)||(run.evidence_hash&&context.evidenceHash&&run.evidence_hash!==context.evidenceHash)))return {agent_lab:{...lab,current:false}};return payload;}
 function render(){if(!build())return;const view=describeLab(currentPayload(),language());panel.dataset.state=view.state;panel.dir=language()==='en'?'ltr':'rtl';nodes.kicker.textContent=tr('بررسی با چهار ایجنت','Four-agent evidence review');nodes.title.textContent=tr('شواهد این تصمیم چگونه بررسی شده؟','How was this decision reviewed?');nodes.market.textContent=context?`${context.symbol} · ${context.frame}`:'';nodes.badge.textContent=view.title;nodes.detail.textContent=view.detail;nodes.stale.hidden=!view.stale;nodes.stale.textContent=view.staleText;nodes.meaning.textContent=view.meaning;nodes.summary.textContent=view.summary;nodes.summary.hidden=!view.summary;nodes.inspect.textContent=tr('بررسی همین بازار با ایجنت‌ها','Review this market with agents');nodes.inspect.disabled=posting||!view.canRun;nodes.refresh.textContent=tr('به‌روزرسانی وضعیت','Refresh status');nodes.refresh.disabled=posting;nodes.used.textContent=view.hasRun?view.usedText:'';
  for(const agent of view.agents){const card=nodes.roleNodes[agent.role];card.card.dataset.tone=agent.tone;card.name.textContent=agent.title;card.badge.textContent=agent.label;card.body.textContent=agent.summary||agent.reason||tr('هنوز نظر ثبت‌شده‌ای نداریم.','No opinion has been recorded yet.');card.tools.textContent=tr(`ابزارهای بررسی: ${agent.toolCalls} · درخواست AI: ${agent.llmCalls}`,`Evidence tools: ${agent.toolCalls} · AI requests: ${agent.llmCalls}`);}
  nodes.learningTitle.textContent=tr('آموزش و ارزیابی عملکرد','Learning and performance evaluation');nodes.learning.textContent=view.learningText;nodes.forward.textContent=view.forwardText;nodes.traceTitle.textContent=tr('شواهد و منابع بررسی‌شده','Evidence and sources reviewed');nodes.traceList.replaceChildren();if(view.identity)nodes.traceList.append(make('p','agentTraceIdentity',view.identity));
  if(intelligenceUI){const data=intelligenceUI.describe(object(currentPayload()?.agent_lab),language());nodes.intelligenceTitle.textContent=data.title;nodes.intelligenceStatus.textContent=data.status;nodes.intelligenceModel.textContent=data.modelText;nodes.intelligenceBudget.textContent=data.budgetText;nodes.intelligenceSummary.textContent=tr('شرط‌ها، علت‌ها و زمان بررسی بعدی','Conditions, reasons and next review');nodes.intelligenceContent.replaceChildren();for(const line of [...data.reasons,data.auditText,data.windowText,data.trainingText,...data.researchReasons,data.refreshText,data.errorText,data.runtimeText,data.next,...data.conditions.map(c=>(c.met?tr('تکمیل شده: ','Met: '):tr('در انتظار: ','Awaiting: '))+c.text),data.meaning])nodes.intelligenceContent.append(make('p',null,line));}
  const performance=describePerformance(object(currentPayload()?.agent_lab?.performance),language());nodes.performanceTitle.textContent=performance.title;nodes.performanceStatus.textContent=performance.status;nodes.performanceActual.textContent=performance.actualText;nodes.performanceCards.replaceChildren();for(const item of performance.cards){const card=make('article');card.append(make('b',null,item.title),make('p',null,item.detail),make('small',null,item.note));nodes.performanceCards.append(card);}nodes.performanceScope.textContent=performance.scope;nodes.performanceCalibration.textContent=performance.calibrationText;nodes.performanceMeaning.textContent=performance.meaning;nodes.performanceReview.textContent=performance.lastReview;
  root.ArashResearch?.render(nodes.research,currentPayload()?.agent_lab?.research_upgrades,language(),context);root.ArashHybridEngine?.render(nodes.hybrid,currentPayload()?.agent_lab,language(),context);
  if(!view.trace.length)nodes.traceList.append(make('p','agentTraceEmpty',tr('ابزار یا منبع بررسی‌شده‌ای برای این اجرا ثبت نشده است.','No evidence tool or source has been recorded for this run.')));
  for(const item of view.trace){const row=make('article','agentTraceRow');row.append(make('b',null,item.role+' · '+item.tool));if(item.summary)row.append(make('p',null,item.summary));for(const source of item.sources){const link=make('a','agentTraceLink',source.title);link.href=source.url;link.target='_blank';link.rel='noopener noreferrer';row.append(link);}nodes.traceList.append(row);}
  nodes.settings.hidden=!view.canManage;nodes.settingsTitle.textContent=tr('تنظیمات و سقف مصرف ایجنت‌ها','Agent settings and request limits');nodes.enabledText.textContent=tr('ایجنت‌ها فعال باشند','Enable agents');nodes.autoText.textContent=tr('بررسی خودکار تحلیل تازه','Automatically review fresh analysis');nodes.dailyText.textContent=tr('سقف روزانهٔ درخواست ایجنت‌ها','Daily agent request allowance');nodes.save.textContent=tr('ذخیرهٔ تنظیمات','Save settings');if(doc.activeElement!==nodes.daily)nodes.daily.value=String(view.settings.dailyCalls);if(doc.activeElement!==nodes.enabled)nodes.enabled.checked=view.settings.enabled;if(doc.activeElement!==nodes.automatic)nodes.automatic.checked=view.settings.automatic;nodes.budget.textContent=view.budgetText;nodes.settingsNote.textContent=tr('بررسی خودکار از اعتبار ارائه‌دهندهٔ AI استفاده می‌کند. دریافت وضعیت فقط نتیجهٔ موجود را می‌خواند.','Automatic review uses AI provider credit. Status checks only read existing results.');nodes.save.disabled=posting;place();
 }
 function schedule(pending){if(timer)root.clearTimeout(timer);if(!context||!doc)return;timer=root.setTimeout(()=>{timer=null;refresh();},pending?10000:60000);}
 async function request(url,options){if(!context||!build())return null;stopRequest();const gen=generation,ctx=context.key;controller=new root.AbortController();const active=controller;const timeout=root.setTimeout(()=>active.abort(),15000);
  try{const response=await root.fetch(url,{...options,credentials:'same-origin',headers:{'Content-Type':'application/json',...(options?.headers||{})},signal:active.signal});if(gen!==generation||ctx!==context?.key)return null;let value;try{value=await response.json();}catch{value=null;}if(gen!==generation||ctx!==context?.key)return null;if(!response.ok){const reason=response.status===401?'agent_auth_required':response.status===403?'agent_forbidden':'agent_status_unavailable';throw Object.assign(new Error(reason),{publicReason:reason});}const adapted=adaptResponse(value,payload,url,context);if(!adapted)throw new Error('invalid_agent_status');payload=adapted;nodes.message.textContent='';render();const view=describeLab(currentPayload(),language());schedule(view.pending);return value;
  }catch(error){if(gen!==generation||ctx!==context?.key)return null;if(active.signal.aborted&&controller!==active)return null;const reason=error.publicReason||'agent_status_unavailable';const prior=object(payload?.agent_lab);payload={agent_lab:{...prior,current:false,attempt:{state:'error',reason}}};render();nodes.message.textContent=reasons[reason][language()==='en'?1:0];schedule(false);return null;
  }finally{root.clearTimeout(timeout);if(controller===active)controller=null;}
 }
 function invalidate(){stopRequest();context=null;payload=null;posting=false;if(nodes.message)nodes.message.textContent='';render();}
 function refresh(){if(!context||posting)return Promise.resolve(null);return request(`/api/agents/status?symbol=${encodeURIComponent(context.symbol)}&timeframe=${encodeURIComponent(context.frame)}`,{method:'GET'});}
 async function inspect(){if(!context||posting||!describeLab(currentPayload(),language()).canRun)return;const key=context.key;posting=true;render();const value=await request('/api/agents/analyze',{method:'POST',body:JSON.stringify({symbol:context.symbol,timeframe:context.frame,language:language()})});if(context?.key===key){posting=false;render();}return value;}
 async function saveSettings(){const view=describeLab(currentPayload(),language());if(posting||!view.canManage)return;const daily=Number(nodes.daily.value);if(!Number.isInteger(daily)||daily<0||daily>100){nodes.message.textContent=tr('سقف روزانه باید عدد صحیح بین صفر تا ۱۰۰ باشد.','Daily allowance must be a whole number from 0 to 100.');return;}const settingsBody={enabled:nodes.enabled.checked,automatic:nodes.automatic.checked,daily_calls:daily};posting=true;render();const result=await request('/api/agents/settings',{method:'POST',body:JSON.stringify(settingsBody)});posting=false;render();if(result)nodes.message.textContent=tr('تنظیمات ایجنت‌ها ذخیره شد.','Agent settings saved.');return result;}
 function update(symbol,frame,engine){if(!doc||typeof symbol!=='string'||typeof frame!=='string'||!symbol||!frame)return;const digest=string(engine?.input_digest,128),evidenceHash=string(engine?.agent_evidence_hash,128),binding=[engine?.source_id,engine?.configuration_id,engine?.recipe_id,engine?.news?.signature].join('|'),key=[symbol,frame,digest,evidenceHash,binding,language()].join('|');const changed=context?.key!==key;context={symbol,frame,digest,evidenceHash,key,engine};if(changed){stopRequest();posting=false;if(payload?.agent_lab)payload={agent_lab:{...payload.agent_lab,current:false,attempt:{}}};render();refresh();}else render();}
 function boot(){if(!doc)return false;if(!booted){booted=true;doc.addEventListener('arash-language-change',()=>{if(context)update(context.symbol,context.frame,context.engine||{input_digest:context.digest});else render();});doc.addEventListener('visibilitychange',()=>{if(!doc.hidden&&context)refresh();});}if(build()){if(observer){observer.disconnect();observer=null;}render();return true;}if(!observer&&root.MutationObserver){observer=new root.MutationObserver(()=>{if(build()){observer.disconnect();observer=null;render();if(context)refresh();}});observer.observe(doc.documentElement,{childList:true,subtree:true});}return false;}
 const api={describePerformance,describeLab,safeSource,sourceLinks,adaptResponse,update,boot,refresh,invalidate};root.ArashAgents=api;if(typeof module==='object'&&module.exports)module.exports=api;
 if(doc){doc.readyState==='loading'?doc.addEventListener('DOMContentLoaded',boot):boot();}
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/chart-size.js */
/* Resize the existing chart surface; its data, viewport and signal levels stay mounted. */
(function(root){
  'use strict';
  function attach({chart,button,document:doc=root.document,window:win=root}){
    if(!chart||!button)return null;
    let expanded=false,nativeSeen=false,disposed=false,previousFocus=null;
    const home=button.parentNode,next=button.nextSibling;
    const header=chart.querySelector?.('.chartHeader');
    const external=home&&!chart.contains(button);
    const listeners=[];
    const listen=(target,name,fn)=>{target.addEventListener(name,fn);listeners.push(()=>target.removeEventListener(name,fn));};
    const resize=()=>win.requestAnimationFrame(()=>{if(!disposed)win.dispatchEvent(new win.Event('resize'));});
    function placeControl(inside){
      if(!external||!header)return;
      if(inside)header.append(button);
      else home.insertBefore(button,next?.parentNode===home?next:null);
    }
    function translate(){
      const english=(win.ArashStorage?.local || win.localStorage)?.getItem('arash-language')==='en';
      const fa=expanded?'بازگشت به اندازهٔ عادی':'بزرگ‌کردن چارت';
      const en=expanded?'Restore chart size':'Enlarge chart';
      button.dataset.fa=fa;button.dataset.en=en;button.textContent=english?en:fa;
      button.setAttribute('aria-label',button.textContent);
      button.setAttribute('title',expanded?(english?'Restore size (Esc)':'بازگشت به اندازهٔ عادی (Esc)'):button.textContent);
      button.setAttribute('aria-pressed',String(expanded));
    }
    function collapse(exitNative=true){
      if(!expanded)return;
      expanded=false;chart.classList.remove('chartExpanded');doc.body.classList.remove('chartExpandedPage');
      placeControl(false);
      translate();resize();
      if(exitNative&&doc.fullscreenElement===chart)Promise.resolve(doc.exitFullscreen()).catch(()=>{});
      const focus=previousFocus;previousFocus=null;
      if(focus?.isConnected!==false)focus?.focus?.({preventScroll:true});
    }
    function expand(){
      if(expanded||disposed)return;
      previousFocus=doc.activeElement;expanded=true;
      chart.classList.add('chartExpanded');doc.body.classList.add('chartExpandedPage');
      placeControl(true);
      translate();button.focus({preventScroll:true});resize();
      if(doc.fullscreenEnabled&&typeof chart.requestFullscreen==='function'){
        // Browsers without the Fullscreen API retain the same viewport-sized layout.
        try{Promise.resolve(chart.requestFullscreen()).then(()=>{
          if(!expanded&&doc.fullscreenElement===chart)Promise.resolve(doc.exitFullscreen()).catch(()=>{});
        }).catch(()=>{});}catch(_error){}
      }
    }
    listen(button,'click',()=>expanded?collapse():expand());
    listen(doc,'fullscreenchange',()=>{
      if(doc.fullscreenElement===chart){nativeSeen=true;resize();}
      else if(nativeSeen){nativeSeen=false;collapse(false);}
    });
    listen(doc,'keydown',event=>{
      if(!expanded)return;
      if(event.key==='Escape'){event.preventDefault();collapse();return;}
      if(event.key!=='Tab')return;
      const visible=[...chart.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),select:not([disabled]),summary,iframe,[tabindex]:not([tabindex="-1"])')]
        .filter(node=>node.getClientRects().length&&!node.closest('[hidden],[inert]'));
      const first=visible[0],last=visible.at(-1);
      if(event.shiftKey&&(doc.activeElement===first||!chart.contains(doc.activeElement))){event.preventDefault();last?.focus();}
      else if(!event.shiftKey&&(doc.activeElement===last||!chart.contains(doc.activeElement))){event.preventDefault();first?.focus();}
    });
    listen(doc,'arash-language-change',translate);translate();
    return {expand,collapse,isExpanded:()=>expanded,destroy(){collapse();disposed=true;for(const remove of listeners)remove();}};
  }
  function install(){
    const doc=root.document;if(!doc)return;
    const button=doc.getElementById('chartSizeToggle');
    if(button&&!button.dataset.chartSizeAttached){
      button.dataset.chartSizeAttached='true';attach({chart:doc.getElementById('marketChart'),button});
    }
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={attach};
  else if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',install,{once:true});
  else install();
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/ai-alerts.js */
(function(root){
 'use strict';
 const copy={
  api_credit_unavailable:[
   'اعتبار یا سهمیهٔ API کافی نیست؛ بررسی AI متوقف شده است.',
   'API credit or quota is insufficient; AI review is unavailable.',
   'آخرین درخواست با خطای اعتبار یا Billing رد شده است. موجودی و سقف مصرف حساب ارائه‌دهنده را بررسی کنید؛ ذخیره یا تعویض کلید به‌تنهایی اعتبار اضافه نمی‌کند. رفع مشکل با پاسخ موفق بعدی تأیید می‌شود.',
   'The last request was rejected for credit, quota or billing. Check the provider account balance and spending limits. Saving or replacing a key does not add credit. Recovery is confirmed by a later successful response.'],
  api_authentication_failed:[
   'کلید API یا مجوز دسترسی مشکل دارد.', 'The API key or permission failed.',
   'کلید و دسترسی مدل را در تنظیمات مدیر بررسی کنید. این خطا به معنی تمام‌شدن اعتبار نیست.',
   'Check the key and model access in admin settings. This does not mean credit is exhausted.'],
  api_provider_limit:[
   'ارائه‌دهنده فعلاً درخواست AI را محدود کرده است.', 'The AI provider is limiting requests.',
   'این پاسخ می‌تواند مربوط به نرخ درخواست یا سهمیه باشد؛ موجودی صفر از آن مشخص نمی‌شود.',
   'This may be a rate or quota limit; a zero balance cannot be inferred.'],
  api_connection_unavailable:[
   'آخرین بررسی اتصال AI موفق نبود.', 'The last AI connection check failed.',
   'علت می‌تواند اتصال یا پاسخ سرویس باشد؛ این هشدار، تمام‌شدن اعتبار را ثابت نمی‌کند.',
   'Connection or provider response may have failed; this does not prove empty credit.'],
  site_daily_limit:[
   'سقف روزانهٔ درخواست AI در سایت تمام شده است.', 'The site daily AI request limit was reached.',
   'این سقفِ داخلی سایت است و با اعتبار مالی API فرق دارد. پس از زمان بازنشانی دوباره درخواست مجاز می‌شود.',
   'This is the site limit, separate from API billing credit. Requests resume after the reset time.']
 };
 function describe(payload,language='fa'){
  const en=language==='en',state=payload?.status||payload||{};
  if(!state.enabled||!state.configured)return [];
  return (Array.isArray(state.alerts)?state.alerts:[]).filter(a=>copy[a?.code] && !(a.provider==='gonka' && a.code==='api_authentication_failed')).slice(0,5).map(a=>{
   const c=copy[a.code],provider={gonka:'GonkaRouter',openai:'OpenAI',deepseek:'DeepSeek',openrouter:'OpenRouter'}[a.provider];
   let detail=c[en?3:2];
   if(a.observed_at&&Number.isFinite(Number(a.observed_at))){
    detail+=' '+(en?'Observed: ':'زمان مشاهده: ')+new Date(Number(a.observed_at)*1000).toLocaleString(en?'en-GB':'fa-IR');
    if(a.stale)detail+=' '+(en?'This observation is old; recovery is not confirmed.':'این مشاهده قدیمی است؛ رفع مشکل هنوز تأیید نشده است.');
   }
   if(a.code==='site_daily_limit'&&Number.isFinite(Number(a.resets_at))){
    detail+=' '+(en?'Reset: ':'بازنشانی: ')+new Date(Number(a.resets_at)*1000).toLocaleString(en?'en-GB':'fa-IR');
   }
   return {code:a.code,title:(provider?provider+' · ':'')+c[en?1:0],detail,severity:a.code==='api_credit_unavailable'?'error':'warning'};
  });
 }
 const api={describe};if(typeof module==='object'&&module.exports)module.exports=api;
 if(!root?.document)return;root.ArashAiAlerts=api;
 const document=root.document;let panel=null,last=null,timer=null,active=false,pending=false,stale=false;
 const en=()=>(root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en';
 const text=(fa,english)=>en()?english:fa;
 function render(){
  const rows=describe(last,en()?'en':'fa');
  if(!rows.length){if(panel)panel.hidden=true;return;}
  if(!panel){
   panel=document.createElement('aside');panel.id='apiCreditAlertPanel';panel.className='aiServiceAlerts';
   panel.setAttribute('role','status');panel.setAttribute('aria-live','polite');
   const anchor=document.querySelector('main');if(!anchor)return;anchor.prepend(panel);
  }
  panel.replaceChildren();panel.hidden=false;panel.dir=en()?'ltr':'rtl';
  for(const row of rows){
   const box=document.createElement('div');box.className='aiServiceAlert '+row.severity;
   const title=document.createElement('strong');title.textContent=row.title;
   const detail=document.createElement('p');detail.textContent=row.detail;box.append(title,detail);panel.append(box);
  }
  if(stale){const note=document.createElement('p');note.textContent=text('وضعیت تازه دریافت نشد؛ آخرین هشدار حفظ شده است.','Could not refresh status; the last alert is retained.');panel.append(note);}
  const link=document.createElement('a');link.href='/admin#centralForm';link.textContent=text('بررسی تنظیمات AI','Review AI settings');
  const refresh=document.createElement('button');refresh.type='button';refresh.textContent=text('به‌روزرسانی وضعیت','Refresh status');refresh.disabled=pending;refresh.addEventListener('click',poll);
  const note=document.createElement('small');note.textContent=text('این بررسی فقط وضعیت ثبت‌شده را می‌خواند و اعتبار AI مصرف نمی‌کند. موجودی مالی دقیق از روی کلید قابل مشاهده نیست.','This check reads recorded status without AI calls. Exact billing balance is not visible from the key.');
  panel.append(link,refresh,note);
 }
 async function poll(){
  if(!active||pending||document.hidden)return;pending=true;
  try{
   const response=await root.fetch('/api/admin/ai-alerts',{cache:'no-store',credentials:'same-origin'});
   if(response.status===401||response.status===403){active=false;last=null;root.clearInterval(timer);render();return;}
   if(!response.ok)throw new Error('status_unavailable');
   last=await response.json();stale=false;
  }catch(error){stale=true;}finally{pending=false;render();}
 }
 async function start(){
  try{
   const response=await root.fetch('/api/me',{cache:'no-store',credentials:'same-origin'});
   if(!response.ok)return;const me=await response.json();if(me.user?.role!=='admin')return;
   active=true;await poll();timer=root.setInterval(poll,60000);
   document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
   root.addEventListener('storage',event=>{if(event.key==='arash-language')render();});
   document.addEventListener('arash-language-change',render);
  }catch(error){/* No account status means no admin-only information is shown. */}
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})(typeof window!=='undefined'?window:null);

;
