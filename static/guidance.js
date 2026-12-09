(function(root) {
  'use strict';
  const choose = (lang, fa, en) => lang === 'en' ? en : fa;
  const terms = (text, lang) => root.ArashI18n?.technicalTerms?.(text, lang) ?? text;
  const reasons = {
    paper_technical_plan_changed:['جهت طرح پس از تحلیل فنی تغییر کرده است؛ تأیید فنی قبلی به جهت تازه منتقل نمی‌شود.','The plan direction changed after technical analysis; the prior technical approval does not transfer to the new direction.'],
    successor_setup_not_after_exit:['طرح قبلی پایان یافته؛ ستاپ فعلی از قبلِ خروج آن باقی مانده است. برای ورود هم‌جهت، شکست یا Retest تأییدشدهٔ تازه پس از خروج لازم است.','The previous plan has ended; this setup predates its exit. Another entry in the same direction requires a new confirmed break or retest after that exit.'],
    successor_source_unverified:['منبعِ شاهد ستاپ تازه تأیید نشد؛ ورود مجدد منتشر نمی‌شود.','The fresh setup evidence source could not be verified; no successor entry is published.'],
    successor_predecessor_unverified:['زمان پایان طرح قبلی برای بررسی ورود مجدد معتبر نیست؛ سطوح قبلی حفظ شده‌اند.','The previous plan’s terminal timing could not be verified for re-entry. Original levels are retained.'],
    successor_technical_setup_unconfirmed:['طرح قبلی پایان یافته؛ شرایط فنی ورود هم‌جهت تازه هنوز کامل نیست. سطوح و نتیجهٔ طرح قبلی حفظ شده‌اند.','The previous plan has ended; the technical conditions for a fresh same-direction entry are incomplete. Its original levels and result are retained.'],
    successor_fresh_trigger_required:['طرح قبلی پایان یافته؛ برای ورود هم‌جهت، شکست یا Retest تأییدشدهٔ تازه پس از خروج لازم است. TP قبلی به Entry تازه تبدیل نمی‌شود.','The previous plan has ended. A new confirmed break or retest after its exit is required for another entry in the same direction. A prior TP is not a new entry.'],
    successor_trigger_unverified:['شاهد معتبرِ ستاپ تازه برای ورود مجدد موجود نیست؛ طرح قبلی و نتیجهٔ آن حفظ شده‌اند.','Verified evidence of a fresh re-entry setup is unavailable. The prior plan and outcome are retained.'],
    learned_loss_risk:['فیلتر ریسکِ یادگرفته‌شده از نتایج معتبر قبلی، این موقعیت را پس از بررسی‌های اصلی مناسب تشخیص نداد. جزئیات آموزش و Forward در بخش ایجنت‌ها آمده است.','The validated outcome-learning risk filter rejected this opportunity after the original checks. Training and Forward details are shown in Agents.'],
    ai_decision_not_enabled:['تصمیم AI لازم است؛ مدیر باید سرویس بیرونی و کلید آن را فعال کند. فعلاً ورود صادر نمی‌شود.','AI selection is required. Admin must enable the external service and key; no new entry.'],
    ai_decision_rejected:['AI این موقعیت را برای ورود انتخاب نکرد؛ منتظر تحلیل بعدی باشید.','AI did not select this entry. Wait for the next analysis.'],
    ai_decision_busy:['تصمیم AI در صف است؛ نتیجه دوباره بررسی می‌شود.','AI selection is busy; analysis will retry.'],
    ai_decision_unavailable:['پاسخ معتبر AI دریافت نشد؛ این موقعیت تأیید نمی‌شود. اتصال و اعتبار API را در مدیریت بررسی کنید.','No valid AI selection. Entry blocked; check API access and credit in Admin.'],
    ai_decision_daily_limit:['سقف روزانه درخواست تصمیم AI تکمیل شد؛ تا بازنشانی روزانه UTC درخواست جدید ارسال نمی‌شود.','The daily AI selection limit has been reached; new requests resume after the UTC daily reset.'],
    ai_decision_actor_unavailable:['حساب معتبر درخواست‌کننده برای بازبینی نهایی مشخص نیست؛ پس از ورود به حساب، همین بازار را روی چارت باز کنید.','A trusted requesting account is unavailable for final review. Sign in and open this market on the chart.'],
    ai_decision_user_daily_limit:['سقف روزانه مشترک درخواست‌های AI این حساب تکمیل شده است؛ پس از بازنشانی روزانه دوباره بررسی می‌شود.','This account’s shared daily AI request allowance has been reached. Review resumes after the daily reset.'],
    ai_decision_central_daily_limit:['سقف روزانه مشترک سرویس مرکزی AI تکمیل شده است؛ مدیر می‌تواند وضعیت سهمیه را بررسی کند.','The central AI service’s shared daily allowance has been reached. The administrator can check the quota status.'],
    entry_review_not_requested:['این بررسی اولیه بازبینی نهایی ورود را درخواست نکرده است؛ شروط نهایی موتور و AI را روی چارت بررسی کنید.','This preliminary scan has not requested final entry review. Check the final engine and AI conditions on the chart.'],
    screening_prequalified:['شروط بررسی اولیه برقرار است؛ این نامزد مجوز ورود نیست و به بررسی نهایی روی چارت نیاز دارد.','Preliminary screening passed. This candidate does not authorize entry and needs final review on the chart.'],
    tracking_history_unavailable:['کندل‌های بستهٔ لازم برای پیگیری کامل نیستند؛ طرح و سطوح اولیه حفظ شده‌اند. ثبت TP و خروج پس از بازیابی داده بررسی می‌شود؛ این وضعیت، رد تازهٔ ورود یا پایان معامله نیست.','Required closed candles for tracking are incomplete. The original plan and levels are retained. TP and exit checks await data recovery; this is not a new entry rejection or a completed trade.'],
    ai_decision_stale:['هنگام پاسخ AI کندل جدید شروع شد؛ منتظر تحلیل تازه باشید.','A new candle started during AI selection. Wait for fresh analysis.'],
    ai_decision_invalid_plan:['سطوح ورود معتبر نبودند؛ سیگنال صادر نشد.','Invalid entry levels; no signal issued.'],
    liquidity_evidence_incomplete:['نقدشوندگی یا Spread همان منبعِ تحلیل تأیید نشد؛ ورود تازه پیشنهاد نمی‌شود.','Liquidity or spread could not be verified for the analysis venue; no entry recommendation.'],
    ai_quality_target_unproven:['مدل هنوز آزمون دقت لازم را نگذرانده است؛ فعلاً ورود تأیید نمی‌شود. دلیل و شواهد در صفحه تحلیل است.','The model has not passed the required accuracy check. Entry is not approved; see Analysis for evidence.'],
    trade_entry_model_unavailable:['مدل نتیجهٔ معاملهٔ معتبر و فعال برای همین بازار و منبع در دسترس نیست؛ ورود از مسیر مدل معامله تأیید نمی‌شود.','No active validated trade-outcome model is available for this market and source; the trade-model path cannot approve entry.'],
    trade_entry_model_unproven:['مدل نتیجهٔ معامله هنوز شواهد کافی برای بازده مثبت پس از هزینه ندارد؛ تأیید ورود صادر نمی‌شود.','The trade-outcome model lacks sufficient evidence of positive after-cost returns; entry is not approved.'],
    trade_entry_candidate_rejected:['مدل معتبرِ نتیجهٔ معامله، این طرح و سطوح را از نظر بازده پس از هزینه مناسب تشخیص نداد.','The validated trade-outcome model did not admit this plan and its levels on after-cost return criteria.'],
    trade_entry_plan_changed:['جهت یا سطوح طرح پس از ارزیابی مدل معامله تغییر کرده‌اند؛ تأیید قبلی به این طرح منتقل نمی‌شود.','The plan direction or levels changed after trade-model evaluation; the earlier approval does not transfer to this plan.'],
    intelligence_evidence_incomplete:['تأیید مدل یا پوشش خبر کامل نیست؛ ورود تازه تأیید نشده است.','Model approval or news coverage is incomplete; no new entry approval.'],
    news_risk_alert:['عنوان خبری مرتبط با ریسک دیده شده؛ ورود تازه متوقف است. منابع را در تحلیل بررسی کنید.','A relevant risk headline blocked new entry. Review sources on Analysis.'],
    macro_event_pause:['خبر اقتصادی تازه منتشر شده؛ ورود تازه موقتاً متوقف است.','A fresh macro headline temporarily blocks new entry.'],
    news_coverage_unavailable:['خبر تازه از منابع بررسی‌شده دریافت نشد؛ ورود تازه تا بازیابی پوشش متوقف است.','Fresh news coverage is unavailable; new entry is blocked until coverage recovers.'],
    structural_stop_too_wide:["حد ضرر بیرون محدوده ساختاری بیش از حد دور است؛ منتظر نقطه ورود نزدیک‌تر بمانید.","A stop beyond market structure is too far away; wait for a closer entry."],
    recorded_paper_scenario:['این سناریو برای پیگیری آزمایشی ثبت شده؛ مجوز ورود واقعی نیست. سطوح اولیه ثابت‌اند.','This scenario is saved for paper tracking, not approved real entry. Original levels are fixed.'],
    research_no_sweep_ifvg:['شکار سقف/کف و اولین بسته‌شدن مخالف شکاف، هم‌زمان طبق قواعد آزمون پیدا نشد.','No liquidity sweep and first inverse gap close matched the research rules.'],
    research_ambiguous_setup:['هر دو جهت با قواعد پژوهشی تطبیق داشتند؛ برای جلوگیری از انتخاب دلخواه ورودی ثبت نشد.','Both directions matched the research rules; no arbitrary side was selected.'],
    research_insufficient_history:['برای بررسی قواعد پژوهشی، کندل بسته کافی نداریم.','Not enough closed bars for the research rules.'],
    research_invalid_volatility:['دامنه نوسان معتبر نیست؛ حد ضرر قابل محاسبه نیست.','Invalid volatility; no stop can be calculated.'],
    analysis_queued:['تحلیل در صف پردازش سرور است؛ نتیجه خودکار نمایش داده می‌شود.','Analysis is queued on the server. The result will appear automatically.'],
    analysis_failed:['تحلیل این بار کامل نشد؛ سرور دوباره تلاش می‌کند.','Analysis did not complete. The server will retry.'],
    analysis_capacity:['ظرفیت بازارهای تحت بررسی پر است؛ از تنظیمات حساب یک بازار را حذف کنید.','The monitored-market limit is reached. Remove a market in account settings.'],
    inconsistent_data_sources:['منابع بازه‌ها هماهنگ نیستند؛ موتور در حال بررسی یک منبع مشترک است.','The timeframe sources are inconsistent. The engine is checking a shared source.'],
    daily_signal_limit:['سقف سیگنال تأییدشده امروز برای این نماد و بازه پر شده است؛ طرح قبلی را در سابقه ببینید.','The daily confirmed-signal limit for this market/timeframe has been reached. See the previous plan in history.'],
    ambiguous_direction: ['هیچ‌کدام از جهت‌های خرید و فروش برتری کافی ندارند.', 'Neither direction has a sufficient advantage.'],
    higher_timeframes_incomplete: ['تاریخچه حداقل یکی از بازه‌های تأیید کافی نیست؛ دریافت تاریخچه قدیمی‌تر دوباره بررسی می‌شود.', 'At least one confirmation timeframe has too little history; deeper history will be checked again.'],
    structure_not_confirmed: ['جهت قیمت مشخص شده، اما شرط شروع ورود هنوز برقرار نیست. فقط بسته‌شدن کندل کافی نیست؛ شکست سطح یا ادامه حرکت پس از بازگشت به میانگین باید تأیید شود.', 'Price has a directional bias, but the entry trigger has not passed. A candle close alone is insufficient: a level break or continuation after a moving-average retest must be confirmed.'],
    higher_timeframes_not_aligned: ['روند بازه‌های بالاتر هم‌جهت نیست؛ منتظر هماهنگ‌شدن روندها باشید.', 'Higher timeframe trends disagree. Wait for alignment.'],
    local_trend_incomplete: ['روند این بازه هنوز تأیید نشده؛ کندل بعدی دوباره بررسی می‌شود.', 'The local trend is not confirmed. The next closed candle will be checked.'],
    abnormal_signal_candle: ['کندل سیگنال نوسان غیرعادی دارد؛ منتظر شرایط آرام‌تر باشید.', 'The signal candle has unusual volatility. Wait for steadier conditions.'],
    insufficient_room: ['تا مانع قیمتی بعدی فضای کافی برای هدف وجود ندارد.', 'There is not enough room to the next price barrier.'],
    ranging_market: ['قیمت در محدوده Range است؛ موتور هنوز ورود روندی را تأیید نمی‌کند.', 'The market is ranging; a trend entry is not confirmed.'],
    cost_too_high_for_stop: ['هزینه معامله نسبت به فاصله حد ضرر زیاد است؛ هزینه حساب را بررسی کنید.', 'Trading costs are too large relative to the stop distance. Check account costs.'],
    trend_overextended: ['قیمت از محدوده مناسب ورود دور شده؛ منتظر فرصت تازه باشید.', 'Price has moved beyond the entry area. Wait for a fresh setup.'],
    quality_votes_insufficient: ['تعداد تأییدهای فنی کافی نیست؛ منتظر تکمیل شرایط باشید.', 'Not enough technical confirmations. Wait for the remaining conditions.'],
    score_or_edge_insufficient: ['قدرت یا برتری جهت این سناریو هنوز به حد لازم برای ورود نرسیده است.', 'This scenario’s strength or directional edge has not yet met the entry threshold.'],
    untrusted_market_data: ['داده مستقیم و تازه تأیید نشده؛ ابتدا اتصال منابع را بررسی کنید.', 'Fresh direct data is not verified. Check feed connectivity first.'],
    ai_model_unavailable: ['مدل داخلی آماده نیست؛ تعداد داده آموزشی و وضعیت نصب مدل را بررسی کنید.', 'The internal model is unavailable. Check training history and model dependencies.'],
    ai_direction_disagreement: ['مدل داخلی با جهت فنی مخالف است؛ منتظر توافق یا سیگنال بعدی باشید.', 'The internal model disagrees with the technical direction. Wait for alignment or a new signal.'],
    ai_validation_gate: ['مدل آزمون کیفیت را نگذرانده؛ نتیجه فعلی برای تأیید ورود کافی نیست.', 'The model failed its quality gate; its result cannot confirm an entry.'],
    meta_model_rejected: ['نتایج آزمایشی مشابه ضعیف بوده‌اند؛ جزئیات حافظه تطبیقی را بررسی کنید.', 'Similar paper outcomes were weak. Review the adaptive model evidence.'],
    adaptive_forward_performance_gate: ['نتایج آزمایشی مشابه ضعیف بوده‌اند؛ منتظر وضعیت تازه باشید و گزارش عملکرد را بررسی کنید.', 'Similar paper outcomes were weak. Review the performance report and wait for a fresh setup.'],
    not_enough_candles: ['تعداد کندل‌های بسته برای تحلیل کافی نیست؛ منتظر دریافت تاریخچه کامل باشید.', 'Too few closed candles for analysis. Wait for complete history.'],
    insufficient_technical_history: ['تاریخچهٔ این تایم‌فریم برای محاسبهٔ کامل EMA بلندمدت کافی نیست؛ دریافت کندل‌های بستهٔ بیشتر ادامه دارد.', 'This timeframe needs more closed history to calculate its full slow EMA. History collection continues.'],
    market_data_unavailable: ['داده بازار دریافت نشد؛ دریافت خودکار دوباره تلاش می‌کند.', 'Market data could not be loaded. Automatic fetching will retry.'],
    confirmation_data_unavailable: ['داده بازه‌های تأیید دریافت نشد؛ منتظر اتصال دوباره باشید.', 'Confirmation timeframe data is unavailable. Wait for reconnection.'],
    stale_market_data: ['آخرین کندل بیش از حد قدیمی است؛ منتظر داده تازه باشید.', 'The latest candle is too old. Wait for fresh data.'],
    awaiting_server_confirmation: ['این سطوح از محاسبه نمودارند؛ هنوز تأیید موتور سرور دریافت نشده است.', 'These levels come from chart calculations; server confirmation has not arrived yet.'],
    ready: ['شرایط ورود موتور تکمیل شده است.', 'The engine entry conditions are complete.']
  };
  Object.assign(reasons,{
    agent_review_pending:['تیم ایجنت‌ها در حال بررسی شواهد همین کندل است؛ نتیجهٔ نهایی هنوز آماده نیست.','The agent team is reviewing this candle’s evidence; its final result is pending.'],
    agent_review_unavailable:['بررسی کامل ایجنت‌ها در دسترس نیست؛ وضعیت هر ایجنت را در کارت تیم تحلیل ببینید.','A complete agent review is unavailable. See each agent’s status in the analysis team card.'],
    agent_review_stale:['شواهد تحلیل تغییر کرده است؛ بررسی قبلی ایجنت‌ها برای ورود تازه معتبر نیست.','Analysis evidence changed. The previous agent review cannot support a fresh entry.'],
    agent_entry_conditions_incomplete:['شواهد ایجنت‌ها جای شرط‌های ناقص موتور را نمی‌گیرند؛ شرط ناقص در جمع‌بندی آمده است.','Agent evidence does not replace an incomplete engine condition; see the summary for the outstanding condition.'],
    early_level_not_reached:['قیمت هنوز در محدوده ورود زودهنگام کنار سطح تأییدشده نیست.','Price is outside the early-entry zone near the confirmed pivot.'],
    hybrid_cross_not_recent:['عبور تازه از خط روند برای مسیر ترکیبی ثبت نشده است.','No recent Supertrend crossing is available for the hybrid route.'],
    signal_body_not_confirmed:['بدنه یا محل بسته‌شدن کندل با جهت ورود هماهنگ نیست.','The candle body or closing location does not confirm the entry direction.'],
    invalid_engine_configuration:['هزینه رفت‌وبرگشت موتور نامعتبر است؛ مدیر مقدار ARASH_AI_COST_BPS را اصلاح کند.','The engine round-trip cost is invalid. Ask the admin to correct ARASH_AI_COST_BPS.']
  });
  function reason(code, lang='fa') {
    const pair = reasons[code];
    return pair ? choose(lang,...pair) : choose(lang,'شرایط ورود هنوز کامل نشده؛ پس از کندل بسته‌شده بعدی دوباره بررسی می‌شود.','Entry conditions are incomplete and will be checked after the next candle closes.');
  }
  function pendingCondition(code,lang='fa') {
    const labels={
      ambiguous_direction:['جهت برتر مشخص نیست','no clear directional advantage'],
      higher_timeframes_incomplete:['تاریخچه کافی نیست','not enough history'],
      structure_not_confirmed:['شرط شروع ورود برقرار نیست','entry trigger not met'],
      higher_timeframes_not_aligned:['روندهای بالاتر هم‌جهت نیستند','higher trends disagree'],
      local_trend_incomplete:['روند این بازه تأیید نشده','local trend unconfirmed'],
      abnormal_signal_candle:['نوسان کندل غیرعادی است','unusual candle volatility'],
      insufficient_room:['فاصله تا مانع بعدی کافی نیست','not enough room to the next barrier'],
      ranging_market:['بازار در محدوده Range است','market is ranging'],
      cost_too_high_for_stop:['هزینه معامله نسبت به حد ضرر زیاد است','cost is high relative to the stop'],
      trend_overextended:['قیمت از محدوده ورود دور شده','price has moved beyond the entry area'],
      quality_votes_insufficient:['تأییدهای فنی کافی نیستند','not enough technical confirmations'],
      score_or_edge_insufficient:['امتیاز یا برتری جهت کافی نیست','score or directional edge is too low'],
      ai_model_unavailable:['مدل داخلی آماده نیست','internal model unavailable'],
      ai_direction_disagreement:['مدل داخلی با جهت مخالف است','internal model disagrees with direction'],
      ai_validation_gate:['آزمون کیفیت مدل قبول نشده','model quality gate not passed'],
      trade_entry_model_unavailable:['مدل معاملهٔ معتبر فعال نیست','validated trade model unavailable'],
      trade_entry_model_unproven:['بازده پس از هزینه هنوز تأیید نشده','after-cost return evidence unproven'],
      trade_entry_candidate_rejected:['مدل معامله این طرح را تأیید نکرد','trade model did not admit this plan'],
      trade_entry_plan_changed:['طرح با ارزیابی مدل معامله مطابقت ندارد','plan differs from trade-model evaluation'],
      meta_model_rejected:['سابقه آزمایشی مشابه ضعیف است','similar paper outcomes are weak'],
      adaptive_forward_performance_gate:['سابقه آزمایشی مشابه ضعیف است','similar paper outcomes are weak'],
      awaiting_server_confirmation:['تأیید سرور دریافت نشده','server confirmation pending'],
      market_data_unavailable:['داده بازار دریافت نشده','market data unavailable'],
      not_enough_candles:['کندل بسته کافی نیست','not enough closed candles'],
      confirmation_data_unavailable:['داده بازه تأیید نرسیده','confirmation data unavailable'],
      stale_market_data:['داده بازار قدیمی است','market data is stale']
    };
    Object.assign(labels,{
      early_level_not_reached:['قیمت در محدوده ورود زودهنگام نیست','price is outside the early-entry zone'],
      hybrid_cross_not_recent:['عبور تازه از خط روند ثبت نشده','no recent trend crossing'],
      signal_body_not_confirmed:['بدنه کندل جهت را تأیید نمی‌کند','candle body does not confirm direction'],
      invalid_engine_configuration:['تنظیم هزینه موتور نامعتبر است','engine cost configuration invalid']
    });
    return choose(lang,...(labels[code]||['دلیل تأیید نشدن از سرور دریافت نشده','server has not supplied the outstanding condition']));
  }
  function confirmationHistory(rows,lang='fa',includeFailures=false) {
    const t=(fa,en)=>choose(lang,fa,en);
    const failures={dns:['اختلال DNS','DNS failure'],timeout:['مهلت پاسخ تمام شد','Timeout'],
      connection:['اتصال برقرار نشد','Connection failed'],authentication:['کلید داده پذیرفته نشد','Data key rejected'],
      access_denied:['دسترسی رد شد','Access denied'],entitlement:['دسترسی اشتراک کافی نیست','Subscription access unavailable'],
      local_daily_quota:['سقف روزانه برنامه برای منبع پر شده','Configured daily source quota reached'],
      rate_limit:['سقف درخواست سرویس','Rate limit'],region_restricted:['محدودیت منطقه‌ای','Region restriction'],
      insufficient_history:['تاریخچه کوتاه','Short history'],missing_candles:['تاریخچه ناپیوسته','Gaps in history'],
      stale_candles:['کندل قدیمی یا بازار بسته','Stale candles or closed market'],unsupported_market:['نماد پشتیبانی نمی‌شود','Unsupported instrument'],
      timestamp_alignment:['زمان شروع کندل با قالب بازه سازگار نیست','Candle opening-time alignment rejected'],
      invalid_ohlc:['مقادیر قیمت یا زمان کندل معتبر نیست','Invalid candle price or timestamp'],
      invalid_response:['ساختار پاسخ منبع قابل خواندن نیست','Provider response format is invalid'],
      invalid_request:['منبع پارامترهای درخواست را نپذیرفت','Provider rejected the request parameters'],
      provider_rejected:['سرویس درخواست را رد کرد','Provider rejected the request'],
      provider_unavailable:['سرویس منبع موقتاً پاسخ‌گو نیست','Provider is temporarily unavailable'],
      response_too_large:['حجم پاسخ از حد مجاز بیشتر است','Response exceeded the size limit'],
      http_error:['خطای HTTP از منبع داده','Provider HTTP error'],tls:['خطای اتصال امن TLS','TLS connection error']};
    return (rows||[]).map(r=>{
      const frame=String(r.timeframe||''),minutes=Number(frame);
      const label=/^(\d*)D$/.test(frame)?t(`${Number(frame.slice(0,-1))||1} روزه`,`${Number(frame.slice(0,-1))||1}d`)
        :minutes>=60&&minutes%60===0?t(`${minutes/60} ساعته`,`${minutes/60}h`):t(`${frame} دقیقه‌ای`,`${frame}m`);
      const provider=r.provider?` (${lang==='en'?r.provider.replace('پشتیبان مستقیم','direct backup'):r.provider})`:'';
      const failed=includeFailures?(r.attempts||[]).filter(a=>a.reason).map(a=>`${a.provider}: ${t(...(failures[a.reason]||['پاسخ قابل استفاده نیست','No usable response']))}${Object.hasOwn(failures,a.reason)?` [${a.reason}]`:''}${Number(a.retry_in)>0?t(`؛ تلاش بعدی تا ${Math.ceil(a.retry_in)} ثانیه دیگر`,`; next retry in up to ${Math.ceil(a.retry_in)}s`):''}`).join(' / '):'';
      return t(`بازه ${label}: ${r.received_bars} از ${r.required_bars} کندل بسته لازم${provider}`,`${label}: ${r.received_bars} of ${r.required_bars} required closed candles${provider}`)+(failed?' — '+failed:'');
    }).join(t('؛ ','; '));
  }
  function structureExplanation(e,lang='fa') {
    if(!e || !['LONG','SHORT'].includes(e.side) || !Number.isFinite(e.last_close) || !(e.last_close>0))return '';
    const t=(fa,en)=>choose(lang,fa,en),long=e.side==='LONG';
    // Prices are evidence from the last server calculation, never an order
    // price or a promise that the same ATR boundary persists next candle.
    const price=value=>new Intl.NumberFormat('en-US',{maximumSignificantDigits:12,useGrouping:false}).format(value);
    const time=new Date(Number(e.candle_close_time)*1000);
    const when=Number.isFinite(time.getTime())?time.toISOString().replace('T',' ').replace('.000Z',' UTC'):'—';
    const frame=String(e.timeframe||''),label=/^(\d*)D$/.test(frame)?t(`${Number(frame.slice(0,-1))||1} روزه`,`${Number(frame.slice(0,-1))||1}d`):t(`${frame} دقیقه‌ای`,`${frame}m`);
    const evidence=t(`آخرین کندل بررسی‌شده (${label}): پایان ${when}، قیمت بسته‌شدن ${price(e.last_close)}.`,`Last evaluated candle (${label}): closed at ${when}, close ${price(e.last_close)}.`);
    const pivot=e.pivot_fresh===true && e.pivot_cross_from_previous===true && Number.isFinite(e.pivot_trigger_price) && e.pivot_trigger_price>0;
    const threshold=pivot?e.pivot_trigger_price:e.rolling_trigger_price;
    if(!Number.isFinite(threshold)||!(threshold>0))return evidence;
    const comparison=long?t('بالاتر از','above'):t('پایین‌تر از','below');
    let trigger=pivot?t(`در مسیر شکست سطح، قیمت باید از سمت قبلی عبور کند و کندل ${comparison} ${price(threshold)} بسته شود.`,`For the level-break route, price must cross from the previous side and the candle must close ${comparison} ${price(threshold)}.`)
      :t(`در مسیر شکست محدوده ${e.rolling_lookback_bars} کندل اخیر، بسته‌شدن ${comparison} ${price(threshold)} لازم است.`,`For a break of the previous ${e.rolling_lookback_bars} candles, the close must be ${comparison} ${price(threshold)}.`);
    if(!pivot){
      trigger+=' '+(long?t(`کندل باید صعودی، بدنه حداقل ${price(e.body_min_percent)}٪ کل دامنه و پایان آن در ۴۰٪ بالایی دامنه باشد.`,`The candle must be bullish, its body at least ${price(e.body_min_percent)}% of its range, and its close in the upper 40%.`)
        :t(`کندل باید نزولی، بدنه حداقل ${price(e.body_min_percent)}٪ کل دامنه و پایان آن در ۴۰٪ پایینی دامنه باشد.`,`The candle must be bearish, its body at least ${price(e.body_min_percent)}% of its range, and its close in the lower 40%.`));
    }
    return evidence+' '+trigger+' '+t('بازگشت به میانگین و ادامه حرکت نیز جداگانه بررسی می‌شود. سطح بالا با هر کندل دوباره محاسبه می‌شود؛ لمس لحظه‌ای آن کافی نیست و تکمیل این شرط به‌تنهایی مجوز ورود نیست.','A moving-average retest followed by continuation is checked separately. This threshold is recalculated each candle; a momentary touch is insufficient, and this trigger alone does not approve entry.');
  }
  function higherTrends(rows,lang='fa',includeValues=false){
    const t=(fa,en)=>choose(lang,fa,en);
    return (rows||[]).map(r=>{
      const names={LONG:t('خرید','Long'),SHORT:t('فروش','Short'),NEUTRAL:t('خنثی','Neutral'),UNAVAILABLE:t('داده ناکافی','Insufficient data')};
      let text=`${r.timeframe||'—'}${/D$/.test(r.timeframe||'')?'':t(' دقیقه','m')}: ${names[r.direction]||names.UNAVAILABLE}`;
      if(includeValues && Number.isFinite(r.close) && Number.isFinite(r.ema))text+=` (${t('بسته‌شدن','close')} ${Number(r.close.toPrecision(9))}; EMA ${r.ema_period}: ${Number(r.ema.toPrecision(9))})`;
      return text;
    }).join(t('؛ ','; '));
  }
  function entryChecklist(d,lang='fa',allRoutes=false){
    if(!d?.routes?.length)return '';
    const t=(fa,en)=>choose(lang,fa,en),names={FULL:t('کامل','Full'),EARLY:t('زودهنگام','Early'),CONTINUATION:t('ادامه روند','Continuation'),HYBRID_V4:t('ترکیبی','Hybrid')};
    if(d.higher_timeframes?.some(r=>r.direction==='UNAVAILABLE'))return t('ارزیابی ورود کامل نشده: تاریخچه بازه‌های بالاتر کافی نیست. ابتدا دریافت داده باید کامل شود؛ سپس هم‌جهتی روندها و شرط‌های هر مسیر دوباره بررسی می‌شوند.','Entry evaluation is incomplete: higher-timeframe history is insufficient. Complete data retrieval first; then trend alignment and each route will be reevaluated.');
    const routes=allRoutes?d.routes:d.routes.filter(r=>r.name===d.closest_branch);
    return routes.map(r=>{
      const missing=(r.missing||[]).map(code=>pendingCondition(code,lang));
      return t(`مسیر ${names[r.name]||r.name}: `,`${names[r.name]||r.name} route: `)+(missing.length?missing.join(t('؛ ','; ')):t('شرط‌های فنی تکمیل‌اند؛ سیاست مدل و داده نیز بررسی می‌شوند.','Technical conditions passed; model policy and data are checked as well.'));
    }).join(' | ');
  }
  function modelStatus(e,lang='fa'){
    const t=(fa,en)=>choose(lang,fa,en),n=Number.isFinite(e.training_samples)?e.training_samples:null;
    if(e.ml_available)return t(`${n??'—'} نمونه آموزشی؛ ${e.ml_approved?'آزمون کیفیت مدل قبول شد':'آزمون کیفیت مدل هنوز تأیید نمی‌کند'}.`,`${n??'—'} training samples; ${e.ml_approved?'model quality gate passed':'model quality gate not passed'}.`);
    if(e.ml_reason==='latest_features_unavailable')return t('پیش‌بینی تازه صادر نشد: داده یا ویژگی‌های آخرین کندل بسته‌شده قابل استفاده نیستند. برای پیش‌بینی، همین کندل باید قابل استفاده باشد؛ منتظر دریافت داده معتبر بازار بمانید.','No current prediction: the latest closed candle has unusable model inputs. A usable latest closed candle is required for a current prediction; wait for valid market data.');
    if(e.ml_reason==='invalid_candle_timestamp')return t('زمان ثبت کندل‌های بازار معتبر نیست؛ پیش‌بینی تا دریافت تاریخچه‌ای با زمان ثبت معتبر متوقف است. دریافت داده بازار باید بررسی شود.','Market candle timestamps are invalid. Prediction is paused until history with valid timestamps is available. Check market data retrieval.');
    if(e.ml_reason==='not_enough_training_data')return t(`مدل هنوز آموزش ندیده: ${n??'نامشخص'} نمونه قابل آموزش از حداقل ${e.minimum_training_samples||260}. ${Number.isFinite(e.received_candles)?`${e.received_candles} کندل قیمت دریافت شده؛ `:''}همه کندل‌ها پس از محاسبه ویژگی‌ها قابل آموزش نیستند.`,`Model not trained: ${n??'unknown'} usable samples; at least ${e.minimum_training_samples||260} required. ${Number.isFinite(e.received_candles)?`${e.received_candles} price candles received. `:''}Not every candle remains trainable after feature preparation.`);
    if(e.ml_reason==='not_enough_target_classes')return t(`مدل هنوز آماده نیست: ${n??'نامشخص'} نمونه وجود دارد، اما نمونه‌های خرید، فروش و خنثی تنوع کافی ندارند.`,`Model not ready: ${n??'unknown'} samples, but long, short and neutral outcomes lack diversity.`);
    if(!e.ml_reason)return t('هنوز نتیجه آموزش برای این انتخاب گزارش نشده است.','No training result has been reported for this selection.');
    const category=/^([A-Za-z]+(?:Error|Exception))(?::|$)/.exec(e.ml_reason)?.[1];
    return t(`محاسبه مدل کامل نشده${category?` (${category})`:''}؛ ${n===null?'تعداد نمونه آموزشی گزارش نشده است':`${n} نمونه گزارش شده است`}. خطای محاسبه مدل در سرور باید بررسی شود.`,`Model computation did not finish${category?` (${category})`:''}; ${n===null?'training sample count was not reported':`${n} samples were reported`}. Check the server model error.`);
  }
  function currentReply(requested, current) { return Boolean(requested) && requested === current; }
  function timestamp(value) {
    if (!value) return NaN;
    const text=String(value).trim().replace(' ','T');
    return Date.parse(/(?:Z|[+-]\d\d:\d\d)$/i.test(text)?text:text+'Z');
  }
  function issuedSignalMatches(signal,source,symbol,frame) {
    const tf=value=>String(value||'').toUpperCase().replace(/M$/,'');
    return Boolean(signal && Number(signal.id)>0 && ['server_native','tradingview_webhook'].includes(source)
      && String(signal.model_version||'').startsWith('v12.')
      && String(signal.source_symbol||signal.symbol||'').toUpperCase()===String(symbol).toUpperCase()
      && tf(signal.timeframe)===tf(frame));
  }
  function issuedHistory(signal,lang='fa') {
    if(!signal)return '';
    const t=(fa,en)=>choose(lang,fa,en),side=signal.side==='LONG'?t('خرید','Long'):t('فروش','Short');
    const date=new Date(Number(signal.signal_time)*1000);
    const when=Number.isFinite(date.getTime())?date.toLocaleString(lang==='en'?'en-GB':'fa-IR',{timeZone:'UTC'})+' UTC':'—';
    const states={TARGET_COMPLETE:t('هر سه هدف در پیگیری آزمایشی ثبت شد','All three targets recorded in paper tracking'),STOPPED:t('حد ضرر در پیگیری آزمایشی ثبت شد','Stop recorded in paper tracking'),TIME_EXIT:t('خروج زمانی در پیگیری آزمایشی ثبت شد','Time exit recorded in paper tracking'),EXPIRED:t('فرصت ورود آزمایشی بدون معامله تمام شد','Paper entry window expired without a trade'),INVALIDATED:t('ورود آزمایشی به علت قیمت نامناسب انجام نشد','Paper entry skipped because its price was not eligible')};
    const outcome=states[signal.tracking_status];
    return t(`آخرین سیگنال تأییدشده: ${side}، شماره ${signal.id}، ${when}.`,`Last confirmed signal: ${side}, #${signal.id}, ${when}.`)+(outcome?' '+outcome+'.':'')+' '+t('جمع‌بندی بالا درباره ورود جدید است؛ جزئیات نتیجه این سیگنال در سابقه معاملات باقی می‌ماند.','The summary above concerns a new entry; this signal’s outcome details remain in trade history.');
  }
  function decision(c, lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en);
    const direction=c.side === 'LONG' ? t('خرید','Long') : c.side === 'SHORT' ? t('فروش','Short') : '—';
    const result=(state,title,detail,status)=>({state,title,detail,status,direction});
    const issued=Boolean(c.signalIssued||c.signalReady);
    const terminal={TARGET_COMPLETE:t('هر سه هدف ثبت شد','All three targets recorded'),STOPPED:t('حد ضرر ثبت شد','Stop recorded'),TIME_EXIT:t('خروج زمانی ثبت شد','Time exit recorded'),EXPIRED:t('بدون ورود پایان یافت','Expired without entry'),INVALIDATED:t('قیمت ورود مناسب نبود','Entry price was not eligible')};
    if(issued && terminal[c.trackingStatus])return result('closed',t(`سیگنال ${direction} صادر شده بود؛ پیگیری آزمایشی پایان یافت`,`${direction} signal was issued; paper tracking ended`),terminal[c.trackingStatus]+'. '+t('برای ورود جدید منتظر ستاپ تازه باشید. این نتیجه پیگیری آزمایشی سایت است؛ نتیجه معامله واقعی را در سابقه خود ثبت کنید.','Wait for a fresh setup before a new entry. This is the site’s paper tracking result; record your actual trade outcome separately.'),terminal[c.trackingStatus]);
    if(issued && ['OPEN','PARTIAL'].includes(c.trackingStatus)){
      const caution=c.trackingError==='tracking_history_unavailable'?reason(c.trackingError,lang)+' ':!c.dataExact||c.trackingError?t('داده تازه یا پیگیری کامل در دسترس نیست؛ وضعیت را با کارگزار بررسی کنید. ','Fresh data or complete tracking is unavailable; check the position with your broker. '):'';
      return result('manage',t(`سیگنال ${direction} ثبت‌شده؛ معامله آزمایشی هنوز باز است`,`Recorded ${direction} signal; paper position is still open`),
        caution+t('جهت، ورود، حد ضرر و هدف‌های این سیگنال ثابت‌اند. پایان مهلت ورود جدید یا عوض‌شدن گرایش بازار، دستور بستن یا معکوس‌کردن معامله نیست. اگر در کارگزار وارد شده‌اید، وضعیت همان معامله را با طرح ثبت‌شده تطبیق دهید؛ ورود تازه نیاز به بررسی جداگانه دارد.','This signal’s direction, entry, stop and targets remain fixed. Entry expiry or a change in market bias is not an instruction to close or reverse a position. If you entered with a broker, compare that position with the recorded plan; a new entry needs a separate check.'),t('پیگیری معامله؛ بدون تغییر جهت','Tracking position; direction unchanged'));
    }
    if(c.reason==='invalid_engine_configuration')return result('wait',pendingCondition(c.reason,lang),reason(c.reason,lang),t('بررسی تنظیمات مدیر','Check admin configuration'));
    const shortHistory=c.reason==='higher_timeframes_incomplete'||(c.history||[]).some(r=>r.sufficient===false);
    if(!issued&&!c.signalReady&&shortHistory){
      const counts=confirmationHistory(c.history,lang);
      return result('wait',t('تأیید ورود منتظر تکمیل تاریخچه است','Entry confirmation is waiting for enough history'),
        (counts||reason('higher_timeframes_incomplete',lang))+'. '+t('برنامه برای دریافت کندل‌های قدیمی‌تر تلاش می‌کند و پس از تکمیل داده، شرایط ورود را دوباره می‌سنجد. صفحه را باز نگه دارید؛ اگر تعدادها افزایش نیافت، مدیر دسترسی تاریخچه و اتصال منبع را بررسی کند. فعلاً جهت و سطوح نمودار یک سناریو هستند.','The app attempts to fetch older candles and reevaluates entry conditions when history is sufficient. Keep the dashboard open; if counts do not increase, ask the admin to check history access and feed connectivity. The chart direction and levels currently describe a scenario.'),t('در انتظار تاریخچه کافی','Waiting for enough history'));
    }
    if (!c.dataExact) return result('wait',issued?t(`سیگنال ${direction} صادر شده؛ بررسی ورود جدید موقتاً متوقف است`,`${direction} signal was issued; new entry checks are paused`):t('تحلیل ورود متوقف است؛ داده معتبر نیست','Entry analysis paused: data is not verified'),t('قدم بعدی: وضعیت اتصال و زمان آخرین قیمت را بررسی کنید. تا دریافت داده مستقیم و تازه، قیمت‌های قبلی مبنای ورود نیستند.','Next: check feed connectivity and quote time. Previous prices cannot support a new entry until fresh direct data arrives.'),t('داده لازم است','Data needed'));
    if(c.expired)return result('wait',t('سیگنال قبلی صادر شده بود؛ مهلت ورود آن تمام شده است','The previous signal was issued; its entry window has expired'),t('صدور قبلی حذف نشده است. منتظر سیگنال تازه باشید؛ اگر قبلاً وارد شده‌اید، معامله و نتیجه آن را در سابقه ثبت کنید.','The earlier issuance has not been erased. Wait for a fresh signal; if you already entered, record your trade and outcome.'),t('مهلت ورود تمام شده','Entry expired'));
    if (!c.signalReady && issued)return result('review',t(`سیگنال ${direction} ثبت شده؛ ورود جدید نیازمند بررسی است`,`${direction} signal was recorded; new entry needs checking`),t('وضعیت یا سطح‌های سیگنال برای ورود فعلی قابل تأیید نیست. صفحه را تازه‌سازی کنید؛ معامله قبلی همچنان در سابقه باقی است.','The signal status or levels cannot be verified for a new entry. Refresh the page; its history remains recorded.'),t('بررسی وضعیت سیگنال','Check signal status'));
    if (!c.signalReady) {
      const hasSetup=c.hasSignal!==false && ['LONG','SHORT'].includes(c.side);
      const code=c.reason==='ready'?'awaiting_server_confirmation':c.reason;
      const evidence=code==='structure_not_confirmed' && c.entryEvidence?.side===c.side?structureExplanation(c.entryEvidence,lang):'';
      let explanation=evidence||reason(code,lang);
      const condition=pendingCondition(code,lang),d=c.entryDiagnostics?.side===c.side?c.entryDiagnostics:null;
      if(d){
        if(code==='higher_timeframes_not_aligned')explanation+=' '+higherTrends(d.higher_timeframes,lang)+'.';
        const route=d.routes?.find(r=>r.name===d.closest_branch),other=(route?.missing||[]).filter(r=>r!==code);
        if(other.length)explanation+=' '+t('شرط‌های دیگری که در همین مسیر کامل نیستند: ','Other outstanding conditions in this route: ')+other.map(r=>pendingCondition(r,lang)).join(t('؛ ','; '))+'.';
        if(code==='cost_too_high_for_stop' && Number.isFinite(d.cost_bps) && Number.isFinite(d.cost_r))explanation+=' '+t(`هزینه فرضی رفت‌وبرگشت ${(d.cost_bps/100).toFixed(3)}٪ قیمت و ${(d.cost_r*100).toFixed(1)}٪ فاصله حد ضرر است؛ سقف موتور ${(d.maximum_cost_r*100).toFixed(0)}٪ است. مدیر هزینه واقعی کارگزار را با تنظیم موتور تطبیق دهد.`,`Assumed round-trip cost is ${(d.cost_bps/100).toFixed(3)}% of price and ${(d.cost_r*100).toFixed(1)}% of the stop distance; the engine limit is ${(d.maximum_cost_r*100).toFixed(0)}%. The admin should match the engine assumption to actual broker costs.`);
      }
      const next=hasSetup?t('خطوط Entry، SL و TP فعلاً سطح‌های احتمالی‌اند؛ با تکمیل شروط، سیگنال ورود جداگانه ثبت می‌شود. اگر قبلاً معامله کرده‌اید، دکمه «این معامله را باز کردم» برای ثبت آن فعال است.','Entry, SL and TP are currently provisional levels; a confirmed signal is recorded separately when conditions pass. If you already traded, “I opened this trade” remains available to record it.'):t('در حال حاضر برنامه ورود تازه‌ای نداریم؛ سابقه سیگنال‌ها و معاملات قبلی حفظ شده است.','There is no new entry plan currently; earlier signal and trade history is preserved.');
      return result('wait',hasSetup?t(`سناریوی ${direction}: ${condition}`,`${direction} scenario: ${condition}`):condition,explanation+' '+next,t('ورود جدید تأیید نشده','New entry unconfirmed'));
    }
    if (c.timing === 'late' || c.timing === 'expired') return result('wait',t('سیگنال قبلی معتبر بود؛ فرصت ورود گذشته است','The earlier signal was valid; its entry window has passed'),t('قیمت را دنبال نکنید؛ منتظر سیگنال تازه باشید. معامله‌ای که قبلاً باز کرده‌اید همچنان قابل ثبت است.','Wait for a new signal instead of chasing price. You can still record a trade you already opened.'),t('فرصت ورود گذشته','Entry expired'));
    if (!c.contractConfirmed) return result('review',t(`موتور سیگنال ${direction} داده؛ مشخصات حساب بررسی نشده`,`Engine ${direction} signal; account specifications unverified`),t('قدم بعدی: اندازه قرارداد، کارمزد، Leverage و کمترین حجم را با حساب کارگزار تطبیق دهید و در بخش محاسبه حجم تأیید کنید.','Next: match contract size, fees, leverage and minimum quantity to your broker account, then confirm them in position sizing.'),t('تطبیق حساب لازم','Check account'));
    if (c.review === 'REJECT' || c.memoryReject) return result('review',t(`سیگنال موتور ${direction} است؛ بازبینی هشدار دارد`,`Engine signal: ${direction}; review warning`),t('پیش از ورود، دلیل هشدار را در کارت بازبین یا حافظه بخوانید. این اختلاف به معنی سیگنال جهت مخالف نیست.','Read the reviewer or memory warning before considering entry. Disagreement is not a signal to trade in the opposite direction.'),t('اختلاف نظر','Review disagreement'));
    if (c.timing === 'warning') return result('review',t(`سیگنال ${direction}؛ قیمت از ورود فاصله گرفته`,`${direction} signal; price has moved from entry`),t('قیمت فعلی، فاصله حد ضرر و حجم را دوباره محاسبه کنید؛ اعداد ورود قبلی را بدون بررسی استفاده نکنید.','Recheck current price, stop distance and position size; do not reuse the earlier entry figures without checking.'),t('بررسی قیمت','Check price'));
    const ai = c.review === 'APPROVE' ? t('بازبین AI نیز موافق است.','The AI reviewer agrees.') : c.review === 'CAUTION' ? t('بازبین AI موارد احتیاط دارد؛ دلیل را بخوانید.','The AI reviewer advises caution; read its reason.') : c.aiStatus === 'error' ? t('بازبینی AI ناموفق بوده؛ این فقط سیگنال موتور است.','AI review failed; this is an engine-only signal.') : c.aiStatus === 'pending' ? t('نظر AI هنوز نرسیده است.','The AI response is still pending.') : t('تأیید AI برای این سیگنال ثبت نشده است.','No AI approval is recorded for this signal.');
    const detail = ai+' '+t('قدم بعدی: Entry، حد ضرر و هدف‌های نمایش‌داده‌شده را با قیمت کارگزار و حجم محاسبه‌شده تطبیق دهید. این سایت سفارش واقعی ارسال نمی‌کند.','Next: compare the displayed entry, stop and targets with broker prices and the calculated position size. This site does not send real orders.');
    return result(c.review === 'CAUTION' ? 'review' : c.side === 'LONG' ? 'buy' : 'sell',t(`سیگنال موتور: ${direction}`,`Engine signal: ${direction}`),detail,t('سیگنال صادر شده','Engine signal issued'));
  }
  function lifecycle(c,lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en),s=c.signal||{},e=c.engine||{};
    const side=value=>value==='LONG'?t('خرید','Long'):value==='SHORT'?t('فروش','Short'):t('نامشخص','Unknown');
    const when=value=>Number.isFinite(value)?new Date(value).toLocaleString(lang==='en'?'en-GB':'fa-IR'): '—';
    const candidate=e.candidate,liveSide=candidate?.side;
    const trusted=c.dataExact===true && e.exact===true && candidate?.data_exact===true;
    const recordedPaper=!c.issued && Number(s.scenario_id)>0;
    const title=c.issued?t(`طرح ثابت روی چارت: ${side(s.side)} · شماره ${s.id}`,`Fixed chart plan: ${side(s.side)} · #${s.id}`):recordedPaper?t(`سناریوی آزمایشی ثابت: ${side(s.side)} · P#${s.scenario_id}؛ ورود تأیید نشده`,`Fixed paper scenario: ${side(s.side)} · P#${s.scenario_id}; entry unconfirmed`):t('سناریوی متغیر؛ هنوز سیگنال ثبت نشده','Developing scenario; no signal recorded yet');
    const terminal=['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED'].includes(c.tracking?.status);
    const detail=c.issued?(terminal?t('پیگیری این طرح پایان یافته؛ خطوط، سابقه همان سیگنال‌اند و برای ورود جدید نیستند.','Tracking has ended; the lines preserve this signal’s history and are not a new entry plan.'):t('این طرح با تغییر تحلیل جایگزین نمی‌شود. نتیجه پیگیری آزمایشی با اجرای واقعی کارگزار یکی نیست.','Fresh analysis does not replace this plan. Paper tracking is separate from actual broker execution.')):recordedPaper?(terminal?t('پیگیری این سناریوی آزمایشی پایان یافته؛ خطوط ثابت، سابقه همان سناریو هستند و مجوز ورود نیستند.','Paper tracking has ended. Fixed lines preserve this scenario’s history and do not authorize entry.'):t('جهت، Entry، حد ضرر و هدف‌های این سناریوی آزمایشی ثبت‌شده ثابت‌اند؛ تحلیل تازه آن‌ها را تغییر نمی‌دهد. ثبت آزمایشی به معنی تأیید ورود نیست.','This recorded paper scenario has a fixed entry and fixed stop and target levels; fresh analysis does not change them. Paper registration does not confirm entry.')):t('این سناریو هنوز ثبت نشده؛ جهت و سطح‌های احتمالی آن ممکن است با تحلیل کندل تازه تغییر کنند.','This scenario has not been recorded; its provisional direction and levels can change with fresh candle analysis.');
    let liveTitle=trusted?t(`گرایش تحلیل تازه: ${side(liveSide)}`,`Fresh analysis bias: ${side(liveSide)}`):t('تحلیل تازه: داده معتبر کامل نیست','Fresh analysis: verified data is incomplete');
    let liveDetail=trusted?(e.state==='ready'&&e.reason==='ready'?t('شروط تحلیل تازه کامل است.','Fresh analysis checks passed.'):reason(e.reason||candidate.setup_reason,lang)):t('تا دریافت داده معتبر، جهت تازه قابل تأیید نیست.','A fresh direction cannot be verified until trusted data is available.');
    if(c.issued&&trusted&&['LONG','SHORT'].includes(liveSide)&&liveSide!==s.side){
      liveTitle+=t(' · مخالف طرح ثبت‌شده',' · opposes the recorded plan');
      liveDetail+=' '+t('این هشدار تغییر شرایط است؛ سیگنال قبلی عوض نشده و دستور معکوس‌کردن معامله صادر نشده است.','This warns of changing conditions; the earlier signal is unchanged and no instruction to reverse it has been issued.');
    }
    if(c.issued&&!terminal)liveDetail+=' '+t('تا پایان پیگیری طرح جاری، سیگنال جایگزین ثبت نمی‌شود.','A replacement is not recorded while the current plan is being tracked.');
    if(c.issued&&terminal&&trusted&&Number(candidate?.signal_time)<=Number(s.signal_time))liveDetail+=' '+t('این کندل قبلاً سیگنال داشته است؛ ورود دوباره روی همان کندل ثبت نمی‌شود.','This candle already had a signal; another entry is not recorded on the same candle.');
    if(e.evaluated_at)liveDetail+=' '+t('زمان تحلیل: ','Analysis time: ')+when(Number(e.evaluated_at)*1000)+'.';
    const expiry=timestamp(s.expires_at),timed=Number(s.signal_time)*1000+Number(c.frameSeconds)*2000;
    const entryEnd=Number.isFinite(expiry)?Math.min(expiry,timed):timed;
    const entry=c.issued?t('پایان مهلت زمانی ورود جدید: ','New-entry time limit: ')+when(entryEnd)+t('؛ فاصله قیمت ممکن است زودتر آن را ببندد.','; price movement can end eligibility sooner.'):t('مهلت ورود با صدور سیگنال شروع می‌شود.','The entry window begins when a signal is issued.');
    const hours=Number(s.max_hold_bars)*Number(c.frameSeconds)/3600;
    const holding=c.issued&&Number.isFinite(hours)&&hours>0?t(`سقف پیگیری پس از ورود: ${hours.toLocaleString('fa-IR',{maximumFractionDigits:1})} ساعت؛ رسیدن به حد ضرر یا هدف نهایی می‌تواند زودتر آن را تمام کند.`,`Maximum tracking after entry: ${hours.toLocaleString('en-US',{maximumFractionDigits:1})} hours; a stop or final target can end it sooner.`):t('بازه کندل، مدت ثابت نگهداری معامله نیست.','A candle timeframe is not a fixed trade holding period.');
    return {title,detail,liveTitle,liveDetail,entry,holding};
  }
  function memory(review,lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en), n=Number(review?.related_count || 0);
    if (n<5) return {state:'wait', title:t(`حافظه شخصی هنوز نظر ندارد؛ ${n} نتیجه مرتبط`,`Personal memory has no verdict yet: ${n} related outcomes`), detail:t('کمبود سابقه نه تأیید معامله است و نه رد آن. حداقل ۵ نتیجه مشابه برای مقایسه اولیه لازم است؛ حتی این تعداد هم اثبات سوددهی نیست.','Insufficient history neither approves nor rejects a trade. At least 5 related outcomes are needed for an initial comparison; that still does not establish profitability.')};
    return {state:review.decision === 'REJECT' ? 'stop' : 'wait',title:t(`حافظه شخصی: ${review.decision==='REJECT'?'هشدار':review.decision==='APPROVE'?'حمایت اولیه':'نتیجه نامطمئن'} از ${n} نتیجه مشابه`,`Personal memory: ${review.decision==='REJECT'?'warning':review.decision==='APPROVE'?'initial support':'uncertain'} from ${n} related outcomes`),detail:t('این بخش تجربه معاملات ثبت‌شده شما را مقایسه می‌کند. جهت و قیمت ورود را موتور تعیین می‌کند؛ اقدام بعدی در کادر جمع‌بندی آمده است.','This compares your recorded trade outcomes. The engine determines direction and prices; use the next step in the decision summary.')};
  }
  function aiError(code,lang='fa') {
    const map={
      external_ai_disabled_free_mode:['بازبین بیرونی خاموش است؛ مصرف اعتبار API متوقف است. مدل داخلی و منابع مستقیم داده مستقل کار می‌کنند. روشن‌کردن بازبین از تنظیمات مدیر انجام می‌شود.','External reviews are off; API credit is not consumed. Local ML and direct data sources work independently. Enable the reviewer in Admin settings.'],
      ai_not_configured:['مدیر باید ارائه‌دهنده، مدل و کلید را ذخیره کند.','The admin must save a provider, model and key.'],
      invalid_api_key:['کلید تأیید نشد؛ مدیر کلید سرویس را در تنظیمات بررسی کند.','Authentication failed. Ask the admin to check the saved key.'],
      insufficient_quota:['اعتبار API کافی نیست؛ مدیر موجودی و سقف مصرف را بررسی کند.','API quota is insufficient. Ask the admin to check credit and limits.'],
      insufficient_balance:['موجودی API کافی نیست؛ مدیر حساب سرویس را بررسی کند.','API balance is insufficient. Ask the admin to check billing.'],
      billing_not_active:['پرداخت یا Billing سرویس API فعال نیست؛ مدیر حساب سرویس را بررسی کند.','API billing is inactive. Ask the admin to check the provider account.'],
      provider_connection_failed:['سرور به سرویس AI متصل نشد؛ اتصال Docker و DNS را بررسی کنید.','The server could not connect to AI. Check Docker connectivity and DNS.'],
      model_not_found:['مدل برای این کلید قابل استفاده نیست؛ مدیر مدل قابل دسترس را انتخاب و آزمون اتصال را اجرا کند.','The model is unavailable for this key. The admin should select an accessible model and run the response test.'],
      invalid_provider_response:['پاسخ مدل کامل یا قابل خواندن نبود؛ آزمون پاسخ AI را اجرا کنید.','The model response was incomplete or unreadable. Run the AI response test.'],
      incomplete_provider_response:['پاسخ مدل به سقف طول رسید و کامل نشد؛ مدیر مدل دیگری را با آزمون پاسخ بررسی کند.','The response reached its token limit. Ask the admin to test another model.'],
      invalid_preview_source:['منبع ستاپ برای سرور قابل تأیید نیست؛ صفحه و نسخه برنامه را تازه‌سازی کنید.','The server could not verify this setup source. Refresh the page and check the application version.'],
      invalid_preview_signal:['جزئیات ستاپ تغییر کرده یا کامل نیست؛ منتظر تحلیل تازه باشید.','Setup details changed or are incomplete. Wait for fresh analysis.'],
      untrusted_signal:['این سیگنال منقضی یا در سرور نامعتبر شده؛ منتظر سیگنال تازه باشید.','This signal expired or is no longer valid on the server. Wait for a new signal.'],
      ai_review_in_progress:['بازبینی همین وضعیت در جریان است؛ منتظر نتیجه بمانید.','This setup is already being reviewed. Wait for the result.'],
      ai_request_budget:['سقف درخواست روزانه بازبین در برنامه پر شده است؛ مدیر سقف مصرف را بررسی کند. نتیجه موتور داخلی جداگانه ادامه دارد.','The app daily review limit has been reached. Ask the admin to check the budget. Internal analysis continues independently.'],
      rate_limit_exceeded:['سقف تعداد درخواست پر شده؛ یک دقیقه بعد دوباره تلاش کنید.','Request limit reached. Retry in one minute.'],
      provider_rate_or_quota_limit:['سقف مصرف یا اعتبار API پر شده؛ مدیر وضعیت حساب سرویس را بررسی کند.','API usage or quota limit reached. Ask the admin to check the provider account.'],
      permission_denied:['دسترسی به سرویس یا مدل رد شده؛ جزئیات تست ارتباط را بررسی کنید.','Provider or model access was denied. Check the connection test details.'],
      unsupported_country_region_territory:['ارائه‌دهندهٔ AI منطقهٔ اتصال فعلی را پشتیبانی نمی‌کند؛ این خطا مربوط به آماده‌نبودن ستاپ نیست.','The AI provider does not support the current connection region; this is not an incomplete setup.'],
      insufficient_permissions:['کلید اجازهٔ لازم برای این درخواست ندارد؛ دسترسی پروژه باید بررسی شود.','The key lacks permission for this request; project access needs review.']
    };
    return choose(lang,...(map[code]||['بازبینی انجام نشد؛ مدیر مدل، دسترسی و آزمون پاسخ سرویس را بررسی کند.','Review failed. Ask the admin to check the model, permissions and response test.']));
  }
  function externalSelection(input={},lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en);
    const action=t('وضعیت ورود تازه را در جمع‌بندی موتور بخوانید. این بررسی سطوح سناریوی ثبت‌شده را تغییر نمی‌دهد.','Read new-entry eligibility in the engine summary. This review does not change a recorded scenario’s levels.');
    const result=(state,title,detail)=>({state,title,detail:terms(detail,lang),action});
    if(input.configured===false)return result('unconfigured',t('بازبین AI تنظیم نشده است','AI selector is not configured'),t('ارائه‌دهنده، مدل و کلید معتبر باید در تنظیمات مدیر ذخیره شوند؛ درخواست بازبینی ارسال نمی‌شود.','Save a provider, model and valid key in Admin settings; no review request is sent.'));
    if(input.freeOnly===true || input.enabled===false)return result('disabled',t('بازبین نهایی AI خاموش است','Final AI selector is disabled'),t('بازبین بیرونی فعال نیست و درخواست دارای هزینه ارسال نمی‌شود. فعال‌سازی آن در تنظیمات مدیر انجام می‌شود.','External AI is disabled and no paid request is sent. Enable it in Admin settings.'));
    const e=input.engine,c=e?.candidate;
    const normalizedFrame=value=>String(value||'').toUpperCase().replace(/M$/,'').replace(/^1D$/,'D');
    const sameMarket=(!c?.symbol || !input.symbol || String(c.symbol).toUpperCase()===String(input.symbol).toUpperCase())
      && (!c?.timeframe || !input.timeframe || normalizedFrame(c.timeframe)===normalizedFrame(input.timeframe));
    if(!e || !sameMarket)return result('unobserved',t('منتظر گزارش تحلیل این بازار هستیم','Waiting for this market’s analysis'),t('هنوز وضعیت بازبینیِ تحلیل این بازار از سرور دریافت نشده است؛ ذخیره تنظیمات، دریافت پاسخ AI را تأیید نمی‌کند.','The server has not supplied this market’s review status yet. Saved settings do not confirm an AI response.'));
    const code=String(e.reason||''),d=e.external_decision;
    if(d && ['APPROVE','CAUTION','REJECT'].includes(d.decision)){
      const stale=code==='ai_decision_stale',approvedCurrent=d.decision==='APPROVE' && code==='ready' && e.state==='ready';
      const title=stale?t('پاسخ AI مربوط به کندل قبلی است؛ ورود تازه تأیید نشده','AI response belongs to an earlier candle; new entry is unconfirmed'):
        d.decision==='APPROVE'?(approvedCurrent?t('AI طرح ورود تازه را انتخاب کرد','AI selected a new-entry plan'):t('AI قبلاً طرحی را انتخاب کرده؛ ورود تازه تأیید نشده','AI previously selected a plan; new entry is unconfirmed')):
        d.decision==='REJECT'?t('AI ورود تازه را رد کرد','AI rejected new entry'):t('AI احتیاط را انتخاب کرد؛ ورود تأیید نشد','AI chose caution; entry was not approved');
      let detail=typeof d.reason==='string' && d.reason.trim()?d.reason.slice(0,1200):t('پاسخ انتخاب‌گر سرور دریافت شد.','The server selector returned a response.');
      if(code && code!=='ready' && code!=='ai_decision_rejected')detail+=' '+reason(code,lang);
      return result(stale?'stale':approvedCurrent?'approved':d.decision==='REJECT'?'rejected':'caution',title,detail);
    }
    const selectionStates={
      ai_decision_not_enabled:['unconfigured','درخواست AI ارسال نشد؛ تنظیمات کامل نیست','AI request was not sent; configuration is incomplete'],
      ai_decision_busy:['busy','بازبین AI مشغول است؛ این درخواست ارسال نشد','AI selector is busy; this request was not sent'],
      ai_decision_daily_limit:['limit','درخواست AI ارسال نشد؛ سقف روزانه تکمیل است','AI request was not sent; daily limit reached'],
      ai_decision_user_daily_limit:['limit','درخواست AI ارسال نشد؛ سهمیه روزانه حساب تکمیل است','AI request was not sent; account daily allowance reached'],
      ai_decision_central_daily_limit:['limit','درخواست AI ارسال نشد؛ سهمیه روزانه سرویس مرکزی تکمیل است','AI request was not sent; central daily allowance reached'],
      ai_decision_actor_unavailable:['unconfigured','درخواست AI ارسال نشد؛ حساب معتبر مشخص نیست','AI request was not sent; a trusted account is unavailable'],
      entry_review_not_requested:['screening','نامزد بررسی؛ بازبینی نهایی در چارت انجام می‌شود','Screening candidate; final review runs on the chart'],
      screening_prequalified:['screening','نامزد بررسی؛ هنوز مجوز ورود نیست','Screening candidate; entry is not authorized'],
      ai_decision_unavailable:['error','پاسخ معتبر AI دریافت نشد','No valid AI response was received'],
      ai_decision_invalid_plan:['invalid','درخواست AI ارسال نشد؛ سطوح ورود معتبر نیست','AI request was not sent; entry levels are invalid'],
      ai_decision_stale:['stale','نتیجهٔ AI برای ورود تازه اعتبار زمانی ندارد','AI result is no longer timely for new entry'],
      ai_decision_rejected:['rejected','AI ورود تازه را تأیید نکرد','AI did not approve new entry']
    };
    if(Object.hasOwn(selectionStates,code)){
      const [state,fa,en]=selectionStates[code];return result(state,t(fa,en),reason(code,lang));
    }
    if(['analysis_queued','analysis_failed','analysis_capacity'].includes(e.state) || ['analysis_queued','analysis_failed','analysis_capacity'].includes(code))return result('unobserved',t('تحلیل سرور هنوز کامل نشده است','Server analysis has not completed'),reason(code||e.state,lang));
    if(e.state==='ready' || code==='ready')return result('unobserved',t('وضعیت بازبینی AI کامل گزارش نشده است','AI review status is incomplete'),t('موتور وضعیت آماده گزارش کرده، اما پاسخ انتخاب‌گر در این گزارش نیست؛ تأیید AI از این صفحه قابل احراز نیست.','The engine reports ready, but this report contains no selector response. This page cannot verify AI approval.'));
    const details=[];
    const add=text=>{if(text && !details.includes(text))details.push(text);};
    const technicalCode=e.technical_reason||code||e.state;
    if(e.technical_ready===false || (!e.ml && code))add(reason(technicalCode,lang));
    const ml=e.ml;
    const tradeApproved=root.ArashCurrentDecision?.tradeEntryApproved?.(e)===true;
    if(tradeApproved)add(t('مدل معتبرِ نتیجهٔ معامله همین طرح را پس از هزینه تأیید کرده است؛ پیش‌بینی جهت و هدف دقت ۸۰٪ آن گزارش جداگانه‌اند.','The validated trade-outcome model approved this exact plan after costs; the direction forecast and its 80% accuracy target are separate diagnostics.'));
    if(ml && !tradeApproved){
      if(!ml.available)add(modelStatus({ml_available:false,ml_reason:ml.reason,training_samples:ml.training_samples,received_candles:ml.received_candles,minimum_training_samples:ml.minimum_training_samples},lang));
      else if(!ml.approved){
        if(ml.validation?.quality_target?.supported===false)add(reason('ai_quality_target_unproven',lang));
        if(ml.validation?.forecast_skill?.supported===false)add(t('برتری مدل داخلی نسبت به Causal Reference (Baseline) در آزمون تأیید نشده است.','The internal model has no validated advantage over the simple historical reference.'));
        if(ml.gates?.validation===false && ml.validation?.quality_target?.supported!==false && ml.validation?.forecast_skill?.supported!==false)add(reason('ai_validation_gate',lang));
        if(ml.gates?.confidence===false)add(t('Confidence مدل داخلی به حد لازم برای ورود نرسیده است.','The internal model’s prediction strength is below the entry threshold.'));
        if(ml.gates?.regime===false)add(t('مدل داخلی شرایط فعلی بازار را برای ورود تأیید نکرده است.','The internal model has not approved the current market conditions for entry.'));
      }
    }
    if(code && code!=='ready')add(reason(code,lang));
    if(!details.length)add(t('شروط ورود هنوز کامل نشده‌اند.','Entry conditions are incomplete.'));
    return result('not_sent',t('درخواست AI ارسال نشده؛ شروط ورود کامل نیست','AI request not sent; entry checks are incomplete'),t('بازبین نهایی پس از تأیید تحلیل فنی، مدل داخلی و خبرها اجرا می‌شود. ','The final selector runs after technical, internal-model and news checks pass. ')+details.join(' '));
  }
  function modelReview(value={},lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en),review=value.review;
    const providerErrors=new Set(['invalid_api_key','insufficient_quota','insufficient_balance','billing_not_active','provider_connection_failed','model_not_found','invalid_provider_response','incomplete_provider_response','rate_limit_exceeded','provider_rate_or_quota_limit','permission_denied','unsupported_country_region_territory','insufficient_permissions']);
    const meaning=t('این نظر تفسیری AI درباره شواهد مدل داخلی است؛ تأیید دقت پیش‌بینی یا مجوز ورود نیست. شروط موتور، جهت و سطوح معامله را تغییر نمی‌دهد.','This is AI commentary on the internal model’s evidence. It does not verify prediction accuracy or authorize entry, and does not change engine checks, direction or trade levels.');
    const result=(state,title,detail,warnings=[])=>({state,title,detail:terms(detail,lang),warnings:warnings.map(text=>terms(text,lang)),meaning});
    if(value.state==='complete' && review && ['APPROVE','CAUTION','REJECT'].includes(review.decision) && typeof review.reason==='string' && review.reason.trim()){
      const title=review.decision==='APPROVE'?t('تحلیل مدل با شواهد سازگار است','The model analysis is consistent with its evidence'):
        review.decision==='REJECT'?t('AI با تحلیل مدل اختلاف دارد','AI disagrees with the model analysis'):t('شواهد برای نظر قطعی کافی نیست','Evidence is insufficient for a firm opinion');
      return result('complete',title,review.reason.slice(0,1200),(Array.isArray(review.warnings)?review.warnings:[]).filter(w=>typeof w==='string').slice(0,8).map(w=>w.slice(0,300)));
    }
    if(value.state==='disabled')return result('disabled',t('بازبینی مدل توسط AI خاموش است','AI model review is disabled'),t('برای این بررسی درخواست دارای هزینه ارسال نمی‌شود. بازبین بیرونی از تنظیمات مدیر فعال می‌شود.','No paid request is sent for this review. Enable external AI in Admin settings.'));
    if(value.state==='unconfigured')return result('unconfigured',t('سرویس بازبینی مدل تنظیم نشده است','Model-review service is not configured'),t('مدیر باید ارائه‌دهنده، مدل و کلید معتبر را ذخیره و سرویس بیرونی را فعال کند.','The admin must save a provider, model and valid key and enable external AI.'));
    if(value.state==='limit')return result('limit',t('سقف درخواست بازبینی مدل تکمیل شد','Model-review request limit reached'),value.reason==='ai_user_minute'?t('سقف کوتاه‌مدت این حساب پر شده است؛ بازبینی با فاصله و به‌صورت محدود دوباره پیگیری می‌شود.','This account’s short-term limit was reached. Review will be checked again after a delay, with bounded retries.'):
      value.reason==='ai_user_day'?t('سقف روزانه بازبینی این حساب پر شده؛ درخواست تازه فعلاً ارسال نمی‌شود.','This account’s daily review limit was reached. No new request is sent for now.'):
      value.reason==='ai_central_day'?t('سقف روزانه بازبین مرکزی پر شده؛ درخواست تازه فعلاً ارسال نمی‌شود.','The central reviewer’s daily limit was reached. No new request is sent for now.'):
      t('درخواست تازه فعلاً ارسال نمی‌شود؛ محدودیت مصرف سرویس در مدیریت باید بررسی شود.','No new request is sent for now. Check the configured service usage limit in Admin settings.'));
    if(value.state==='busy')return result('busy',t('بازبین مدل مشغول است','Model reviewer is busy'),t('بررسی همین کندل با فاصله دوباره پیگیری می‌شود؛ این انتظار، نظر AI یا تأیید مدل نیست.','This candle’s review will be checked again after a delay. Waiting is not an AI opinion or model approval.'));
    if(value.state==='pending')return result('pending',t('بازبینی مدل در جریان است','Model review is in progress'),value.reason==='analysis_input_changed'?t('دادهٔ تحلیل همین کندل اصلاح شده؛ نظر قبلی نمایش داده نمی‌شود و بررسی تازه در جریان است.','This candle’s analysis inputs were corrected. The earlier opinion is hidden while a fresh review is in progress.'):t('نظر AI درباره نتیجه و شواهد مدل داخلی دریافت می‌شود؛ آماده‌نبودن ورود مانع این بررسی نیست.','AI commentary on the internal model’s result and evidence is being requested. Incomplete entry checks do not prevent this review.'));
    if(value.state==='stale' || value.reason==='analysis_input_changed')return result('stale',t('این نظر برای تحلیل فعلی معتبر نیست','This opinion does not match the current analysis'),t('کندل یا دادهٔ تحلیل تغییر کرده است؛ پاسخ قبلی به نتیجهٔ تازه نسبت داده نمی‌شود.','The candle or analysis inputs changed. The earlier response is not attributed to the new result.'));
    if(value.state==='error' || value.state==='complete')return result('error',t('پاسخ معتبر بازبین مدل دریافت نشد','No valid model-review response was received'),value.reason==='review_lease_expired'?t('بررسی قبلی در سرور کامل نشده است؛ پاسخی معتبر برای این تحلیل نداریم.','The earlier server review did not complete. No valid opinion is available for this analysis.'):
      value.reason==='model_review_auth_required'?t('نشست ورود معتبر نیست؛ دوباره وارد سایت شوید تا بازبینی مدل دریافت شود.','The login session is invalid. Sign in again to receive the model review.'):
      value.reason==='model_review_forbidden'?t('این نشست اجازهٔ بازبینی مدل را ندارد؛ صفحه و دسترسی حساب باید بررسی شود.','This session is not allowed to request model review. Check the page and account access.'):
      value.reason==='invalid_model_review_request'?t('درخواست این نماد یا بازه پذیرفته نشد؛ صفحه را تازه‌سازی کنید.','The market or timeframe request was rejected. Reload the page.'):
      aiError(providerErrors.has(value.reason)?value.reason:'',lang));
    const reasons={
      analysis_required:t('منتظر تحلیل سرور روی کندل بسته‌شده هستیم؛ پس از آماده‌شدن همین تحلیل، نظر AI جداگانه بررسی می‌شود.','Waiting for server analysis of a closed candle. AI commentary is reviewed separately once that analysis is available.'),
      untrusted_market_data:t('دادهٔ معتبر و تازه برای تحلیل مدل تأیید نشده؛ ابتدا دریافت داده بازار باید بازیابی شود.','Fresh, trusted model-analysis data is unverified. Market data must recover first.'),
      stale_analysis:t('تحلیل مدل قدیمی است؛ برای دریافت نظر مرتبط، تحلیل کندل تازه لازم است.','The model analysis is stale. A fresh closed-candle analysis is required for a relevant opinion.'),
      market_data_unavailable:t('دادهٔ بازار برای تهیهٔ شواهد مدل دریافت نشد؛ منتظر بازیابی منبع داده هستیم.','Market data needed for model evidence is unavailable. Waiting for the data source to recover.'),
      ai_user_minute:t('سقف کوتاه‌مدت درخواست این حساب پر شده؛ بررسی با فاصله باید دوباره انجام شود.','This account’s short-term request limit was reached. Retry after a delay.'),
      ai_user_day:t('سقف روزانه بازبینی این حساب پر شده؛ درخواست تازه فعلاً ارسال نمی‌شود.','This account’s daily review limit was reached. No new request is sent for now.'),
      ai_central_day:t('سقف روزانه بازبین مرکزی پر شده؛ درخواست تازه فعلاً ارسال نمی‌شود.','The central reviewer’s daily limit was reached. No new request is sent for now.')
    };
    const detail=Object.hasOwn(reasons,value.reason)?reasons[value.reason]:t('هنوز شواهد جاریِ قابل بررسی از سرور دریافت نشده است.','Current reviewable evidence has not been received from the server yet.');
    return result(value.state==='blocked'?'blocked':'waiting',t('منتظر شواهد مدل داخلی هستیم','Waiting for internal-model evidence'),detail);
  }
  function historyFailures(d,lang='fa') {
    const t=(fa,en)=>choose(lang,fa,en);
    const providers={TWELVEDATA:'Twelve Data',OANDA:'OANDA',BINANCE:'Binance',BYBIT:'Bybit',OKX:'OKX',KUCOIN:'KuCoin',KRAKEN:'Kraken',COINBASE:'Coinbase'};
    const actions={
      local_daily_quota:['سقف روزانه دریافت داده در برنامه پر شده است؛ پس از بازنشانی سهمیه تلاش می‌شود. مدیر مقدار سقف را با طرح سرویس تطبیق دهد.','The configured daily data budget is exhausted. Fetching resumes after the quota resets. The admin should match this limit to the provider plan.'],
      dns:['نام سرور منبع پیدا نشد؛ مدیر DNS و اتصال اینترنت Docker را بررسی کند.','The provider hostname could not be resolved. Ask the admin to check Docker DNS and connectivity.'],
      connection:['اتصال به منبع برقرار نشد؛ مدیر مسیر اینترنت و تنظیمات پراکسی Docker را بررسی کند.','The provider connection failed. Ask the admin to check Docker networking and proxy settings.'],
      timeout:['منبع در مهلت درخواست پاسخ نداد؛ کمی بعد یک بار دیگر تلاش کنید. اگر تکرار شد، مدیر اتصال را بررسی کند.','The provider did not respond within the request timeout. Retry once later; ask the admin to check connectivity if it persists.'],
      authentication:['کلید منبع داده پذیرفته نشد؛ مدیر کلید همان منبع را در تنظیمات داده بررسی کند. این خطا مربوط به کلید OpenAI نیست.','The market-data key was rejected. Ask the admin to check that provider key in data settings. This is not an OpenAI-key error.'],
      entitlement:['دسترسی حساب منبع برای این درخواست کافی نیست؛ مدیر مجوز نماد و تاریخچه را در حساب منبع بررسی کند.','The data account lacks access for this request. Ask the admin to check instrument and historical-data permissions.'],
      access_denied:['منبع دسترسی را رد کرد؛ مدیر مجوز حساب و محدودیت‌های دسترسی سرویس را بررسی کند.','The provider denied access. Ask the admin to check account permissions and service access restrictions.'],
      rate_limit:['سقف درخواست یا اعتبار منبع داده پر شده؛ درخواست را پشت سر هم تکرار نکنید. مدیر سهمیه و زمان بازنشانی آن را در حساب منبع بررسی کند.','The data provider request or credit limit was reached. Avoid repeated retries; ask the admin to check quota and its reset time.'],
      region_restricted:['منبع محدودیت منطقه‌ای اعلام کرده؛ مدیر شرایط دسترسی سرویس یا منبع مجاز دیگر را بررسی کند.','The provider reported a regional restriction. Ask the admin to check service availability or another permitted provider.'],
      unsupported_market:['منبع این نماد را نپذیرفت؛ مدیر شناسه نماد و دسترسی حساب را بررسی کند.','The provider rejected this instrument. Ask the admin to check its symbol and account access.'],
      invalid_request:['منبع پارامترهای درخواست تاریخچه را نپذیرفت؛ این خطا به بررسی اتصال نرم‌افزار به منبع نیاز دارد.','The provider rejected the history request parameters. The provider integration needs checking.'],
      timestamp_alignment:['زمان شروع کندل با بازه سازگار تشخیص داده نشد؛ مدیر نسخه برنامه و قالب زمان منبع را بررسی کند.','Candle opening times failed interval validation. Ask the admin to check the application version and provider timestamps.'],
      invalid_ohlc:['قیمت یا زمان بعضی کندل‌ها نامعتبر بود؛ این داده برای Backtest پذیرفته نشد.','Some candle prices or timestamps were invalid. This data was rejected for backtesting.'],
      insufficient_history:['کندل بسته قابل استفاده کافی دریافت نشد؛ مدیر پوشش تاریخچه این نماد را بررسی کند.','Too few usable closed candles arrived. Ask the admin to check historical coverage for this instrument.'],
      history_has_gaps:['در تاریخچه کندل گمشده وجود دارد؛ برای جلوگیری از نتیجه نادرست، آزمون اجرا نشد.','History contains missing candles. The test was stopped to avoid misleading results.'],
      missing_candles:['در تاریخچه کندل گمشده وجود دارد؛ آزمون به داده کامل نیاز دارد.','History contains missing candles. Complete data is required for this test.'],
      history_time_budget:['زمان مجاز دریافت تاریخچه تمام شد؛ این با تمام‌شدن اعتبار API یکی نیست. مدیر سرعت پاسخ و نتیجه منابع را بررسی کند.','The overall history-fetch time budget expired. This does not mean API credit is exhausted. Ask the admin to check response speed and provider results.'],
      tls:['اتصال امن به منبع برقرار نشد؛ مدیر ساعت سیستم، گواهی‌ها و پراکسی را بررسی کند.','The secure connection failed. Ask the admin to check system time, certificates and proxy settings.'],
      provider_unavailable:['سرویس منبع موقتاً پاسخ‌گو نیست؛ کمی بعد دوباره تلاش کنید.','The provider is temporarily unavailable. Retry later.'],
      provider_rejected:['منبع درخواست را رد کرد؛ مدیر دسترسی نماد و تنظیمات تاریخچه را بررسی کند.','The provider rejected the request. Ask the admin to check instrument access and history settings.'],
      invalid_response:['پاسخ منبع قالب قابل استفاده نداشت؛ مدیر اتصال و نسخه برنامه را بررسی کند.','The provider response had an unusable format. Ask the admin to check connectivity and the application version.'],
      response_too_large:['پاسخ تاریخچه از حد حجم مجاز بیشتر بود؛ صفحه‌بندی دریافت باید بررسی شود.','The history response exceeded the size limit. History pagination needs checking.'],
      http_error:['منبع خطای ارتباطی HTTP برگرداند؛ مدیر اتصال سرویس را بررسی کند.','The provider returned an HTTP error. Ask the admin to check the service connection.']
    };
    const frameLabel=value=>{
      const frame=String(value||'');
      if(!['1','5','15','30','45','60','120','240','480','960','D','2D','3D','4D','16D'].includes(frame))return '';
      const minutes=Number(frame);
      return frame.endsWith('D')?t(`${Number(frame.slice(0,-1))||1} روزه`,`${Number(frame.slice(0,-1))||1}d`)
        :minutes>=60&&minutes%60===0?t(`${minutes/60} ساعته`,`${minutes/60}h`):t(`${minutes} دقیقه‌ای`,`${minutes}m`);
    };
    const attempts=Array.isArray(d.attempts)?d.attempts:[];
    return attempts.filter(a=>a&&a.error).slice(0,8).map(a=>{
      const provider=Object.hasOwn(providers,a.provider)?providers[a.provider]:t('منبع داده','Data provider');
      const label=frameLabel(a.timeframe);
      const action=Object.hasOwn(actions,a.error)?actions[a.error]:actions.invalid_response;
      const completed=(Array.isArray(a.completed)?a.completed:[]).filter(r=>r&&frameLabel(r.timeframe)&&Number.isInteger(r.received_bars)&&r.received_bars>0&&r.received_bars<=24000)
        .slice(0,3).map(r=>t(`${r.received_bars} کندل ${frameLabel(r.timeframe)}`,`${r.received_bars} ${frameLabel(r.timeframe)} candles`));
      return `${provider}${label?t(`، بازه ${label}`,`, ${label}`):''}: ${t(...action)}`
        +(completed.length?t(` دریافت موفق پیش از خطا: ${completed.join('، ')}.`,` Received before the failure: ${completed.join(', ')}.`):'');
    }).join(' ');
  }
  function historyError(code,d={},lang='fa') {
    d=d&&typeof d==='object'?d:{};
    const t=(fa,en)=>choose(lang,fa,en);
    if(code==='not_enough_backtest_candles')return t(`از ${d.provider||'منبع'} فقط ${d.received_bars??0} کندل بسته دریافت شد؛ حداقل ${d.required_bars??702} لازم است (${d.warmup_bars??700} برای آماده‌سازی مدل). انتخاب تعداد بیشتر، محدودیت منبع را حذف نمی‌کند. اتصال و دسترسی تاریخچه منبع را بررسی کنید یا نمادی با سابقه بیشتر انتخاب کنید.`,`Only ${d.received_bars??0} closed candles arrived from ${d.provider||'the provider'}; at least ${d.required_bars??702} are required (${d.warmup_bars??700} for warmup). Selecting more bars cannot bypass provider limits. Check historical data access or choose an instrument with longer history.`);
    if(code==='not_enough_confirmation_history')return t(`تاریخچه پیش از شروع آزمون کافی نیست: ${d.mid_frame}: ${d.mid_context_bars} و ${d.high_frame}: ${d.high_context_bars} کندل؛ هرکدام حداقل ${d.required_context_bars??'—'} لازم دارند. مدیر دسترسی تاریخچه منبع را بررسی کند یا بازه آزمون کوتاه‌تری انتخاب کنید.`,`History before the test starts is too short: ${d.mid_frame}: ${d.mid_context_bars}, ${d.high_frame}: ${d.high_context_bars} bars; each needs at least ${d.required_context_bars??'—'}. Ask the admin to check historical data access or select a shorter test range.`);
    if(code==='invalid_report_filter')return t('نماد، بازه یا تاریخ گزارش درست نیست؛ نماد را کامل مثل OANDA:XAUUSD بنویسید.','Invalid report filter. Use the full symbol, such as OANDA:XAUUSD, and valid dates.');
    if(code==='invalid_backtest_strategy')return t('روش آزمون شناخته نشد؛ صفحه را تازه‌سازی کنید.','Unknown strategy. Reload the page.');
    if(code==='backtest_interrupted')return t('اجرای قبلی با توقف سرور نیمه‌کاره ماند؛ گزارشی کامل از آن ساخته نشده است. دوباره اجرا کنید.','The previous run was interrupted by a server stop. No completed report was produced. Run it again.');
    if(code==='backtest_busy')return t('یک Backtest در حال اجراست؛ پس از پایان دوباره تلاش کنید.','A backtest is already running. Retry after it finishes.');
    if(code==='historical_market_data_unavailable'){
      if(d.reason==='no_direct_provider')return t('برای این بازار منبع مستقیم تاریخچه تنظیم نشده؛ مدیر در تنظیمات داده، کلید Twelve Data یا دسترسی OANDA Live را تنظیم کند. ذخیره کلید OpenAI تاریخچه بازار را فعال نمی‌کند.','No direct history provider is configured for this market. Ask the admin to configure Twelve Data or OANDA Live in data settings. An OpenAI key does not enable market history.');
      const details=historyFailures(d,lang);
      return t('Backtest شروع نشد؛ دریافت تاریخچه متوقف شد. ','Backtest did not start because history retrieval failed. ')+(details||t('سرور علت منبع را گزارش نکرده است. مدیر نسخه برنامه را بررسی و عیب‌یابی تاریخچه را اجرا کند.','The server did not report a provider cause. Ask the admin to check the application version and run the history diagnostic.'));
    }
    return t('Backtest اجرا نشد؛ تنظیمات و اتصال سرور را بررسی کنید.','Backtest failed. Check settings and server connectivity.');
  }
  const api={reason,pendingCondition,confirmationHistory,structureExplanation,higherTrends,entryChecklist,modelStatus,decision,lifecycle,memory,aiError,externalSelection,modelReview,historyError,currentReply,timestamp,issuedSignalMatches,issuedHistory};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.ArashGuidance=api;
})(typeof window==='undefined'?globalThis:window);
