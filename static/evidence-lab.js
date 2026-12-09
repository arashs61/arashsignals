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
