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
