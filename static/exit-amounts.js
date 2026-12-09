/* Current-capital exit estimates; no account records, approvals or orders. */
(function(root){
'use strict';
const WEIGHTS=Object.freeze([.40,.35,.25]);
const number=value=>value!==null&&value!==undefined&&!(typeof value==='string'&&value.trim()==='')&&typeof value!=='boolean'&&Number.isFinite(Number(value))?Number(value):null;
function format(value,places=8){
 if(typeof value!=='number'||!Number.isFinite(value))return '—';
 const absolute=Math.abs(value);
 if(absolute>0&&absolute<1e-12)return value.toExponential(6);
 const precision=absolute>0&&absolute<10**-places?Math.min(12,Math.max(places,Math.ceil(-Math.log10(absolute))+2)):places;
 return value.toLocaleString('en-US',{maximumFractionDigits:precision});
}
const usd=value=>typeof value==='number'&&Number.isFinite(value)?`${value<0?'−':''}$${Math.abs(value)>0&&Math.abs(value)<1e-6?format(Math.abs(value)):Math.abs(value).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:Math.abs(value)>0&&Math.abs(value)<.01?6:2})}`:'—';
function allocate(lots,step,minLot){
 const total=Math.round(lots/step),minimum=Math.max(1,Math.ceil(minLot/step-1e-9));
 if(!Number.isSafeInteger(total)||!Number.isSafeInteger(minimum)||total<3*minimum||Math.abs(total*step-lots)>Math.max(step*1e-6,Math.abs(lots)*1e-12))return null;
 const ideals=WEIGHTS.map(weight=>weight*total),fixed=new Set();let projected=[];
 for(let pass=0;pass<4;pass++){
  const free=[0,1,2].filter(i=>!fixed.has(i));
  if(!free.length){projected=[minimum,minimum,minimum];break;}
  const shift=(total-fixed.size*minimum-free.reduce((sum,i)=>sum+ideals[i],0))/free.length;
  projected=ideals.map((v,i)=>fixed.has(i)?minimum:v+shift);
  const tooSmall=free.filter(i=>projected[i]<minimum);
  if(!tooSmall.length)break;
  for(const i of tooSmall)fixed.add(i);
 }
 const units=projected.map(v=>Math.max(minimum,Math.floor(v)));
 let left=total-units.reduce((sum,v)=>sum+v,0);
 if(!Number.isSafeInteger(left)||left<0||left>3)return null;
 const order=[0,1,2].sort((a,b)=>(projected[b]-units[b])-(projected[a]-units[a])||a-b);
 for(let i=0;i<left;i++)units[order[i]]++;
 if(units.reduce((a,b)=>a+b,0)!==total||units.some(v=>v<minimum))return null;
 return {total,minimum,units,adjusted:units.some((v,i)=>Math.abs(v/total-WEIGHTS[i])>1e-10)};
}
function describe(input={},lang='fa'){
 const t=(fa,en)=>lang==='en'?en:fa;
 const base={state:'unavailable',entryAuthority:false,recordedBrokerProfit:false,currency:'USD',rows:[],
  title:t('مبلغ و روش خروج با سرمایهٔ انتخابی شما','Exit amounts using your selected capital'),
  reason:'sizing_unavailable',notes:[t('برآورد فرضی با سرمایه و تنظیمات فعلی، بر مبنای Entry ثابت طرح؛ حجم واقعی حساب و Fill بروکر از این جدول مشخص نمی‌شود.','Hypothetical estimates from current capital and settings using the frozen plan Entry; this table does not establish actual account size or broker Fill.')]};
 const sizing=input&&typeof input.sizing==='object'&&input.sizing!==null?input.sizing:null,signal=input?.signal;
 if(!sizing||!signal||!root.ArashRisk?.calculatePosition)return base;
 const required=['account','marginPercent','maxLossPercent','leverage'];
 if(required.some(key=>number(sizing[key])===null)||number(sizing.account)<=0||number(sizing.marginPercent)<=0||number(sizing.marginPercent)>100||number(sizing.maxLossPercent)<=0||number(sizing.maxLossPercent)>10||number(sizing.leverage)<1)return {...base,reason:'invalid_capital_or_limits'};
 const spec=sizing.specification;
 if(!spec||['contractSize','minLot','step','maxLot'].some(key=>!(number(spec[key])>0)))return {...base,reason:'invalid_contract_specification'};
 for(const field of ['spread','slippagePerSide','commissionPerLot','commissionPercent','quoteToUsdRate','manualLots']){
  if(sizing[field]!==undefined&&sizing[field]!==null&&!(typeof sizing[field]==='string'&&sizing[field].trim()==='')){
   if(number(sizing[field])===null||number(sizing[field])<0)return {...base,reason:'invalid_cost_or_quantity'};
  }
 }
 let result;
 try{result=root.ArashRisk.calculatePosition({...sizing,signal,symbol:input.symbol||signal.source_symbol||signal.symbol,targetWeights:[...WEIGHTS]});}
 catch(_){return base;}
 if(!result?.ok)return {...base,reason:result?.error||'sizing_unavailable'};
 if(!result.tradable)return {...base,reason:'below_minimum_position',minimumLot:spec.minLot};
 if(['lots','quantity','marginUsed','stopLoss','exposureUsd'].some(key=>!(number(result[key])>=0))||!Array.isArray(result.targetProfits)||result.targetProfits.length!==3||result.targetProfits.some(v=>number(v)===null))return {...base,reason:'numeric_overflow'};
 const allocation=allocate(result.lots,result.specification.step,result.specification.minLot);
 const costFields=['spread','slippagePerSide','commissionPerLot','commissionPercent'];
 const costsKnown=input.costsDeclared===true&&costFields.every(key=>number(sizing[key])!==null&&number(sizing[key])>=0);
 const common={...base,account:number(sizing.account),marginUsed:result.marginUsed,initialLots:result.lots,baseQuantity:result.quantity,
  entry:number(signal.entry),stop:number(signal.stop),side:String(signal.side).toUpperCase(),symbol:input.symbol||signal.source_symbol||signal.symbol||'',
  targetWeights:[...WEIGHTS],contractConfirmed:input.contractConfirmed===true,costsDeclared:costsKnown,manualWasCapped:result.manualWasCapped===true,
  leverage:number(sizing.leverage),baseUnit:result.specification.unit||t('واحد','units'),allocationAdjusted:allocation?.adjusted===true,contextState:input.contextState||'hypothetical'};
 if(!allocation)return {...common,state:'unsplittable',reason:'three_minimum_tranches_unavailable',notes:[...base.notes,t('حجم فعلی برای سه خروج قانونی با حداقل و گام حجم بروکر کافی نیست. حجم معامله برای ساخت سه TP افزایش داده نشده است؛ تا مشخص‌شدن روش مجاز بروکر، دستور خروج عددی سه‌مرحله‌ای وجود ندارد.','The current position cannot support three legal exits under the broker minimum and step. Its size has not been increased to force three TPs; executable three-stage instructions are unavailable until the broker-supported method is known.')]};
 const rows=[];let used=0,cumulativeGross=0,cumulativeNet=0,cumulativeCost=0;
 for(let i=0;i<3;i++){
  const units=allocation.units[i],fraction=units/allocation.total,remainingBeforeUnits=allocation.total-used;
  used+=units;const remainingUnits=allocation.total-used;
  const price=number(signal[`tp${i+1}`]),exitLots=units*result.specification.step,baseQuantity=exitLots*result.specification.contractSize;
  const conversion=root.ArashRisk.quoteToUsdRate(common.symbol,price,sizing.quoteToUsdRate);
  const grossProfit=(common.side==='LONG'?price-common.entry:common.entry-price)*baseQuantity*conversion;
  const fullTargetNet=(result.targetProfits[i]-(i?result.targetProfits[i-1]:0))/WEIGHTS[i];
  const netProfit=costsKnown?fullTargetNet*fraction:null,cost=costsKnown?grossProfit-netProfit:null;
  const marginReleased=result.marginUsed*fraction,remainingMargin=result.marginUsed*(remainingUnits/allocation.total);
  if([price,exitLots,baseQuantity,conversion,grossProfit,fullTargetNet,marginReleased,remainingMargin].some(v=>!Number.isFinite(v))||conversion<=0)return {...base,reason:'numeric_overflow'};
  cumulativeGross+=grossProfit;if(costsKnown){cumulativeNet+=netProfit;cumulativeCost+=cost;}
  const row={index:i+1,label:`TP${i+1}`,price,exitLots,baseQuantity,initialFraction:fraction,weightPercent:fraction*100,
   remainingBeforeLots:remainingBeforeUnits*result.specification.step,percentOfRemainingToClose:units/remainingBeforeUnits*100,
   remainingLots:remainingUnits*result.specification.step,remainingBaseQuantity:remainingUnits*result.specification.step*result.specification.contractSize,
   marginReleased,remainingMargin,grossProfit,netProfit,cost,cumulativeGrossProfit:cumulativeGross,
   cumulativeNetProfit:costsKnown?cumulativeNet:null,cumulativeCost:costsKnown?cumulativeCost:null,
   allocationCashEstimate:costsKnown?marginReleased+netProfit:null};
  if(Object.values(row).some(v=>typeof v==='number'&&!Number.isFinite(v)))return {...base,reason:'numeric_overflow'};
  rows.push(row);
 }
 const notes=[...base.notes];
 notes.push(t('برای خروج، همان پوزیشن باز را در بروکر انتخاب و با Partial Close / Close Position، مقدار Volume نوشته‌شده را ببندید. این راهنما دستور بازکردن معاملهٔ مخالف نیست.','To exit, select the existing open broker position and use Partial Close / Close Position with the stated Volume. These instructions do not open a separate opposite trade.'));
 if(input.contractConfirmed!==true)notes.push(t('مشخصات قرارداد هنوز توسط شما با بروکر تأیید نشده؛ اعداد فقط برآورد تنظیمات فعلی‌اند.','You have not confirmed these contract specifications against your broker; the figures only estimate current settings.'));
 if(allocation.adjusted)notes.push(t('حجم خروج‌ها برای رعایت حداقل و گام بروکر گرد شده است؛ درصدهای شخصی این جدول ممکن است با ۴۰/۳۵/۲۵ نظری فرق داشته باشند. پروتکل پیگیری سیگنال تغییر نکرده است.','Exit sizes have been rounded to broker minimum/step rules; this personal allocation may differ from theoretical 40/35/25. The signal tracking protocol is unchanged.'));
 if(!costsKnown)notes.push(t('هزینه‌ها کامل اعلام نشده‌اند؛ سود خالص و مجموع Margin و سود نامشخص است. سود ناخالص هزینه، Funding یا Swap را کم نمی‌کند.','Costs are incompletely declared; net profit and margin-plus-profit remain unknown. Gross profit does not subtract costs, Funding or Swap.'));
 else notes.push(t('سود خالص فقط با فرض Spread، Slippage و کمیسیون‌های واردشده است؛ Funding، Swap، تفاوت Fill و کارمزد حداقل هر سفارش در این برآورد لحاظ نشده‌اند.','Net estimates use only the entered Spread, Slippage and commission assumptions; Funding, Swap, Fill differences and per-order minimum fees are excluded.'));
 if(common.manualWasCapped)notes.push(t('حجم دستی طبق سقف ریسک یا Margin کاهش یافته؛ خروج‌ها بر اساس همین حجم نهایی محاسبه شده‌اند.','The manual size was capped by risk or margin limits; exits use that final position size.'));
 if(['ended','closed'].includes(input.contextState))notes.push(t('طرح پایان یافته است؛ این اعداد فقط محاسبهٔ فرضی همان سطوح با سرمایهٔ فعلی‌اند و دستور ورود دوباره نیستند.','The plan has ended; these figures only estimate its levels with current capital and do not instruct re-entry.'));
 else if(input.contextState==='unapproved')notes.push(t('این جدول فقط برآورد خروج از همان معامله است؛ تأیید ورود تازه محسوب نمی‌شود و خروج‌ها فقط برای پوزیشن واقعاً بازشده معنا دارند.','This table only estimates exits from that same trade; it does not approve a fresh entry and applies only to an actually open position.'));
 notes.push(t('Margin آزادشده سود نیست. جمع Margin و سود، وجه قابل‌برداشت حساب را تعیین نمی‌کند؛ وضعیت واقعی بروکر ملاک است.','Released margin is not profit. Margin plus profit does not determine withdrawable account funds; actual broker account conditions apply.'));
 return {...common,state:'ready',reason:'hypothetical_personal_exit_amounts',rows,notes};
}
function render(host,input,lang='fa'){
 if(!host)return null;const view=describe(input,lang),doc=host.ownerDocument,t=(fa,en)=>lang==='en'?en:fa;
 host.classList.add('exitAmounts');host.replaceChildren();host.dataset&&(host.dataset.state=view.state);
 const add=(parent,tag,text,cls)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;parent.append(node);return node;};
 add(host,'h3',view.title);
 if(view.state==='unavailable'){
  add(host,'p',view.reason==='below_minimum_position'?t('حجم قابل‌محاسبه از حداقل بروکر کمتر است؛ مبلغ خروج نمایش داده نمی‌شود.','The calculated position is below the broker minimum; exit amounts are unavailable.'):t('برای محاسبهٔ خروج، سرمایه، سطوح معتبر و مشخصات قرارداد را کامل کنید.','Complete the capital, valid plan levels and contract specifications to calculate exits.'));
  return view;
 }
 add(host,'p',t(`سرمایهٔ انتخابی: ${usd(view.account)} · حجم اولیه: ${format(view.initialLots)} لات / قرارداد · Margin مصرفی تخمینی: ${usd(view.marginUsed)} · مبنای Entry: ${format(view.entry)}`,`Selected capital: ${usd(view.account)} · Initial size: ${format(view.initialLots)} lots/contracts · Estimated used margin: ${usd(view.marginUsed)} · Entry basis: ${format(view.entry)}`),'exitAmountsBasis');
 const ended=['ended','closed'].includes(view.contextState);
 if(ended)add(host,'p',t('این طرح پایان یافته است؛ جدول فقط مقایسهٔ فرضی با سرمایهٔ فعلی است و ورود یا خروج تازه‌ای پیشنهاد نمی‌کند.','This plan has ended; the table is only a hypothetical comparison using current capital and does not propose a fresh entry or exit.'),'exitAmountsContext');
 else if(view.contextState==='unapproved')add(host,'p',t('این جدول صرفاً برآورد خروج از پوزیشن واقعاً بازشده است؛ تأیید ورود تازه نیست و شروط ورود را تغییر نمی‌دهد.','This table only estimates exits from an actually open position; it does not approve a fresh entry or change entry requirements.'),'exitAmountsContext');
 if(view.state==='ready'){
  const cards=add(host,'div',undefined,'exitAmountsCards');
  for(const row of view.rows){
   const card=add(cards,'article',undefined,'exitAmountsCard');
   add(card,'h4',`${row.label} · ${format(row.price)}`);
   add(card,'p',ended?t(`حجم خروج فرضی این مرحله: ${format(row.exitLots)} لات / قرارداد؛ ${format(row.percentOfRemainingToClose,4)}٪ از حجم باقی‌ماندهٔ قبلی.`,`Hypothetical exit size for this stage: ${format(row.exitLots)} lots/contracts; ${format(row.percentOfRemainingToClose,4)}% of the preceding remaining size.`):t(`در صورت رسیدن قیمت و بازبودن همین معامله، ${format(row.exitLots)} لات / قرارداد ببندید؛ ${format(row.percentOfRemainingToClose,4)}٪ از حجم بازِ قبل از همین مرحله.`,`If reached and this same trade is open, close ${format(row.exitLots)} lots/contracts; ${format(row.percentOfRemainingToClose,4)}% of the open size immediately before this stage.`),'exitAmountsAction');
   const list=add(card,'dl');
   const values=[
    [t('سهم از حجم اولیه','Share of initial position'),format(row.weightPercent,4)+'%'],
    [t('مقدار دارایی برای خروج','Base quantity to close'),format(row.baseQuantity)+' '+view.baseUnit],
    [t('سود ناخالص همین مرحله','This stage’s gross profit'),usd(row.grossProfit)],
    [t('سود خالص فرضی همین مرحله','This stage’s assumed net profit'),usd(row.netProfit)],
    [t('جمع سود خالص فرضی تا این TP','Cumulative assumed net profit'),usd(row.cumulativeNetProfit)],
    [t('Margin آزادشدهٔ تخمینی','Estimated margin released'),usd(row.marginReleased)],
    [t('Margin این خروج + سود خالص فرضی','This exit’s margin + assumed net profit'),usd(row.allocationCashEstimate)],
    [t('حجم باقی‌مانده پس از خروج','Size remaining after exit'),`${format(row.remainingLots)} ${t('لات / قرارداد','lots/contracts')}`],
    [t('Margin باقی‌ماندهٔ تخمینی','Estimated remaining margin'),usd(row.remainingMargin)]];
   for(const [label,value] of values){add(list,'dt',label);add(list,'dd',value);}
  }
 }
 for(const note of view.notes)add(host,'p',note,'exitAmountsNote');
 return view;
}
const api={describe,render};root.ArashExitAmounts=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
