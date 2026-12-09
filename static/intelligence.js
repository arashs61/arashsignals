'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
(function(){'use strict';
let language='fa';
try{language=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';}catch(_){}
const $=id=>document.getElementById(id),lang=()=>language,t=(fa,en)=>lang()==='en'?en:fa;
const frames=['1','5','15','30','45','60','120','240','480','960','D'];let data=null,busy=false,generation=0,controller=null,requestTimer=null,expiryTimer=null,serverOffset=0;
for(const f of frames){const o=document.createElement('option');o.value=f;o.textContent=f==='D'?'1D':f+'m';$('intelFrame').append(o);}
const requested=new URLSearchParams(location.search).get('timeframe');$('intelFrame').value=frames.includes(requested)?requested:'30';
function node(tag,text){const e=document.createElement(tag);e.textContent=text;return e;}
function timeLine(fa,en,stamp){const p=node('p',t(fa,en)),time=node('time',new Date(stamp*1000).toISOString().replace('T',' ').replace('.000Z',' UTC'));time.dir='ltr';time.style.display='inline-block';p.append(time);return p;}
function card(row){const e=node('article','');e.className='intelCard';e.append(node('h3',row.symbol+' · '+row.timeframe));
 const screening=row.analysis_scope==='screening'||row.entry_authority===false;
 const state=row.state==='eligible'?(screening?t('نامزد بررسی؛ ورود نهایی نیازمند بررسی روی چارت','Screening candidate; final entry requires chart review'):t('تأیید فعلی؛ نیازمند بررسی دوباره پیش از ورود','Currently qualified; recheck before entry')):row.state==='expired'?t('مهلت این نتیجه تمام شده','This result expired'):t('زیر نظر؛ ورود تأیید نشده','Watching; entry not approved');e.append(node('strong',state));
 if(screening)e.append(node('p',t('این بررسی اولیه مجوز ورود نیست؛ شروط نهایی موتور و AI در چارت دوباره بررسی می‌شوند.','This preliminary scan does not authorize entry. Final engine and AI checks run again on the chart.')));
 if(row.state!=='eligible')e.append(node('p',window.ArashGuidance?.reason?.(row.reason,lang())||row.reason));
 const p=node('p',window.ArashIntelligenceEvidence.evidence({selected_model:row.model,validation:{quality_target:row.quality}},row.news,lang()));p.className='intelEvidence';const evidence=node('details','');evidence.append(node('summary',t('دلیل و شواهد مدل','Model evidence')),p);e.append(evidence);
 if(row.plan){const side=row.side==='LONG'?t('خرید','Long'):t('فروش','Short');e.append(node('p',side+' · '+t('سطوح طرح؛ موارد تأییدنشده پیشنهاد ورود نیستند','Plan levels; unqualified plans are not entry recommendations')));e.append(node('p',['entry','stop','tp1','tp2','tp3'].map(k=>k.toUpperCase()+': '+row.plan[k]).join(' · ')));}
 e.append(timeLine('زمان بررسی: ','Checked: ',row.checked_at));
 if(row.valid_until>row.checked_at)e.append(timeLine('حداکثر اعتبار این نتیجه: ','Snapshot expires: ',row.valid_until));
 const a=node('a',t('بازکردن چارت و بررسی تازه','Open chart & revalidate'));a.href='/dashboard?'+new URLSearchParams({market:row.symbol,timeframe:row.timeframe});e.append(a);
 const articles=[...(row.news?.asset_articles||[]),...(row.news?.macro_articles||[])].slice(0,6);if(articles.length){const d=node('details','');d.append(node('summary',t('خبرهای استفاده‌شده','Headlines used')));const ul=node('ul','');for(const n of articles){const u=window.ArashIntelligenceEvidence.safeLink(n.url);if(!u)continue;const li=node('li',''),a=node('a',n.title+' · '+n.publisher+' · '+new Date(n.published_at*1000).toISOString());a.href=u;a.dir='auto';a.target='_blank';a.rel='noopener noreferrer';li.append(a);ul.append(li);}d.append(ul);e.append(d);}return e;}
function render(){if(!data)return;
 const now=Date.now()/1000+serverOffset,eligible=data.eligible.filter(r=>r.state==='eligible'&&Number(r.valid_until)>now);
 const rows=data.rows.map(r=>r.state==='eligible'&&!(Number(r.valid_until)>now)?{...r,state:'expired',reason:'snapshot_expired'}:r);
 clearTimeout(expiryTimer);expiryTimer=null;
 if(eligible.length)expiryTimer=setTimeout(()=>{expiryTimer=null;render();},Math.max(1,Math.min(2147483647,Math.ceil((Math.min(...eligible.map(r=>Number(r.valid_until)))-now)*1000))));
 $('intelCoverage').textContent=t(`پوشش این بازه: ${data.analyzed_count} از ${data.universe_count} جفت واجد نقدشوندگی. ${eligible.length} نامزد تأییدشده.`,`This timeframe: ${data.analyzed_count} of ${data.universe_count} liquid pairs checked. ${eligible.length} qualified candidates.`);
 $('intelCoverage').textContent+=' '+t('بازه‌های فعال مشترک: ','Shared active timeframes: ')+(data.active_timeframes||[]).join(', ');
 $('intelSources').textContent=[...(data.sources||[]),...(data.news_sources||[])].map(s=>s.name+': '+(s.status==='ok'?t('در دسترس','available'):t('داده تازه ندارد','fresh data unavailable'))).join(' · ');
 $('intelStatus').textContent=data.status==='idle'?t('برای شروع پایش، دکمه بالا را بزنید.','Start monitoring with the button above.'):data.active_symbol?t('در حال بررسی ','Checking ')+data.active_symbol:!data.universe_count?t('پایش فعال است؛ هنوز فهرست بازارها دریافت نشده است. وضعیت منابع را در همین بخش ببینید.','Monitoring is active; the market list is not available yet. Check the source status here.'):t('پایش فعال است؛ نتایج به نوبت تازه می‌شوند.','Monitoring is active; results refresh in rotation.');if(data.last_error)$('intelStatus').textContent+=' '+t('آخرین نوبت کامل نشد؛ سرور دوباره تلاش می‌کند.','Last cycle was incomplete; the server will retry.');
 $('intelEligible').replaceChildren(...eligible.map(card));if(!eligible.length)$('intelEligible').append(node('p',t('فعلاً موردی همه شروط را ندارد. فهرست زیر دلیل را نشان می‌دهد؛ فهرست را با گزینه نامعتبر پر نمی‌کنیم.','No candidate passes every gate yet. Reasons appear below; the list is not filled with unqualified entries.')));
 $('intelRows').replaceChildren(...rows.filter(r=>r.state!=='eligible').map(card));}
async function load(start=false,stop=false,replace=false){
 if(busy&&!replace)return;
 const id=++generation,frame=$('intelFrame').value,requestStarted=Date.now()/1000;
 controller?.abort();clearTimeout(requestTimer);
 const requestController=new AbortController();controller=requestController;
 let timedOut=false;
 const timeout=setTimeout(()=>{timedOut=true;requestController.abort();},15000);requestTimer=timeout;
 busy=true;$('intelStart').disabled=true;$('intelStop').disabled=true;
 $('intelStatus').textContent=t('در حال دریافت وضعیت پایش…','Loading monitoring status…');
 try{
  const r=await fetch('/api/intelligence'+(start?'':'?timeframe='+encodeURIComponent(frame)),{
   method:start?'POST':'GET',cache:'no-store',signal:requestController.signal,
   ...(start?{headers:{'Content-Type':'application/json'},body:JSON.stringify({timeframe:frame,action:stop?'stop':'start'})}:{})});
  if(id!==generation||frame!==$('intelFrame').value)return;
  if(r.status===401){location.href='/login';return;}
  const result=await r.json();
  if(id!==generation||frame!==$('intelFrame').value)return;
  if(!r.ok){
   $('intelStatus').textContent=result.error==='monitor_capacity_three_timeframes'
    ?t('ظرفیت ۳ بازه مشترک تکمیل است؛ یکی از بازه‌های فعال را انتخاب کنید.','All 3 shared timeframe slots are occupied. Choose an active timeframe.')
    :result.error==='rate_limit'?t('تعداد درخواست‌ها زیاد است؛ کمی بعد دوباره تلاش کنید.','Too many requests; retry shortly.')
    :t('درخواست انجام نشد؛ کمی بعد دوباره تلاش کنید.','Request failed; try again shortly.');return;
  }
  // Charge the full request duration as snapshot age rather than extending validity over a slow tunnel.
  if(Number.isFinite(result.server_time)&&result.server_time>0)serverOffset=result.server_time-requestStarted;
  data=result;render();
 }catch(e){
  if(id===generation&&frame===$('intelFrame').value&&(e.name!=='AbortError'||timedOut))$('intelStatus').textContent=t('پاسخ سرور دریافت نشد؛ وضعیت به‌طور خودکار دوباره بررسی می‌شود.','The server did not respond; monitoring status will be checked again automatically.');
 }finally{
  clearTimeout(timeout);
  if(id===generation){busy=false;requestTimer=null;$('intelStart').disabled=false;$('intelStop').disabled=false;}
 }
}
function translate(){document.documentElement.lang=lang();document.documentElement.dataset.arashLanguage=lang();document.documentElement.dir=lang()==='en'?'ltr':'rtl';$('intelLanguage').textContent=t('English','فارسی');for(const n of document.querySelectorAll('[data-fa][data-en]'))n.textContent=t(n.dataset.fa,n.dataset.en);document.title=t('پایش هوشمند بازار','Market intelligence')+' | Arash AI';render();document.dispatchEvent(new CustomEvent('arash-language-change'));}
$('intelLanguage').onclick=()=>{language=lang()==='en'?'fa':'en';try{(globalThis.ArashStorage?.local || localStorage).setItem('arash-language',language);}catch(_){}translate();};$('intelFrame').onchange=()=>{data=null;clearTimeout(expiryTimer);expiryTimer=null;$('intelRows').replaceChildren();$('intelEligible').replaceChildren();$('intelCoverage').textContent='';$('intelSources').textContent='';load(false,false,true);};$('intelStart').onclick=()=>load(true);$('intelStop').onclick=()=>load(true,true);translate();load();setInterval(()=>{if(!document.hidden){render();load();}},15000);
})();
