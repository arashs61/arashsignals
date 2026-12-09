(function(root) {
  'use strict';
  const MAX_BARS=12000;
  const PROVIDERS=new Set(['BINANCE','BYBIT','OKX','KUCOIN','KRAKEN','COINBASE','TWELVEDATA','OANDA']);
  const identity=c=>[c?.symbol,c?.timeframe,c?.provider_key,c?.history_source_id].join('|');
  function validBar(b) {
    return b && Number.isInteger(b.time) && b.time>0 &&
      ['open','high','low','close','volume'].every(k=>Number.isFinite(b[k])) &&
      Math.min(b.open,b.high,b.low,b.close)>0 && b.volume>=0 &&
      b.low<=Math.min(b.open,b.close) && b.high>=Math.max(b.open,b.close);
  }
  // The latest REST window is authoritative. Only retain the older prefix;
  // never resurrect missing/revised candles inside that current window.
  function mergeLive(previous,latest,maximum=MAX_BARS) {
    if(!latest.length)return previous.slice();
    return [...previous.filter(b=>b.time<latest[0].time),...latest].slice(-maximum);
  }
  function mergeOlder(current,older,maximum=MAX_BARS) {
    if(!current.length)return [];
    if(current.length>=maximum)return current.slice(-maximum);
    const unique=new Map();
    for(const bar of older)if(validBar(bar)&&bar.time<current[0].time)unique.set(bar.time,bar);
    return [...unique.values()].sort((a,b)=>a.time-b.time)
      .slice(-(maximum-current.length))
      .concat(current).slice(-maximum);
  }
  function sameBar(left,right) {
    return left===right || left.time===right.time && left.open===right.open &&
      left.high===right.high && left.low===right.low && left.close===right.close && left.volume===right.volume;
  }
  function updateSeries(series,previous,next,navigation,{sourceChanged=false}={}) {
    const last=previous.length-1;
    if(!sourceChanged && last>=0 && next.length>=previous.length &&
        next[last].time===previous[last].time &&
        previous.every((bar,index)=>index===last || sameBar(bar,next[index]))) {
      if(!sameBar(previous[last],next[last]))series.update(next[last]);
      for(let index=last+1;index<next.length;index++)series.update(next[index]);
      return;
    }
    const replace=()=>series.setData(next);
    if(navigation)navigation.preserveDataUpdate(previous,next,replace);
    else replace();
  }
  function attach({host,chart,getContext,getCandles,prepend,document:doc=root.document,
                   fetch:fetcher=root.fetch.bind(root),clock=()=>Date.now(),
                   schedule=root.setTimeout.bind(root),cancel=root.clearTimeout.bind(root)}) {
    const status=doc.getElementById('chartHistoryStatus'),button=doc.getElementById('chartLoadOlder');
    const time=chart.timeScale(),removers=[];
    let active=identity(getContext()),revision=0,destroyed=false,pending=null;
    let debounce=null,wakeup=null,lastGesture=-Infinity,retryAt=0,paused=false,message='';
    const english=()=>(root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en';
    const text=(fa,en)=>english()?en:fa;
    function listen(target,name,fn,options){
      if(!target)return;
      target.addEventListener(name,fn,options);removers.push(()=>target.removeEventListener(name,fn,options));
    }
    function eligible(){const c=getContext();return PROVIDERS.has(c.provider_key)&&/^[a-f0-9]{64}$/.test(c.history_source_id||'')&&getCandles().length>0;}
    function explanation(code){
      const messages={
        loading:['در حال دریافت کندل‌های قدیمی‌تر از همان منبع…','Loading older candles from the same source…'],
        local_daily_quota:['سقف روزانه دریافت داده در برنامه پر شده؛ پس از بازنشانی سهمیه دوباره تلاش کنید.','The configured daily data quota is exhausted. Retry after the quota resets.'],
        rate_limit:['سهمیه منبع داده محدود شده است؛ پس از رفع محدودیت، دکمه دریافت را دوباره بزنید.','The data source quota is limited. Retry with the button after the limit resets.'],
        history_throttled:['برای حفظ سهمیه منبع، کمی صبر کنید و دوباره دریافت را بزنید.','To conserve the source quota, wait briefly before requesting more.'],
        history_busy:['درخواست دیگری در حال اجراست؛ کمی بعد دوباره دریافت را بزنید.','Another request is running. Retry shortly.'],
        no_older_history:['منبع فعلی کندل قدیمی‌تری برنگرداند؛ دریافت خودکار متوقف شد.','This source returned no older candles. Automatic history loading paused.'],
        provider_history_limit:['به محدودیت تاریخچه این منبع رسیده‌اید.','The history limit of this source has been reached.'],
        history_source_changed:['منبع یا تنظیمات آن تغییر کرده؛ منتظر به‌روزرسانی چارت بمانید.','The source or its settings changed. Wait for the chart to refresh.'],
        authentication:['کلید منبع پذیرفته نشد؛ مدیر تنظیمات منبع را بررسی کند.','The source rejected its key. Ask the administrator to check data settings.'],
        entitlement:['حساب این منبع به تاریخچه درخواستی دسترسی ندارد.','This source account does not have access to the requested history.'],
        unsupported_provider:['این منبع برای دریافت تاریخچه فعال نیست.','History access for this source is not enabled.'],
        unsupported_market:['منبع برای این نماد تاریخچه ندارد.','This source does not provide history for this symbol.'],
        timeout:['دریافت تاریخچه طول کشید؛ کمی بعد دوباره دریافت را بزنید.','History retrieval timed out. Retry shortly.'],
        history_time_budget:['زمان مجاز دریافت تاریخچه تمام شد؛ کمی بعد دوباره دریافت را بزنید.','The history request time limit was reached. Retry shortly.'],
        partial_history:['بخشی از تاریخچه دریافت شد؛ برای ادامه، دوباره دریافت را بزنید.','Some history was received. Use the button to continue.'],
        unauthorized:['نشست شما پایان یافته؛ دوباره وارد حساب شوید.','Your session expired. Sign in again.'],
        failed:['دریافت تاریخچه کامل نشد؛ اتصال و دسترسی منبع را بررسی و دوباره تلاش کنید.','History could not be loaded. Check source access and connection, then retry.']
      };
      const pair=messages[code]||messages.failed;return text(...pair);
    }
    function render(){
      if(destroyed)return;
      const candles=getCandles(),remaining=Math.max(0,Math.ceil((retryAt-clock())/1000)),full=candles.length>=MAX_BARS;
      if(button){
        button.disabled=Boolean(pending)||remaining>0||full||!eligible();
        button.textContent=pending?text('در حال دریافت…','Loading…'):remaining?
          text(`دریافت مجدد (${remaining} ثانیه)`,`Retry (${remaining}s)`):text('کندل‌های قدیمی‌تر','Older candles');
      }
      if(status){
        const count=candles.length.toLocaleString(english()?'en-US':'fa-IR');
        const oldest=candles.length?new Date(candles[0].time*1000).toISOString().slice(0,16).replace('T',' '):'—';
        const detail=pending?explanation('loading'):full?text('سقف نمایش ۱۲٬۰۰۰ کندل است.','Display limit: 12,000 candles.'):
          !eligible()?text('پس از دریافت داده مستقیم، تاریخچه فعال می‌شود.','History will be available when direct data loads.'):
          message?explanation(message):text('برای دریافت تاریخچه بیشتر، چارت را به چپ بکشید یا دکمه را بزنید.','Drag left or use the button to load more history.');
        status.textContent=text(`${count} کندل · قدیمی‌ترین: ${oldest} UTC · ${detail}`,`${count} candles · Oldest: ${oldest} UTC · ${detail}`);
      }
      cancel(wakeup);wakeup=null;
      if(remaining>0)wakeup=schedule(render,Math.min(1000,retryAt-clock()));
    }
    function sync(){
      const next=identity(getContext());
      if(next!==active){
        active=next;revision++;pending?.abort();pending=null;
        cancel(debounce);debounce=null;paused=false;message='';retryAt=0;lastGesture=-Infinity;
      }
      render();
    }
    async function load(manual=true){
      sync();
      if(destroyed||pending||!eligible()||getCandles().length>=MAX_BARS||clock()<retryAt||(!manual&&paused))return;
      const context={...getContext()},version=revision,requestIdentity=identity(context);
      const before=getCandles()[0].time,limit=Math.min(300,MAX_BARS-getCandles().length);
      const controller=new AbortController();pending=controller;message='';render();
      let timedOut=false;
      const timeout=schedule(()=>{timedOut=true;controller.abort();},18000);
      try{
        const query=new URLSearchParams({symbol:context.symbol,timeframe:context.timeframe,
          provider:context.provider_key,source_id:context.history_source_id,before,limit});
        const response=await fetcher(`/api/candles/history?${query}`,{cache:'no-store',signal:controller.signal});
        const data=await response.json();
        if(timedOut)throw {code:'timeout'};
        if(destroyed||version!==revision||requestIdentity!==identity(getContext()))return;
        if(!response.ok)throw {code:response.status===401?'unauthorized':data.error,retry:data.retry_after};
        if(identity(data)!==requestIdentity||Number(data.before)!==before||!Array.isArray(data.candles)||!data.candles.every(validBar))throw {code:'history_source_changed'};
        const older=data.candles.filter(b=>b.time<before);
        if(older.length)prepend(older);
        const warnings=Array.isArray(data.warnings)?data.warnings:[];
        message=warnings.includes('rate_limit')?'rate_limit':warnings[0]||data.reason||(!older.length?'no_older_history':'');
        if(message==='history_time_budget'&&older.length)message='partial_history';
        paused=!older.length||data.has_more===false||Boolean(warnings.length);
        const delay=paused?Math.max(60,Number(data.retry_after)||0):Number(data.retry_after)||0;
        retryAt=clock()+Math.min(300,Math.max(0,delay))*1000;
      }catch(error){
        if(destroyed||version!==revision||requestIdentity!==identity(getContext()))return;
        message=timedOut?'timeout':error.code||'failed';paused=true;
        retryAt=clock()+Math.min(300,Math.max(2,Number(error.retry)||20))*1000;
      }finally{
        cancel(timeout);
        if(pending===controller){pending=null;render();}
      }
    }
    function rangeChanged(range){
      // Initial fit, setData, resize and live updates must not consume quota.
      if(destroyed||pending||paused||!range||range.from>40||clock()-lastGesture>2000)return;
      cancel(debounce);debounce=schedule(()=>{debounce=null;void load(false);},200);
    }
    function gesture(){lastGesture=clock();}
    listen(host,'pointerdown',gesture,{capture:true});
    listen(host,'pointermove',event=>{if(event.buttons||event.pointerType==='touch')gesture();},{capture:true,passive:true});
    listen(host,'wheel',gesture,{capture:true,passive:true});
    listen(button,'click',()=>{void load(true);});
    listen(doc,'arash-language-change',render);
    time.subscribeVisibleLogicalRangeChange(rangeChanged);
    render();
    return {load,sync,destroy(){
      destroyed=true;revision++;pending?.abort();pending=null;cancel(debounce);cancel(wakeup);
      time.unsubscribeVisibleLogicalRangeChange(rangeChanged);for(const remove of removers)remove();
      if(button)button.disabled=true;
    }};
  }
  const api={MAX_BARS,mergeLive,mergeOlder,updateSeries,attach};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.ArashChartHistory=api;
})(typeof window==='undefined'?globalThis:window);
