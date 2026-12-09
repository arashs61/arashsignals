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
