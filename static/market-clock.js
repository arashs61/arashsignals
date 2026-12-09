(() => {
  const sessions = [
    { id:'sydney', fa:'سیدنی', en:'Sydney', zone:'Australia/Sydney', start:8*60, end:17*60 },
    { id:'tokyo', fa:'توکیو', en:'Tokyo', zone:'Asia/Tokyo', start:9*60, end:18*60 },
    { id:'london', fa:'لندن', en:'London', zone:'Europe/London', start:8*60, end:17*60 },
    { id:'newyork', fa:'نیویورک', en:'New York', zone:'America/New_York', start:8*60, end:17*60 }
  ];
  const formatters = new Map();
  let schedule = null, scheduleKey = '';
  const lang = () => window.ArashI18n?.language?.() === 'en' ? 'en' : 'fa';
  const tr = (fa,en) => lang() === 'en' ? en : fa;
  const formatter = zone => {
    if (!formatters.has(zone)) formatters.set(zone,new Intl.DateTimeFormat('en-US',{timeZone:zone,weekday:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}));
    return formatters.get(zone);
  };
  function zoned(date,zone){
    const p=Object.fromEntries(formatter(zone).formatToParts(date).filter(x=>x.type!=='literal').map(x=>[x.type,x.value]));
    return { weekday:p.weekday, minute:Number(p.hour)*60+Number(p.minute) };
  }
  const weekdayOpen = day => !['Sat','Sun'].includes(day);
  const sessionOpen = (date,s) => { const z=zoned(date,s.zone); return weekdayOpen(z.weekday)&&z.minute>=s.start&&z.minute<s.end; };
  function fxOpen(date){
    const z=zoned(date,'America/New_York');
    if(z.weekday==='Sat') return false;
    if(z.weekday==='Sun') return z.minute>=17*60;
    if(z.weekday==='Fri') return z.minute<17*60;
    return true;
  }
  function usCashOpen(date){ const z=zoned(date,'America/New_York'); return weekdayOpen(z.weekday)&&z.minute>=570&&z.minute<960; }
  function nextChange(from,predicate,wantState=null){
    const initial=predicate(from), wanted=wantState===null?!initial:wantState;
    let low=new Date(from), high=null;
    for(let i=1;i<=8*24*4;i++){ const probe=new Date(from.getTime()+i*15*60000); if(predicate(probe)===wanted){high=probe;break;} low=probe; }
    if(!high) return null;
    while(high-low>60000){ const mid=new Date((high.getTime()+low.getTime())/2); if(predicate(mid)===wanted) high=mid; else low=mid; }
    return high;
  }
  function nextSessionStart(now,s){
    let cursor=now;
    if(sessionOpen(cursor,s)){ const close=nextChange(cursor,d=>sessionOpen(d,s),false); if(!close)return null; cursor=new Date(close.getTime()+60000); }
    return nextChange(cursor,d=>sessionOpen(d,s),true);
  }
  function assetClass(symbol=''){
    const s=symbol.toUpperCase();
    if(/BINANCE|BYBIT|COINBASE|USDT|BTC|ETH|SOL|XRP|DOGE|ADA|BNB/.test(s)) return 'crypto';
    if(/NASDAQ|NDX|SPX|SP500|DJI|DOW|US30|US100/.test(s)) return 'index';
    if(/XAU|XAG|WTI|BRENT|USOIL|UKOIL/.test(s)) return 'cfd';
    return 'fx';
  }
  function buildSchedule(now,ctx){
    const active=sessions.filter(s=>sessionOpen(now,s));
    const endings=active.map(s=>({s,at:nextChange(now,d=>sessionOpen(d,s),false)})).filter(x=>x.at);
    const starts=sessions.map(s=>({s,at:nextSessionStart(now,s)})).filter(x=>x.at).sort((a,b)=>a.at-b.at);
    const kind=assetClass(ctx.symbol), marketPredicate=kind==='index'?usCashOpen:fxOpen;
    const marketOpen=kind==='crypto'?true:marketPredicate(now);
    const marketTransition=kind==='crypto'?null:nextChange(now,marketPredicate,!marketOpen);
    return { active,endings,starts,kind,marketOpen,marketTransition };
  }
  const pad=n=>String(n).padStart(2,'0');
  function duration(ms){
    if(!Number.isFinite(ms)||ms<0)return '—';
    const total=Math.max(0,Math.floor(ms/1000)),d=Math.floor(total/86400),h=Math.floor(total%86400/3600),m=Math.floor(total%3600/60),s=total%60;
    return `${d?`${d}${tr('ر','d')} `:''}${pad(h)}:${pad(m)}:${pad(s)}`;
  }
  function candleRemaining(timeframe,now){
    const table={1:60,5:300,15:900,30:1800,45:2700,60:3600,120:7200,240:14400,480:28800,960:57600,D:86400,'2D':172800,'3D':259200,'4D':345600,'16D':1382400};
    const seconds=table[String(timeframe).toUpperCase()]||300, epoch=Math.floor(now.getTime()/1000);
    return (seconds-epoch%seconds)*1000;
  }
  function set(id,value,state=''){
    const el=document.getElementById(id); if(!el)return; el.textContent=value;
    const box=el.closest('.marketClockItem'); if(box){box.classList.remove('good','warn','bad');if(state)box.classList.add(state);}
  }
  function render(){
    const ctx=window.ArashMarketClockContext?.()||{symbol:'',timeframe:'5',lastDataAt:0,exact:false};
    const now=new Date(), key=`${ctx.symbol}|${Math.floor(now.getTime()/60000)}`;
    if(!schedule||scheduleKey!==key){schedule=buildSchedule(now,ctx);scheduleKey=key;}
    const local=new Intl.DateTimeFormat(lang()==='en'?'en-GB':'fa-IR',{hour:'2-digit',minute:'2-digit',second:'2-digit'}).format(now);
    const utc=new Intl.DateTimeFormat('en-GB',{timeZone:'UTC',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(now);
    set('marketLocalTime',local); set('marketUtcTime',`${utc} UTC`);
    const names=schedule.active.map(s=>lang()==='en'?s.en:s.fa);
    const overlap=schedule.active.some(s=>s.id==='london')&&schedule.active.some(s=>s.id==='newyork');
    set('marketSessions',names.length?`${overlap?'⚡ ':''}${names.join(' + ')}`:tr('بین سشن‌های اصلی','Between major sessions'),names.length?'good':'warn');
    const ending=schedule.endings.sort((a,b)=>a.at-b.at)[0];
    set('sessionCloseCountdown',ending?`${duration(ending.at-now)} · ${lang()==='en'?ending.s.en:ending.s.fa}`:'—',ending?'good':'warn');
    const next=schedule.starts[0];
    set('nextSessionCountdown',next?`${lang()==='en'?next.s.en:next.s.fa} · ${duration(next.at-now)}`:'—');
    if(schedule.kind==='crypto') set('marketState',tr('بازار ۲۴/۷ باز','24/7 market open'),'good');
    else set('marketState',schedule.marketOpen?`${tr('باز · بسته‌شدن در','Open · closes in')} ${duration(schedule.marketTransition-now)}`:`${tr('بسته · بازشدن در','Closed · opens in')} ${duration(schedule.marketTransition-now)}`,schedule.marketOpen?'good':'bad');
    set('marketCandleClose',duration(candleRemaining(ctx.timeframe,now)));
    const age=ctx.lastDataAt?now.getTime()-ctx.lastDataAt:Infinity, stale=age>30000;
    const quoteAge=ctx.lastDataAt?`${duration(age)} ${tr('قبل','ago')}${ctx.exact?'':` · ${tr('نیازمند بررسی','needs review')}`}`:tr('هنوز دریافت نشده','Not received yet');
    set('marketQuoteAge',`${ctx.displayMode==='tradingview'?tr('دادهٔ تحلیل سایت: ','Site analysis data: '):''}${quoteAge}`,ctx.lastDataAt?(stale?'bad':ctx.exact?'good':'warn'):'bad');
    const note=document.getElementById('marketScheduleNote');
    if(note){
      const scheduleText=schedule.kind==='crypto'?tr('رمزارز ۲۴/۷ است؛ سشن‌ها فقط دوره‌های نقدشوندگی جهانی را نشان می‌دهند.','Crypto trades 24/7; sessions indicate global liquidity periods only.') : schedule.kind==='cfd'?tr('ساعات فلزات، نفت و CFD تقریبی است؛ ساعت دقیق توقف روزانه را در مشخصات کارگزار بررسی کنید.','Metals, oil and CFD hours are approximate; verify the daily pause with your broker.') : schedule.kind==='index'?tr('زمان شاخص بر اساس بازار نقدی آمریکا است؛ ساعات CFD کارگزار می‌تواند متفاوت باشد.','Index time follows the US cash market; broker CFD hours may differ.') : tr('زمان بازار ارز بر پایه هفته معاملاتی نیویورک محاسبه شده است.','FX hours follow the New York trading week.');
      const sourceText=ctx.displayMode==='tradingview'?tr('سن قیمت مربوط به آخرین دادهٔ تحلیل سایت است؛ تازگی و تأخیر چارت TradingView را داخل همان چارت ببینید.','Quote age refers to the latest site analysis data; check TradingView chart freshness and delays inside its chart.'):'';
      note.textContent=`${scheduleText} ${sourceText} ${tr('این نوار فقط راهنمای زمان و تازگی داده است و سیگنال خرید یا فروش محسوب نمی‌شود.','This bar only explains timing and data freshness; it is not a buy or sell signal.')}`;
    }
  }
  function openHelp(){
    if(window.ArashWorkspace){location.href=window.ArashWorkspace.link('/guide');return;}
    const dialog=document.getElementById('helpDialog');
    if(!dialog)return;
    if(!dialog.open) dialog.showModal();
    requestAnimationFrame(()=>document.getElementById('marketClockHelpSection')?.scrollIntoView({behavior:'smooth',block:'start'}));
  }
  function boot(){
    render();
    setInterval(render,1000);
    document.getElementById('marketClockHelp')?.addEventListener('click',openHelp);
    document.addEventListener('arash-language-change',()=>{scheduleKey='';render();});
  }
  document.readyState==='loading'?document.addEventListener('DOMContentLoaded',boot):boot();
})();
