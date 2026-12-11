
/* Source: /static/guidance.js */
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
    ai_decision_caution:['بازبین به شواهد بیشتری نیاز دارد؛ وضعیت در انتظار تأیید است.','The reviewer needs more evidence. Approval is pending.'],
    ai_decision_service_error:['ارتباط با ارائه‌دهندهٔ AI برقرار نشد. اگر مهلت ورود باقی باشد، بررسی دوباره انجام می‌شود.','Could not reach the AI provider. A retry may run within the entry window.'],
    ai_decision_credentials:['مدیر، کلید و مجوز سرویس AI را در تنظیمات بازبین بررسی کنید.','Admin: check the AI reviewer key and provider permissions.'],
    ai_decision_provider_quota:['مدیر، سهمیه و اعتبار حساب ارائه‌دهندهٔ AI را بررسی کنید.','Admin: check the AI provider quota and balance.'],
    ai_decision_model_unavailable:['مدیر، نام مدل و دسترسی حساب به آن را بررسی کنید.','Admin: check the selected AI model and access.'],
    ai_decision_invalid_response:['بازبین پاسخ معتبر برای گزینه‌های این طرح نداد.','The reviewer did not return a valid response for the plan options.'],
    direction_model_pending:['پیش‌بینی جهت همین کندل در حال آماده‌شدن است.','The directional prediction for this candle is being prepared.'],
    direction_queue_busy:['صف آماده‌سازی مدل پر است؛ مهلت این کندل بررسی می‌شود.','Direction preparation is busy. The entry deadline still applies.'],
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

;

