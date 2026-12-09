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
