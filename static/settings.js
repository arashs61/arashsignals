'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
"use strict";
let settingsUser = null;
let settingsLang = (globalThis.ArashStorage?.local || localStorage).getItem("arash-language") === "en" ? "en" : "fa";
const preferenceForm = document.querySelector("#preferencesForm");
const passwordForm = document.querySelector("#passwordForm");
if(window.ArashTimeframes?.signal_timeframes){
  const selected=preferenceForm.elements.frame.value;
  preferenceForm.elements.frame.replaceChildren(...window.ArashTimeframes.signal_timeframes.map(frame=>new Option(frame==='D'?'1D':Number(frame)>=60&&Number(frame)%60===0?Number(frame)/60+'h':frame+'m',frame)));
  if(window.ArashTimeframes.signal_timeframes.includes(selected))preferenceForm.elements.frame.value=selected;
}
const tr = (fa,en) => settingsLang === "en" ? en : fa;
function translateSettings() {
  document.documentElement.lang = settingsLang;
  document.documentElement.dir = settingsLang === "fa" ? "rtl" : "ltr";
  document.querySelectorAll("[data-fa][data-en]").forEach(el => { el.textContent = el.dataset[settingsLang]; });
  document.querySelector("#settingsLanguage").textContent = settingsLang === "fa" ? "English" : "فارسی";
  document.title = tr("تنظیمات حساب | Arash AI", "Account settings | Arash AI");
  if (settingsUser) renderProfile();
}
function showMessage(id, fa, en, error=false) {
  const el = document.querySelector(id); el.textContent = tr(fa,en); el.className = error ? "error" : "success";
}
async function settingsApi(url, body, signal) {
  const options = body ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)} : {cache:"no-store",signal};
  const response = await fetch(url, options);
  if (response.status === 401) { location.href="/login"; throw new Error("unauthorized"); }
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "request_failed");
  return payload;
}
function renderProfile() {
  const u = settingsUser;
  const expiry = u.role === "admin" ? tr("حساب مدیر", "Administrator account") : u.membership_expires_at ? new Date(u.membership_expires_at).toLocaleString(settingsLang === "fa" ? "fa-IR" : "en-US") : tr("بدون تاریخ انقضا", "No expiry date");
  const rows = [[tr("نام کاربری","Username"),u.username],[tr("ایمیل","Email"),u.email],[tr("تلفن","Phone"),u.phone],[tr("کشور","Country"),u.country],[tr("نوع حساب","Account type"),u.role === "admin" ? tr("مدیر","Administrator") : tr("کاربر","Member")],[tr("پایان دسترسی","Access expires"),expiry]];
  const host = document.querySelector("#profileDetails"); host.replaceChildren();
  rows.forEach(([label,value]) => { const dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value || "—";host.append(dt,dd); });
}
function saveBrowserPreferences(p) {
  (globalThis.ArashStorage?.local || localStorage).setItem("arash-language",p.language);
  (globalThis.ArashStorage?.local || localStorage).setItem(`arash-view-${settingsUser.username}`,p.view);
  const key=`arash-settings-${settingsUser.username}`;
  let old={}; try {old=JSON.parse((globalThis.ArashStorage?.local || localStorage).getItem(key)||"{}");} catch (_) {}
  (globalThis.ArashStorage?.local || localStorage).setItem(key,JSON.stringify({...old,...p,customSymbol:""}));
}
document.querySelector("#settingsLanguage").onclick = () => {
  settingsLang = settingsLang === "fa" ? "en" : "fa";
  preferenceForm.elements.language.value=settingsLang;
  (globalThis.ArashStorage?.local || localStorage).setItem("arash-language",settingsLang);translateSettings();
};
preferenceForm.addEventListener("submit", async event => {
  event.preventDefault();const button=preferenceForm.querySelector("button");button.disabled=true;
  const fields=preferenceForm.elements;
  const priceSource=fields.source.value;
  const preferences={language:fields.language.value,view:fields.view.value,frame:fields.frame.value,
    source:priceSource,sourceManual:priceSource!=="AUTO",market:fields.market.value.trim().toUpperCase(),
    capital:Number(fields.capital.value),risk:Number(fields.risk.value),maxLossPercent:Number(fields.maxLossPercent.value)};
  try {
    const data=await settingsApi("/api/account/settings",{display_name:fields.display_name.value.trim(),preferences});
    settingsUser=data.user;settingsLang=preferences.language;saveBrowserPreferences(preferences);translateSettings();
    showMessage("#preferencesMessage","تنظیمات ذخیره شد؛ با بازگشت به داشبورد اعمال می‌شود.","Preferences saved. Return to the dashboard to use them.");
  } catch (_) {showMessage("#preferencesMessage","ذخیره انجام نشد؛ مقادیر و اتصال را بررسی کنید.","Could not save. Check the values and your connection.",true);}
  finally {button.disabled=false;}
});
passwordForm.addEventListener("submit", async event => {
  event.preventDefault();const fields=passwordForm.elements;
  if (fields.new_password.value!==fields.confirm_new_password.value) {showMessage("#passwordMessage","رمز جدید و تکرار آن یکسان نیستند.","The new passwords do not match.",true);return;}
  const button=passwordForm.querySelector("button");button.disabled=true;
  try {await settingsApi("/api/account/password",{current_password:fields.current_password.value,new_password:fields.new_password.value,confirm_new_password:fields.confirm_new_password.value});passwordForm.reset();showMessage("#passwordMessage","رمز تغییر کرد؛ نشست‌های دیگر بسته شدند.","Password changed. Other sessions have been signed out.");}
  catch (error) {const wrong=error.message==="current_password_incorrect",locked=error.message==="too_many_attempts";showMessage("#passwordMessage",wrong?"رمز فعلی اشتباه است.":locked?"تلاش‌های ناموفق زیاد است؛ ۱۰ دقیقه بعد تلاش کنید.":"تغییر رمز انجام نشد؛ اتصال و مقادیر را بررسی کنید.",wrong?"Current password is incorrect.":locked?"Too many attempts. Try again in 10 minutes.":"Password could not be changed. Check the values and connection.",true);}
  finally {button.disabled=false;}
});
document.querySelector("#enableNotifications").onclick = async () => {
  if (!settingsUser) return;
  if (!("Notification" in window) || !window.isSecureContext) {showMessage("#notificationMessage","اعلان روی این مرورگر یا اتصال قابل استفاده نیست.","Notifications are unavailable in this browser or connection.",true);return;}
  const permission=await Notification.requestPermission();
  (globalThis.ArashStorage?.local || localStorage).setItem(`arash-notify-${settingsUser.username}`,permission==="granted"?"on":"off");
  showMessage("#notificationMessage",permission==="granted"?"اعلان فعال شد.":"مرورگر اجازه اعلان نداد.",permission==="granted"?"Notifications enabled.":"Browser permission was not granted.",permission!=="granted");
};
document.querySelector("#disableNotifications").onclick = () => {if(settingsUser)(globalThis.ArashStorage?.local || localStorage).setItem(`arash-notify-${settingsUser.username}`,"off");showMessage("#notificationMessage","اعلان خاموش شد.","Notifications disabled.");};
translateSettings();
preferenceForm.querySelector("button").disabled=true;
settingsApi("/api/account/settings").then(data => {
  settingsUser=data.user;const p=data.preferences;
  if (data.has_saved_preferences) {settingsLang=p.language;(globalThis.ArashStorage?.local || localStorage).setItem("arash-language",settingsLang);}
  Object.entries(p).forEach(([key,value]) => {const field=preferenceForm.elements[key];if(field)field.type==="checkbox"?field.checked=value:field.value=value;});
  // Match the dashboard's migration of older, implicit venue preferences.
  if(p.sourceManual!==true && p.source===p.market.split(":",1)[0])preferenceForm.elements.source.value="AUTO";
  preferenceForm.elements.language.value=settingsLang;preferenceForm.elements.display_name.value=data.user.display_name;
  translateSettings();preferenceForm.querySelector("button").disabled=false;
}).catch(()=>showMessage("#pageMessage","دریافت اطلاعات حساب انجام نشد؛ صفحه را تازه‌سازی کنید.","Could not load your account. Refresh the page.",true));