/* Source: /static/price-ladder.js */
(function(root){
  'use strict';
  function levels(price){
    price=Number(price);
    if(!Number.isFinite(price)||price<=0)return null;
    // Preserve the reference's $5 spacing for larger dollar-priced markets;
    // use a proportional spacing for FX/small prices so every level is positive.
    const step=price>=50?5:10**Math.floor(Math.log10(price*.001));
    const digits=Math.min(10,Math.max(2,-Math.floor(Math.log10(step))+1));
    return {step,digits,rows:Array.from({length:15},(_,index)=>({
      value:price+(7-index)*step,offset:7-index,state:index===7?'current':index<7?'above':'below'
    }))};
  }
  function render({price,exact,language,document:doc=root.document}){
    const host=doc.getElementById('priceLadder'),list=doc.getElementById('priceLadderRows');
    if(!host||!list)return;
    const en=language==='en',model=levels(price),state=model?(exact?'direct':'saved'):'unavailable';
    // Keep the DOM stable while the current price has not changed.
    const key=JSON.stringify([price,exact,en]);if(host.dataset.renderKey===key)return;
    host.dataset.renderKey=key;host.dataset.state=state;
    const format=value=>Number(value).toLocaleString('en-US',{minimumFractionDigits:model?.digits||2,maximumFractionDigits:model?.digits||2});
    const step=doc.getElementById('priceLadderStep'),note=doc.getElementById('priceLadderNote');
    if(step)step.textContent=model?(en?'Step: ':'گام: ')+format(model.step):en?'Waiting for price':'در انتظار قیمت';
    if(note)note.textContent=!model?(en?'Waiting for the selected market data.':'در انتظار دادهٔ بازار انتخابی.'):
      !exact?(en?'Reference levels from saved data; not a live quote.':'سطوح مرجع از دادهٔ ذخیره‌شده؛ قیمت زنده نیست.'):
      en?'Reference levels around the latest received price; not an order book.':'سطوح مرجع اطراف آخرین قیمت دریافتی؛ دفتر سفارش نیست.';
    list.replaceChildren(...Array.from({length:15},(_,index)=>{
      const level=model?.rows[index],row=doc.createElement('p'),label=doc.createElement('span'),value=doc.createElement('b');
      row.className=level?.state||'';
      label.textContent=level?.offset===0?(en?'Price':'قیمت'):level?(level.offset>0?'+':'−')+Math.abs(level.offset):'—';
      value.textContent=level?format(level.value):'—';
      row.append(label,value);return row;
    }));
  }
  const api={levels,render};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ArashPriceLadder=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/current-decision.js */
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

;

/* Source: /static/signal-summary.js */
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

;

/* Source: /static/current-dashboard.js */
/* A single visible signal card; move existing controls without replacing their handlers. */
function installClearDecisionUi(){
 const $=s=>document.querySelector(s),main=$('main'),chart=$('#marketChart'),card=$('#finalDecisionBox');
 if(!main||!chart||!card)return;
 const label=(n,fa,en)=>{n.dataset.fa=fa;n.dataset.en=en;n.textContent=dataText(fa,en);};
 document.body.classList.add('clearDashboard');
 card.innerHTML=`<div class="signalHead"><div><span id="signalSummaryScope" class="kicker" data-fa="جمع‌بندی وضعیت ورود" data-en="Entry status summary">جمع‌بندی وضعیت ورود</span><h2 id="finalDecisionTitle">در حال بررسی…</h2><p id="signalIdentity"></p></div><b id="signalPositionStatus" class="signalStateBadge">—</b></div>
 <div class="signalTimes"><div><span data-fa="زمان ثبت طرح" data-en="Plan registered">زمان ثبت طرح</span><b id="signalIssuedAt">—</b></div><div><span data-fa="آخرین مهلت ورود" data-en="Entry deadline">آخرین مهلت ورود</span><b id="signalDeadline">—</b></div><div><span data-fa="کندل ورود در شبیه‌سازی" data-en="System simulated entry candle">کندل ورود در شبیه‌سازی</span><b id="signalOpenedAt">—</b></div><div><span data-fa="زمان پایان / انقضا" data-en="End / expiry time">زمان پایان / انقضا</span><b id="signalClosedAt">—</b></div></div>
 <section id="entryWindowBanner" class="entryWindowBanner" data-state="unconfirmed" hidden><strong id="entryWindowTitle" role="status" aria-live="polite">ورود تأیید نشده</strong><b id="entryWindowClock" class="entryTimer" aria-live="off">—</b><p id="entryWindowDetail"></p><p id="entryWindowDeadline" class="entryDeadline"></p></section><p id="signalEntryAvailability" class="signalEntryAvailability" hidden></p><p id="signalTrackingMeaning" class="signalSmall"></p>
 <section id="signalPlanProgress" class="signalPlanProgress" hidden><h3 data-fa="پیشرفت همین طرح با Entry ثابت" data-en="This plan’s progress with fixed Entry">پیشرفت همین طرح با Entry ثابت</h3><p id="signalOriginalEntry"></p><p id="signalPaperFill" class="signalSmall"></p><p id="signalTargetProgress" class="signalTargetProgress"></p><p id="signalPartialResult"></p><p id="signalHoldingProgress" class="signalSmall"></p><p id="signalCompletionReason"></p></section>
 <section id="signalSpacing" class="signalSpacing" hidden><b id="signalSpacingTitle"></b><p id="signalSpacingDetail"></p><strong id="freshSpacingTitle"></strong><p id="freshSpacingDetail" role="status"></p></section>
 <section id="previousCompletedPlan" class="previousCompletedPlan" hidden><b id="previousCompletedTitle"></b><p id="previousCompletedLevels"></p><p id="previousCompletedResult"></p></section>
 <div class="unifiedAssessment"><h3 data-fa="جمع‌بندی موتور و هوش مصنوعی" data-en="Combined engine and AI assessment">جمع‌بندی موتور و هوش مصنوعی</h3><b id="signalNextAction">—</b><p id="finalDecisionReason"></p><p id="signalTechnicalExplanation"></p><p id="signalModelExplanation"></p><p id="signalExternalExplanation"></p><small id="signalAnalysisTime"></small></div>
 <div class="signalFooter"><p id="signalTimeZone" class="signalSmall"></p><p id="signalCheckedAt" class="signalSmall"></p></div>
 <div class="hidden" aria-hidden="true"><span id="finalDecisionDirection"></span><span id="finalDecisionStatus"></span><span id="currentForecast"></span><span id="forecastHorizon"></span><span id="forecastAsOf"></span><span id="forecastMeaning"></span><span id="forecastProbabilities"></span><p id="finalDecisionHistory"></p></div>`;
 chart.after(card);
 const plan=$('#tradePlan');if(plan){card.append(plan);const title=plan.querySelector('.tradeInstruction > span');if(title)label(title,'قیمت‌های همین طرح','Prices for this plan');}
 const controls=document.createElement('div');controls.className='chartPlanControls';
 controls.innerHTML='<div class="chartSignalActions"><button id="showSignalOnChart" type="button" data-fa="محل طرح روی چارت" data-en="Locate plan on chart">محل طرح روی چارت</button><label><span data-fa="خطوط" data-en="Levels">خطوط</span><select id="chartPlanView"><option value="auto" data-fa="طرح ثبت‌شدهٔ جاری" data-en="Current recorded plan">طرح ثبت‌شدهٔ جاری</option><option value="hidden" data-fa="فقط کندل‌ها" data-en="Candles only">فقط کندل‌ها</option></select></label></div><p id="chartSignalLocation" class="signalSmall" aria-live="polite"></p>';
 chart.prepend(controls);
 $('#chartPlanView').addEventListener('change',()=>{
  const view=$('#chartPlanView');
  $('#chartSignalLocation').textContent='';
  renderSignal();
  if(view.value==='auto'&&$('#recordedPlanDetails')&&!$('#recordedPlanDetails').hidden)$('#recordedPlanDetails').open=true;
 });
 $('#showSignalOnChart').addEventListener('click',()=>focusCurrentSignalOnChart());
 const details=(id,fa,en)=>{const box=document.createElement('details');box.id=id;box.className='clearDetails panel';const summary=document.createElement('summary');label(summary,fa,en);box.append(summary);return box;};
 const recorded=details('recordedPlanDetails','سطوح و سابقهٔ طرح ثبت‌شده','Recorded plan levels and history');
 recorded.hidden=true;
 const paperResult=document.createElement('p');paperResult.id='paperTrackingResult';paperResult.className='signalSmall';paperResult.hidden=true;card.append(paperResult);
 const recordedTitle=document.createElement('b');recordedTitle.id='recordedPlanTitle';
 const recordedExplanation=document.createElement('p');recordedExplanation.id='recordedPlanExplanation';
 const scoreMeaning=document.createElement('p');scoreMeaning.id='recordedScoreMeaning';scoreMeaning.className='signalSmall';
 const assessment=details('recordedEntryAssessment','ارزیابی مدل هنگام ثبت طرح','Model assessment at plan registration');
 assessment.hidden=true;
 const assessmentDetail=document.createElement('p');assessmentDetail.id='recordedEntryAssessmentDetail';
 assessment.append(assessmentDetail);
 recorded.append(recordedTitle,recordedExplanation,scoreMeaning,assessment);
 for(const selector of ['.signalTimes','#signalTrackingMeaning','#signalPlanProgress','#signalSpacing','#previousCompletedPlan','.signalFooter','#tradePlan']){const node=$(selector);if(node)recorded.append(node);}
 card.append(recorded);
 const analysis=details('analysisDetails','جزئیات تخصصی تحلیل و سابقه','Technical analysis details and history');
 const tracking=details('trackingDetails','من واقعاً معامله کردم؛ ثبت و نتیجهٔ حساب من','I actually traded: record my position and result');
 const manual=$('.manualOutcome');if(manual)tracking.append(manual);
 for(const selector of ['.signalLifecycle','.mlPanel','.aiReview','#conditionalSetupPanel']){const node=$(selector);if(node)analysis.append(node);}
 card.after(tracking);tracking.after(analysis);
 const modelReview=$('#internalModelAiReview');if(modelReview)card.after(modelReview);
 const risk=details('positionDetails','محاسبهٔ حجم، سود و زیان احتمالی','Position size and estimated profit or loss');
 for(const selector of ['.positionSettings','.brokerQuickSelect','.contractAudit','#profits','#profitNotice']){const node=$(selector);if(node)risk.append(node);}
 analysis.after(risk);const scanner=$('#tradeRecommendations');if(scanner)risk.after(scanner);
 const title=$('.secondaryReview .kicker');if(title)label(title,'بازبین نهایی ورود تازه','Final selector for new entry');
 const sub=$('.secondaryReview .reviewTitle small');if(sub)label(sub,'تحلیل تازهٔ این بازار؛ سطوح سناریوی قبلی جداست','Fresh market analysis; earlier scenario levels are separate');
 const footer=$('main .notice');if(footer)label(footer,'مدل داخلی در تأیید ورود نقش دارد. پیش‌بینی می‌تواند اشتباه باشد؛ نتیجهٔ پیگیری خودکار از شبیه‌سازی سیستم است و سفارش واقعی ارسال نمی‌شود.','The internal model gates entry. Predictions can be wrong; automated tracking reports a system simulation and sends no real orders.');
 const notice=$('.accessNotice');if(notice)notice.classList.add('advancedOnly');
}

;

/* Source: /static/timeframes.js */
/* Generated from timeframes.py; do not edit the registry by hand. */
(function(root){root.ArashTimeframes={"confirmations":{"1":["60","240"],"120":["480","2D"],"15":["60","240"],"240":["960","3D"],"30":["120","480"],"45":["240","960"],"480":["2D","8D"],"5":["60","240"],"60":["240","960"],"960":["3D","12D"],"D":["4D","16D"]},"seconds":{"1":60,"120":7200,"12D":1036800,"15":900,"16D":1382400,"240":14400,"2D":172800,"30":1800,"3D":259200,"45":2700,"480":28800,"4D":345600,"5":300,"60":3600,"8D":691200,"960":57600,"D":86400},"signal_timeframes":["1","5","15","30","45","60","120","240","480","960","D"]};})(typeof window!=="undefined"?window:globalThis);

;

/* Source: /static/intelligence-evidence.js */
(function(root){'use strict';
function evidence(ml,news,lang='fa'){
 const en=lang==='en',q=ml?.validation?.quality_target||{},pct=n=>Number.isFinite(n)?(100*n).toFixed(1)+'%':'—';
 const models={boosting:en?'Boosting':'Boosting',logistic:en?'Logistic regression':'Logistic Regression',ensemble:en?'Ensemble':'Ensemble'};
 const lines=[en?'Selected model: '+(models[ml?.selected_model]||'Not selected yet'):'مدل منتخب: '+(models[ml?.selected_model]||'هنوز انتخاب نشده')];
 lines.push(en?`Held-out directional hits: ${pct(q.observed_rate)} across ${q.samples||0} forecasts; statistical interval ${pct(q.lower_95)}–${pct(q.upper_95)}.`:`Directional Accuracy در Out-of-Sample Test: ${pct(q.observed_rate)} از ${q.samples||0} پیش‌بینی؛ بازه آماری ${pct(q.lower_95)} تا ${pct(q.upper_95)}.`);
 const validationSamples=ml?.validation?.samples;
 if(Number.isSafeInteger(validationSamples)&&validationSamples>0&&Number(q.samples||0)===0)
  lines.push(en?`Validation contains ${validationSamples} test examples; zero eligible forecasts does not mean zero test examples.`:`${validationSamples} نمونهٔ Validation موجود است؛ صفر پیش‌بینی واجد شرایط به معنی نبود دادهٔ آزمون نیست.`);
 lines.push(q.supported?(en?'80% audit screen passed; future accuracy and trade profits remain unproven.':'شرط آزمون ۸۰٪ برقرار است؛ دقت آینده و سود معاملات تضمین نشده است.'):(en?'80% target is not supported by this audit. No quality approval.':'هدف ۸۰٪ با این آزمون پشتیبانی نشده؛ تأیید کیفیت صادر نمی‌شود.'));
 const skill=ml?.validation?.forecast_skill;
 if(skill){
  const status=skill.supported===true?(en?'the learned model passed this comparison; other entry checks must still pass.':'شرط برتری مدل آموزش‌دیده برقرار است؛ سایر شروط ورود نیز باید تأیید شوند.'):skill.supported===false?(en?'the learned model has no supported advantage; this check blocks new entry.':'برتری مدل آموزش‌دیده تأیید نشده است؛ این شرط ورود تازه را متوقف می‌کند.'):(en?'comparison evidence is unavailable.':'شواهد این مقایسه در دسترس نیست.');
  let line=(en?'Comparison with a reference based on long, short and wait frequencies in past training data: ':'مقایسه با Causal Reference (Baseline ساخته‌شده فقط از داده‌های گذشته): ')+status;
  if(Number.isFinite(skill.audit_model_log_loss)&&Number.isFinite(skill.audit_reference_log_loss))line+=en?` Audit probability loss (lower is better): model ${skill.audit_model_log_loss.toFixed(3)}, reference ${skill.audit_reference_log_loss.toFixed(3)}.`:` Log Loss در Out-of-Sample Test (کمتر بهتر است): مدل ${skill.audit_model_log_loss.toFixed(3)}، مرجع ${skill.audit_reference_log_loss.toFixed(3)}.`;
  lines.push(line);
 }
 const states={clear:['در منابع بررسی‌شده هشدار پیدا نشد؛ پوشش کامل نیست.','No alert found in checked feeds; coverage is incomplete.'],risk:['عنوان خبری مرتبط با ریسک پیدا شد؛ ورود تازه متوقف است.','A relevant risk headline was found; new entry blocked.'],event_pause:['خبر مهم اقتصادی تازه منتشر شده؛ ورود تازه موقتاً متوقف است.','A fresh macro headline triggered a temporary entry pause.'],unavailable:['خبر تازهٔ قابل بررسی دریافت نشد؛ ورود تازه متوقف است.','Fresh news coverage unavailable; new entry blocked.']};
 lines.push((en?'News: ':'خبر: ')+(states[news?.state||'unavailable']||states.unavailable)[en?1:0]);
 lines.push(en?'Directional accuracy is not TP/SL trade win rate. News uses risk rules, not trained sentiment AI.':'دقت جهت با Win Rate معامله در TP/SL فرق دارد. خبر با قواعد ریسک بررسی می‌شود، نه مدل آموزش‌دیدهٔ احساسات.');
 return lines.join('\n');
}
function safeLink(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null;}catch{return null;}}
const api={evidence,safeLink};root.ArashIntelligenceEvidence=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/tradingview-chart.js */
(function(root) {
  'use strict';
  const SCRIPT='https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';
  // Keep uncommon site analysis intervals explicit; never silently display another interval.
  const INTERVALS=new Set(['1','5','15','30','45','60','120','240','D']);
  function mount({host,symbol,timeframe,language='fa',document:doc=root.document}) {
    let destroyed=false;
    const text=(fa,en)=>language==='en'?en:fa;
    const wrapper=doc.createElement('div');wrapper.className='tradingview-widget-container hostedTradingView';
    const interval=String(timeframe).toUpperCase();
    const link=doc.createElement('a');link.href=`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}`;
    link.target='_blank';link.rel='noopener noreferrer';link.textContent=text('بازکردن همین نماد در TradingView ↗','Open this symbol on TradingView ↗');
    const attribution=doc.createElement('div');attribution.className='tradingview-widget-copyright';attribution.append(link);
    const message=doc.createElement('p');message.className='hostedChartMessage';message.setAttribute('role','status');
    host.replaceChildren(wrapper);
    if(!INTERVALS.has(interval)) {
      message.textContent=text('این بازه در چارت تعبیه‌شده فعال نیست. بازه دیگری انتخاب کنید یا برای همین بازه «چارت تحلیل سایت» را بزنید. بازه تحلیل شما تغییر نکرده است.','This interval is not enabled in the embedded chart. Select another interval or Site analysis chart to keep this interval. Your analysis interval has not changed.');
      wrapper.append(message,attribution);
      return {destroy(){destroyed=true;wrapper.remove();},supported:false};
    }
    const canvas=doc.createElement('div');canvas.className='tradingview-widget-container__widget';
    const script=doc.createElement('script');script.type='text/javascript';script.src=SCRIPT;script.async=true;
    script.textContent=JSON.stringify({autosize:true,symbol,interval,timezone:'Etc/UTC',theme:'dark',style:'1',locale:'en',
      allow_symbol_change:false,hide_volume:true,hide_top_toolbar:false,hide_side_toolbar:false,save_image:false,calendar:false,support_host:'https://www.tradingview.com'});
    script.onerror=()=>{
      if(destroyed)return;
      canvas.replaceChildren();
      message.textContent=text('چارت TradingView بارگذاری نشد. اتصال مرورگر را بررسی کنید؛ می‌توانید نماد را با لینک زیر باز کنید یا چارت را دوباره بارگذاری کنید.','TradingView did not load. Check your browser connection; open the symbol below or reload the chart.');
      canvas.append(message);
    };
    // A script load does not prove that a symbol has live data. Availability stays inside the widget.
    wrapper.append(canvas,attribution,script);
    return {supported:true,destroy(){destroyed=true;script.onerror=null;wrapper.remove();}};
  }
  root.ArashTradingViewChart={mount,intervals:[...INTERVALS]};
})(typeof window!=='undefined'?window:globalThis);

;

/* Source: /static/outcome-research.js */
/* Current technical-plan research. This view has no entry or price authority. */
(function(root){
'use strict';
const SCOPE='technical_candidate_before_external_ai';
const object=value=>value&&typeof value==='object'&&!Array.isArray(value)?value:{};
const text=value=>typeof value==='string'?value.trim().slice(0,240):'';
const finite=value=>typeof value==='number'&&Number.isFinite(value)?value:null;
const count=value=>Number.isInteger(value)&&value>=0?value:null;
const provider=value=>{
 const clean=text(value).split(' · ')[0].trim().toUpperCase();
 const aliases={'KUCOIN SPOT':'KUCOIN','BINANCE SPOT':'BINANCE','BYBIT SPOT':'BYBIT','OKX SPOT':'OKX','COINBASE SPOT':'COINBASE','KRAKEN SPOT':'KRAKEN'};
 return aliases[clean]||clean;
};
function currentContext(engine){
 const candidate=object(engine.candidate);
 return {symbol:text(candidate.symbol),timeframe:text(candidate.timeframe),provider:provider(engine.provider),source_id:text(engine.source_id)};
}
function bound(context,current){
 const value=object(context);
 return ['symbol','timeframe','provider','source_id'].every(key=>{
  const expected=current[key],actual=key==='provider'?provider(value[key]):text(value[key]);
  return Boolean(expected)&&actual===expected;
 });
}
function describe(engine,lang='fa',analysisFresh=false){
 engine=object(engine);
 const t=(fa,en)=>lang==='en'?en:fa;
 const number=(value,digits=1)=>value.toLocaleString('en-US',{maximumFractionDigits:digits});
 const duration=value=>value<60?t('حدود کمتر از ۱ دقیقه','about <1 min'):value<3600?t(`حدود ${number(value/60)} دقیقه`,`about ${number(value/60)} min`):value<86400?t(`حدود ${number(value/3600)} ساعت`,`about ${number(value/3600)} h`):t(`حدود ${number(value/86400)} روز`,`about ${number(value/86400)} days`);
 const reasons={
  stale:t('تحلیل تازه آماده نیست؛ برآوردها و داده‌های عددی قبلی نمایش داده نمی‌شوند.','Fresh analysis is not ready; earlier estimates and market values are hidden.'),
  context_mismatch:t('شواهد با Symbol، Timeframe یا منبع دقیق Spot این تحلیل یکسان نیست؛ برآورد نمایش داده نمی‌شود.','Evidence does not match this analysis\u2019s Symbol, Timeframe or exact Spot source; estimates are hidden.'),
  scope_mismatch:t('دامنهٔ این شواهد برای ستاپ تکنیکال فعلی مشخص نشده؛ برآورد نمایش داده نمی‌شود.','The evidence is not scoped to this current technical setup; estimates are hidden.'),
  path_baseline_improvement_unproven:t('برتری مدل این TP نسبت به Baseline در Audit تأیید نشده است.','This TP model has not passed the Audit comparison with its Baseline.'),
  insufficient_target_classes:t('نمونه‌های مستقل hit و عدم hit این TP کافی نیست.','There are not enough independent hit and non-hit examples for this TP.'),
  insufficient_independent_path_partitions:t('برای Train، Validation و Audit نمونهٔ مستقل بیشتری لازم است.','More independent Train, Validation and Audit samples are needed.'),
  target_path_model_stale:t('اعتبار زمانی مدل پایان یافته؛ مدل تازه لازم است.','The model is too old; a fresh model is required.'),
  target_path_context_mismatch:t('مدل با بازار، Timeframe یا منبع Spot فعلی مطابقت ندارد.','The model does not match the current market, Timeframe or Spot source.'),
  target_path_evaluation_not_known:t('شواهد آزمون در زمان این تصمیم هنوز موجود نبوده است.','The evaluation evidence was not yet known at this decision time.'),
  invalid_target_path_artifact_or_features:t('اعتبار فایل مدل یا ورودی‌ها تأیید نشده است.','The model artifact or inputs could not be verified.'),
  target_path_artifact_integrity_or_revision:t('اعتبار یا نسخهٔ فایل مدل تأیید نشده است.','The model artifact integrity or revision could not be verified.'),
  no_receipt_before_decision:t('تا زمان تصمیم این کندل، دادهٔ مشتقهٔ ثبت‌شده در دسترس نبوده است.','No recorded derivative observation was available by this candle\u2019s decision time.'),
  derivative_observation_stale:t('دادهٔ مشتقه برای این تصمیم تازه نیست.','The derivative observation is too old for this decision.'),
  derivative_source_time_in_future:t('زمان منبع پس از زمان تصمیم است؛ داده نمایش داده نمی‌شود.','The source time is after the decision; the observation is hidden.'),
  derivative_observation_integrity:t('اعتبار دادهٔ مشتقه تأیید نشده است.','The derivative observation could not be verified.')
 };
 const reason=code=>reasons[code]||t('برآورد معتبر برای این مورد هنوز موجود نیست؛ «—» به معنی صفر درصد نیست.','A validated estimate is not available yet; \u201c—\u201d does not mean zero percent.');
 const fresh=analysisFresh===true,current=currentContext(engine),model=object(engine.trade_outcome_model),path=object(model.target_path);
 const modelBound=bound(model.context,current),pathBound=bound(path.context,current);
 const scopeOK=model.scope===SCOPE&&model.entry_authority===false;
 const pathOK=fresh&&modelBound&&pathBound&&scopeOK&&path.available===true&&path.entry_authority===false&&path.probability_is_trade_profit_probability===false;
 const blocker=!fresh?'stale':!scopeOK?'scope_mismatch':!modelBound||(path.available===true&&!pathBound)?'context_mismatch':'';
 const rows=Array.isArray(path.targets)?path.targets:[];
 const unique=new Map();
 for(const raw of rows){const row=object(raw);if([1,2,3].includes(row.target))unique.set(row.target,unique.has(row.target)?null:row);}
 // Reject contradictory cumulative probabilities rather than present an impossible TP path.
 let prior=1,coherent=true;
 for(const index of [1,2,3]){
  const row=object(unique.get(index)),p=finite(row.probability_hit_before_stop);
  if(row.estimate_available===true&&row.validated_for_research_use===true&&p!==null&&p>=0&&p<=1){if(p>prior+1e-12)coherent=false;prior=p;}
 }
 const targets=[1,2,3].map(index=>{
  const row=object(unique.get(index)),p=finite(row.probability_hit_before_stop),audit=object(row.audit);
  const available=pathOK&&coherent&&row.estimate_available===true&&row.validated_for_research_use===true&&p!==null&&p>=0&&p<=1;
  const timing=object(row.conditional_time_seconds),seconds=finite(timing.point);
  const timeAvailable=available&&seconds!==null&&seconds>=0&&timing.exact_time===false&&timing.prediction_interval===false&&timing.condition==='target_reached_before_original_stop_within_holding'&&timing.target==='OHLC_interval_midpoint'&&timing.validated_for_research_use!==false;
  const code=blocker||(!coherent?'incoherent_path_estimates':text(row.reason)||text(path.reason));
  const samples=fresh&&modelBound&&pathBound&&scopeOK?count(audit.samples):null;
  return {target:index,label:`TP${index}`,available,probability:available?p:null,probabilityText:available?number(p*100)+'%':'—',
   detail:available?t('برآورد hit قبل از SL اصلی در بازهٔ نگهداری؛ احتمال سود کل معامله نیست.','Estimated hit before the original SL within the holding window; not total trade profitability.'):reason(code),
   reasonCode:available?'validated_path_research':code,samples,auditText:t('نمونهٔ Audit: ','Audit samples: ')+(samples===null?'—':number(samples,0)),
   timeAvailable,timeSeconds:timeAvailable?seconds:null,timeText:timeAvailable?duration(seconds):'—'};
 });
 const independent=fresh&&modelBound&&pathBound&&scopeOK?count(path.independent_audit_samples):null;
 const status=blocker||(targets.some(row=>row.available)?'research':'unavailable');
 const sourceReady=Object.values(current).every(Boolean);
 const result={fresh,scope:SCOPE,state:status,entryAuthority:false,context:current,
  title:t('پژوهش TP و دادهٔ مشتقه','TP research and derivative context'),
  statusText:status==='research'?t('برآورد پژوهشی؛ مجوز ورود نیست','Research estimates; no entry authority'):status==='stale'?t('تحلیل قبلی؛ منتظر تحلیل تازه','Earlier analysis; waiting for fresh analysis'):t('برآورد معتبر هنوز آماده نیست','Validated estimates are not ready'),
  scopeText:t('فقط ستاپ تکنیکال همین تحلیل، پیش از تصمیم External AI. این اعداد به سیگنال قدیمی روی چارت یا TPهای تغییرکرده توسط AI منتقل نمی‌شوند.','Only this analysis\u2019s original technical setup, before External AI. These estimates do not apply to an older chart plan or TP prices changed by AI.'),
  sourceText:sourceReady?`${current.symbol} · ${current.timeframe} · Spot ${current.provider} · ${current.source_id}`:t('منبع دقیق ستاپ فعلی هنوز آماده نیست.','The current setup\u2019s exact source is not ready.'),
  detail:blocker?reason(blocker):t('هر TP جداگانه با Audit ارزیابی می‌شود. نبود برآورد، شکست یا صفر درصد بودن TP را نشان نمی‌دهد.','Each TP is checked separately against its Audit evidence. An unavailable estimate does not mean a failed TP or zero probability.'),
  targets,independentAuditSamples:independent,auditText:t('نمونه‌های مستقل Audit: ','Independent Audit samples: ')+(independent===null?'—':number(independent,0)),
  timeMeaning:t('زمان فقط در صورت hit شدن TP پیش از SL اصلی تخمین زده می‌شود؛ تقریب مبتنی بر کندل OHLC است، بدون Prediction Interval. شمارش معکوس یا وعدهٔ رسیدن نیست.','Time is estimated only conditional on the TP hitting before the original SL. It is an OHLC candle approximation without a Prediction Interval, not a countdown or a promise.'),
  authorityText:t('این پژوهش اجازهٔ ورود نمی‌دهد، سطح‌های ثبت‌شده را تغییر نمی‌دهد و Win Rate اثبات‌شدهٔ سایت نیست.','This research does not authorize entry, change recorded levels or establish the site\u2019s Win Rate.'),
  derivatives:null,economic:null};
 const shadow=object(engine.derivatives_shadow),features=object(shadow.features),coverage=object(shadow.coverage),values=object(features.features);
 const featureBound=bound(features.spot_context,current),coverageBound=bound(coverage.spot_context,current);
 const derivative=object(features.derivative_source),coverageSource=object(coverage.derivative_source);
 const derivativeOK=derivative.venue==='OKX'&&derivative.instrument_type==='SWAP'&&text(derivative.instrument).endsWith('-SWAP')&&text(derivative.source_id)&&derivative.source_id!==current.source_id;
 const candidateTime=finite(object(engine.candidate).signal_time),asOf=finite(features.as_of),received=finite(features.received_at);
 const receiptOK=candidateTime!==null&&candidateTime>0&&asOf===candidateTime&&received!==null&&received>0&&received<=asOf;
 const shadowOnly=features.mode==='shadow'&&features.entry_authority===false&&features.model_input_enabled===false;
 const derivativeAvailable=fresh&&featureBound&&features.available===true&&shadowOnly&&derivativeOK&&receiptOK&&features.evidence_scope==='related_OKX_swap_not_spot_candle_source';
 const dReason=!fresh?'stale':!Object.keys(object(features.spot_context)).length?text(features.reason):!featureBound?'context_mismatch':features.available===true&&!receiptOK?'no_receipt_before_decision':text(features.reason);
 const metric=(label,value,suffix='',digits=2)=>({label,value:derivativeAvailable&&finite(value)!==null?number(value,digits)+suffix:'—'});
 const coverageOK=fresh&&coverageBound&&coverage.mode==='shadow'&&coverage.model_input_enabled===false&&coverage.entry_authority===false;
 const derivativeSource=fresh&&featureBound&&derivativeOK?derivative:coverageOK&&coverageSource.venue==='OKX'&&coverageSource.instrument_type==='SWAP'&&coverageSource.source_id!==current.source_id?coverageSource:null;
 result.derivatives={available:derivativeAvailable,state:derivativeAvailable?'shadow':!fresh?'stale':'unavailable',
  title:t('Funding / Open Interest — Shadow','Funding / Open Interest — Shadow'),
  statusText:derivativeAvailable?t('دادهٔ ثبت‌شده تا زمان تصمیم؛ فقط Shadow','Recorded by decision time; Shadow only'):reason(dReason),
  sourceText:derivativeSource?t(`منبع جداگانه: OKX ${text(derivativeSource.instrument)}؛ قرارداد SWAP مرتبط، نه منبع کندل Spot.` ,`Separate source: OKX ${text(derivativeSource.instrument)}; a related SWAP contract, not the Spot candle source.`):t('منبع مشتقهٔ مطابق با Spot فعلی هنوز آماده نیست.','No derivative source matched to the current Spot context is ready.'),
  metrics:[metric(t('Funding تخمینی اعلام‌شده','Announced Funding estimate'),values.funding_estimate_bps,' bps',3),metric('Open Interest (USD)',values.open_interest_usd,' USD',0),metric(t('تغییر OI در یک ساعت','OI change over one hour'),values.open_interest_change_1h_pct,'%',2)],
  observationCount:coverageOK?count(coverage.observation_count):null,
  coverageText:t('تعداد مشاهدهٔ ذخیره‌شده: ','Stored observations: ')+(coverageOK&&count(coverage.observation_count)!==null?number(coverage.observation_count,0):'—'),
  meaning:t('Funding نمایش‌داده‌شده estimate اعلام‌شده است، نه نرخ نهایی تسویه. این داده هنوز ورودی مدل نیست؛ سودآوری یا ارزش افزودهٔ آن با Ablation / Forward تأیید نشده است.','Funding is an announced estimate, not a final settled rate. These data are not model inputs; profitability or added value has not been verified by Ablation / Forward.')};
 const economic=object(engine.economic_evaluation);
 if(Object.keys(economic).length){
  const eBound=bound(economic.context,current),criteria=object(economic.criteria_review),variant=object(object(economic.variants).trade_outcome_ml),metrics=object(variant.metrics);
  const eReady=fresh&&eBound&&object(economic.audit_contract).verified===true&&object(economic.cost_contract).verified===true&&economic.entry_authority===false&&economic.live_policy_changed===false;
  const fmt=(value,suffix='',digits=2)=>eReady&&finite(value)!==null?number(value,digits)+suffix:'—';
  result.economic={available:eReady,title:t('ارزیابی اقتصادی پژوهش','Economic research review'),
   statusText:!fresh?reason('stale'):!eBound?reason('context_mismatch'):eReady&&criteria.research_evidence_passed===true?t('معیارهای پژوهش گذشته؛ هنوز نیازمند Forward','Historical research checks passed; Forward still required'):t('معیارهای پژوهش هنوز تأیید نشده‌اند','Research checks are not yet passed'),
   metrics:[{label:t('معاملات بستهٔ واجد شرایط','Qualified closed trades'),value:eReady&&count(variant.qualified_closed_trades)!==null?number(variant.qualified_closed_trades,0):'—'},{label:'Net Expectancy',value:fmt(metrics.expectancy_r,' R')},{label:'Profit Factor',value:fmt(metrics.profit_factor)},{label:'Max Drawdown',value:fmt(metrics.max_drawdown_r,' R')}],
   meaning:t('مقایسهٔ تاریخی با هزینه‌های تعریف‌شده؛ کل فرایند زنده، خبر و External AI بازپخش نشده‌اند. این نتیجه مجوز ورود یا سودآوری آینده را تأیید نمی‌کند.','Historical comparison with declared costs; the full live process, news and External AI were not replayed. This does not approve entries or future profitability.')};
 }
 return result;
}
function render(engine,lang='fa',analysisFresh=false){
 const view=describe(engine,lang,analysisFresh),doc=root.document,host=doc&&doc.querySelector('#analysisDetails');
 if(!host)return view;
 let panel=host.querySelector('#outcomeResearchPanel');
 const node=(tag,value,className)=>{const el=doc.createElement(tag);if(value!==undefined)el.textContent=value;if(className)el.className=className;return el;};
 if(!panel){
  panel=node('section',undefined,'outcomeResearchPanel');panel.id='outcomeResearchPanel';panel.setAttribute('aria-labelledby','outcomeResearchTitle');
  const details=node('details',undefined,'outcomeResearchDetails'),summary=node('summary'),title=node('span',undefined,'outcomeResearchTitle'),status=node('span',undefined,'outcomeResearchStatus'),body=node('div',undefined,'outcomeResearchBody');
  title.id='outcomeResearchTitle';status.id='outcomeResearchStatus';status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.setAttribute('aria-atomic','true');body.id='outcomeResearchBody';
  summary.append(title,status);details.append(summary,body);panel.append(details);host.append(panel);
 }
 panel.lang=lang==='en'?'en':'fa';panel.dir=lang==='en'?'ltr':'rtl';panel.dataset.state=view.state;
 panel.querySelector('#outcomeResearchTitle').textContent=view.title;
 panel.querySelector('#outcomeResearchStatus').textContent=view.statusText;
 const body=panel.querySelector('#outcomeResearchBody');body.replaceChildren();
 const add=(parent,tag,value,className)=>{const el=node(tag,value,className);parent.append(el);return el;};
 add(body,'p',view.scopeText);add(body,'p',view.sourceText,'outcomeResearchSource');add(body,'p',view.detail,'outcomeResearchMuted');
 const grid=add(body,'div',undefined,'outcomeResearchTargets');
 for(const target of view.targets){
  const card=add(grid,'section',undefined,'outcomeResearchTarget');card.setAttribute('aria-label',target.label);card.dataset.available=String(target.available);
  add(card,'h3',target.label);add(card,'strong',target.probabilityText,'outcomeResearchProbability');add(card,'p',target.detail);add(card,'p',target.auditText,'outcomeResearchMuted');
  add(card,'p',(lang==='en'?'Conditional time: ':'زمان مشروط: ')+target.timeText,'outcomeResearchTime');
 }
 add(body,'p',view.auditText,'outcomeResearchMuted');add(body,'p',view.timeMeaning,'outcomeResearchMuted');
 const renderMetrics=(parent,metrics)=>{const list=add(parent,'dl',undefined,'outcomeResearchMetrics');for(const metric of metrics){const item=add(list,'div');add(item,'dt',metric.label);add(item,'dd',metric.value);}};
 const derivatives=add(body,'section',undefined,'outcomeResearchContext');add(derivatives,'h3',view.derivatives.title);add(derivatives,'p',view.derivatives.statusText);add(derivatives,'p',view.derivatives.sourceText,'outcomeResearchSource');renderMetrics(derivatives,view.derivatives.metrics);add(derivatives,'p',view.derivatives.coverageText,'outcomeResearchMuted');add(derivatives,'p',view.derivatives.meaning,'outcomeResearchMuted');
 if(view.economic){const section=add(body,'section',undefined,'outcomeResearchContext');add(section,'h3',view.economic.title);add(section,'p',view.economic.statusText);renderMetrics(section,view.economic.metrics);add(section,'p',view.economic.meaning,'outcomeResearchMuted');}
 add(body,'p',view.authorityText,'outcomeResearchMeaning');
 return view;
}
function reportView(report,lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,r=object(report),e=object(r.economic_evaluation),a=object(object(r.artifact).target_path_artifact);
 const same=ctx=>['symbol','timeframe','provider','source_id','policy_id'].every(k=>text(object(ctx)[k])&&object(ctx)[k]===object(r.context)[k]);
 const valid=same(e.context)&&e.entry_authority===false&&e.live_policy_changed===false&&object(e.cost_contract).verified===true;
 const format=(v,s='')=>finite(v)===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:2})+s;
 const names={technical_only:t('تکنیکال','Technical'),current_direction_ml:'Direction ML',trade_outcome_ml:'Outcome ML'};
 const variants=Object.entries(names).map(([key,label])=>{
  const v=object(object(e.variants)[key]),m=object(v.metrics),ready=valid&&v.status==='descriptive';
  return {label,state:ready&&v.qualified_closed_trades===0?t('معامله‌ای انتخاب نشد','No trades selected'):ready?t('شبیه‌سازی گذشته','Historical simulation'):t('اجرا نشده یا شواهد نامعتبر','Not run or invalid evidence'),
   samples:ready&&count(v.qualified_closed_trades)!==null?String(v.qualified_closed_trades):'—',
   net:ready?format(m.net_r,' R'):'—',expectancy:ready?format(m.expectancy_r,' R'):'—',drawdown:ready?format(m.max_drawdown_r,' R'):'—'};
 });
 const pathOK=same(a.context)&&a.entry_authority===false;
 const targets=[1,2,3].map(i=>{const v=object((Array.isArray(a.targets)?a.targets:[]).find(x=>x.target===i));
  return `TP${i}: `+(pathOK&&v.validated_for_research_use===true?t('آزمون پژوهشی گذشته','Passed research checks'):t('برتری تأیید نشده','Advantage unproven'))+(pathOK&&count(object(v.audit).samples)!==null?` · Audit ${v.audit.samples}`:'');});
 return {title:t('TP و ارزیابی اقتصادی همین گزارش','TP and economic review of this report'),variants,targets,
  status:valid&&object(e.criteria_review).research_evidence_passed===true?t('معیارهای پژوهش گذشته؛ Forward هنوز لازم است','Historical research checks passed; Forward still required'):t('معیارهای پژوهش هنوز تأیید نشده‌اند','Research checks have not passed'),
  note:t('اعداد فقط شبیه‌سازی همین دوره با هزینهٔ اعلام‌شده‌اند. Direction ML اجرا‌نشده صفر سود محسوب نمی‌شود. خبر و External AI تاریخی بازپخش نشده‌اند؛ احتمال تازه و مجوز ورود از این گزارش ساخته نمی‌شود.','Numbers describe this historical simulation with declared costs. Unrun Direction ML does not mean zero profit. Historical news and External AI were not replayed; this report supplies no fresh probabilities or entry authority.')};
}
function renderReport(report,lang='fa'){
 const view=reportView(report,lang),doc=root.document,host=doc&&doc.querySelector('#researchReport');if(!host)return view;
 let panel=host.querySelector('#outcomeResearchReport');
 if(!panel){panel=doc.createElement('section');panel.id='outcomeResearchReport';panel.className='outcomeResearchPanel outcomeResearchBody';host.append(panel);}
 panel.replaceChildren();panel.lang=lang==='en'?'en':'fa';panel.dir=lang==='en'?'ltr':'rtl';
 const add=(tag,value)=>{const n=doc.createElement(tag);n.textContent=value;panel.append(n);return n;};
 add('h3',view.title);add('p',view.status);
 for(const line of view.targets)add('p',line);
 for(const v of view.variants)add('p',`${v.label} · ${v.state} · n ${v.samples} · Net R ${v.net} · Expectancy ${v.expectancy} · Drawdown ${v.drawdown}`);
 add('p',view.note);return view;
}
const api={describe,render,reportView,renderReport};root.ArashOutcomeResearch=api;
if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/trade-guide.js */
/* Frozen-plan execution guide. No quotes, forecasts, broker orders or network calls. */
(function(root){
'use strict';
const WEIGHTS=Object.freeze([40,35,25]);
const FILLED=new Set(['OPEN','PARTIAL','TARGET_COMPLETE','STOPPED','TIME_EXIT']);
const TERMINAL=new Set(['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED']);
function number(value){return value!==null&&value!==undefined&&value!==''&&typeof value!=='boolean'&&Number.isFinite(Number(value))?Number(value):null;}
function timestamp(value){
 if(value===null||value===undefined||value===''||typeof value==='boolean')return null;
 if(typeof value==='number'||/^\d+(\.\d+)?$/.test(String(value))){const n=number(value);return n!==null&&n>0?(n<1e12?n*1000:n):null;}
 let text=String(value).trim().replace(' ','T');if(!/(Z|[+-]\d\d:?\d\d)$/i.test(text))text+='Z';
 const ms=Date.parse(text);return Number.isFinite(ms)&&ms>0?ms:null;
}
function format(value){return value===null?'—':value.toLocaleString('en-US',{maximumFractionDigits:8});}
function describe(input={},lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa,s=input.signal||{},tr=input.tracking||{},issued=input.issued===true;
 const record=input.recordedPlan||null,readOnly=record?.readOnly===true;
 const title=record?.phase==='closed'?t('نتیجهٔ ثبت‌شدهٔ طرح','Recorded plan outcome'):
  readOnly?t('سطوح ثبت‌شدهٔ طرح','Recorded plan levels'):t('راهنمای اجرای طرح و خروج مرحله‌ای','Plan execution and staged exit guide');
 const entryPrice=number(s.entry),stop=number(s.stop),prices=[s.tp1,s.tp2,s.tp3].map(number),side=s.side;
 const positive=entryPrice>0&&stop>0&&prices.every(p=>p!==null&&p>0);
 const geometryValid=Boolean(positive&&(side==='LONG'?stop<entryPrice&&entryPrice<prices[0]&&prices[0]<=prices[1]&&prices[1]<=prices[2]:side==='SHORT'&&stop>entryPrice&&entryPrice>prices[0]&&prices[0]>=prices[1]&&prices[1]>=prices[2]));
 const now=timestamp(input.now)??Date.now(),entryAt=timestamp(tr.entry_hit_at),rawFill=number(tr.entry_fill);
 const validFill=Boolean(geometryValid&&rawFill>0&&(side==='LONG'?stop<rawFill&&rawFill<prices[0]:stop>rawFill&&rawFill>prices[0]));
 const identityMismatch=(tr.signal_id!==undefined&&tr.signal_id!==null&&s.id!==undefined&&s.id!==null&&String(tr.signal_id)!==String(s.scenario_id||s.id));
 const filled=Boolean(!identityMismatch&&FILLED.has(tr.status)&&validFill&&entryAt!==null&&entryAt<=now);
 const statusTerminal=TERMINAL.has(tr.status)||record?.phase==='closed',closedAt=timestamp(tr.closed_at),stopAt=timestamp(tr.stop_hit_at);
 const terminal=Boolean(statusTerminal&&closedAt!==null&&closedAt<=now&&(!filled||closedAt>=entryAt));
 const expiry=timestamp(s.expires_at),expired=expiry!==null&&expiry<now;
 const exact=tr.exact_source===1||tr.exact_source===true;
 const stage=Number.isInteger(tr.target_stage)&&tr.target_stage>=0&&tr.target_stage<=3?tr.target_stage:0;
 const notes=[t('این راهنما طرح و خروج‌های شبیه‌سازی را توضیح می‌دهد؛ سفارش یا سود حساب کارگزار نیست.','This guide describes the plan and tracked paper exits; it is not a broker order or account profit.')];
 let instruction;
 if(!geometryValid)instruction=t('سطوح معتبر و کامل Entry / SL / TP برای این طرح موجود نیست؛ دستور ورود نمایش داده نمی‌شود.','Valid complete Entry / SL / TP geometry is unavailable; no entry instruction is shown.');
 else if(statusTerminal)instruction=t('پیگیری این طرح پایان یافته است. سطوح برای مرور نتیجه نمایش داده می‌شوند.','Tracking of this plan has ended. The levels are shown for reviewing the outcome.');
 else if(readOnly)instruction=record.phase==='pending'
  ?t('این طرح در انتظار ثبت ورود آزمایشی است. سطح‌های جدول برای پیگیری‌اند.','This plan is awaiting a simulated entry. The table shows its tracking levels.')
  :t('این جدول سطح‌های ثبت‌شده را نشان می‌دهد. پیگیری تازه نیاز به تأیید دارد.','This table shows recorded levels. Current tracking awaits verification.');
 else if(!issued)instruction=Number.isSafeInteger(Number(s.scenario_id))&&Number(s.scenario_id)>0
  ?t('پیگیری سیستمی طرح ثبت‌شده؛ وضعیت اهداف و خروج‌ها در جدول آمده است.','System tracking of the recorded plan; target and exit progress are shown below.')
  :t('طرح برای پیگیری است؛ ورود تأیید نشده.','This plan is for observation; entry is unapproved.');
 else if(filled)instruction=t('ورود در پیگیری ثبت شده است؛ همین طرح را دنبال کنید، ورود تازه در TPها تعریف نشده است.','A tracked entry exists; follow this same plan. Targets are not new entry points.');
 else if(expired)instruction=t('مهلت Entry این طرح گذشته است؛ ورود تازه مجاز نیست.','This plan’s entry window has expired; no fresh entry is authorized.');
 else instruction=t(`Entry ثابت طرح: ${format(entryPrice)}. ورود شبیه‌سازی فقط در Open کندل بعدی، داخل محدودهٔ SL تا TP1 ثبت می‌شود؛ قیمت Fill ممکن است متفاوت باشد.`,`Frozen plan Entry: ${format(entryPrice)}. Paper entry is recorded only at the next candle open within SL and TP1; the Fill may differ.`);
 if(identityMismatch)notes.push(t('شناسهٔ پیگیری با طرح یکسان نیست؛ رویدادها به این طرح نسبت داده نمی‌شوند.','The tracking identity differs from this plan; events are not attributed to it.'));
 if(!geometryValid)notes.push(t('اعداد ناقص یا چیدمان نامعتبر سطح‌ها قابل اجرا نیست.','Incomplete numbers or invalid price ordering cannot define an executable plan.'));
 if(!filled&&FILLED.has(tr.status))notes.push(t('Fill یا زمان ورود معتبر ثبت نشده؛ سود مرحله‌ای محاسبه نمی‌شود.','A valid Fill or entry time is missing; partial returns cannot be calculated.'));
 if(statusTerminal&&!terminal&&record?.showTracking!==false)notes.push(t('زمان پایان پیگیری معتبر نیست؛ خروج نهایی یا سود نهایی محاسبه نمی‌شود.','The tracked closing time is invalid; no final exit or final return is calculated.'));
 const targets=[];let achievedStage=0,lastHit=entryAt,cumulative=0,partialGrossR=0;
 for(let i=0;i<3;i++){
  cumulative+=WEIGHTS[i];const hitAt=timestamp(tr[`tp${i+1}_hit_at`]);
  // A live price crossing, an asserted stage alone or a future timestamp cannot
  // establish an achievement. Earlier qualified targets survive a later stop.
  const hit=Boolean(!identityMismatch&&filled&&exact&&stage>=i+1&&achievedStage===i&&hitAt!==null&&hitAt>=lastHit&&hitAt<=now&&(!terminal||closedAt!==null&&hitAt<=closedAt)&&(tr.status!=='STOPPED'||stopAt!==null&&hitAt<stopAt));
  if(hit){achievedStage=i+1;lastHit=hitAt;}
  const risk=filled?Math.abs(rawFill-stop):null;
  const weightedGrossR=risk>0?WEIGHTS[i]/100*(side==='LONG'?prices[i]-rawFill:rawFill-prices[i])/risk:null;
  if(hit&&weightedGrossR!==null)partialGrossR+=weightedGrossR;
  const unverified=!hit&&(stage>=i+1||hitAt!==null);
  const action=hit?t(`هدف محقق‌شده؛ ${WEIGHTS[i]}٪ از حجم اولیه برای این مرحله بسته شد.`,`Target achieved; this stage closed ${WEIGHTS[i]}% of the initial size.`):unverified?t('ثبت معتبر برای تأیید تحقق این هدف کافی نیست؛ سود محقق‌شده نسبت داده نمی‌شود.','Qualified records cannot verify this target achievement; no realized target return is attributed.'):statusTerminal?t('ثبت تحقق این هدف موجود نیست؛ این طرح بسته است و هدف بعدی ندارد.','No achievement is recorded; this plan is closed and has no next target.'):readOnly?t('سطح ثبت‌شده برای پیگیری؛ خروجی در این هدف ثبت نشده است.','Recorded tracking level; no exit at this target is recorded.'):t(`در صورت تحقق TP${i+1}، ${WEIGHTS[i]}٪ از حجم اولیه بسته شود؛ مجموع خروج ${cumulative}٪، باقی‌مانده ${100-cumulative}٪.`,`If TP${i+1} is reached, close ${WEIGHTS[i]}% of the initial size; cumulative exits ${cumulative}%, remaining ${100-cumulative}%.`);
  targets.push({index:i+1,label:`TP${i+1}`,price:prices[i],weightPercent:WEIGHTS[i],cumulativePercent:cumulative,remainingAfterPercent:100-cumulative,achieved:hit,achievementState:hit?'achieved':unverified?'unverified':'not_recorded',hitAt:hit?hitAt:null,action,weightedGrossR:geometryValid&&(!readOnly||hit)?weightedGrossR:null});
 }
 if(stage!==achievedStage&&(stage>0||targets.some(row=>row.hitAt!==null)))notes.push(t('برای همهٔ مراحل ادعاشده شاهد زمانی و منبع معتبر نداریم؛ فقط هدف‌های دارای ثبت معتبر تیک خورده‌اند.','Some claimed stages lack qualified time/source evidence; only verified recorded targets are checked.'));
 const targetClosedPercent=WEIGHTS.slice(0,achievedStage).reduce((a,b)=>a+b,0);
 const closedPercent=filled?(terminal?100:targetClosedPercent):0,remainingPercent=filled?(terminal?0:100-targetClosedPercent):null;
 const terminalFill=filled&&terminal,exitPrice=terminalFill?number(tr.exit_price):null,grossR=terminalFill?number(tr.gross_r):null;
 const nextTargetIndex=filled&&!readOnly&&!statusTerminal&&!identityMismatch&&achievedStage<3?achievedStage+1:null;
 const allocationKnown=stage===achievedStage;
 const closingAllocation=targetClosedPercent===100?t('کل حجم در هدف‌های همین طرح بسته شد.','All size exited at this plan’s targets.'):allocationKnown?t(`${100-targetClosedPercent}٪ باقی‌مانده در خروج نهایی ${format(exitPrice)} بسته شد.`,`The remaining ${100-targetClosedPercent}% exited at final price ${format(exitPrice)}.`):t('سهم دقیق خروج نهایی با ثبت‌های موجود قابل تأیید نیست.','The exact final-exit allocation cannot be verified from the available records.');
 const finalText=terminalFill?t(`طرح بسته شد؛ ${closingAllocation} نتیجهٔ ناخالص ثبت‌شده: ${grossR===null?'نامعلوم':grossR.toFixed(2)+'R'}. نتیجهٔ خالص پس از هزینه جداگانه در گزارش نتایج است.`,`Plan closed; ${closingAllocation} Recorded gross outcome: ${grossR===null?'unknown':grossR.toFixed(2)+'R'}. Net return after costs is reported separately.`):terminal?t('این طرح بدون ورود قابل اثبات پایان یافته؛ سود معامله‌ای محاسبه نمی‌شود.','This plan ended without a verifiable entry; no trade profit is calculated.'):'';
 if(filled&&achievedStage>0)notes.push(t(`بازده نظری بخش خارج‌شده در TPها: ${partialGrossR.toFixed(2)}R، پیش از هزینه. این عدد سود قطعی کارگزار یا نتیجهٔ نهایی طرح باز نیست.`,`Theoretical gross return of target exits: ${partialGrossR.toFixed(2)}R before costs. This is not broker profit or the final result of an open plan.`));
 notes.push(t('هر TP یک هدف محقق‌شده از همان معامله است؛ سه TP به معنی سه معاملهٔ برنده نیست.','Each TP is an achieved target within the same trade; three targets are not three winning trades.'));
 notes.push(t('SL اولیه ثابت می‌ماند؛ این راهنما SL را جابه‌جا نمی‌کند. زمان رویدادها شروع کندل پیگیری است، نه ثانیهٔ دقیق اجرا.','The original SL stays fixed; this guide does not move it. Event times identify tracked candle starts, not exact execution seconds.'));
 return {title,recordedPlan:record,geometryValid,issued,side,entry:{originalPrice:entryPrice,stop,fillPrice:validFill?rawFill:null,filled,hitAt:filled?entryAt:null,instruction},targets,
  progress:{targetStage:achievedStage,targetClosedPercent,closedPercent,remainingPercent,nextTargetIndex,partialGrossR:filled&&achievedStage>0?partialGrossR:null},
  terminal:{ended:terminal,status:tr.status||null,exitPrice,grossR,text:finalText},notes};
}
function render(host,input,lang='fa'){
 if(!host)return;const v=describe(input,lang),doc=host.ownerDocument,t=(fa,en)=>lang==='en'?en:fa;
 host.classList.add('tradeGuide');host.replaceChildren();
 const add=(tag,text,parent=host)=>{const node=doc.createElement(tag);node.textContent=text;parent.append(node);return node;};
 add('h3',v.title);
 if(v.recordedPlan){
  const {reference,status,registeredAt,closedAt}=v.recordedPlan;
  add('p',[reference,status,t('ثبت در '+registeredAt+' تهران','Registered '+registeredAt+' Tehran'),
   closedAt!=='—'?t('پایان در '+closedAt+' تهران','Ended '+closedAt+' Tehran'):''].filter(Boolean).join(' · ')).className='tradeGuideDecision';
 }
 add('p',v.entry.instruction).className='tradeGuideDecision';
 if(!v.geometryValid){for(const note of v.notes)add('p',note).className='tradeGuideNote';return v;}
 add('p',t(`Entry اولیه: ${format(v.entry.originalPrice)} · SL اولیه: ${format(v.entry.stop)} · Fill ثبت‌شده: ${v.entry.filled?format(v.entry.fillPrice):'ثبت قابل تأیید ندارد'}`,`Original Entry: ${format(v.entry.originalPrice)} · Original SL: ${format(v.entry.stop)} · Recorded Fill: ${v.entry.filled?format(v.entry.fillPrice):'no verified record'}`));
 const wrap=doc.createElement('div');wrap.className='tradeGuideTableWrap';host.append(wrap);
 const table=doc.createElement('table');wrap.append(table);const head=doc.createElement('thead'),header=doc.createElement('tr');table.append(head);head.append(header);
 for(const text of [t('مرحله','Stage'),t('سطح ثابت','Frozen price'),t('خروج از حجم اولیه','Initial size exited'),t('وضعیت / اقدام','Status / action')]){const cell=add('th',text,header);cell.scope='col';}
 const body=doc.createElement('tbody');table.append(body);
 for(const row of v.targets){const tr=doc.createElement('tr');tr.className=row.achieved?'tradeGuideAchieved':'';body.append(tr);add('th',row.label,tr).scope='row';add('td',format(row.price),tr);add('td',`${row.weightPercent}%`,tr);
  let text=row.action;if(row.hitAt!==null)text+=' '+t('کندل: ','Candle: ')+new Date(row.hitAt).toLocaleString(lang==='en'?'en-GB':'fa-IR',{timeZone:'Asia/Tehran'});
  if(row.weightedGrossR!==null)text+=' '+t(`${row.achieved?'بازده نظری این خروج':'بازده نظری در صورت تحقق'}: ${row.weightedGrossR.toFixed(2)}R پیش از هزینه.`,`${row.achieved?'Theoretical gross exit return':'Theoretical return if reached'}: ${row.weightedGrossR.toFixed(2)}R before costs.`);
  add('td',text,tr);}
 if(v.entry.filled)add('p',t(`خروج در هدف‌ها: ${v.progress.targetClosedPercent}٪ · کل حجم بسته‌شده: ${v.progress.closedPercent}٪ · حجم باز باقی‌مانده: ${v.progress.remainingPercent}٪.`,`Target exits: ${v.progress.targetClosedPercent}% · Total closed: ${v.progress.closedPercent}% · Remaining open: ${v.progress.remainingPercent}%.`));
 if(v.terminal.text)add('p',v.terminal.text).className='tradeGuideFinal';
 for(const note of v.notes)add('p',note).className='tradeGuideNote';return v;
}
const api={describe,render};root.ArashTradeGuide=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/evidence-lab.js */
/* Public execution and locked evidence reports. These requests cannot spend AI quota. */
(function(root){
'use strict';
const COMPONENTS=['spread','fee','slippage','funding'];
const LABELS={spread:'Spread',fee:'Fee / Commission',slippage:'Slippage',funding:'Funding'};
const finite=v=>typeof v==='number'&&Number.isFinite(v)?v:null;
const text=v=>typeof v==='string'?v.slice(0,300):'';
const count=v=>Number.isSafeInteger(v)&&v>=0?v:null;
const fmt=(v,d=2)=>finite(v)===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:d});
const stamp=v=>finite(v)!==null&&Number.isFinite(new Date(v*1000).getTime())?new Date(v*1000).toISOString().replace('T',' ').replace('.000Z',' UTC'):'—';
function context(value={}){value=value&&typeof value==='object'?value:{};return {symbol:String(value.symbol||'').trim().toUpperCase(),timeframe:String(value.timeframe||'').trim(),provider:String(value.provider||'').trim().toUpperCase(),source_id:String(value.source_id||'').trim()};}
function same(actual,expected){return ['symbol','timeframe','provider','source_id'].every(k=>!expected[k]||actual[k]===expected[k]);}
function describe(value,lang='fa',expected={},now=Date.now()/1000){
 const t=(fa,en)=>lang==='en'?en:fa,raw=value&&typeof value==='object'?value:{},scope=context(raw.context),want=context(expected);
 const localState=['loading','failed','expired','unavailable'].includes(raw.ui_state)?raw.ui_state:null;
 const state=localState||(!scope.symbol||!scope.timeframe?'unavailable':same(scope,want)?'complete':'expired');
 const out={state,title:t('شواهد هزینه، نتیجه و Forward','Costs, outcomes and Forward evidence'),scope,
  message:state==='loading'?t('در حال دریافت شواهد همین بازار…','Loading evidence for this market…'):state==='expired'?t('بازار، تایم‌فریم یا منبع عوض شده است؛ اعداد قبلی نمایش داده نمی‌شوند.','The market, timeframe or source changed; earlier numbers are hidden.'):state==='failed'?t('دریافت شواهد ناموفق بود؛ اعداد قبلی پنهان شدند.','Evidence could not be loaded; earlier numbers are hidden.'):state==='complete'?'':t('شواهد این بازار هنوز دریافت نشده است.','Evidence for this market has not been received.'),costs:null,diagnostics:null,forward:null};
 if(state!=='complete')return out;
 const bound={};for(const key of ['symbol','timeframe','provider','source_id'])bound[key]=want[key]||scope[key];
 const cost=raw.execution_costs&&typeof raw.execution_costs==='object'?raw.execution_costs:{};
 const observed=cost.observed||{},ttl=finite(observed.ttl_seconds)??30,receipt=finite(observed.received_at);
 const fresh=observed.available===true&&receipt!==null&&now-receipt<ttl&&receipt<=now+5;
 const names={observed:t('مشاهده‌شده در Bid/Ask عمومی','Observed in public Bid/Ask'),declared:t('اعلام‌شده','Declared'),unknown:t('نامشخص','Unknown')};
 out.costs={title:t('شواهد هزینهٔ اجرا','Execution-cost evidence'),budget:finite(cost.model_budget_bps),effective:finite(cost.effective_round_trip_bps),lastAnalysisBudget:finite(cost.last_analysis_budget_bps),fallback:finite(cost.configured_fallback_bps),subtotal:finite(cost.known_cost_subtotal_bps),checked:stamp(cost.checked_at),binding:cost.profile_binding||null,brokerPreference:cost.broker_preference||raw.broker_preference||null,quoteVenue:fresh?text(observed.venue):'',
  rows:COMPONENTS.map(name=>{const c=(cost.components||{})[name]||{},valid=finite(c.bps)!==null&&c.bps>=0,kind=c.status==='declared'&&valid?'declared':c.status==='observed'&&valid&&fresh?'observed':'unknown';return {name:LABELS[name],kind,status:names[kind],bps:kind==='unknown'?null:c.bps,source:kind==='unknown'?'':text(c.source)};}),
  note:t('Bid/Ask عمومی، هزینهٔ واقعی حساب یا Fill کارگزار نیست. Fee، Slippage و Funding اعلام‌شده فرض‌های رفت‌وبرگشت‌اند؛ مقدار نامشخص صفر محسوب نمی‌شود.','Public Bid/Ask is not an account execution cost or broker Fill. Declared Fee, Slippage and Funding are round-trip assumptions; unknown values are not zero.'),
  budgetNote:t('بودجهٔ محاسبه‌شده برای تحلیل تازه است؛ با پروفایل اعلام‌شده به بالا در گام‌های ۵ bps گرد می‌شود. تحلیل و سطوح ذخیره‌شده بودجهٔ ثبت‌شدهٔ خود را حفظ می‌کنند. هزینهٔ کاملِ مشاهده‌شده نیست.','This is the calculated budget for a fresh analysis; declared profiles round it up in 5 bps steps. Saved analyses and levels retain their recorded budget. It is not a fully observed execution cost.')};
 const diag=raw.outcome_diagnostics||{};
 out.diagnostics={title:t('نتیجه‌های ثبت‌شده و شرایط همراه','Recorded outcomes and associated conditions'),input:count(diag.input_rows),processed:count(diag.processed_rows),omitted:count(diag.omitted_older_rows),totalCohorts:count(diag.total_cohorts),omittedCohorts:count(diag.omitted_cohorts),invalid:diag.invalid_row_reasons||{},cohorts:[],
  note:t('این گروه‌بندی ارتباط مشاهده‌شده را نشان می‌دهد، نه علت قطعی یا سود قابل بازیابی. هر TP یک هدف از همان معامله است؛ سود و زیان نهایی فقط از نتایج واجد شرایط و پس از هزینه‌های فرض‌شده است.','These groups show observed associations, not proven causes or recoverable profit. Each TP is a milestone of the same trade; final profit and loss use qualified terminal outcomes after assumed costs.')};
 for(const cohort of Array.isArray(diag.cohorts)?diag.cohorts:[]){
  if(!cohort||typeof cohort!=='object')continue;
  if(!same(context(cohort.context),bound))continue;
  const m=cohort.independent_metrics||{};
  out.diagnostics.cohorts.push({id:text(cohort.cohort_id),context:context(cohort.context),population:text(cohort.context?.population),counts:cohort.counts||{},lifecycle:cohort.lifecycle_counts||{},independentLifecycle:cohort.independent_lifecycle_counts||{},exclusions:cohort.exclusions||{},metrics:{samples:count(m.samples),wins:count(m.wins),losses:count(m.losses),breakeven:count(m.breakeven),net_r:finite(m.net_r),expectancy_r:finite(m.expectancy_r)},groups:cohort.groups||{},calibration:cohort.profit_calibration||{}});
 }
 const forward=raw.forward_comparison||{},runtime=raw.study_runtime||{};
 out.forward={title:t('Forward قفل‌شده؛ Base در برابر مدل جاری','Locked Forward: Base versus the current model'),cohorts:[],runtime:{enabled:runtime.enabled===true,state:text(runtime.state),error:text(runtime.last_error)},
  note:t('Base فقط برای پژوهش شش‌کندلی است و مجوز ورود ندارد. مقایسهٔ قیمت و پروکسی خالص پس از هزینه، نتیجهٔ معاملهٔ Entry/SL/TP یا سود حساب نیست. دادهٔ آینده فقط پس از گذشت زمان ثبت می‌شود.','Base is used only for six-bar research and has no entry authority. Price comparisons and costed net proxies are not Entry/SL/TP trade results or account profit. Future evidence is recorded only as time elapses.'),
  unknown:t('کسر مسیرهای نمونه، احتمال سود کالیبره‌شده نیست؛ Calibration یا Brier از آن ساخته نمی‌شود.','Sample-path fractions are not calibrated profit probabilities; no Calibration or Brier score is inferred from them.')};
 for(const cohort of Array.isArray(forward.cohorts)?forward.cohorts:[]){
  if(!cohort||typeof cohort!=='object')continue;
  const p=cohort.protocol||{};
  if(!same(context(p),bound))continue;
  out.forward.cohorts.push({id:text(cohort.cohort_id),active:cohort.active===true,start:stamp(cohort.scheduled_start),activated:stamp(cohort.activated_at),minimum:count(p.criteria?.minimum_mature_pairs)??50,
   scheduled:count(cohort.scheduled_origins),matureScheduled:count(cohort.mature_scheduled_origins),pairs:count(cohort.mature_pairs),missingControl:count(cohort.missing_control_forecasts),missingChallenger:count(cohort.missing_challenger_forecasts),missingLabels:count(cohort.missing_or_unqualified_labels),revised:count(cohort.revised_candle_exclusions),coverage:finite(cohort.valid_challenger_coverage),receipts:cohort.receipts||{},paired:cohort.paired||{},all:cohort.all_opportunities_with_unchanged_fallback||{},completeLabels:cohort.all_opportunity_label_coverage_complete===true,state:text(cohort.state),criteriaPassed:cohort.criteria_passed===true});
 }
 return out;
}
function render(host,value,lang='fa',expected={}){
 if(!host)return null;
 const d=describe(value,lang,expected),doc=host.ownerDocument||root.document,t=(fa,en)=>lang==='en'?en:fa;
 host.replaceChildren();host.classList.add('evidenceLab');host.dataset.state=d.state;
 const add=(parent,tag,content,cls)=>{const el=doc.createElement(tag);el.textContent=content;if(cls)el.className=cls;parent.append(el);return el;};
 const section=title=>{const el=doc.createElement('section');el.className='evidenceSection';add(el,'h3',title);host.append(el);return el;};
 const details=(parent,title)=>{const el=doc.createElement('details');add(el,'summary',title);parent.append(el);return el;};
 const metric=(label,v)=>`${label}: ${v===null?'—':v}`;
 add(host,'h2',d.title);
 if(d.message){const p=add(host,'p',d.message,'evidenceStatus');p.setAttribute('role','status');return d;}
 add(host,'p',[d.scope.symbol,/D$/i.test(d.scope.timeframe)?d.scope.timeframe:d.scope.timeframe+'m',d.scope.provider].filter(Boolean).join(' · '),'evidenceScope').dir='ltr';
 const cost=section(d.costs.title);
 if(d.costs.brokerPreference?.venue)add(cost,'p',t('کارگزار اجرای اعلام‌شده: ','Declared execution broker: ')+text(d.costs.brokerPreference.venue)+(d.costs.brokerPreference.market_type?' · '+text(d.costs.brokerPreference.market_type):'')+' · '+t('ابزار و هزینه‌ها فقط با مشخصات همان حساب تأیید می‌شوند.','Instrument and costs require that account’s actual specifications.'),'evidenceNote');
 add(cost,'p',t('منبع کندل: ','Candle source: ')+d.scope.provider+' · '+(d.costs.quoteVenue?t('مظنهٔ عمومی مشاهده‌شده: ','Observed public quote venue: ')+d.costs.quoteVenue:t('مظنهٔ اجرایی تازه مشاهده نشده است.','No fresh execution quote has been observed.')),'evidenceNote');
 if(d.costs.binding){const b=d.costs.binding;add(cost,'p',[text(b.venue),text(b.instrument),text(b.market_type)].filter(Boolean).join(' · '),'evidenceScope').dir='ltr';}
 const list=doc.createElement('dl');list.className='evidenceCosts';cost.append(list);
 for(const row of d.costs.rows){add(list,'dt',row.name);add(list,'dd',row.status+(row.bps!==null?` · ${fmt(row.bps,4)} bps`:'')+(row.source?' · '+row.source:''));}
 add(cost,'p',t('بودجهٔ محافظه‌کارانهٔ مدل','Conservative model budget')+`: ${fmt(d.costs.budget,4)} bps · `+t('کف پیکربندی','Configured floor')+`: ${fmt(d.costs.fallback,4)} bps`,'evidenceBudget');
 add(cost,'p',t('برآورد هزینه پیش از گردکردن بودجه','Cost estimate before budget rounding')+`: ${fmt(d.costs.effective,4)} bps · `+t('بودجهٔ ثبت‌شدهٔ آخرین تحلیل همین منبع و پروفایل','Last recorded analysis budget for this source and profile')+`: ${fmt(d.costs.lastAnalysisBudget,4)} bps`,'evidenceNote');
 add(cost,'p',d.costs.budgetNote,'evidenceNote');add(cost,'p',d.costs.note,'evidenceNote');
 add(cost,'small',t('زمان بررسی: ','Checked: ')+d.costs.checked);
 const diagnostic=section(d.diagnostics.title);
 add(diagnostic,'p',`${metric(t('ردیف ورودی','Input rows'),d.diagnostics.input)} · ${metric(t('ردیف قابل بررسی','Processed rows'),d.diagnostics.processed)} · ${metric(t('قدیمی‌تر از سقف گزارش','Older rows omitted'),d.diagnostics.omitted)}`);
 if(!d.diagnostics.cohorts.length)add(diagnostic,'p',t('نتیجهٔ نهایی واجد شرایط برای این منبع در گزارش موجود نیست.','No qualified terminal outcomes for this source are present in the report.'));
 const excluded=details(diagnostic,t('موارد خارج از ارزیابی','Evaluation exclusions'));
 for(const [reason,n] of Object.entries(d.diagnostics.invalid).slice(0,20))add(excluded,'p',`${reason}: ${count(n)??'—'}`);
 if(d.diagnostics.cohorts.length>8||d.diagnostics.omittedCohorts>0)add(diagnostic,'p',t('نمایش گروه‌های اخیر از مجموع ','Showing recent cohorts out of ')+(d.diagnostics.totalCohorts??d.diagnostics.cohorts.length)+' · '+t('گروه‌ها با هم ادغام نشده‌اند.','Cohorts are not pooled.'),'evidenceNote');
 for(const c of d.diagnostics.cohorts.slice(-8)){
  const box=details(diagnostic,t('گروه مستقل ','Separate cohort ')+c.id.slice(0,10));
  const m=c.metrics;
  add(box,'p',`${metric(t('نتیجهٔ مستقل نهایی','Independent terminal outcomes'),m.samples)} · ${metric(t('سود','Wins'),m.wins)} · ${metric(t('زیان','Losses'),m.losses)} · ${metric(t('سر‌به‌سر','Breakeven'),m.breakeven)} · Net ${fmt(m.net_r,4)}R`);
  if(Object.keys(c.lifecycle).length){
   const labels={PENDING_ENTRY:t('در انتظار ورود','Pending entry'),OPEN:t('باز','Open'),PARTIAL_OPEN:t('باز با خروج مرحله‌ای','Partially closed'),NO_FILL_INVALIDATED:t('Open بعدی نامناسب؛ ورود انجام نشد','Invalid next Open; no fill'),NO_FILL_EXPIRED:t('مهلت ورود تمام شد؛ بدون معامله','Expired; no fill'),QUALIFIED_CLOSED:t('بسته و قابل ارزیابی','Qualified closed'),EXCLUDED_CLOSED:t('بسته با شاهد ناکافی','Closed but excluded'),UNKNOWN_OR_EXCLUDED:t('نامعلوم یا خارج از ارزیابی','Unknown or excluded')};
   const states=details(box,t('وضعیت ثبت‌ها؛ ورود انجام‌نشده زیان نیست','Observation states; no fill is not a loss'));
   add(states,'p',t('شمارش کل ثبت‌های یکتا / مبدأهای مستقل؛ این اعداد Win Rate نیستند.','All unique observations / independent origins; these counts are not a Win Rate.'),'evidenceNote');
   for(const [key,label] of Object.entries(labels))add(states,'p',`${label}: ${count(c.lifecycle[key])??'—'} / ${count(c.independentLifecycle[key])??'—'}`);
  }else add(box,'p',`${metric(t('باز یا بدون نتیجهٔ نهایی','Open or no terminal result'),count(c.counts.open_or_without_terminal_result))} · ${metric(t('بسته اما خارج از ارزیابی','Closed but excluded'),count(c.counts.excluded_closed))}`);
  const pathNames={SL_BEFORE_TP:'SL '+t('قبل از TP1','before TP1'),SL_AFTER_TP1:'TP1 → SL',SL_AFTER_TP2:'TP2 → SL',TP3_COMPLETE:'TP3',TIME_EXIT_NO_TP:t('خروج زمانی قبل از TP1','Time exit before TP1'),TIME_EXIT_AFTER_TP1:'TP1 → Time Exit',TIME_EXIT_AFTER_TP2:'TP2 → Time Exit',COST_ERASED_GROSS_PROFIT:t('سود ناخالص با هزینه از بین رفت','Costs erased gross profit'),NET_POSITIVE:t('سود خالص فرضی','Modeled net profit'),NET_NEGATIVE:t('زیان خالص فرضی','Modeled net loss'),NET_BREAKEVEN:t('سر‌به‌سر','Breakeven')};
  const paths=details(box,t('مسیر معامله و اثر هزینه','Trade path and cost impact'));
  for(const dimension of ['trade_path','net_outcome'])for(const [key,item] of Object.entries(c.groups[dimension]||{})){
   if(!pathNames[key])continue;const m=item.metrics||{};
   add(paths,'p',`${pathNames[key]}: ${count(item.observations)??'—'} · ${t('نتیجهٔ مستقل نهایی','independent closed outcomes')} ${count(m.samples)??'—'} · Net ${fmt(m.net_r,4)}R`);
  }
  add(paths,'p',t('این مسیر پس از ورود مشاهده می‌شود؛ برخورد به SL به‌تنهایی ثابت نمی‌کند پیش‌بینی جهت اشتباه بوده است.','This is a post-entry path; a Stop hit alone does not establish a wrong direction forecast.'),'evidenceNote');
  for(const [reason,n] of Object.entries(c.exclusions).slice(0,12))add(box,'p',`${reason}: ${count(n)??'—'}`,'evidenceNote');
  const groups=details(box,t('شرایط همراه با نتیجه‌ها؛ غیرعلّی','Conditions associated with outcomes; not causal'));
  for(const [dimension,items] of Object.entries(c.groups).filter(([key])=>!['trade_path','net_outcome'].includes(key)))for(const [name,item] of Object.entries(items||{}).slice(0,8)){
   const unknown=name==='UNKNOWN'?t('نامشخص','Unknown'):name,metrics=item?.metrics||{};
   add(groups,'p',`${dimension} · ${unknown}: ${count(item?.observations)??'—'} · ${t('نمونهٔ مستقل نهایی','independent terminal samples')} ${count(metrics.samples)??'—'} · Net ${fmt(metrics.net_r,4)}R`);
  }
  const calibration=c.calibration;
  add(box,'p',calibration.available===true?`Calibration (terminal net profit): ${count(calibration.samples)??'—'} · Brier ${fmt(calibration.brier,4)} · ${t('حداقل لازم','minimum required')} ${count(calibration.minimum_samples)??100}`:t('Calibration احتمال سود نهایی: شواهد معتبر کافی موجود نیست؛ Confidence جهت یا AI جای آن قرار نمی‌گیرد.','Terminal-profit Calibration: qualified probability evidence is unavailable; directional or AI Confidence cannot substitute for it.'),'evidenceNote');
  if(calibration.available===true&&calibration.sample_sufficient!==true)add(box,'p',t('نمونهٔ Calibration هنوز کافی نیست؛ این عدد تأیید دقت یا احتمال سود قابل اتکا نیست.','The Calibration sample is still insufficient; this value does not establish accuracy or a reliable profit probability.'),'evidenceNote');
 }
 add(diagnostic,'p',d.diagnostics.note,'evidenceNote');
 const forward=section(d.forward.title);
 const runtime=d.forward.runtime;
 add(forward,'p',runtime.enabled?t('جمع‌آوری آینده فعال است','Future collection is enabled')+ (runtime.state?' · '+runtime.state:''):t('جمع‌آوری آینده هنوز فعال گزارش نشده است.','Future collection has not been reported as enabled.'));
 if(runtime.error)add(forward,'p',t('وضعیت فنی: ','Technical status: ')+runtime.error,'evidenceNote');
 if(!d.forward.cohorts.length)add(forward,'p',t('برای این بازار و منبع پروتکل آینده‌ای در گزارش نیست. مطالعهٔ Base فعلاً برای ETH در 30m و 60m تعریف می‌شود.','No future protocol for this market and source appears in the report. The Base study is initially defined for ETH 30m and 60m.'));
 if(d.forward.cohorts.length>4)add(forward,'p',t('نمایش ۴ پروتکل آخر از ','Showing the latest 4 protocols out of ')+d.forward.cohorts.length,'evidenceNote');
 for(const c of d.forward.cohorts.slice(-4)){
  const box=details(forward,(c.active?t('پروتکل جاری ','Current protocol '):t('پروتکل پیشین ','Earlier protocol '))+c.id.slice(0,10));
  if(c.active)box.open=true;
  add(box,'p',t('فعال‌سازی: ','Activated: ')+c.activated+' · '+t('اولین مبدأ آینده: ','First future origin: ')+c.start,'evidenceNote');
  add(box,'p',`${metric(t('کل مبدأهای برنامه‌ریزی‌شده','All scheduled origins'),c.scheduled)} · ${metric(t('افق کامل‌شده','Mature scheduled origins'),c.matureScheduled)} · ${t('جفت مستقل کامل‌شده','Mature independent pairs')}: ${c.pairs??'—'} · ${t('حداقل لازم','Minimum required')}: ${c.minimum}`,'evidenceProgress');
  add(box,'p',`${metric(t('مدل جاری موجود نیست','Missing control forecast'),c.missingControl)} · ${metric(t('Base موجود نیست','Missing Base forecast'),c.missingChallenger)} · ${metric(t('نتیجهٔ قیمت نامعلوم یا نامعتبر','Missing or unqualified price labels'),c.missingLabels)} · ${metric(t('کندل اصلاح‌شده','Revised-candle exclusions'),c.revised)}`);
  add(box,'p',t('پوشش Base نسبت به تمام مبدأهای بالغ: ','Base coverage across all mature origins: ')+(c.coverage===null?'—':fmt(c.coverage*100,1)+'%'));
  for(const [role,label] of [['control',t('مدل جاری','Current model')],['challenger','Base'],['unchanged','Unchanged-price']]){
   const pair=c.paired[role]||{},all=c.all[role]||{};
   add(box,'p',`${label} · ${t('MAE روی جفت‌های یکسان','MAE on identical pairs')}: ${fmt(pair.mae_bps,3)} bps · ${t('MAE همهٔ فرصت‌ها با Unchanged fallback','all-opportunity MAE with Unchanged fallback')}: ${fmt(all.mae_bps,3)} bps`);
  }
  if(!c.completeLabels)add(box,'p',t('قیمت نتیجهٔ همهٔ مبدأها موجود نیست؛ میانگین کامل همهٔ فرصت‌ها هنوز قابل محاسبه نیست.','Not all origins have price outcomes; complete all-opportunity means are not yet measurable.'),'evidenceNote');
  add(box,'p',c.pairs<c.minimum?t('برای نتیجه‌گیری حداقل نمونه هنوز فراهم نشده است.','The minimum sample size for a conclusion has not been reached.'):c.criteriaPassed?t('معیارهای پژوهشی ثبت‌شده برقرار شده‌اند؛ فقط قابل بررسی انسانی است و مجوز ورود نیست.','The predeclared research checks passed; this permits human research review only, not entry.'):t('معیارهای پژوهشی هنوز تأیید نشده‌اند.','The research criteria are not yet met.'),'evidenceNote');
 }
 add(forward,'p',d.forward.note,'evidenceNote');add(forward,'p',d.forward.unknown,'evidenceNote');
 return d;
}

function profilePayload(fields){
 const venue=String(fields.venue||'').trim(),instrument=String(fields.instrument||'').trim(),kind=String(fields.market_type||'');
 if(!/^[A-Za-z0-9_.-]{2,64}$/.test(venue)||!instrument||!['spot','futures','cfd'].includes(kind))throw Error('profile_identity_required');
 const profile={venue,instrument,market_type:kind};
 for(const name of COMPONENTS){
  const raw=fields[name+'_round_trip_bps'],source=String(fields[name+'_source']||'').trim();
  if(raw===null||raw===undefined||String(raw).trim()===''){profile[name+'_round_trip_bps']=null;continue;}
  if(typeof raw==='boolean')throw Error('component_value_or_source_invalid');
  const value=Number(raw);
  if(!Number.isFinite(value)||value<0||value>1000||!source||source.length>200)throw Error('component_value_or_source_invalid');
  profile[name+'_round_trip_bps']=value;profile[name+'_source']=source;
 }
 return {profile};
}
const state={context:null,key:'',token:0,lastStarted:-Infinity,pending:null,controller:null,data:null,adminChecked:false,admin:null,profileSaving:false,profileDraft:null,profileOpen:false,renderedData:null,renderedAdmin:null,renderedLang:null};
const lang=()=>{try{return (root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en'?'en':'fa';}catch(_){return 'fa';}};
function mounted(){
 const doc=root.document;if(!doc)return null;
 let host=doc.querySelector('#evidenceLabEvidence');const target=doc.querySelector('#analysisDetails');
 if(!host&&target){host=doc.createElement('section');host.id='evidenceLabEvidence';host.className='panel detailedAssessment';target.prepend(host);}
 else if(host&&target&&host.parentNode!==target)target.prepend(host);
 return host;
}
function renderCurrent(){const host=mounted(),language=lang();if(state.renderedData===state.data&&state.renderedAdmin===state.admin&&state.renderedLang===language)return;render(host,state.data,language,state.context||{});if(host&&state.admin?.can_edit===true)renderAdmin(host);state.renderedData=state.data;state.renderedAdmin=state.admin;state.renderedLang=language;}
async function adminProfile(){
 if(state.adminChecked||typeof root.fetch!=='function')return;
 state.adminChecked=true;
 try{const response=await root.fetch('/api/admin/execution-profile',{credentials:'same-origin'});if(!response.ok)return;const value=await response.json();if(value.can_edit===true){state.admin=value;renderCurrent();}}catch(_){}
}
function renderAdmin(host){
 const doc=host.ownerDocument||root.document,en=lang()==='en',t=(fa,english)=>en?english:fa;
 const box=doc.createElement('details');box.className='evidenceProfile';box.open=state.profileOpen;box.addEventListener('toggle',()=>{state.profileOpen=box.open;});host.append(box);
 const add=(parent,tag,value)=>{const el=doc.createElement(tag);if(value!==undefined)el.textContent=value;parent.append(el);return el;};
 add(box,'summary',t('تعریف فرض‌های هزینهٔ اجرا — مدیر','Execution-cost assumptions — admin'));
 add(box,'p',t('سکو، ابزار و نوع حساب واقعی اجرای معامله را مشخص کنید. منبع کندل، نوع حساب را تعیین نمی‌کند. مقادیر خالی نامشخص می‌مانند؛ اعداد bps باید رفت‌وبرگشت باشند.','Specify the actual execution venue, instrument and market type. The candle source does not determine the account type. Blank values remain unknown; bps values must cover the round trip.'));
 const form=doc.createElement('form');form.className='evidenceProfileForm';box.append(form);const inputs={};
 const profile=state.profileDraft||state.admin.profile||{venue:state.admin.broker_preference?.venue||'',market_type:state.admin.broker_preference?.market_type||''};
 for(const [name,label] of [['venue',t('سکوی اجرا','Execution venue')],['instrument',t('ابزار اجرا','Execution instrument')]]){
  const item=add(form,'label',label),input=doc.createElement('input');input.name=name;input.type='text';input.maxLength=80;input.required=true;input.value=profile[name]||'';inputs[name]=input;item.append(input);
 }
 const market=add(form,'label',t('نوع بازار حساب اجرا','Execution account market type')),select=doc.createElement('select');select.name='market_type';select.required=true;
 for(const [value,label] of [['',t('انتخاب کنید؛ هنوز مشخص نیست','Select; not yet specified')],['spot','Spot'],['futures','Futures'],['cfd','CFD']]){const option=doc.createElement('option');option.value=value;option.textContent=label;select.append(option);}
 select.value=profile.market_type||'';inputs.market_type=select;market.append(select);
 for(const name of COMPONENTS){
  const item=add(form,'label',LABELS[name]+' · round-trip bps'),input=doc.createElement('input');input.type='number';input.name=name+'_round_trip_bps';input.min='0';input.max='1000';input.step='any';input.placeholder=t('نامشخص','Unknown');input.value=state.profileDraft?String(profile[input.name]??''):finite(profile[input.name])===null?'':String(profile[input.name]);inputs[input.name]=input;item.append(input);
  const src=add(form,'label',LABELS[name]+' · '+t('منبع اعلام','Declaration source')),source=doc.createElement('input');source.type='text';source.name=name+'_source';source.maxLength=200;source.value=profile[source.name]||'';inputs[source.name]=source;src.append(source);
 }
 const submit=add(form,'button',t('ذخیرهٔ فرض‌های اعلام‌شده','Save declared assumptions'));submit.type='submit';
 const clear=add(form,'button',t('حذف پروفایل و بازگشت به نامشخص','Clear profile and return to unknown'));clear.type='button';
 const message=add(box,'p','');message.setAttribute('role','status');
 for(const input of Object.values(inputs)){const remember=()=>{state.profileDraft={};for(const [key,node] of Object.entries(inputs))state.profileDraft[key]=node.value;};input.addEventListener('input',remember);input.addEventListener('change',remember);}
 async function save(body){
  if(state.profileSaving)return;state.profileSaving=true;submit.disabled=true;clear.disabled=true;
  try{const response=await root.fetch('/api/admin/execution-profile',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!response.ok)throw Error('save_failed');const returned=await response.json();state.admin={can_edit:true,profile:returned.profile??body.profile};state.profileDraft=null;state.lastStarted=-Infinity;await refresh(state.context,{force:true});}
  catch(_){message.textContent=t('ذخیره انجام نشد؛ تنظیم قبلی معتبر است.','Saving failed; the previous setting remains in effect.');}
  finally{state.profileSaving=false;submit.disabled=false;clear.disabled=false;}
 }
 form.addEventListener('submit',event=>{event.preventDefault();try{const fields={};for(const [key,input] of Object.entries(inputs))fields[key]=input.value;save(profilePayload(fields));}catch(_){message.textContent=t('هویت اجرا، نوع بازار و منبع هر عدد را کامل کنید؛ خالی یعنی نامشخص.','Complete the execution identity, market type and source for each number; blank means unknown.');}});
 clear.addEventListener('click',()=>save({profile:null}));
}
function refresh(expected={},options={}){
 const desired=context(expected),key=JSON.stringify(desired),changed=key!==state.key;
 if(changed){state.controller?.abort();state.token++;state.key=key;state.context=desired;state.lastStarted=-Infinity;state.pending=null;state.data={ui_state:'loading'};renderCurrent();}
 const now=Date.now();
 if(!options.force&&!changed&&now-state.lastStarted<15000){renderCurrent();return state.pending||Promise.resolve(state.data);}
 if(!desired.symbol||!desired.timeframe||typeof root.fetch!=='function'){state.data={ui_state:'unavailable'};renderCurrent();return Promise.resolve(state.data);}
 state.controller?.abort();const controller=new root.AbortController(),token=++state.token;state.controller=controller;state.lastStarted=now;
 state.data={ui_state:'loading'};renderCurrent();
 const timer=root.setTimeout(()=>controller.abort(),8000);
 const work=(async()=>{
  try{
   const response=await root.fetch('/api/evidence?symbol='+encodeURIComponent(desired.symbol)+'&timeframe='+encodeURIComponent(desired.timeframe),{credentials:'same-origin',signal:controller.signal});
   if(!response.ok)throw Error('evidence_failed');const value=await response.json();
   if(token!==state.token)return null;
   state.data=describe(value,lang(),desired).state==='complete'?value:{ui_state:'expired'};renderCurrent();adminProfile();return state.data;
  }catch(_){if(token===state.token){state.data={ui_state:'failed'};renderCurrent();}return null;}
  finally{root.clearTimeout(timer);if(token===state.token)state.pending=null;}
 })();state.pending=work;return work;
}
const api={describe,render,refresh,profilePayload};root.ArashEvidenceLab=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window!=='undefined'?window:globalThis);

;

/* Source: /static/platform-lab.js */
/* Personal declarations and conditional scenarios have no entry authority. */
(function(root){
'use strict';
const finite=v=>typeof v==='number'&&Number.isFinite(v)?v:null;
const fmt=v=>finite(v)===null?'—':v.toLocaleString('en-US',{maximumFractionDigits:3});
const language=()=>{try{return (root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en'?'en':'fa';}catch(_){return 'fa';}};
const t=(fa,en)=>language()==='en'?en:fa;
function numeric(value,required=false){
 if(String(value??'').trim()===''){if(required)throw Error('required');return null;}
 const n=Number(value);if(!Number.isFinite(n)||typeof value==='boolean')throw Error('invalid_number');return n;
}
function policyPayload(fields,revision,previous={}){
 const policy={...previous,account_currency:String(fields.account_currency||'').trim().toUpperCase(),
  account_equity:numeric(fields.account_equity,true),declaration_source:'user_declared_account_settings',declared_at:Date.now()/1000};
 if(!/^[A-Z][A-Z0-9]{1,11}$/.test(policy.account_currency)||policy.account_equity<=0)throw Error('invalid_account');
 for(const k of ['max_trade_risk_percent','max_portfolio_risk_percent','daily_loss_limit_percent'])policy[k]=numeric(fields[k]);
 return {policy,expected_revision:revision};
}
function scenarioView(job,expected){
 if(!job||job.context_id!==expected||job.context_matches!==true)return {state:'stale',rows:[]};
 if(job.state!=='complete')return {state:job.state,rows:[]};
 const r=job.result;if(!r||r.context_id!==expected||r.calibrated_probability!==false||r.entry_authority!==false)return {state:'invalid',rows:[]};
 const c=r.metrics?.counts||{},n=r.configuration?.paths;
 if(!Number.isSafeInteger(n)||n<1)return {state:'invalid',rows:[]};
 return {state:'complete',result:r,rows:[['TP1',c.tp1],['TP2',c.tp2],['TP3',c.tp3],
  [t('مسیر باز در پایان بررسی','Unresolved at research horizon'),c.unresolved],
  [t('توقف با SL','Stopped'),c.stopped]].map(([label,value])=>({label,value:Number.isSafeInteger(value)&&value>=0&&value<=n?`${value} / ${n}`:'—'}))};
}
const state={key:'',context:null,token:0,job:null,busy:false,policy:null,host:null,scenario:null,risk:null,available:null};
function add(parent,tag,value,cls){const el=parent.ownerDocument.createElement(tag);if(value!==undefined)el.textContent=value;if(cls||tag==='button')el.className=cls||'secondary';parent.append(el);return el;}
function field(form,name,label,options={}){
 const wrap=add(form,'label',label),input=form.ownerDocument.createElement(options.select?'select':'input');input.name=name;
 if(options.select){for(const [value,title] of options.select){const o=add(input,'option',title);o.value=value;}}
 else{input.type=options.type||'number';if(input.type==='number'){input.step='any';input.min=options.min??'0';}input.maxLength=120;}
 if(options.value!==undefined)input.value=String(options.value);if(options.required)input.required=true;
 if(options.placeholder)input.placeholder=options.placeholder;
 wrap.append(input);return input;
}
async function request(url,body){const response=await root.fetch(url,{credentials:'same-origin',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});const value=await response.json();if(!response.ok)throw Error(value.error||'request_failed');return value;}
function mount(){
 const doc=root.document,target=doc?.querySelector('#analysisDetails');if(!target)return;
 if(state.host&&doc.contains(state.host))return;
 const host=add(target,'section',undefined,'panel platformLab');host.id='personalResearch';state.host=host;
 add(host,'h2',t('سناریو و ریسک شخصی','Scenarios and personal risk'));
 add(host,'p',t('این بررسی برای تحلیل تازهٔ بازار است؛ Entry و TPهای طرح ثبت‌شده روی چارت ثابت می‌مانند.','This examines the fresh market analysis; the recorded chart plan keeps its frozen Entry and TPs.'));
 const scenario=add(host,'div',undefined,'platformScenario');state.scenario=scenario;
 const details=add(host,'details');add(details,'summary',t('تنظیم ریسک حساب من','My account risk settings'));
 add(details,'p',t('اطلاعات این بخش فقط برای حساب شما ذخیره می‌شود. موجودی، قرارداد و معاملات بروکر از طریق سایت دریافت نمی‌شود.','These settings belong only to your account. Broker equity, contracts and positions are not connected.'));
 const policyForm=add(details,'form',undefined,'platformForm'),pfields={};
 for(const [key,label,type] of [
  ['account_currency',t('ارز حساب، مانند USD','Account currency, e.g. USD'),'text'],
  ['account_equity',t('Equity واقعی حساب','Actual account equity')],
  ['max_trade_risk_percent',t('حداکثر ریسک هر معامله ٪','Maximum trade risk %')],
  ['max_portfolio_risk_percent',t('حداکثر ریسک معاملات باز ٪','Maximum open-portfolio risk %')],
  ['daily_loss_limit_percent',t('حد ضرر روزانه ٪؛ صفر یعنی غیرفعال','Daily loss limit %; zero disables')]]){
  pfields[key]=field(policyForm,key,label,{type,required:['account_currency','account_equity'].includes(key),placeholder:t('نامشخص','Unknown')});
 }
 const save=add(policyForm,'button',t('ذخیرهٔ تنظیمات من','Save my settings'));save.type='submit';
 const message=add(details,'p');message.setAttribute('role','status');
 request('/api/account/risk-policy').then(value=>{state.policy=value;for(const [key,input] of Object.entries(pfields))input.value=value.policy?.[key]??'';}).catch(()=>{message.textContent=t('تنظیمات دریافت نشد؛ صفحه را تازه کنید.','Settings could not be loaded; refresh the page.');});
 policyForm.addEventListener('submit',async event=>{event.preventDefault();save.disabled=true;try{
  if(!state.policy)throw Error('policy_not_loaded');const values=Object.fromEntries(Object.entries(pfields).map(([key,input])=>[key,input.value]));
  state.policy=await request('/api/account/risk-policy',policyPayload(values,state.policy.revision,state.policy.policy||{}));message.textContent=t('تنظیمات شخصی ذخیره شد.','Personal settings saved.');
 }catch(error){message.textContent=error.message==='risk_policy_revision_conflict'?t('تنظیمات در تب دیگری تغییر کرده؛ صفحه را تازه کنید.','Settings changed in another tab; refresh the page.'):t('ذخیره نشد؛ ارز حساب و اعداد را بررسی کنید.','Saving failed; check the account currency and values.');}finally{save.disabled=false;}});
 const calculator=add(host,'details');add(calculator,'summary',t('محاسبهٔ ریسک با مشخصات قرارداد واقعی','Calculate risk using actual contract specifications'));
 add(calculator,'p',t('قیمت و مشخصات را از حساب اجرای خود وارد کنید. این محاسبه بر مبنای اعلام شماست؛ قیمت چارت، قیمت اجرای اوپو فایننس فرض نمی‌شود. هزینهٔ خالی نامشخص است.','Enter the execution-account price and contract details. This uses your declarations; chart prices are not assumed to be Opofinance execution prices. Blank costs remain unknown.'));
 const form=add(calculator,'form',undefined,'platformForm'),fields={};
 fields.side=field(form,'side',t('جهت','Side'),{select:[['LONG','Long / Buy'],['SHORT','Short / Sell']]});
 fields.market_type=field(form,'market_type',t('نوع بازار اجرا','Execution market'),{select:[['cfd','CFD'],['spot','Spot'],['futures','Futures']]});
 for(const [key,label,type] of [
  ['venue',t('بروکر یا صرافی اجرا','Execution venue'),'text'],['instrument',t('نماد دقیق قرارداد اجرا','Exact execution instrument'),'text'],
  ['entry','Entry'],['stop','Stop Loss'],['price',t('قیمت فعلی اعلام‌شده از بروکر','Current declared broker price')],
  ['quantity',t('حجم به لات یا قرارداد','Quantity in lots or contracts')],['contract_size',t('اندازهٔ هر لات یا قرارداد به واحد دارایی','Base units per lot or contract')],
  ['quote_currency',t('ارز قیمت قرارداد','Contract quote currency'),'text'],['quote_to_account_rate',t('ضریب تبدیل ارز قیمت به ارز حساب','Quote-to-account conversion rate')],
  ['round_trip_account',t('کل هزینهٔ رفت‌وبرگشت به ارز حساب','Total round-trip cost in account currency')],['source',t('منبع مشخصات، قیمت و هزینه','Source of contract, price and costs'),'text']]){
  fields[key]=field(form,key,label,{type,required:key!=='round_trip_account',placeholder:t('از حساب بروکر وارد کنید','Enter from your broker account')});
 }
 const calculate=add(form,'button',t('بررسی ریسک اعلام‌شده','Check declared risk'));calculate.type='submit';
 const result=add(calculator,'div');result.setAttribute('role','status');state.risk=result;
 form.addEventListener('submit',async event=>{event.preventDefault();calculate.disabled=true;try{
  const p=state.policy?.policy;if(!p?.account_currency)throw Error('policy_required');
  const v=Object.fromEntries(Object.entries(fields).map(([key,input])=>[key,input.value]));
  const now=Date.now()/1000,identity={instrument:v.instrument.trim().toUpperCase(),venue:v.venue.trim().toUpperCase(),market_type:v.market_type};
  const source_id='user-declared:'+identity.venue+':'+identity.instrument+':'+identity.market_type;
  const proposal={...identity,source_id,side:v.side,entry:numeric(v.entry,true),stop:numeric(v.stop,true),quantity:numeric(v.quantity,true),
   contract_size:numeric(v.contract_size,true),quote_currency:v.quote_currency.toUpperCase(),account_currency:p.account_currency,
   quote_to_account_rate:numeric(v.quote_to_account_rate,true),declaration_source:v.source,declared_at:now,
   quote:{...identity,source_id,price:numeric(v.price,true),received_at:now,source:v.source}};
  const cost=numeric(v.round_trip_account);if(cost!==null)proposal.costs={...identity,round_trip_account:cost,currency:p.account_currency,source:v.source,declared_at:now};
  const report=await request('/api/account/risk-check',{proposal});renderRisk(result,report);
 }catch(_){result.textContent=t('ابتدا تنظیمات حساب را ذخیره و مشخصات قرارداد را کامل کنید.','Save account settings first and complete the contract details.');}finally{calculate.disabled=false;}});
 renderScenario();
}
function renderRisk(host,r){
 host.replaceChildren();add(host,'p',t('ریسک تا Stop با هزینهٔ اعلام‌شده: ','Risk to Stop including declared cost: ')+fmt(r.proposal?.risk_at_stop_account)+' '+(r.account_currency||''));
 const blockers={stop_already_reached_at_quote:t('قیمت اعلام‌شده از Stop عبور کرده است.','The declared quote has already crossed the Stop.'),invalid_stop_geometry:t('جای Stop با جهت ورود سازگار نیست.','Stop placement does not match the entry direction.'),trade_risk_limit_exceeded:t('ریسک این حجم از حد معامله بیشتر است.','This quantity exceeds the trade risk limit.'),daily_loss_lock:t('حد ضرر روزانه فعال شده است.','The daily loss limit has been reached.')};
 for(const reason of r.reasons||[]){if(reason.severity==='blocked')add(host,'p',blockers[reason.code]||t('یکی از حدود اعلام‌شده نقض شده است.','A declared limit has been exceeded.'));}
 const labels={max_trade_risk_percent:t('ریسک هر معامله','Trade risk'),max_portfolio_risk_percent:t('ریسک همهٔ معاملات','Portfolio risk'),daily_loss_limit_percent:t('ضرر روزانه','Daily loss')};
 for(const check of r.checks||[]){if(!labels[check.control])continue;add(host,'p',labels[check.control]+': '+(check.status==='blocked'?t('از حد تعیین‌شده عبور کرده','Limit reached or exceeded'):check.status==='passed'?t('در حد اعلام‌شده','Within declared limit'):check.status==='disabled'?t('غیرفعال','Disabled'):t('اطلاعات کافی نیست','Insufficient information')));}
 add(host,'p',t('وضعیت کامل حساب نامشخص است: فهرست کامل معاملات باز و نتایج روزانهٔ بروکر تأیید نشده. این محاسبه مجوز ورود یا تضمین حداکثر زیان نیست.','Full-account status remains unknown: complete broker positions and daily results are not verified. This calculation is not entry approval or a guaranteed maximum loss.'));
}
function renderScenario(){
 const host=state.scenario;if(!host)return;host.replaceChildren();
 const descriptor=state.context?.engine?.scenario_research;
 const available=descriptor?.available===true&&finite(descriptor.expires_at)!==null&&Date.now()/1000<descriptor.expires_at,id=descriptor?.context_id;
 state.available=available;
 add(host,'h3',t('تست سناریوی تحلیل تازه','Fresh-analysis scenario test'));
 add(host,'small',(state.context?.symbol||'')+' · '+(state.context?.timeframe||'')+'m');
 const button=add(host,'button',t('بررسی سناریوهای قیمت و هزینه','Test price and cost scenarios'));button.type='button';button.disabled=!available||state.busy;
 add(host,'p',t('۱۲۸ مسیر شرطی از کندل‌های بسته‌شده، با حفظ ترتیب بلوک‌ها و خروج‌های ۴۰٪ / ۳۵٪ / ۲۵٪. این تعداد، نمونهٔ واقعی یا درصد احتمال برد نیست.','128 conditional paths sampled from closed-candle blocks, using 40% / 35% / 25% exits. These are not real observations or calibrated winning probabilities.'));
 const view=scenarioView(state.job,id);
 if(state.busy)add(host,'p',t('در حال بررسی محدود روی همین تحلیل…','Running the bounded test for this analysis…'));
 else if(!available)add(host,'p',t('برای این تحلیل، ورودی تازه و هم‌منبع کافی در دسترس نیست. پس از تحلیل تازه دوباره بررسی کنید.','A fresh, exact-source input is unavailable for this analysis. Check again after fresh analysis.'));
 else if(state.job?.state==='failed')add(host,'p',t('بررسی کامل نشد؛ نتیجهٔ معتبر وجود ندارد.','The test did not complete; no valid result is available.'));
 else if(view.state==='complete'){
  const r=view.result;add(host,'p',t('سطوح همین تست: ','Test levels: ')+r.plan.side+' · Entry '+fmt(r.plan.entry)+' · SL '+fmt(r.plan.stop));
  add(host,'p',t('افق بررسی: ','Research horizon: ')+r.configuration.horizon_bars+t(' کندل؛ هزینهٔ فرضی رفت‌وبرگشت: ',' bars; assumed round-trip cost: ')+fmt(r.cost_assumption?.round_trip_bps)+' bps'+(r.cost_assumption?.basis==='configured_fallback'?t(' (بودجهٔ پیش‌فرض؛ هزینهٔ واقعی بروکر مشخص نیست)',' (configured budget; actual broker cost is unknown)'):t(' (فرض هزینهٔ این تست)',' (test cost assumption)')));
  const list=add(host,'dl',undefined,'platformMetrics');for(const row of view.rows){add(list,'dt',row.label);add(list,'dd',row.value);}
  add(host,'p',t('میانگین Net R فقط در مسیرهای بسته: ','Mean Net R for terminal paths only: ')+fmt(r.metrics.terminal_mean_net_r));
  add(host,'p',t('با دو برابر هزینه: ','With double costs: ')+fmt(r.metrics.terminal_mean_double_cost_net_r));
  add(host,'p',t('ورود بعد از کندل تحلیل و در Open بعدی بررسی می‌شود. مسیرهای باز یا باطل‌شده برد شمرده نمی‌شوند؛ این تست نتیجهٔ سیگنال قبلی روی چارت را تغییر نمی‌دهد.','Entry is evaluated at the next Open after the analysis candle. Unresolved and invalidated paths are not counted as wins; this test does not change the previous chart signal.'));
 }
 button.addEventListener('click',()=>runScenario(id));
}
async function runScenario(id){
 const descriptor=state.context?.engine?.scenario_research;
 if(state.busy||!id||descriptor?.context_id!==id||finite(descriptor?.expires_at)===null||Date.now()/1000>=descriptor.expires_at){renderScenario();return;}
 const token=state.token,ctx={symbol:state.context.symbol,timeframe:state.context.timeframe};state.busy=true;state.job=null;renderScenario();
 try{let job=await request('/api/scenario-research',{...ctx,context_id:id});
  for(let i=0;i<60&&['queued','running'].includes(job.state);i++){
   await new Promise(resolve=>root.setTimeout(resolve,1000));if(token!==state.token)return;
   job=await request('/api/scenario-research?'+new URLSearchParams({...ctx,job_id:job.job_id}));
  }
  if(token===state.token)state.job=job;
 }catch(_){if(token===state.token)state.job={state:'failed'};}
 finally{if(token===state.token){state.busy=false;renderScenario();}}
}
function refresh(context){
 const key=JSON.stringify([context?.symbol,context?.timeframe,context?.engine?.scenario_research?.context_id,language()]);
 const changed=state.key!==key;state.context=context;if(changed){state.key=key;state.token++;state.job=null;state.busy=false;}
 mount();const d=context?.engine?.scenario_research,available=d?.available===true&&finite(d.expires_at)!==null&&Date.now()/1000<d.expires_at;
 if(changed||state.available!==available)renderScenario();
}
const api={refresh,policyPayload,scenarioView,renderRisk};root.ArashPlatformLab=api;if(typeof module!=='undefined'&&module.exports)module.exports=api;
})(typeof window!=='undefined'?window:globalThis);

;

/* Source: /static/exit-amounts.js */
/* Current-capital exit estimates; no account records, approvals or orders. */
(function(root){
'use strict';
const WEIGHTS=Object.freeze([.40,.35,.25]);
const number=value=>value!==null&&value!==undefined&&!(typeof value==='string'&&value.trim()==='')&&typeof value!=='boolean'&&Number.isFinite(Number(value))?Number(value):null;
function format(value,places=8){
 if(typeof value!=='number'||!Number.isFinite(value))return '—';
 const absolute=Math.abs(value);
 if(absolute>0&&absolute<1e-12)return value.toExponential(6);
 const precision=absolute>0&&absolute<10**-places?Math.min(12,Math.max(places,Math.ceil(-Math.log10(absolute))+2)):places;
 return value.toLocaleString('en-US',{maximumFractionDigits:precision});
}
const usd=value=>typeof value==='number'&&Number.isFinite(value)?`${value<0?'−':''}$${Math.abs(value)>0&&Math.abs(value)<1e-6?format(Math.abs(value)):Math.abs(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:Math.abs(value)>0&&Math.abs(value)<.01?6:2})}`:'—';
function allocate(lots,step,minLot){
 const total=Math.round(lots/step),minimum=Math.max(1,Math.ceil(minLot/step-1e-9));
 if(!Number.isSafeInteger(total)||!Number.isSafeInteger(minimum)||total<3*minimum||Math.abs(total*step-lots)>Math.max(step*1e-6,Math.abs(lots)*1e-12))return null;
 const ideals=WEIGHTS.map(weight=>weight*total),fixed=new Set();let projected=[];
 for(let pass=0;pass<4;pass++){
  const free=[0,1,2].filter(i=>!fixed.has(i));
  if(!free.length){projected=[minimum,minimum,minimum];break;}
  const shift=(total-fixed.size*minimum-free.reduce((sum,i)=>sum+ideals[i],0))/free.length;
  projected=ideals.map((v,i)=>fixed.has(i)?minimum:v+shift);
  const tooSmall=free.filter(i=>projected[i]<minimum);
  if(!tooSmall.length)break;
  for(const i of tooSmall)fixed.add(i);
 }
 const units=projected.map(v=>Math.max(minimum,Math.floor(v)));
 let left=total-units.reduce((sum,v)=>sum+v,0);
 if(!Number.isSafeInteger(left)||left<0||left>3)return null;
 const order=[0,1,2].sort((a,b)=>(projected[b]-units[b])-(projected[a]-units[a])||a-b);
 for(let i=0;i<left;i++)units[order[i]]++;
 if(units.reduce((a,b)=>a+b,0)!==total||units.some(v=>v<minimum))return null;
 return {total,minimum,units,adjusted:units.some((v,i)=>Math.abs(v/total-WEIGHTS[i])>1e-10)};
}
function describe(input={},lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa;
 const base={state:'unavailable',entryAuthority:false,recordedBrokerProfit:false,currency:'USD',rows:[],
  title:t('مبلغ و روش خروج با سرمایهٔ انتخابی شما','Exit amounts using your selected capital'),
  reason:'sizing_unavailable',notes:[t('برآورد فرضی با سرمایه و تنظیمات فعلی، بر مبنای Entry ثابت طرح؛ حجم واقعی حساب و Fill بروکر از این جدول مشخص نمی‌شود.','Hypothetical estimates from current capital and settings using the frozen plan Entry; this table does not establish actual account size or broker Fill.')]};
 const sizing=input&&typeof input.sizing==='object'&&input.sizing!==null?input.sizing:null,signal=input?.signal;
 if(!sizing||!signal||!root.ArashRisk?.calculatePosition)return base;
 const required=['account','marginPercent','maxLossPercent','leverage'];
 if(required.some(key=>number(sizing[key])===null)||number(sizing.account)<=0||number(sizing.marginPercent)<=0||number(sizing.marginPercent)>100||number(sizing.maxLossPercent)<=0||number(sizing.maxLossPercent)>10||number(sizing.leverage)<1)return {...base,reason:'invalid_capital_or_limits'};
 const spec=sizing.specification;
 if(!spec||['contractSize','minLot','step','maxLot'].some(key=>!(number(spec[key])>0)))return {...base,reason:'invalid_contract_specification'};
 for(const field of ['spread','slippagePerSide','commissionPerLot','commissionPercent','quoteToUsdRate','manualLots']){
  if(sizing[field]!==undefined&&sizing[field]!==null&&!(typeof sizing[field]==='string'&&sizing[field].trim()==='')){
   if(number(sizing[field])===null||number(sizing[field])<0)return {...base,reason:'invalid_cost_or_quantity'};
  }
 }
 let result;
 try{result=root.ArashRisk.calculatePosition({...sizing,signal,symbol:input.symbol||signal.source_symbol||signal.symbol,targetWeights:[...WEIGHTS]});}
 catch(_){return base;}
 if(!result?.ok)return {...base,reason:result?.error||'sizing_unavailable'};
 if(!result.tradable)return {...base,reason:'below_minimum_position',minimumLot:spec.minLot};
 if(['lots','quantity','marginUsed','stopLoss','exposureUsd'].some(key=>!(number(result[key])>=0))||!Array.isArray(result.targetProfits)||result.targetProfits.length!==3||result.targetProfits.some(v=>number(v)===null))return {...base,reason:'numeric_overflow'};
 const allocation=allocate(result.lots,result.specification.step,result.specification.minLot);
 const costFields=['spread','slippagePerSide','commissionPerLot','commissionPercent'];
 const costsKnown=input.costsDeclared===true&&costFields.every(key=>number(sizing[key])!==null&&number(sizing[key])>=0);
 const common={...base,account:number(sizing.account),marginUsed:result.marginUsed,initialLots:result.lots,baseQuantity:result.quantity,
  entry:number(signal.entry),stop:number(signal.stop),side:String(signal.side).toUpperCase(),symbol:input.symbol||signal.source_symbol||signal.symbol||'',
  targetWeights:[...WEIGHTS],contractConfirmed:input.contractConfirmed===true,costsDeclared:costsKnown,manualWasCapped:result.manualWasCapped===true,
  leverage:number(sizing.leverage),baseUnit:result.specification.unit||t('واحد','units'),allocationAdjusted:allocation?.adjusted===true,contextState:input.contextState||'hypothetical'};
 if(!allocation)return {...common,state:'unsplittable',reason:'three_minimum_tranches_unavailable',notes:[...base.notes,t('حجم فعلی برای سه خروج قانونی با حداقل و گام حجم بروکر کافی نیست. حجم معامله برای ساخت سه TP افزایش داده نشده است؛ تا مشخص‌شدن روش مجاز بروکر، دستور خروج عددی سه‌مرحله‌ای وجود ندارد.','The current position cannot support three legal exits under the broker minimum and step. Its size has not been increased to force three TPs; executable three-stage instructions are unavailable until the broker-supported method is known.')]};
 const rows=[];let used=0,cumulativeGross=0,cumulativeNet=0,cumulativeCost=0;
 for(let i=0;i<3;i++){
  const units=allocation.units[i],fraction=units/allocation.total,remainingBeforeUnits=allocation.total-used;
  used+=units;const remainingUnits=allocation.total-used;
  const price=number(signal[`tp${i+1}`]),exitLots=units*result.specification.step,baseQuantity=exitLots*result.specification.contractSize;
  const conversion=root.ArashRisk.quoteToUsdRate(common.symbol,price,sizing.quoteToUsdRate);
  const grossProfit=(common.side==='LONG'?price-common.entry:common.entry-price)*baseQuantity*conversion;
  const fullTargetNet=(result.targetProfits[i]-(i?result.targetProfits[i-1]:0))/WEIGHTS[i];
  const netProfit=costsKnown?fullTargetNet*fraction:null,cost=costsKnown?grossProfit-netProfit:null;
  const marginReleased=result.marginUsed*fraction,remainingMargin=result.marginUsed*(remainingUnits/allocation.total);
  if([price,exitLots,baseQuantity,conversion,grossProfit,fullTargetNet,marginReleased,remainingMargin].some(v=>!Number.isFinite(v))||conversion<=0)return {...base,reason:'numeric_overflow'};
  cumulativeGross+=grossProfit;if(costsKnown){cumulativeNet+=netProfit;cumulativeCost+=cost;}
  const row={index:i+1,label:`TP${i+1}`,price,exitLots,baseQuantity,initialFraction:fraction,weightPercent:fraction*100,
   remainingBeforeLots:remainingBeforeUnits*result.specification.step,percentOfRemainingToClose:units/remainingBeforeUnits*100,
   remainingLots:remainingUnits*result.specification.step,remainingBaseQuantity:remainingUnits*result.specification.step*result.specification.contractSize,
   marginReleased,remainingMargin,grossProfit,netProfit,cost,cumulativeGrossProfit:cumulativeGross,
   cumulativeNetProfit:costsKnown?cumulativeNet:null,cumulativeCost:costsKnown?cumulativeCost:null,
   allocationCashEstimate:costsKnown?marginReleased+netProfit:null};
  if(Object.values(row).some(v=>typeof v==='number'&&!Number.isFinite(v)))return {...base,reason:'numeric_overflow'};
  rows.push(row);
 }
 const notes=[...base.notes];
 notes.push(t('برای خروج، همان پوزیشن باز را در بروکر انتخاب و با Partial Close / Close Position، مقدار Volume نوشته‌شده را ببندید. این راهنما دستور بازکردن معاملهٔ مخالف نیست.','To exit, select the existing open broker position and use Partial Close / Close Position with the stated Volume. These instructions do not open a separate opposite trade.'));
 if(input.contractConfirmed!==true)notes.push(t('مشخصات قرارداد هنوز توسط شما با بروکر تأیید نشده؛ اعداد فقط برآورد تنظیمات فعلی‌اند.','You have not confirmed these contract specifications against your broker; the figures only estimate current settings.'));
 if(allocation.adjusted)notes.push(t('حجم خروج‌ها برای رعایت حداقل و گام بروکر گرد شده است؛ درصدهای شخصی این جدول ممکن است با ۴۰/۳۵/۲۵ نظری فرق داشته باشند. پروتکل پیگیری سیگنال تغییر نکرده است.','Exit sizes have been rounded to broker minimum/step rules; this personal allocation may differ from theoretical 40/35/25. The signal tracking protocol is unchanged.'));
 if(!costsKnown)notes.push(t('هزینه‌ها کامل اعلام نشده‌اند؛ سود خالص و مجموع Margin و سود نامشخص است. سود ناخالص هزینه، Funding یا Swap را کم نمی‌کند.','Costs are incompletely declared; net profit and margin-plus-profit remain unknown. Gross profit does not subtract costs, Funding or Swap.'));
 else notes.push(t('سود خالص فقط با فرض Spread، Slippage و کمیسیون‌های واردشده است؛ Funding، Swap، تفاوت Fill و کارمزد حداقل هر سفارش در این برآورد لحاظ نشده‌اند.','Net estimates use only the entered Spread, Slippage and commission assumptions; Funding, Swap, Fill differences and per-order minimum fees are excluded.'));
 if(common.manualWasCapped)notes.push(t('حجم دستی طبق سقف ریسک یا Margin کاهش یافته؛ خروج‌ها بر اساس همین حجم نهایی محاسبه شده‌اند.','The manual size was capped by risk or margin limits; exits use that final position size.'));
 if(['ended','closed'].includes(input.contextState))notes.push(t('طرح پایان یافته است؛ این اعداد فقط محاسبهٔ فرضی همان سطوح با سرمایهٔ فعلی‌اند و دستور ورود دوباره نیستند.','The plan has ended; these figures only estimate its levels with current capital and do not instruct re-entry.'));
 else if(input.contextState==='unapproved')notes.push(t('این جدول فقط برآورد خروج از همان معامله است؛ تأیید ورود تازه محسوب نمی‌شود و خروج‌ها فقط برای پوزیشن واقعاً بازشده معنا دارند.','This table only estimates exits from that same trade; it does not approve a fresh entry and applies only to an actually open position.'));
 notes.push(t('Margin آزادشده سود نیست. جمع Margin و سود، وجه قابل‌برداشت حساب را تعیین نمی‌کند؛ وضعیت واقعی بروکر ملاک است.','Released margin is not profit. Margin plus profit does not determine withdrawable account funds; actual broker account conditions apply.'));
 return {...common,state:'ready',reason:'hypothetical_personal_exit_amounts',rows,notes};
}
function render(host,input,lang='fa'){
 if(!host)return null;const view=describe(input,lang),doc=host.ownerDocument,t=(fa,en)=>lang==='en'?en:fa;
 host.classList.add('exitAmounts');host.replaceChildren();host.dataset&&(host.dataset.state=view.state);
 const add=(parent,tag,text,cls)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;parent.append(node);return node;};
 add(host,'h3',view.title);
 if(view.state==='unavailable'){
  add(host,'p',view.reason==='below_minimum_position'?t('حجم قابل‌محاسبه از حداقل بروکر کمتر است؛ مبلغ خروج نمایش داده نمی‌شود.','The calculated position is below the broker minimum; exit amounts are unavailable.'):t('برای محاسبهٔ خروج، سرمایه، سطوح معتبر و مشخصات قرارداد را کامل کنید.','Complete the capital, valid plan levels and contract specifications to calculate exits.'));
  return view;
 }
 add(host,'p',t(`سرمایهٔ انتخابی: ${usd(view.account)} · حجم اولیه: ${format(view.initialLots)} لات / قرارداد · Margin مصرفی تخمینی: ${usd(view.marginUsed)} · مبنای Entry: ${format(view.entry)}`,`Selected capital: ${usd(view.account)} · Initial size: ${format(view.initialLots)} lots/contracts · Estimated used margin: ${usd(view.marginUsed)} · Entry basis: ${format(view.entry)}`),'exitAmountsBasis');
 const ended=['ended','closed'].includes(view.contextState);
 if(ended)add(host,'p',t('این طرح پایان یافته است؛ جدول فقط مقایسهٔ فرضی با سرمایهٔ فعلی است و ورود یا خروج تازه‌ای پیشنهاد نمی‌کند.','This plan has ended; the table is only a hypothetical comparison using current capital and does not propose a fresh entry or exit.'),'exitAmountsContext');
 else if(view.contextState==='unapproved')add(host,'p',t('این جدول صرفاً برآورد خروج از پوزیشن واقعاً بازشده است؛ تأیید ورود تازه نیست و شروط ورود را تغییر نمی‌دهد.','This table only estimates exits from an actually open position; it does not approve a fresh entry or change entry requirements.'),'exitAmountsContext');
 if(view.state==='ready'){
  const cards=add(host,'div',undefined,'exitAmountsCards');
  for(const row of view.rows){
   const card=add(cards,'article',undefined,'exitAmountsCard');
   add(card,'h4',`${row.label} · ${format(row.price)}`);
   add(card,'p',ended?t(`حجم خروج فرضی این مرحله: ${format(row.exitLots)} لات / قرارداد؛ ${format(row.percentOfRemainingToClose,4)}٪ از حجم باقی‌ماندهٔ قبلی.`,`Hypothetical exit size for this stage: ${format(row.exitLots)} lots/contracts; ${format(row.percentOfRemainingToClose,4)}% of the preceding remaining size.`):t(`در صورت رسیدن قیمت و بازبودن همین معامله، ${format(row.exitLots)} لات / قرارداد ببندید؛ ${format(row.percentOfRemainingToClose,4)}٪ از حجم بازِ قبل از همین مرحله.`,`If reached and this same trade is open, close ${format(row.exitLots)} lots/contracts; ${format(row.percentOfRemainingToClose,4)}% of the open size immediately before this stage.`),'exitAmountsAction');
   const list=add(card,'dl');
   const values=[
    [t('سهم از حجم اولیه','Share of initial position'),format(row.weightPercent,4)+'%'],
    [t('مقدار دارایی برای خروج','Base quantity to close'),format(row.baseQuantity)+' '+view.baseUnit],
    [t('سود ناخالص همین مرحله','This stage’s gross profit'),usd(row.grossProfit)],
    [t('سود خالص فرضی همین مرحله','This stage’s assumed net profit'),usd(row.netProfit)],
    [t('جمع سود خالص فرضی تا این TP','Cumulative assumed net profit'),usd(row.cumulativeNetProfit)],
    [t('Margin آزادشدهٔ تخمینی','Estimated margin released'),usd(row.marginReleased)],
    [t('Margin این خروج + سود خالص فرضی','This exit’s margin + assumed net profit'),usd(row.allocationCashEstimate)],
    [t('حجم باقی‌مانده پس از خروج','Size remaining after exit'),`${format(row.remainingLots)} ${t('لات / قرارداد','lots/contracts')}`],
    [t('Margin باقی‌ماندهٔ تخمینی','Estimated remaining margin'),usd(row.remainingMargin)]];
   for(const [label,value] of values){add(list,'dt',label);add(list,'dd',value);}
  }
 }
 for(const note of view.notes)add(host,'p',note,'exitAmountsNote');
 return view;
}
const api={describe,render};root.ArashExitAmounts=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);

;

/* Source: /static/independent-ai.js */
(function(root){
 'use strict';
 const object=v=>v&&typeof v==='object'&&!Array.isArray(v)?v:{};
 const text=(v,max=3000)=>typeof v==='string'?v.slice(0,max):'';
 const finite=v=>typeof v==='number'&&Number.isFinite(v);
 const direction=v=>['LONG','SHORT','WAIT'].includes(v)?v:null;
 const stamp=v=>finite(v)?v*1000:typeof v==='string'?Date.parse(v):NaN;
 const identity=c=>[c?.symbol,c?.timeframe,c?.context_hash,c?.input_digest,c?.closed_candle_time].join('|');
 const attemptIdentity=c=>identity(c)+'|'+text(c?.news_hash,128);
 const selection=(symbol,timeframe)=>({symbol:text(symbol,100).trim().toUpperCase(),timeframe:text(timeframe,12)});
 const reasons={
  cooldown:['فاصلهٔ مجاز بررسی هنوز تمام نشده است.','The review cooldown has not ended.'],
  ai_user_day:['سقف روزانهٔ حساب مصرف شده است.','The account daily limit has been reached.'],
  ai_central_day:['سقف روزانهٔ سایت مصرف شده است.','The site daily limit has been reached.'],
  independent_daily_limit:['سهم روزانهٔ بررسی مستقل مصرف شده است.','The independent review daily allowance has been reached.'],
  independent_budget_reserved:['باقی‌ماندهٔ بودجه برای سایر بررسی‌ها محفوظ است.','The remaining budget is protected for other reviews.'],
  analysis_required:['منتظر Snapshot تازهٔ سرور از کندل بسته‌شده هستیم.','Waiting for a fresh server snapshot of a closed candle.'],
  untrusted_market_data:['دادهٔ معتبر و متصل به منبع برای این بررسی آماده نیست.','Source-bound trustworthy data is not ready for this review.'],
  independent_review_auth_required:['برای خواندن نتیجه دوباره وارد حساب شوید.','Sign in again to read this result.'],
  independent_review_forbidden:['این حساب اجازهٔ اجرای بررسی را ندارد.','This account cannot run this review.'],
  provider_credit_exhausted:['اعتبار ارائه‌دهنده کافی نیست؛ نتیجهٔ قبلی حفظ شده است.','Provider credit is insufficient; the earlier result is retained.'],
  api_credit_unavailable:['اعتبار یا سهمیهٔ ارائه‌دهنده کافی نیست.','Provider credit or quota is insufficient.']
 };
 Object.assign(reasons,{
  independent_review_cooldown:reasons.cooldown,ai_independent_day:reasons.independent_daily_limit,independent_priority_reserve:reasons.independent_budget_reserved,
  independent_review_cached:['نتیجهٔ همین زمینه از قبل ثبت شده؛ درخواست تکراری ارسال نمی‌شود.','This context already has a recorded result; a duplicate request will not be sent.'],
  independent_review_pending:['بررسی همین زمینه در حال اجراست؛ فقط وضعیت خوانده می‌شود.','This context is being reviewed; only its status will be read.'],
  independent_review_in_progress:['بررسی دیگری در حال اجراست؛ زمان مجاز بعدی از سرور خوانده می‌شود.','Another review is running; the next eligible time comes from the server.'],
  independent_review_terminal:['این تلاش پایان یافته است؛ برای همین زمینه درخواست خودکار تکرار نمی‌شود.','This attempt has ended; automatic requests will not repeat for this context.'],
  provider_connection_failed:['اتصال یا پاسخ ارائه‌دهنده موفق نبود؛ این به معنی تمام‌شدن اعتبار نیست.','Provider connection or response failed; this does not prove exhausted credit.'],
  invalid_provider_response:['پاسخ ارائه‌دهنده قالب معتبر تحلیل مستقل نداشت.','The provider did not return a valid independent opinion.'],
  analysis_input_changed:['Snapshot تحلیل تغییر کرده است؛ بررسی باید به دادهٔ تازه متصل باشد.','The analysis snapshot changed; review must bind to fresh data.'],
  market_data_unavailable:['کندل معتبر این Snapshot در دسترس نیست.','Valid candles for this snapshot are unavailable.']
 });
 function reasonLabel(code,en){return reasons[code]?.[en?1:0]||'';}
 function escalationLabel(value,language='fa'){
  const e=object(value),en=language==='en',pick=(fa,english)=>en?english:fa;
  if(e.entry_authority!==false||(e.scope!=='independent_disagreement_diagnostic'&&!(!e.scope&&['not_requested','not_needed'].includes(e.state))))return '';
  const labels={queued:pick('بررسی تشخیصی اختلاف با چهار ایجنت در صف است.','The four-agent disagreement diagnostic is queued.'),
   pending:pick('چهار ایجنت در حال بررسی تشخیصی اختلاف‌اند.','The four-agent disagreement diagnostic is running.'),
   busy:pick('چهار ایجنت در حال بررسی تشخیصی اختلاف‌اند.','The four-agent disagreement diagnostic is running.'),
   complete:pick('بررسی تشخیصی اختلاف با چهار ایجنت کامل شده است.','The four-agent disagreement diagnostic is complete.'),
   holding:pick('بررسی تشخیصی اختلاف فعلاً در انتظار مجوز زمان یا بودجه است.','The disagreement diagnostic is held for scheduling or budget.'),
   disabled:pick('بررسی تشخیصی اختلاف اجرا نشد؛ ایجنت‌ها غیرفعال‌اند.','The disagreement diagnostic did not run because agents are disabled.'),
   not_requested:pick('برای این نتیجه بررسی تشخیصی اختلاف درخواست نشده است.','No disagreement diagnostic was requested for this result.'),
   not_needed:pick('اختلاف مهمی برای بررسی تشخیصی بیشتر ثبت نشده است.','No important disagreement was recorded for further diagnostic review.'),
   stale:pick('بررسی اختلاف مربوط به Snapshot قبلی است.','The disagreement diagnostic belongs to an earlier snapshot.'),
   error:pick('بررسی تشخیصی اختلاف نتیجهٔ کامل نداد.','The disagreement diagnostic did not complete.'),
   unavailable:pick('وضعیت بررسی تشخیصی اختلاف در دسترس نیست.','Disagreement diagnostic status is unavailable.')};
  let result=labels[e.state];if(!result)return '';
  if(e.reason==='schedule_conflict_daily_limit')result+=' '+pick('سهم یک بررسی اضافهٔ روزانه مصرف شده است.','The additional daily diagnostic allowance has been used.');
  if(e.reason==='schedule_conflict_entry_reserve')result+=' '+pick('بودجهٔ بررسی ورود محفوظ می‌ماند.','The entry-review allowance remains protected.');
  if(e.cached===true||e.reused_cached===true)result+=' '+pick('نتیجهٔ ذخیره‌شدهٔ همان زمینه دوباره استفاده شد.','The cached result for the same context was reused.');
  if(finite(e.new_physical_calls)&&e.new_physical_calls>=0)result+=' '+pick(`درخواست تازهٔ AI: ${e.new_physical_calls}.`,`New AI calls: ${e.new_physical_calls}.`);
  else if(finite(e.physical_calls)&&e.physical_calls>=0)result+=' '+pick(`کل درخواست‌های ثبت‌شده برای آن اجرا: ${e.physical_calls}؛ این عدد هزینهٔ اضافهٔ این بار را مشخص نمی‌کند.`,`Calls recorded for that run: ${e.physical_calls}; this does not identify the additional cost of this reuse.`);
  return result+' '+pick('این بررسی تأیید ورود نیست.','This diagnostic does not approve entry.');
 }
 function validEnvelope(value,selected){
  const v=object(value?.independent_review);
  if(v.scope!=='independent_market_analysis'||v.entry_authority!==false||!['empty','complete','pending','error','blocked','disabled','unconfigured','limit','busy'].includes(v.state))throw Error('invalid_independent_review');
  for(const candidate of [v,v.current_context])if(candidate&&(candidate.symbol&&String(candidate.symbol).toUpperCase()!==selected.symbol||candidate.timeframe&&String(candidate.timeframe)!==selected.timeframe))throw Error('invalid_independent_review');
  if(v.state==='complete'&&(!direction(v.opinion?.direction)||!finite(v.opinion?.confidence)||v.opinion.confidence<0||v.opinion.confidence>100||!text(v.opinion?.reason).trim()||!text(v.input_digest,128)||!text(v.context_hash,128)||!finite(v.closed_candle_time)||v.closed_candle_time<=0))throw Error('invalid_independent_review');
  if(v.previous_review!==undefined){
   const p=object(v.previous_review);
   if(p.state!=='complete'||p.current!==false||p.stale!==true||p.display_role!=='historical_last_success'||p.previous_review!==undefined)throw Error('invalid_independent_review');
   validEnvelope({independent_review:p},selected);
  }
  return v;
 }
 function currentReview(value,local={}){
  const v=object(value),c=object(v.current_context);
  return v.state==='complete'&&v.current===true&&v.stale!==true&&identity(v)===identity(c)&&
   (!local.input_digest||c.input_digest===local.input_digest)&&(!Number(local.last_closed_time)||c.closed_candle_time===Number(local.last_closed_time));
 }
 function describe(value,language='fa',local={}){
  const v=object(value),en=language==='en',pick=(fa,english)=>en?english:fa;
  const previous=object(v.previous_review),historical=v.state!=='complete'&&previous.state==='complete'&&previous.display_role==='historical_last_success';
  const shown=historical?previous:v,o=object(shown.opinion),c=object(shown.comparison),admission=object(v.admission),budget=object(admission.budget);
  const complete=shown.state==='complete'&&direction(o.direction)&&finite(o.confidence)&&text(o.reason).trim(),current=complete&&!historical&&currentReview(v,local);
  const label=d=>({LONG:pick('خرید','Long'),SHORT:pick('فروش','Short'),WAIT:pick('انتظار','Wait')})[d]||pick('گزارش نشده','Not reported');
  let status=pick('در حال خواندن وضعیت بررسی مستقل','Reading independent review status');
  if(complete)status=pick('دیدگاه مستقل AI: ','Independent AI view: ')+label(o.direction);
  else if(v.state==='pending'||v.state==='busy')status=pick('بررسی مستقل در حال اجراست','Independent review is running');
  else if(v.state==='unconfigured')status=pick('ارائه‌دهندهٔ AI تنظیم نشده است','AI provider is not configured');
  else if(v.state==='disabled')status=pick('بررسی AI غیرفعال است','AI review is disabled');
  else if(v.state==='error')status=pick('بررسی مستقل پاسخ معتبر نداد','Independent review did not return a valid result');
  else if(v.state==='blocked'||v.state==='limit')status=pick('بررسی تازه فعلاً مجاز نیست','A new review is currently unavailable');
  else if(v.state==='empty')status=pick('هنوز نظر مستقلی برای این وضعیت ثبت نشده است','No independent opinion is recorded for this context yet');
  if(historical)status=pick('نمایش آخرین نظر موفق؛ بررسی تازه کامل نشده است','Last successful opinion; the latest review did not complete');
  let comparison='';
  if(complete){
   const candidate=['LONG','SHORT'].includes(c.engine_candidate_direction)?c.engine_candidate_direction:null;
   if(!candidate)comparison=pick('موتور در زمان همین بررسی ستاپ جهت‌دار نداشت؛ جهت AI به‌تنهایی اختلاف با یک سیگنال محسوب نمی‌شود.','The engine had no directional setup at this review time; an AI direction alone is not a disagreement with a signal.');
   else if(o.direction==='WAIT')comparison=pick(`AI انتظار را انتخاب کرده؛ جهت ستاپ همان زمان ${label(candidate)} بود.`,`AI chose to wait; the setup direction at that time was ${label(candidate)}.`);
   else if(candidate===o.direction)comparison=pick(`جهت AI با ستاپ ${label(candidate)} همان زمان هم‌جهت است.`,`AI agrees with the ${label(candidate)} setup direction recorded at that time.`);
   else comparison=pick(`جهت AI با ستاپ ${label(candidate)} همان زمان مخالف است.`,`AI disagrees with the ${label(candidate)} setup direction recorded at that time.`);
   comparison+=' '+(c.engine_entry_ready===true?pick('ورود موتور در همان Snapshot تأیید بود.','Engine entry was approved in that snapshot.'):pick('ورود موتور در همان Snapshot تأیید نبود.','Engine entry was not approved in that snapshot.'));
  }
  let modelComparison='';
  if(complete&&c.ml_available===true&&direction(c.ml_direction)){
   modelComparison=pick(`گرایش مدل همان زمان: ${label(c.ml_direction)}؛ تأیید مدل: ${c.ml_approved===true?'بله':'خیر'}.`,`Model direction at that time: ${label(c.ml_direction)}; model approval: ${c.ml_approved===true?'yes':'no'}.`);
   if(['LONG','SHORT'].includes(c.ml_direction)&&['LONG','SHORT'].includes(o.direction))modelComparison+=' '+(c.ml_direction===o.direction?pick('AI با گرایش مدل هم‌جهت است.','AI agrees with the model direction.'):pick('AI با گرایش مدل مخالف است.','AI disagrees with the model direction.'));
  }
  const bnum=k=>finite(budget[k])?budget[k]:null;
  const allowance=bnum('independent_limit'),used=bnum('independent_used'),userLimit=bnum('user_limit'),userUsed=bnum('user_used');
  let budgetText=allowance!==null&&used!==null?pick(`مصرف مستقل امروز: ${used} از ${allowance} درخواست`,`Independent calls today: ${used} of ${allowance}`)+(userLimit!==null&&userUsed!==null?pick(`؛ از سقف مشترک حساب ${userUsed} از ${userLimit}.`,`; shared account usage ${userUsed} of ${userLimit}.`):''):pick('سهم مستقل از همان سقف مشترک حساب مصرف می‌شود؛ بودجه هنوز از سرور نرسیده است.','Independent reviews share the account allowance; server budget status has not arrived yet.');
  if(bnum('available_calls')!==null&&bnum('protected_calls')!==null)budgetText+=' '+pick(`قابل استفاده برای تحلیل مستقل: ${bnum('available_calls')}؛ رزرو بررسی ورود: ${bnum('protected_calls')}.`,`Available for independent review: ${bnum('available_calls')}; protected entry allowance: ${bnum('protected_calls')}.`);
  const details=[...new Set([reasonLabel(v.reason,en),reasonLabel(admission.reason,en)].filter(Boolean))].join(' ')||(admission.eligible===false?pick('Snapshot، زمان مجاز و سهمیه از سرور کنترل می‌شوند.','The server checks snapshot freshness, cooldown and available allowance.'):'');
  return {complete:Boolean(complete),current:Boolean(current),status,direction:complete?o.direction:null,reason:complete?text(o.reason):'',
   confidence:complete?`${o.confidence} / 100`:'',comparison,modelComparison,budgetText,details,
   staleText:complete&&!current?pick('نتیجهٔ قبلی؛ برای وضعیت تازه تأیید نشده است. مقایسهٔ زیر نیز متعلق به همان Snapshot قبلی است.','Earlier result; it is not current. The comparison below also belongs to that earlier frozen snapshot.'):'',
   risks:(Array.isArray(o.risks)?o.risks:[]).filter(x=>typeof x==='string').slice(0,8).map(x=>text(x,500)),
   uncertainties:(Array.isArray(o.uncertainties)?o.uncertainties:[]).filter(x=>typeof x==='string').slice(0,8).map(x=>text(x,500)),
   evidence:(Array.isArray(o.evidence_ids)?o.evidence_ids:[]).filter(x=>typeof x==='string').slice(0,12).map(x=>text(x,160)),
   createdAt:stamp(shown.completed_at||shown.created_at),barAt:stamp(shown.closed_candle_time),nextAt:stamp(admission.next_due_at),
   provider:text(shown.provider,80),model:text(shown.model,120)};
 }
 function createController(options={}){
  const fetcher=options.fetch||root.fetch?.bind(root),notify=options.onChange||(()=>{}),clock=options.now||Date.now,
   later=options.setTimeout||root.setTimeout?.bind(root),cancel=options.clearTimeout||root.clearTimeout?.bind(root);
  let selected=null,local={},version='',generation=0,active=null,timer=null,payload=null,busy='',failure='',pendingReads=0;
  const attempted=new Set();
  function snapshot(){return {selected,local,payload,busy,failure,canAsk:canAsk()};}
  function emit(){notify(snapshot());}
  function stop(){if(timer)cancel(timer);timer=null;active?.abort();active=null;}
  function freshContext(){
   const c=object(payload?.current_context);
   return selected&&c.symbol===selected.symbol&&String(c.timeframe)===selected.timeframe&&finite(c.closed_candle_time)&&c.closed_candle_time>0&&text(c.input_digest,128)&&text(c.context_hash,128)&&
    (!local.input_digest||local.input_digest===c.input_digest)&&(!Number(local.last_closed_time)||Number(local.last_closed_time)===c.closed_candle_time);
  }
  function canAsk(){return !busy&&freshContext()&&payload?.admission?.eligible===true&&!currentReview(payload,local);}
  function schedule(){
   if(timer)cancel(timer);timer=null;
   if(!selected||!later)return;
   let delay=null,automatic=false;
   if((['pending','busy'].includes(payload?.state)||['queued','pending','busy'].includes(payload?.escalation?.state))&&pendingReads<6){delay=10000;pendingReads++;}
   else {const due=Number(payload?.admission?.next_due_at)*1000;if(Number.isFinite(due)&&due>clock()+1000){delay=Math.min(due-clock()+300,2147483000);automatic=true;}}
   if(delay!==null)timer=later(()=>{timer=null;refresh(automatic);},delay);
  }
  async function transport(method){
   if(!selected||typeof fetcher!=='function')return null;
   const gen=generation,key=version,context={...selected};active?.abort();const controller=new root.AbortController();active=controller;
   const timeout=later(()=>controller.abort(),method==='POST'?75000:15000);
   try{
    const language=options.language?.()||'fa',url=method==='GET'?`/api/ai/independent-review?symbol=${encodeURIComponent(context.symbol)}&timeframe=${encodeURIComponent(context.timeframe)}&language=${encodeURIComponent(language)}`:'/api/ai/independent-review';
    const response=await fetcher(url,{method,cache:'no-store',credentials:'same-origin',signal:controller.signal,
     headers:method==='POST'?{'Content-Type':'application/json'}:{},...(method==='POST'?{body:JSON.stringify({...context,language})}:{})});
    const data=await response.json();if(gen!==generation||key!==version||active!==controller)return null;
    if(!response.ok&&!data?.independent_review)throw Error(response.status===401?'independent_review_auth_required':response.status===403?'independent_review_forbidden':'status_unavailable');
    return validEnvelope(data,context);
   }catch(error){
    if(gen!==generation||key!==version||active!==controller)return null;
    failure=['independent_review_auth_required','independent_review_forbidden'].includes(error.message)?error.message:'status_unavailable';return null;
   }finally{cancel(timeout);if(active===controller)active=null;}
  }
  async function post(manual=false){
   if(!canAsk())return null;const key=attemptIdentity(payload.current_context);
   if(!manual&&attempted.has(key))return null;
   attempted.add(key);if(attempted.size>128)attempted.delete(attempted.values().next().value);
   busy='posting';failure='';emit();const gen=generation,value=await transport('POST');if(gen!==generation)return null;
   if(value)payload=value;else if(payload)payload={...payload,current:false,stale:true};busy='';emit();schedule();return value;
  }
  async function refresh(automatic=false){
   if(!selected||busy)return null;busy='reading';failure='';emit();const gen=generation,value=await transport('GET');if(gen!==generation)return null;
   if(value)payload=value;else if(payload)payload={...payload,current:false,stale:true};busy='';emit();if(value&&automatic&&canAsk()&&!attempted.has(attemptIdentity(value.current_context)))return post(false);
   schedule();return value;
  }
  async function ask(){if(busy)return null;const value=await refresh(false);return value?post(true):null;}
  function update(symbol,timeframe,engine={}){
   engine=object(engine);
   const next=selection(symbol,timeframe);if(!next.symbol||!next.timeframe)return;
   const nextVersion=[next.symbol,next.timeframe,engine.last_closed_time||'',engine.input_digest||'',engine.source_id||'',engine.configuration_id||'',engine.recipe_id||'',engine.news?.signature||''].join('|');
   if(nextVersion===version){local=object(engine);emit();return;}
   const changedMarket=selected?.symbol!==next.symbol||selected?.timeframe!==next.timeframe;generation++;stop();busy='';failure='';pendingReads=0;
   if(changedMarket)payload=null;else if(payload)payload={...payload,current:false,stale:true};
   selected=next;local=object(engine);version=nextVersion;emit();return refresh(true);
  }
  function invalidate(){generation++;stop();selected=null;payload=null;version='';local={};busy='';failure='';emit();}
  return {update,invalidate,refresh:()=>refresh(false),ask,snapshot,destroy:invalidate};
 }
 const api={describe,escalationLabel,validEnvelope,currentReview,createController,identity};root.ArashIndependentAI=api;if(typeof module==='object'&&module.exports)module.exports=api;
 const doc=root.document;if(!doc)return;
 let panel=null,nodes={},controller;
 const language=()=>{try{return (root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en'?'en':'fa';}catch{return 'fa';}};
 const tr=(fa,en)=>language()==='en'?en:fa;
 const make=(tag,cls,value)=>{const n=doc.createElement(tag);if(cls)n.className=cls;if(value)n.textContent=value;return n;};
 function place(){
  if(!panel)return;const path=root.location?.pathname||'/dashboard';
  if(!['/dashboard','/analysis','/'].includes(path)){panel.hidden=true;return;}
  panel.hidden=false;
  const anchor=doc.querySelector(path==='/analysis'?'#analysisDetails':'#finalDecisionBox');
  if(anchor){if(path==='/analysis'&&panel.nextSibling!==anchor)anchor.before(panel);else if(path!=='/analysis'&&panel.previousSibling!==anchor)anchor.after(panel);}
 }
 function build(){
  if(panel)return true;panel=doc.querySelector('#independentAIReview');if(!panel)return false;
  panel.classList.add('independentAI');panel.setAttribute('aria-labelledby','independentAITitle');panel.replaceChildren();
  const head=make('header','independentAIHead');nodes.title=make('h2',null);nodes.title.id='independentAITitle';nodes.state=make('b','independentAIState');nodes.state.setAttribute('role','status');nodes.state.setAttribute('aria-live','polite');head.append(nodes.title,nodes.state);
  nodes.scope=make('p','independentAIScope');nodes.meaning=make('p','independentAIMeaning');nodes.stale=make('p','independentAIStale');nodes.reason=make('p','independentAIReason');nodes.confidence=make('p','independentAIConfidence');nodes.times=make('p','independentAITimes');
  nodes.compare=make('section','independentAIComparison');nodes.compareTitle=make('h3');nodes.compareText=make('p');nodes.compareModel=make('p');nodes.compare.append(nodes.compareTitle,nodes.compareText,nodes.compareModel);
  nodes.escalation=make('p','independentAIEscalation');nodes.escalation.setAttribute('role','status');
  const details=make('details','independentAIDetails');nodes.detailsTitle=make('summary');nodes.risks=make('ul');nodes.evidence=make('p','independentAIEvidence');details.append(nodes.detailsTitle,nodes.risks,nodes.evidence);
  nodes.forward=make('section','independentAIForward');nodes.budget=make('p','independentAIBudget');nodes.next=make('p','independentAINext');nodes.message=make('p','independentAIMessage');nodes.message.setAttribute('role','status');
  const actions=make('div','independentAIActions');nodes.refresh=make('button');nodes.refresh.type='button';nodes.refresh.addEventListener('click',()=>controller.refresh());nodes.ask=make('button');nodes.ask.type='button';nodes.ask.addEventListener('click',()=>controller.ask());actions.append(nodes.refresh,nodes.ask);
  panel.append(head,nodes.scope,nodes.meaning,nodes.stale,nodes.reason,nodes.confidence,nodes.times,nodes.compare,nodes.escalation,details,nodes.forward,nodes.budget,nodes.next,actions,nodes.message);return true;
 }
 function forwardView(value,selected){
  nodes.forward.replaceChildren();nodes.forward.append(make('h3',null,tr('ارزیابی Forward مستقل','Independent Forward evaluation')));
  const f=object(value),cohorts=(Array.isArray(f.cohorts)?f.cohorts:[]).filter(c=>c.context?.symbol===selected?.symbol&&String(c.context?.timeframe)===selected?.timeframe).slice(0,6);
  nodes.forward.append(make('p',null,tr('این مقایسه فیلتر AI روی طرح اصلی موتور است؛ مخالفت یا WAIT یعنی صرف‌نظر از همان طرح، نه معاملهٔ معکوس AI. نتیجه، سود واقعی بروکر یا Win Rate هوش مصنوعی نیست.','This compares an AI filter of original engine plans. Opposite/WAIT means abstaining from that plan, not a reversed AI trade. It is neither broker profit nor an AI win rate.')));
  if(!cohorts.length){nodes.forward.append(make('p',null,tr('هنوز نمونهٔ جفت‌شدهٔ قابل ارزیابی برای این زمینه گزارش نشده است.','No eligible paired sample is reported for this context yet.')));return;}
  for(const cohort of cohorts){
   const n=finite(cohort.paired_eligible_n)?cohort.paired_eligible_n:0,min=finite(f.minimum_independent_pairs)?f.minimum_independent_pairs:50;
   const card=make('article'),ctx=object(cohort.context),label=[ctx.provider,ctx.ai_model,ctx.source_id&&String(ctx.source_id).slice(0,12),ctx.recipe_id&&String(ctx.recipe_id).slice(0,12)].filter(x=>typeof x==='string').join(' · ');
   card.append(make('small',null,text(label,250)),make('p',null,tr(`نمونه‌های مستقل و جفت‌شده: ${n}؛ حداقل موردنیاز ${min}.`,`Independent paired samples: ${n}; required minimum ${min}.`)));
   if(finite(cohort.paired_mean_delta_r))card.append(make('p',null,tr(`اختلاف میانگین جفت‌شده: ${cohort.paired_mean_delta_r.toFixed(3)} R`,`Paired mean difference: ${cohort.paired_mean_delta_r.toFixed(3)} R`)));
   if(finite(cohort.pending))card.append(make('small',null,tr(`در انتظار نتیجه: ${cohort.pending}.`,`Pending outcomes: ${cohort.pending}.`)));
   const excluded=Object.values(object(cohort.excluded_reasons)).filter(finite).reduce((sum,value)=>sum+value,0);
   if(excluded)card.append(make('small',null,tr(`نمونه‌های کنارگذاشته‌شده: ${excluded}.`,`Excluded observations: ${excluded}.`)));
   card.append(make('p',null,tr('تعداد نمونه به‌تنهایی بهبود مدل را اثبات نمی‌کند؛ زمینه‌ها و نسخه‌ها با هم جمع نشده‌اند.','Sample count alone does not prove improvement; different contexts and versions are not pooled.')));nodes.forward.append(card);
  }
  if(finite(f.cohorts_omitted)&&f.cohorts_omitted>0)nodes.forward.append(make('small',null,tr(`در این خلاصه ${f.cohorts_omitted} زمینهٔ قدیمی‌تر نمایش داده نشده است.`,`This summary omits ${f.cohorts_omitted} older contexts.`)));
 }
 function render(state){
  if(!build())return;place();const v=describe(state.payload,language(),state.local),en=language()==='en';panel.dir=en?'ltr':'rtl';panel.dataset.state=state.busy||state.payload?.state||'waiting';panel.setAttribute('aria-busy',String(Boolean(state.busy)));
  nodes.title.textContent=tr('تحلیل مستقل بازار با AI','Independent AI market analysis');nodes.state.textContent=state.busy==='posting'?tr('درخواست مستقل ارسال شد؛ در حال بررسی','Independent request sent; reviewing'):state.failure?tr('وضعیت تازهٔ AI دریافت نشد','Fresh AI status unavailable'):state.busy==='reading'?tr('در حال خواندن نتیجهٔ ذخیره‌شده','Reading cached review status'):state.selected?v.status:tr('در انتظار Snapshot بازار انتخاب‌شده','Waiting for the selected market snapshot');
  nodes.scope.textContent=state.selected?`${state.selected.symbol} · ${state.selected.timeframe}`:tr('در انتظار بازار انتخاب‌شده','Waiting for the selected market');
  nodes.meaning.textContent=tr('AI پیش از دیدن نتیجهٔ موتور، دادهٔ همین بازار را بررسی می‌کند. این نظر مستقل، مجوز ورود نیست و جهت یا سطوح طرح‌های ثبت‌شده را تغییر نمی‌دهد.','AI reviews this market data before seeing the engine result. This independent opinion does not authorize entry or change recorded plan directions or levels.');
  nodes.stale.textContent=v.staleText;nodes.stale.hidden=!v.staleText;nodes.reason.textContent=v.reason;nodes.reason.hidden=!v.reason;
  nodes.confidence.textContent=v.complete?tr(`قدرت تحلیلی AI: ${v.confidence}؛ احتمال سود معامله نیست.`,`AI analytical strength: ${v.confidence}; this is not the probability of profit.`):'';
  const date=ms=>Number.isFinite(ms)?new Date(ms).toLocaleString(en?'en-GB':'fa-IR',{timeZone:'Asia/Tehran'}):'';
  nodes.times.textContent=[Number.isFinite(v.createdAt)?tr('زمان ثبت نتیجه: ','Result recorded: ')+date(v.createdAt):'',Number.isFinite(v.barAt)?tr('کندل بررسی‌شده: ','Reviewed candle: ')+date(v.barAt):'',v.model&&tr('مدل: ','Model: ')+v.model].filter(Boolean).join(' · ');
  nodes.compare.hidden=!v.complete;nodes.compareTitle.textContent=tr('مقایسه با Snapshot ثابت موتور در زمان بررسی','Comparison with the engine snapshot frozen at review time');nodes.compareText.textContent=v.comparison;nodes.compareModel.textContent=v.modelComparison;
  nodes.escalation.textContent=escalationLabel(state.payload?.escalation,language());nodes.escalation.hidden=!nodes.escalation.textContent;
  nodes.detailsTitle.textContent=tr('ریسک‌ها، عدم‌قطعیت و شناسهٔ شواهد','Risks, uncertainty and evidence IDs');nodes.risks.replaceChildren();for(const item of [...v.risks,...v.uncertainties])nodes.risks.append(make('li',null,item));nodes.evidence.textContent=v.evidence.join(' · ');
  forwardView(state.payload?.forward,state.selected);nodes.budget.textContent=v.budgetText;
  nodes.next.textContent=[v.details,Number.isFinite(v.nextAt)&&v.nextAt>Date.now()?tr('زمان بررسی بعدی: ','Next review time: ')+date(v.nextAt):''].filter(Boolean).join(' ');
  nodes.refresh.textContent=tr('خواندن نتیجهٔ ذخیره‌شده','Read cached result');nodes.refresh.disabled=Boolean(state.busy)||!state.selected;
  nodes.ask.textContent=tr('درخواست بررسی مستقل','Request independent review');nodes.ask.disabled=!state.canAsk;
  nodes.message.textContent=state.failure?(reasonLabel(state.failure,en)||tr('وضعیت تازه دریافت نشد؛ درخواست خودکارِ تکراری ارسال نمی‌شود. نتیجهٔ قبلی با زمان خودش حفظ شده است.','Could not read fresh status; automatic paid retries will not run. An earlier result retains its original timestamp.')):tr('خواندن نتیجه AI مصرف نمی‌کند. بررسی تازه فقط با Snapshot معتبر، فاصلهٔ مجاز و بودجهٔ سرور ارسال می‌شود؛ تأیید ورود موتور شرط ارسال نیست.','Reading cached results uses no AI calls. A fresh review requires a valid snapshot, server cooldown and budget; engine entry approval is not required.');
 }
 controller=createController({onChange:render,language});Object.assign(api,{update:controller.update,invalidate:controller.invalidate,refresh:controller.refresh,ask:controller.ask,snapshot:controller.snapshot});
 doc.addEventListener('arash-language-change',()=>{render(controller.snapshot());if(controller.snapshot().selected)controller.refresh();});
 root.addEventListener('pagehide',()=>controller.destroy());
 if(doc.readyState==='loading')doc.addEventListener('DOMContentLoaded',()=>render(controller.snapshot()),{once:true});else render(controller.snapshot());
})(typeof window==='undefined'?globalThis:window);

;
