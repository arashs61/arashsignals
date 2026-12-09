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