const watchlistForm=document.querySelector('#watchlistForm');
const watchlistInput=document.querySelector('#watchlistInput');
const watchlistSubmit=watchlistForm.querySelector('button[type="submit"]');
const watchlistRetry=document.querySelector('#watchlistRetry');
let watchlistLimit=window.ArashTimeframes?.signal_timeframes?.length;
let watchlistLoaded=false,watchlistLoading=false;
async function loadWatchlist(){
  if(watchlistLoaded||watchlistLoading)return;
  watchlistLoading=true;
  watchlistRetry.hidden=true;
  const message=document.querySelector('#watchlistMessage');
  message.className='muted';
  message.textContent=tr('در حال دریافت بازارهای زیر نظر…','Loading monitored markets…');
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),15000);
  try{
    const data=await settingsApi('/api/account/watchlist',null,controller.signal);
    if(Number.isInteger(data.limit)&&data.limit>0)watchlistLimit=data.limit;
    watchlistInput.value=data.markets.filter(item=>item.pinned).map(item=>`${item.symbol} ${item.timeframe}`).join('\n');
    watchlistLoaded=true;
    watchlistInput.disabled=false;
    watchlistSubmit.disabled=false;
    message.textContent='';
  }catch(_){
    showMessage('#watchlistMessage','فهرست دریافت نشد. برای دریافت دوباره تلاش کنید.','Could not load markets. Try loading again.',true);
    watchlistRetry.hidden=false;
  }finally{
    clearTimeout(timeout);
    watchlistLoading=false;
  }
}
watchlistRetry.addEventListener('click',loadWatchlist);
loadWatchlist();
watchlistForm.addEventListener('submit',async event=>{
  event.preventDefault();
  if(!watchlistLoaded||watchlistSubmit.disabled)return;
  watchlistSubmit.disabled=true;
  const markets=watchlistInput.value.split(/\n/).map(x=>x.trim()).filter(Boolean).map(line=>{const [symbol,timeframe]=line.toUpperCase().split(/\s+/);return {symbol,timeframe};});
  try{await settingsApi('/api/account/watchlist',{markets});showMessage('#watchlistMessage','ذخیره شد؛ تحلیل روی سرور ادامه می‌یابد.','Saved. Server analysis continues.');}
  catch(e){
    if(e.message==='analysis_capacity'){
      showMessage('#watchlistMessage','ظرفیت پایش سرور تکمیل است.','Server monitoring capacity reached.',true);
    }else if(e.message==='invalid_watchlist'){
      const faLimit=watchlistLimit?` حداکثر ${watchlistLimit.toLocaleString('fa-IR')} خط وارد کنید.`:'';
      const enLimit=watchlistLimit?` Enter up to ${watchlistLimit} lines.`:'';
      showMessage('#watchlistMessage',`نماد و تایم‌فریم را بررسی کنید.${faLimit}`,`Check each symbol and timeframe.${enLimit}`,true);
    }else{
      showMessage('#watchlistMessage','فهرست ذخیره نشد. اتصال را بررسی کنید.','Could not save the watchlist. Check your connection.',true);
    }
  }
  finally{watchlistSubmit.disabled=false;}
});
