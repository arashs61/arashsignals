/* Authenticated document routes share existing controls and their handlers. */
(function(root){
'use strict';
const pages={
 '/intelligence':['پایش هوشمند بازار','Market intelligence','مدل، آزمون مستقل و ریسک خبر','Models, held-out evaluation and news risk'],
 '/dashboard':['چارت و سیگنال','Chart & signal','نماد و بازه را انتخاب کنید؛ وضعیت ورود و سطوح همین طرح را بخوانید.','Choose a market and timeframe, then check this plan’s entry status and levels.'],
 '/analysis':['دلیل نتیجه','Why this result','دلیل تأیید یا انتظار، نظر مدل و وضعیت دادهٔ همین نماد.','Why entry is approved or pending, model evidence and data status for this market.'],
 '/position':['محاسبهٔ حجم و ریسک','Position size & risk','سرمایه، هزینه و مشخصات حساب خود را تنظیم کنید.','Set your capital, costs and account contract specifications.'],
 '/trade':['ثبت معامله و نتیجهٔ من','Log my trade & result','فقط معامله‌ای را ثبت کنید که خودتان در کارگزار انجام داده‌اید.','Record a trade you actually made with your broker.'],
 '/reports':['پیگیری سایت','Site tracking','نتیجهٔ پیگیری خودکارِ سیگنال‌ها و طرح‌های تأییدنشده؛ زمان‌ها UTC هستند.','Automatic tracking of signals and unconfirmed plans. Times use UTC.'],
 '/account-history':['معاملات ثبت‌شدهٔ من','My logged trades','نتیجه‌هایی که خودتان از حساب کارگزار ثبت کرده‌اید؛ زمان‌ها UTC هستند.','Results you entered from your broker account. Times use UTC.'],
 '/backtests':['Backtest تاریخی','Historical backtests','آزمون یک روش روی گذشته، با هزینه‌ها و دادهٔ همان بازار.','Test a method on historical data with the costs of that market.'],
 '/recommendations':['پیشنهاد میم‌کوین‌ها','Meme coin ideas','بررسی نامزدهای معامله در صفحه‌ای مستقل.','Screen trade candidates on a separate page.'],
 '/research':['قواعد پژوهشی','Research rules','روش‌های پژوهشی و محدودیت‌های آن‌ها.','Research methods and their limitations.'],
 '/guide':['راهنمای سادهٔ سایت','Website guide','معنی وضعیت‌ها و مسیر انجام هر کار.','Understand the statuses and where to perform each task.'],
 '/settings':['تنظیمات حساب','Account settings','تنظیمات شخصی و تغییر رمز عبور.','Your preferences and password.']
};
const marketPaths=new Set(['/dashboard','/analysis','/position','/trade','/guide']);
const lang=()=>{
 const sessionLanguage=root.document?.documentElement?.dataset?.arashLanguage;
 if(sessionLanguage==='en'||sessionLanguage==='fa')return sessionLanguage;
 try{return (root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en'?'en':'fa';}
 catch(_){return root.document?.documentElement?.lang==='en'?'en':'fa';}
};
const path=()=>pages[root.location?.pathname]?root.location.pathname:'/dashboard';
function label(node,fa,en){node.dataset.fa=fa;node.dataset.en=en;node.textContent=lang()==='en'?en:fa;}
function context(){
 const doc=root.document,q=new URLSearchParams(root.location?.search||'');
 const symbol=typeof root.selectedChartSymbol==='function'?root.selectedChartSymbol():doc.querySelector(path()==='/backtests'?'#backtestSymbol':'#historySymbol')?.value||q.get('market')||q.get('symbol')||'';
 const frame=doc.querySelector('.timeframes .active')?.dataset.frame||doc.querySelector('#intelFrame')?.value||doc.querySelector(path()==='/backtests'?'#backtestFrame':'#historyFrame')?.value||q.get('timeframe')||'30';
 return {symbol,timeframe:frame};
}
function link(destination){const c=context(),q=new URLSearchParams();if(c.symbol){q.set('market',c.symbol);q.set('symbol',c.symbol);}q.set('timeframe',c.timeframe);return destination+'?'+q;}
function installNavigation(role){
 const doc=root.document,header=doc.querySelector('.topbar');if(!header||path()==='/dashboard')return;
 let menu=doc.querySelector('#workspaceMenu');
 if(!menu){
  menu=doc.createElement('div');menu.id='workspaceMenu';menu.className='workspaceMenu';
  const summary=doc.createElement('button');summary.type='button';summary.setAttribute('aria-expanded','false');summary.setAttribute('aria-controls','workspaceTools');label(summary,'ابزارها و راهنما','Tools & help');menu.append(summary);
  const nav=doc.createElement('nav');nav.className='workspaceMenuItems';nav.id='workspaceTools';nav.hidden=true;nav.setAttribute('aria-label','Site sections');
  for(const url of ['/backtests','/guide']){
   const text=pages[url],a=doc.createElement('a');a.href=link(url);a.dataset.workspacePath=url;label(a,text[0],text[1]);a.addEventListener('click',()=>a.href=link(url));nav.append(a);
  }
  menu.append(nav);header.insertBefore(menu,header.children[1]||null);
  const positionMenu=()=>{
   if(!menu.open)return;
   const anchor=summary.getBoundingClientRect(),width=Math.min(360,doc.documentElement.clientWidth-28);
   nav.style.position='fixed';nav.style.width=width+'px';nav.style.right='auto';
   nav.style.left=Math.max(14,Math.min(anchor.left,doc.documentElement.clientWidth-width-14))+'px';
   nav.style.top=(anchor.bottom+8)+'px';nav.style.maxHeight=Math.max(120,Math.min(root.innerHeight*.7,root.innerHeight-anchor.bottom-24))+'px';
  };
  const setOpen=open=>{menu.open=open;nav.hidden=!open;summary.setAttribute('aria-expanded',String(open));if(open)positionMenu();};
  summary.addEventListener('click',()=>setOpen(!menu.open));root.addEventListener('resize',positionMenu);
  root.addEventListener('scroll',positionMenu,{passive:true});
  doc.addEventListener('click',event=>{if(!menu.contains(event.target))setOpen(false);});
  doc.addEventListener('keydown',event=>{if(event.key==='Escape'&&menu.open){setOpen(false);summary.focus();}});
 }
 const administrator=role==='admin'||doc.querySelector('#adminLink:not(.hidden)')||root.location?.pathname==='/admin';
 if(administrator&&!menu.querySelector('[data-workspace-admin]')){
  const a=doc.createElement('a');a.href='/admin';a.dataset.workspaceAdmin='true';label(a,'مدیریت سایت','Site administration');menu.querySelector('nav').append(a);
 }
 for(const a of header.querySelectorAll('.userBox > a, nav > a, .helpButton'))if(!a.closest('#workspaceMenu')&&!a.closest('#primaryNavigation'))a.hidden=true;
 if(!doc.querySelector('#primaryNavigation')){
  const nav=doc.createElement('nav');nav.id='primaryNavigation';nav.className='primaryNavigation';nav.setAttribute('aria-label','Main navigation');
  const groups=[['/dashboard','چارت','Chart',['/analysis','/position','/trade','/guide']],['/intelligence','پایش بازار','Markets',['/recommendations']],['/reports','سوابق','History',['/account-history','/backtests','/research']],['/settings','حساب من','Account',[]]];
  for(const [url,fa,en,related] of groups){const a=doc.createElement('a');a.href=link(url);a.dataset.workspacePath=url;label(a,fa,en);if(path()===url||related.includes(path()))a.setAttribute('aria-current','page');a.addEventListener('click',()=>a.href=link(url));nav.append(a);}header.after(nav);
 }
 installSectionLinks();
}
function installSectionLinks(){
 const doc=root.document,p=path();if(doc.querySelector('#sectionNavigation'))return;
 const groups=[['/reports','/account-history'],['/intelligence','/recommendations'],['/backtests','/research']];
 const group=groups.find(g=>g.includes(p));if(!group)return;
 const nav=doc.createElement('nav');nav.id='sectionNavigation';nav.className='sectionNavigation';
 for(const url of group){const a=doc.createElement('a');a.href=link(url);label(a,pages[url][0],pages[url][1]);if(url===p)a.setAttribute('aria-current','page');a.addEventListener('click',()=>a.href=link(url));nav.append(a);}
 const main=doc.querySelector('main');if(main)main.prepend(nav);
}
function updateHint(engine){
 const node=root.document.querySelector('#simpleDecisionHint');if(!node)return;
 const reason=engine?.reason;
 node.textContent=engine?.state==='ready'?'':root.ArashGuidance?.reason(reason,lang())||'';
 node.hidden=!node.textContent;
}
function pageHeader(){
 const doc=root.document,main=doc.querySelector('main'),copy=pages[path()];
 let heading=doc.querySelector('#workspaceHeading');
 if(!heading){heading=doc.createElement('header');heading.id='workspaceHeading';heading.className='workspaceHeading';const h=doc.createElement('h1'),p=doc.createElement('p');heading.append(h,p);main.prepend(heading);}
 label(heading.querySelector('h1'),copy[0],copy[1]);label(heading.querySelector('p'),copy[2],copy[3]);
 doc.title=copy[lang()==='en'?1:0]+' | Arash AI';
 doc.documentElement.dataset.faTitle=copy[0]+' | Arash AI';doc.querySelector('title').dataset.en=copy[1]+' | Arash AI';
 return heading;
}
function park(){let node=root.document.querySelector('#workspaceInactive');if(!node){node=root.document.createElement('div');node.id='workspaceInactive';node.hidden=true;node.inert=true;node.setAttribute('aria-hidden','true');root.document.body.append(node);}return node;}
function styleDecisionLinks(nav){
 const copy={'/analysis':['دلیل این نتیجه','Why this result'],'/position':['محاسبهٔ حجم معامله','Calculate trade size'],'/trade':['ثبت معاملهٔ من','Log my trade']};
 nav.setAttribute('aria-label','پیوندهای مرتبط با طرح');
 Object.assign(nav.style,{display:'flex',flexWrap:'wrap',alignItems:'center',gap:'12px',direction:'rtl',margin:'12px 0 20px'});
 for(const a of nav.querySelectorAll('a')){
  const path=new URL(a.href,root.location.href).pathname,words=copy[path];
  if(words)label(a,...words);
  Object.assign(a.style,{display:'inline-flex',alignItems:'center',justifyContent:'center',minHeight:'40px',padding:'8px 13px',border:'1px solid #3a485d',borderRadius:'9px',background:'#0c1621',fontSize:'13px',lineHeight:'1.7',whiteSpace:'normal',textAlign:'center'});
  a.style.setProperty('color','#f4cb85','important');
  a.style.setProperty('text-decoration','none','important');
 }
}
function installDashboardDecisionLinks(){
 const doc=root.document,card=doc.querySelector('#finalDecisionBox');if(!card)return;
 let actions=doc.querySelector('#dashboardDecisionLinks');if(actions){styleDecisionLinks(actions);return;}
 actions=doc.createElement('nav');actions.id='dashboardDecisionLinks';actions.className='workspaceQuickLinks';actions.setAttribute('aria-label','پیوندهای مرتبط با طرح');
 for(const [url,fa,en] of [['/analysis','دلیل این نتیجه','Why this result'],['/position','محاسبهٔ حجم معامله','Calculate trade size'],['/trade','ثبت معاملهٔ من','Log my trade']]){
  const a=doc.createElement('a');label(a,fa,en);a.href=link(url);a.addEventListener('click',()=>a.href=link(url));actions.append(a);
 }
 styleDecisionLinks(actions);
 const first=card.children[0];if(first)first.after(actions);else card.prepend(actions);
}
function installMarketPages(){
 if(path()==='/dashboard'){root.document.body.classList.add('classicReady18');installDashboardDecisionLinks();return;}
 const doc=root.document,main=doc.querySelector('main');if(!main||!marketPaths.has(path()))return;
 doc.body.classList.add('layeredWorkspace');doc.body.dataset.workspacePage=path().slice(1);
 const clock=doc.querySelector('#marketClockBar');
 if(clock&&!clock.closest('details')){const details=doc.createElement('details');details.className='marketClockDetails';const summary=doc.createElement('summary');label(summary,'ساعت بازار و سشن‌ها','Market clock & sessions');clock.before(details);details.append(summary,clock);}
 const inactive=park(),card=doc.querySelector('#finalDecisionBox'),analysis=doc.querySelector('#analysisDetails'),risk=doc.querySelector('#positionDetails'),tracking=doc.querySelector('#trackingDetails');
 // Move the existing inputs, preserving validation, preferences and listeners.
 const account=doc.createElement('section');account.className='accountRiskControls panel';
 for(const id of ['capital','risk','maxLossPercent']){const node=doc.querySelector('#'+id)?.closest('label');if(node)account.append(node);}risk?.prepend(account);
 const calculator=doc.querySelector('.calculatorPanel');if(calculator){calculator.classList.remove('advancedOnly');risk?.append(calculator);}
 for(const node of risk?.querySelectorAll('.advancedOnly')||[])node.classList.remove('advancedOnly');
 const diagnostics=doc.querySelector('#dataSourcesPanel')||doc.querySelector('.dataSourcesPanel');if(diagnostics)analysis?.append(diagnostics);
 const explanations=doc.createElement('section');explanations.className='panel detailedAssessment';
 const h=doc.createElement('h2');label(h,'دلیل تصمیم برای این طرح','Decision evidence for this plan');explanations.append(h);
 for(const id of ['finalDecisionReason','signalTechnicalExplanation','signalModelExplanation','signalExternalExplanation','signalAnalysisTime','signalTrackingMeaning','signalTimeZone','signalCheckedAt']){const n=doc.querySelector('#'+id);if(n)explanations.append(n);}analysis?.prepend(explanations);
 const advanced=doc.createElement('details');advanced.className='technicalDrawer';
 const advancedTitle=doc.createElement('summary');label(advancedTitle,'اعداد و جزئیات تخصصی','Numbers & technical details');advanced.append(advancedTitle);
 for(const child of [...(analysis?.children||[])])if(child!==explanations&&child.tagName!=='SUMMARY')advanced.append(child);
 analysis?.append(advanced);
 let guide=doc.querySelector('.helpContent');
 if(path()==='/guide'){
  guide=doc.createElement('section');guide.className='helpContent';
  const items=[
   ['از کجا شروع کنم؟','Where do I start?','در «چارت» نماد و بازه را انتخاب کنید. اول وضعیت ورود و زمان اعتبار را بخوانید، سپس سطوح Entry، SL و TP را بررسی کنید.','On Chart, choose a market and timeframe. Read entry status and expiry first, then review Entry, SL and TP.','/dashboard'],
   ['سیگنال با تحلیل چه فرقی دارد؟','Signal or analysis?','تحلیل، جهت احتمالی است و می‌تواند تغییر کند. فقط پیام تأیید ورود، سیگنال جدید است. طرح تأییدنشده یا پایان‌یافته برای ورود تازه نیست.','Analysis is a possible direction and can change. Only an entry confirmation is a new signal. Unconfirmed or expired plans are not new entries.','/analysis'],
   ['مهلت ورود تمام شده؛ معامله هم بسته شده؟','Does entry expiry close a trade?','خیر. مهلت ورود فقط فرصت ورود جدید است. وضعیت باز یا بستهٔ پیگیری جداست و نتیجهٔ واقعی را باید در حساب کارگزار ببینید.','No. Entry expiry ends the new-entry window. Tracking status is separate; check your broker for the actual position.','/reports'],
   ['من معامله کرده‌ام؛ چطور ثبت کنم؟','How do I log a trade I made?','از «ثبت معاملهٔ من» استفاده کنید. این دکمه سفارش ارسال نمی‌کند؛ معامله و نتیجه‌ای را ثبت می‌کند که خودتان در کارگزار انجام داده‌اید.','Use Log my trade. It sends no order; it records a position and result you actually made with your broker.','/trade'],
   ['هوش مصنوعی چه می‌کند؟','What does AI do?','مدل محلی در تأیید ورود نقش دارد. خبرها ریسک را غربال می‌کنند؛ نظر سرویس بیرونی توضیح تکمیلی است. دقت ۸۰٪ و سود تضمین نشده‌اند.','Local ML gates entry. Headlines screen risk; the external service adds commentary. Neither 80% accuracy nor profit is guaranteed.','/intelligence']];
  for(const [fa,en,bodyFa,bodyEn,url] of items){const section=doc.createElement('section'),h=doc.createElement('h3'),p=doc.createElement('p'),a=doc.createElement('a');label(h,fa,en);label(p,bodyFa,bodyEn);label(a,'بازکردن این بخش','Open this section');a.href=link(url);section.append(h,p,a);guide.append(section);}
 }
 const allowed=new Set([doc.querySelector('.controls'),doc.querySelector('.timeframeAnalysis')]);
 if(path()==='/dashboard')allowed.add(card);
 if(path()==='/analysis'&&card){const identity=doc.querySelector('#signalIdentity');if(identity){const copy=doc.createElement('p');copy.className='analysisScope';label(copy,'توضیحات زیر برای نماد و بازهٔ انتخاب‌شده است. وضعیت ورود و زمان اعتبار را در چارت ببینید.','These explanations belong to the selected market and timeframe. See Chart for entry status and expiry.');analysis?.prepend(copy);}}
 if(path()==='/dashboard'){const chart=doc.querySelector('#marketChart');allowed.add(chart);if(chart&&card)chart.after(card);}
 if(path()==='/analysis')allowed.add(analysis);
 if(path()==='/position')allowed.add(risk);
 if(path()==='/trade')allowed.add(tracking);
 if(path()==='/guide'){allowed.clear();if(guide){guide.classList.add('guidePageContent','panel');main.append(guide);allowed.add(guide);}}
 for(const node of [...main.children])if(!allowed.has(node)&&node.id!=='sectionNavigation')inactive.append(node);
 for(const node of [analysis,risk,tracking])if(node){node.open=true;node.classList.add('workspaceSection');}
 // Keep just two timestamp fields on the chart; the entry banner is always visible.
 for(const id of ['signalOpenedAt','signalClosedAt']){const n=doc.querySelector('#'+id)?.parentElement;if(n)analysis?.querySelector('.detailedAssessment')?.append(n);}
 pageHeader();installNavigation();
 if(card){const hint=doc.createElement('p');hint.id='simpleDecisionHint';hint.className='simpleDecisionHint';card.querySelector('.unifiedAssessment')?.append(hint);const note=doc.createElement('p');note.className='trackingScopeNote';label(note,'وضعیت «باز / بسته» از پیگیری شبیه‌سازی‌شدهٔ سایت است؛ حساب کارگزار به سایت متصل نیست.','Open / closed is the site’s simulated tracking status; your broker account is not connected.');card.append(note);}
 if(path()!=='/guide'){
  const dashboard=path()==='/dashboard',actionsId=dashboard?'dashboardDecisionLinks':'workspaceQuickLinks';
  let actions=doc.querySelector('#'+actionsId);
  if(!actions){
   actions=doc.createElement('nav');actions.id=actionsId;actions.className='workspaceQuickLinks';actions.setAttribute('aria-label','پیوندهای مرتبط با طرح');
   for(const url of (dashboard?['/analysis','/position','/trade']:['/dashboard']))if(url!==path()){
    const a=doc.createElement('a');const short={'/analysis':['دلیل این نتیجه','Why this result'],'/position':['محاسبهٔ حجم معامله','Calculate trade size'],'/trade':['ثبت معاملهٔ من','Log my trade']};label(a,...(short[url]||pages[url].slice(0,2)));a.href=link(url);a.addEventListener('click',()=>a.href=link(url));actions.append(a);
   }
   if(dashboard&&card){const first=card.children[0];if(first)first.after(actions);else card.prepend(actions);}
   else main.append(actions);
  }
 }
}
function installReportPages(){
 const doc=root.document,p=path();if(!['/reports','/account-history','/backtests','/research'].includes(p))return;
 const main=doc.querySelector('main'),inactive=park();doc.body.classList.add('layeredReports');doc.body.dataset.workspacePage=p.slice(1);
 const filters=doc.querySelector('#historyFilters')?.parentElement,pager=doc.querySelector('.pager');
 if(filters&&pager)filters.append(pager);
 const allowed=new Set(p==='/backtests'?[doc.querySelector('#backtest')]:p==='/research'?[doc.querySelector('#videoStudy')]:[filters,doc.querySelector(p==='/reports'?'#paper':'#actual')]);
 for(const node of [...main.children])if(!allowed.has(node)&&node.id!=='sectionNavigation')inactive.append(node);
 if(p==='/account-history'){const label=doc.querySelector('#historySource')?.closest('label');if(label)inactive.append(label);}
 pageHeader();installNavigation();
}
function translate(){for(const n of root.document.querySelectorAll('#workspaceMenu [data-fa], #primaryNavigation [data-fa], #sectionNavigation [data-fa], #workspaceHeading [data-fa], .workspaceQuickLinks [data-fa], .technicalDrawer > summary[data-fa], .guidePageContent [data-fa], .marketClockDetails > summary[data-fa]'))label(n,n.dataset.fa,n.dataset.en);if(root.document.querySelector('#workspaceHeading'))pageHeader();}
const api={updateHint,pages,path,link,installNavigation,installMarketPages,installReportPages,needsMarket:()=>path()!=='/guide'};
root.ArashWorkspace=api;
if(root.document&&path()==='/dashboard'){const sheet=root.document.querySelector('link[href*="workspace.css"]');if(sheet)sheet.disabled=true;}
if(typeof module==='object'&&module.exports)module.exports=api;
else {root.document.addEventListener('DOMContentLoaded',()=>{
 installNavigation();
 if(!marketPaths.has(root.location.pathname)&&typeof root.fetch==='function')root.fetch('/api/me',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(data=>{if(data?.user?.role==='admin')installNavigation('admin');}).catch(()=>{});
});root.document.addEventListener('arash-language-change',translate);}
})(typeof window==='undefined'?globalThis:window);
