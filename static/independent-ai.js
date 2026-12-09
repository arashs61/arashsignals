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
