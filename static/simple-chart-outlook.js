/* Fresh, source-bound simple chart outlook. Never grants entry permission. */
(function(root){'use strict';
function build(input){
 const {engine:e={}, candles=[], symbol='', timeframe='', seconds:s, now, market={}, current={}, exact, mode}=input;
 const number=x=>typeof x==='number'&&Number.isFinite(x);
 const frame=x=>String(x||'').toUpperCase().replace(/M$/,'').replace(/^1D$/,'D');
 const same=(x,y)=>String(x||'').toUpperCase()===String(y||'').toUpperCase();
 const bar=e.last_closed_time, m=e.ml||{}, f=e.price_forecast||{}, c=e.candidate||{};
 const closed=candles.filter(x=>number(x.time)&&number(x.close)&&number(x.low)&&number(x.high)&&x.low>0&&x.low<=x.close&&x.close<=x.high&&x.time+s<=now);
 const anchor=closed.at(-1), source=Boolean(e.source_id&&e.source_id===market.history_source_id&&e.provider_key&&e.provider_key===market.provider_key);
 const fresh=Boolean(exact&&e.exact===true&&source&&number(s)&&s>0&&number(bar)&&now>=bar+s&&now<bar+2*s&&current.analysisFresh===true);
 const chartFresh=Boolean(fresh&&mode==='site'&&anchor?.time===bar);
 const result={fresh,chartFresh,action:fresh&&['buy','sell','manage'].includes(current.state)?current.state:'wait',detail:fresh?current.detail:'',bar,provider:market.provider_key||'',direction:null,probability:null,projection:null,plan:null,shortTrend:null,broadTrend:null,support:null,resistance:null};
 const trend=n=>{const a=closed.slice(-n);if(a.length<n)return null;const move=a.at(-1).close-a[0].close;const avg=a.reduce((sum,x)=>sum+x.high-x.low,0)/a.length;return move>avg?'up':move< -avg?'down':'flat';};
 if(chartFresh){
   result.shortTrend=trend(8);result.broadTrend=trend(40);
   const bars=closed.slice(-48), price=anchor.close, lows=[],highs=[];
   for(let i=1;i<bars.length-1;i++){const a=bars[i-1],b=bars[i],d=bars[i+1];if(b.low<=a.low&&b.low<=d.low&&b.low<price)lows.push(b.low);if(b.high>=a.high&&b.high>=d.high&&b.high>price)highs.push(b.high);}
   result.support=lows.length?Math.max(...lows):null;result.resistance=highs.length?Math.min(...highs):null;
 }
 if(!fresh)return result;
 const probabilities=[m.probability_long,m.probability_short,m.probability_wait];
 const idx=m.signal==='LONG'?0:m.signal==='SHORT'?1:-1;
 if(m.available===true&&m.approved===true&&m.gates?.validation===true&&m.last_candle_time===bar&&idx>=0
    &&probabilities.every(x=>number(x)&&x>=0&&x<=1)&&Math.abs(probabilities.reduce((a,b)=>a+b,0)-1)<.02
    &&probabilities.every((x,i)=>i===idx||x<probabilities[idx])){
   result.direction=m.signal;result.probability=probabilities[idx];result.horizon=m.prediction_horizon_bars;
 }
 const keys=['entry','stop','tp1','tp2','tp3'];
 const context=same(c.source_symbol||c.symbol,symbol)&&frame(c.timeframe)===frame(timeframe)&&c.data_provider===e.provider_key&&c.data_exact===true&&c.signal_time===bar+s;
 const geometry=keys.every(k=>number(c[k])&&c[k]>0)&&(c.side==='LONG'?c.stop<c.entry&&c.entry<c.tp1&&c.tp1<=c.tp2&&c.tp2<=c.tp3:c.side==='SHORT'&&c.stop>c.entry&&c.entry>c.tp1&&c.tp1>=c.tp2&&c.tp2>=c.tp3);
 if(context&&geometry&&(!result.direction||result.direction===c.side)&&e.sources_consistent===true&&e.confirmation_history_complete===true)result.plan={side:c.side,...Object.fromEntries(keys.map(k=>[k,c[k]]))};
 if(!chartFresh||!result.direction||f.available!==true||!same(f.symbol,symbol)||frame(f.timeframe)!==frame(timeframe)||f.as_of_bar!==bar)return result;
 const sign=result.direction==='LONG'?1:-1;
 const options=(Array.isArray(f.horizons)?f.horizons:[]).filter(h=>h.available===true&&h.validated_for_research_use===true
   &&[3,6].includes(h.horizon_bars)&&h.horizon_seconds===h.horizon_bars*s&&number(h.point_price)&&h.point_price>0
   &&number(h.low)&&number(h.high)&&h.low>0&&h.low<=h.point_price&&h.point_price<=h.high
   &&sign*(h.point_price-anchor.close)>0);
 options.sort((a,b)=>Math.abs(a.horizon_bars-(result.horizon||3))-Math.abs(b.horizon_bars-(result.horizon||3))||a.horizon_bars-b.horizon_bars);
 const h=options[0];if(h)result.projection={side:result.direction,bar,price:anchor.close,target:h.point_price,low:h.low,high:h.high,bars:h.horizon_bars,seconds:s,points:Array.from({length:h.horizon_bars+1},(_,i)=>({time:bar+i*s,value:anchor.close+(h.point_price-anchor.close)*i/h.horizon_bars}))};
 return result;
}
function render(view,opts){
 const {document:doc,chart,lang,format,mode,symbol,timeframe}=opts;
 const t=(fa,en)=>lang==='en'?en:fa, price=x=>Number.isFinite(x)?format(x):'—';
 let host=doc.querySelector('#simpleChartOutlook');
 if(!host){const chartPanel=doc.querySelector('#marketChart');if(!chartPanel)return;host=doc.createElement('section');host.id='simpleChartOutlook';host.className='panel simpleChartOutlook';host.setAttribute('aria-label','Market outlook');chartPanel.after(host);}
 const p=view.projection;
 const key=JSON.stringify([lang,symbol,timeframe,mode,view]);
 if(host.dataset.renderKey!==key){
   host.dataset.renderKey=key;host.dataset.state=view.action;host.dir=lang==='en'?'ltr':'rtl';host.replaceChildren();
   const add=(tag,txt,cls='')=>{const el=doc.createElement(tag);el.className=cls;el.textContent=txt;host.append(el);return el;};
   const direction=x=>x==='LONG'?t('صعودی','upward'):x==='SHORT'?t('نزولی','downward'):t('نامشخص','unclear');
   const trend=x=>x==='up'?t('صعودی','rising'):x==='down'?t('نزولی','falling'):x==='flat'?t('خنثی','flat'):'—';
   const side=x=>x==='LONG'?'BUY':'SELL';
   add('h2',t('تحلیل ساده و مسیر احتمالی قیمت','Simple analysis and likely price direction'));
   const state={buy:t('BUY — ورود تأیید شده','BUY — entry confirmed'),sell:t('SELL — ورود تأیید شده','SELL — entry confirmed'),manage:t('پیگیری معامله قبلی؛ ورود تازه نیست','Manage existing plan; no new entry'),wait:t('WAIT — فعلاً ورود نکنید','WAIT — no new entry')};
   add('strong',state[view.action],'outlookAction');
   if(!view.fresh){add('p',t('داده و تحلیل تازه و هم‌منبع هنوز تأیید نشده است. تا آن زمان مسیر پیش‌بینی نمایش داده نمی‌شود.','Fresh, source-matched analysis is not verified yet. No projection is shown.')); }
   else {
     if(view.chartFresh){
       add('p',t('روند کوتاه‌مدت (۸ کندل): ','Short-term trend (8 bars): ')+trend(view.shortTrend)+' · '+t('روند گسترده‌تر همین تایم‌فریم (۴۰ کندل): ','Broader trend on this timeframe (40 bars): ')+trend(view.broadTrend));
       add('p',t('حمایت نزدیک: ','Nearby support: ')+price(view.support)+' · '+t('مقاومت نزدیک: ','Nearby resistance: ')+price(view.resistance));
     }
     if(view.direction){add('p',t('گرایش محتمل‌تر: ','Higher-probability bias: ')+direction(view.direction)+' · '+t('برآورد مدل جهت: ','Direction model estimate: ')+Math.round(view.probability*100)+'%'+(Number.isInteger(view.horizon)&&view.horizon>0?' · '+view.horizon+t(' کندل آینده',' future bars'):'')+t(' (نه احتمال سود معامله)',' (not trade win probability)'));}
     else add('p',t('مدل هنوز جهت قابل اتکایی تأیید نکرده است.','The model has not confirmed a reliable direction.'));
     if(view.detail)add('p',view.detail);
     if(view.plan){
       const a=view.plan;
       add('p',t('طرح فنی فعلی: ','Current technical plan: ')+side(a.side)+' · '+t('ورود احتمالی: ','Potential entry: ')+price(a.entry)+' · SL: '+price(a.stop)+' · TP1: '+price(a.tp1)+' · TP2: '+price(a.tp2)+' · TP3: '+price(a.tp3),'outlookLevels');
       add('p',t('فقط پس از تأیید نهایی موتور و شرایط ورود؛ رسیدن به قیمت ورود به تنهایی کافی نیست. عبور قیمت از حد ضرر در جهت مخالف، طرح را نقض می‌کند.','Only after final engine and entry confirmation; touching the entry alone is insufficient. Moving past the stop against the trade invalidates the plan.'));
     }
     if(p)add('p',t('خط‌چین روی چارت: ','Dashed chart line: ')+price(p.target)+' · '+p.bars+t(' کندل آینده؛ محدوده برآوردی ',' future bars; estimated range ')+price(p.low)+' – '+price(p.high)+t('؛ فقط برآورد قیمت انتهای بازه، نه مسیر واقعی کندل‌ها.','; endpoint estimate only, not the actual candle path.'));
     else add('p',mode==='tradingview'?t('مسیر مدل روی چارت داخلی سایت قابل نمایش است، نه چارت تعبیه‌شده TradingView.','Projection can be displayed on the native site chart, not the embedded TradingView chart.'):t('فعلاً پیش‌بینی قیمت معتبر و هم‌جهت برای رسم خط‌چین وجود ندارد.','No validated, aligned price forecast is available to plot.'));
     add('small',t('منبع: ','Source: ')+view.provider+' · '+t('زمان بسته‌شدن کندل تحلیل: ','Analysis candle close: ')+new Date((view.bar+opts.seconds)*1000).toISOString()+' · '+t('تحلیل احتمالی؛ بدون تضمین سود.','Probabilistic analysis; no profit guarantee.'));
   }
 }
 const old=render.overlay;
 const chartKey=p&&chart?JSON.stringify([symbol,timeframe,p]):null;
 if(old?.chart===chart&&old?.key===chartKey)return;
 if(old?.chart===chart&&old?.series){try{chart.removeSeries(old.series);}catch(_){}}
 render.overlay=null;
 if(chartKey&&chart){
   try{const series=chart.addLineSeries({color:p.side==='LONG'?'#34d399':'#fb7185',lineWidth:3,lineStyle:2,priceLineVisible:false,lastValueVisible:false,crosshairMarkerVisible:false,title:'Forecast'});series.setData(p.points);render.overlay={chart,key:chartKey,series};}
   catch(_){addUnavailable();}
 }
 function addUnavailable(){const note=doc.createElement('p');note.textContent=t('نمایش خط پیش‌بینی روی این چارت ممکن نشد.','Projection could not be drawn on this chart.');host.append(note);}
}
const api={build,render};if(typeof module==='object'&&module.exports)module.exports=api;root.ArashSimpleChartOutlook=api;
})(typeof window!=='undefined'?window:globalThis);
