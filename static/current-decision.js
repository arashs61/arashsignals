/* Current prediction and new-entry status. A saved trade is never a new forecast. */
(function(root){
  'use strict';
  const terminal=new Set(['STOPPED','TARGET_COMPLETE','TIME_EXIT','EXPIRED','INVALIDATED']);
  const prices=['entry','stop','tp1','tp2','tp3'];
  const frame=value=>String(value||'').toUpperCase().replace(/M$/,'').replace(/^1D$/,'D');
  function tradeEntryApproved(engine,signal){
    // A profit model approves one frozen, source-bound plan. It cannot approve
    // a later AI edit or turn a PAPER scenario into a recorded entry in the UI.
    const e=engine||{},m=e.entry_model||{},b=m.plan_binding||{},c=e.candidate||{},context=m.context||{};
    const matches=p=>Boolean(p && ['LONG','SHORT'].includes(b.side) && p.side===b.side
      && typeof b.symbol==='string' && b.symbol.length>0 && String(p.source_symbol||p.symbol||'').toUpperCase()===b.symbol.toUpperCase()
      && frame(b.timeframe) && frame(p.timeframe)===frame(b.timeframe)
      && Number(b.signal_time)>0 && Number(p.signal_time)===Number(b.signal_time)
      && prices.every(key=>typeof b[key]==='number' && Number.isFinite(b[key]) && b[key]>0
        && typeof p[key]==='number' && Number.isFinite(p[key]) && p[key]===b[key]));
    if(m.basis!=='trade_outcome' || m.approved!==true || m.side!==b.side
      || Number(m.signal_time)!==Number(b.signal_time) || !matches(c))return false;
    if(typeof b.source_id!=='string' || !/^[a-f0-9]{64}$/.test(b.source_id) || b.source_id!==e.source_id || b.source_id!==context.source_id
      || typeof b.data_provider!=='string' || !b.data_provider || b.data_provider!==c.data_provider || b.data_provider!==context.provider
      || context.symbol!==b.symbol || frame(context.timeframe)!==frame(b.timeframe)
      || typeof b.round_trip_cost_bps!=='number' || !Number.isFinite(b.round_trip_cost_bps) || b.round_trip_cost_bps<0
      || b.round_trip_cost_bps!==c.round_trip_cost_bps)return false;
    if(typeof e.provider==='string' && /^[A-Z][A-Z0-9_]*$/.test(e.provider) && e.provider!==b.data_provider)return false;
    if(signal!==undefined && (!matches(signal) || !(Number(signal.id)>0)
      || !['server_native','tradingview_webhook'].includes(signal.signal_source)
      || signal.data_provider!==b.data_provider || signal.round_trip_cost_bps!==b.round_trip_cost_bps))return false;
    return true;
  }
  function build(input,language='fa'){
    const en=language==='en', t=(fa,eng)=>en?eng:fa;
    const e=input.engine||{}, m=e.ml||{}, s=input.signal||{}, c=e.candidate||{};
    const seconds=Number(input.frameSeconds)||1800, now=Number(input.now)||Date.now()/1000;
    const closed=Number(e.last_closed_time)||0;
    const fresh=closed>0 && now>=closed+seconds && now<closed+seconds*4;
    const dataOk=Boolean(input.dataExact && fresh && !['market_data_unavailable','stale_market_data','not_enough_candles','invalid_engine_configuration'].includes(e.state));
    const sameModelBar=Number(m.last_candle_time)===closed;
    const available=Boolean(dataOk && m.available && sameModelBar);
    const validated=Boolean(available && m.gates?.validation);
    const approved=Boolean(validated && m.approved && ['LONG','SHORT'].includes(m.signal));
    const record={...s,signal_source:s.signal_source||input.signalSource};
    const selectedMarketMatches=(!input.symbol||String(input.symbol).toUpperCase()===String(c.symbol||'').toUpperCase())
      && (!input.timeframe||frame(input.timeframe)===frame(c.timeframe));
    const tradeApproved=Boolean(dataOk && input.issued && selectedMarketMatches && tradeEntryApproved(e,record));
    const entryApproved=e.entry_model?.basis==='trade_outcome'?tradeApproved:approved;
    const entrySide=tradeApproved?c.side:entryApproved?m.signal:null;
    const horizon=Number(m.prediction_horizon_bars)||0;
    const period=horizon? t(`${horizon} کندل آینده؛ حدود ${horizon*seconds/60} دقیقه`,`${horizon} future bars; about ${horizon*seconds/60} minutes`):'—';
    const sideName=side=>side==='LONG'?t('خرید','Long'):side==='SHORT'?t('فروش','Short'):t('نامشخص','Unclear');
    const prediction=m.signal==='LONG'?t('احتمال حرکت صعودی بیشتر است','Upward move is more likely'):m.signal==='SHORT'?t('احتمال حرکت نزولی بیشتر است','Downward move is more likely'):t('جهت مشخصی برتری ندارد','No clear directional advantage');
    const r={state:'waiting',title:t('ورود تازه تأیید نشده','No new entry confirmed'),detail:'',analysisFresh:dataOk,modelApproved:entryApproved,modelSide:entrySide,entryBasis:tradeApproved?'trade_outcome':'direction',directionModelApproved:approved,
      direction:t('بدون پیش‌بینی معتبر','No validated prediction'),status:t('انتظار','Wait'),
      forecast:t('در انتظار داده و مدل','Waiting for data and model'),horizon:period,probabilities:'',
      modelNote:t('مدل داخلی روی کندل‌های بسته‌شده محاسبه می‌شود. انتخاب AI بیرونی نیز برای صدور ورود جدید لازم است.','The internal model uses closed bars. External AI plan selection is also required for new issuance.'),
      asOf:closed?new Date((closed+seconds)*1000).toLocaleString(en?'en-GB':'fa-IR',{timeZone:'UTC'})+' UTC':'—'};
    if(available){
      r.forecast=validated?prediction:t('خروجی مدل هنوز اعتبار کافی ندارد','Model output has not passed validation');
      r.direction=validated?(m.signal==='LONG'?t('صعودی','Upward'):m.signal==='SHORT'?t('نزولی','Downward'):t('نامشخص','Unclear')):r.direction;
      if(validated){
        const pct=x=>(100*Number(x||0)).toFixed(0)+'%';
        r.probabilities=t(`برآورد مدل: صعود ${pct(m.probability_long)} · نزول ${pct(m.probability_short)} · خنثی ${pct(m.probability_wait)}`,`Model estimates: up ${pct(m.probability_long)} · down ${pct(m.probability_short)} · neutral ${pct(m.probability_wait)}`);
        r.modelNote=t('این برآورد برای قیمت پایان بازهٔ پیش‌بینی است؛ حرکت لحظه‌ای و احتمال برد معامله را نشان نمی‌دهد.','This estimates the price at the end of the forecast horizon, not each price tick or the chance of a winning trade.');
      }
    }
    const tracking=input.issued && ['OPEN','PARTIAL'].includes(input.trackingStatus);
    const freshEntry=Boolean(input.signalReady && entryApproved && e.state==='ready'
      && s.side===c.side && s.side===entrySide && Number(s.signal_time)===Number(c.signal_time)
      && !['late','warning','unavailable'].includes(input.timing));
    if(tracking && !freshEntry){
      r.state='manage';r.status=t('پیگیری طرح قبلی','Tracking existing plan');
      r.title=t(`طرح ${sideName(s.side)} شماره ${s.id} در حال پیگیری است`,`Recorded ${sideName(s.side)} plan #${s.id} is being tracked`);
      r.detail=t('جهت و سطوح این طرح ثابت‌اند و دستور ورود تازه نیستند. نتیجه و حد ضرر را در بخش پیگیری ببینید.', 'Its direction and levels stay fixed; this is not a new-entry instruction. See tracking for the stop and outcome.');
      if(approved && m.signal!==s.side)r.detail+=' '+t('پیش‌بینی تازه مدل با این طرح مخالف شده است؛ معامله قبلی خودکار معکوس نمی‌شود.','The new model prediction opposes this plan; the existing trade is not automatically reversed.');
      if(!dataOk)r.detail+=' '+t('داده تازه نداریم؛ وضعیت واقعی معامله را در کارگزار بررسی کنید.','Fresh data is missing; check the actual position with your broker.');
      return r;
    }
    if(!dataOk){
      r.detail=t('دادهٔ تازه و قابل بررسی نداریم. اتصال منابع در حال بررسی است؛ تا دریافت داده، جهت خرید یا فروش اعلام نمی‌شود.','Fresh, verifiable data is missing. Source connections are being checked; no buy or sell direction is asserted until data arrives.');
      if(!e.state)r.detail=t('در حال دریافت کندل‌ها و محاسبه مدل؛ نتیجه پس از آماده‌شدن داده نمایش داده می‌شود.','Fetching bars and calculating the model. The result appears when data is ready.');
      if(e.state==='analysis_queued')r.detail=t('تحلیل این نماد در صف پردازش سرور است؛ نتیجه خودکار نمایش داده می‌شود. نگه‌داشتن صفحه باز لازم نیست.','This market is queued for server analysis. The result updates automatically; the page does not need to remain open.');
      if(e.state==='invalid_engine_configuration')r.detail=t('تنظیم هزینهٔ معامله معتبر نیست؛ مدیر باید آن را اصلاح کند تا تحلیل ادامه پیدا کند.','The trading cost configuration is invalid. The admin must correct it before analysis can continue.');
    }else if(e.entry_model?.basis==='trade_outcome' && !tradeApproved){
      r.detail=input.reasonText||t('تأیید مدل نتیجهٔ معامله با همین طرح، منبع و سیگنال ثبت‌شده قابل احراز نیست؛ ورود تازه تأیید نمی‌شود.','Trade-outcome approval cannot be verified for this exact plan, source and recorded signal; no new entry is confirmed.');
    }else if(!tradeApproved && !available){
      const n=Number(m.training_samples)||0;
      r.detail=t(`مدل هنوز آماده نیست (${n} نمونه آموزشی). برنامه تاریخچه بیشتری درخواست می‌کند؛ اگر این وضعیت باقی ماند، مدیر دسترسی تاریخچه را بررسی کند.`,`The model is not ready (${n} training samples). More history is requested; if this persists, the admin should check history access.`);
      if(m.reason==='not_enough_target_classes')r.detail=t('دادهٔ آموزشی تنوع کافی بین صعود، نزول و حالت خنثی ندارد. تاریخچهٔ متنوع‌تری لازم است؛ فعلاً پیش‌بینی معتبر نداریم.','Training data lacks a mix of rising, falling and neutral examples. More varied history is needed; there is no valid forecast yet.');
      else if(m.available && !sameModelBar)r.detail=t('خروجی مدل مربوط به کندل قبلی است؛ منتظر محاسبهٔ همین کندل بسته‌شده بمانید.','The model output belongs to an older bar. Wait for evaluation of the current closed bar.');
      else if(m.reason && m.reason!=='not_enough_training_data')r.detail=t('اجرای مدل با خطا روبه‌رو شد. مدیر گزارش فنی مدل را بررسی کند؛ نتیجهٔ قدیمی به‌جای پیش‌بینی تازه نمایش داده نمی‌شود.','The model failed to run. The admin should inspect its technical report; an old prediction is not substituted for a new one.');
    }else if(!tradeApproved && !validated && m.validation?.quality_target?.supported===false){
      r.detail=t('مدل محاسبه شد، اما آزمون جداگانه هنوز هدف دقت جهت ۸۰٪ را پشتیبانی نمی‌کند. این مقدار تضمین Win Rate معامله نیست. تعداد نمونه و بازه آماری را در صفحه تحلیل ببینید.','The model ran, but held-out evidence does not support the 80% directional target. This is not a guaranteed trade win rate. See sample counts and the interval on Analysis.');
    }else if(!tradeApproved && !validated){
      const v=m.validation||{};
      r.detail=Number(v.folds)<3 || Number(v.directional_predictions)<30
        ?t('دادهٔ آزمون کافی نیست. تاریخچه بیشتری لازم است تا کیفیت پیش‌بینی روی دوره‌های جداگانه بررسی شود.','Validation has too few samples. More history is needed to test predictions on separate periods.')
        :t('مدل آزمون کیفیت روی گذشته را نگذرانده؛ پیش‌بینی آن مبنای ورود قرار نمی‌گیرد. نتیجهٔ تازه پس از بسته‌شدن کندل بررسی می‌شود.','The model did not pass historical quality checks, so its prediction cannot authorize entry. Reassessment follows a closed bar.');
    }else if(!entryApproved){
      r.detail=t('مدل هنوز جهتِ به‌اندازه کافی قوی و متناسب با شرایط بازار ندارد. پس از بسته‌شدن کندل دوباره بررسی می‌شود.','The model lacks a sufficiently strong direction for these market conditions. It is reassessed after a bar closes.');
    }else if(e.state!=='ready' || c.side!==entrySide){
      r.detail=input.reasonText||t('پیش‌بینی مدل آماده است، اما شرایط فنی ورود کامل نیست. منتظر تکمیل شرط روی کندل بسته بمانید.','A model prediction is available, but technical entry conditions are incomplete. Wait for confirmation on a closed bar.');
    }else if(!input.issued || !input.signalReady || terminal.has(input.trackingStatus) || Number(s.signal_time)!==Number(c.signal_time) || s.side!==c.side){
      r.detail=t('تحلیل تازه آماده است، اما سیگنال تازهٔ قابل ورود ثبت نشده است. سوابق قبلی را به‌عنوان ورود جدید استفاده نکنید.','The new analysis is ready, but no eligible new signal has been recorded. Previous records are not new entries.');
    }else if(['late','warning','unavailable'].includes(input.timing)){
      r.detail=t('قیمت فعلی در محدودهٔ مناسب ورود ثبت‌شده نیست یا هنوز تأیید نشده؛ منتظر فرصت تازه بمانید.','The current price is outside the recorded entry area, or is unverified. Wait for a fresh opportunity.');
    }else if(!input.contractConfirmed){
      r.detail=t('تأیید موتور و مدل برقرار است؛ پیش از محاسبه حجم، مشخصات قرارداد کارگزار را تأیید کنید.','Engine and model agree. Confirm the broker contract settings before calculating position size.');
    }else{
      r.state=s.side==='LONG'?'buy':'sell';r.status=tradeApproved?t('تأیید موتور و مدل نتیجهٔ معامله','Engine + trade-outcome model confirmed'):t('تأیید موتور و مدل','Engine + model confirmed');
      r.title=t(`سیگنال تازهٔ ${sideName(s.side)} تأیید شد`,`New ${sideName(s.side)} signal confirmed`);
      r.detail=t('قیمت ورود، حد ضرر و هدف‌های همین سیگنال روی چارت مشخص‌اند. این تأیید، تضمین رسیدن قیمت به هدف نیست.','This signal’s entry, stop and targets are marked on the chart. Confirmation does not guarantee that a target will be reached.');
      if(tradeApproved)r.detail+=' '+t('مبنای تأیید مدل، نتیجهٔ معامله پس از هزینه با همین سطوح است؛ آزمون جهت قیمت جداگانه گزارش می‌شود.','Model approval is based on after-cost trade outcomes for these exact levels; price-direction validation is reported separately.');
    }
    if(!input.issued && Number(s.scenario_id)>0){
      const technical=dataOk && e.technical_ready===false?(input.technicalReasonText||input.reasonText||''):'';
      r.newEntry={title:t('ورود تازه در تحلیل فعلی','New entry in the current analysis'),state:r.state,allowed:false,
        detail:technical?t('شرط فنی تحلیل تازه: ','Fresh technical condition: ')+technical+(r.detail&&r.detail!==technical?' '+r.detail:''):r.detail};
    }
    return r;
  }
  function levelsVisible({issued,valid,recorded=false,requested='auto'}){
    // Chart visibility describes a saved plan, independently of entry approval.
    // A transient developing setup must not look like a recorded entry plan.
    return Boolean(valid && requested!=='hidden' && (issued||recorded));
  }
  function planKey(signal,symbol,timeframe,source,provider='',sourceId=''){
    if(!signal)return '';
    return JSON.stringify([symbol,String(timeframe),source,provider,sourceId,signal.data_provider||'',signal.id||0,signal.scenario_id||0,
      signal.signal_time||signal.anchored_at,signal.side,signal.entry,signal.stop,signal.tp1,signal.tp2,signal.tp3]);
  }
  function levelMode(requested,binding,current){
    // Research visibility belongs to one frozen plan, never the next market or setup.
    return requested==='scenario'&&(!binding||binding!==current)?'auto':requested;
  }
  const api={build,levelsVisible,planKey,levelMode,tradeEntryApproved};
  if(typeof module==='object'&&module.exports)module.exports=api;
  root.ArashCurrentDecision=api;
})(typeof window!=='undefined'?window:globalThis);
