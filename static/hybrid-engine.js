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
