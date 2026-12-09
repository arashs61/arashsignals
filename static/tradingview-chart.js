(function(root) {
  'use strict';
  const SCRIPT='https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';
  // Keep uncommon site analysis intervals explicit; never silently display another interval.
  const INTERVALS=new Set(['1','5','15','30','45','60','120','240','D']);
  function mount({host,symbol,timeframe,language='fa',document:doc=root.document}) {
    let destroyed=false;
    const text=(fa,en)=>language==='en'?en:fa;
    const wrapper=doc.createElement('div');wrapper.className='tradingview-widget-container hostedTradingView';
    const interval=String(timeframe).toUpperCase();
    const link=doc.createElement('a');link.href=`https://www.tradingview.com/chart/?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}`;
    link.target='_blank';link.rel='noopener noreferrer';link.textContent=text('بازکردن همین نماد در TradingView ↗','Open this symbol on TradingView ↗');
    const attribution=doc.createElement('div');attribution.className='tradingview-widget-copyright';attribution.append(link);
    const message=doc.createElement('p');message.className='hostedChartMessage';message.setAttribute('role','status');
    host.replaceChildren(wrapper);
    if(!INTERVALS.has(interval)) {
      message.textContent=text('این بازه در چارت تعبیه‌شده فعال نیست. بازه دیگری انتخاب کنید یا برای همین بازه «چارت تحلیل سایت» را بزنید. بازه تحلیل شما تغییر نکرده است.','This interval is not enabled in the embedded chart. Select another interval or Site analysis chart to keep this interval. Your analysis interval has not changed.');
      wrapper.append(message,attribution);
      return {destroy(){destroyed=true;wrapper.remove();},supported:false};
    }
    const canvas=doc.createElement('div');canvas.className='tradingview-widget-container__widget';
    const script=doc.createElement('script');script.type='text/javascript';script.src=SCRIPT;script.async=true;
    script.textContent=JSON.stringify({autosize:true,symbol,interval,timezone:'Etc/UTC',theme:'dark',style:'1',locale:'en',
      allow_symbol_change:false,hide_volume:true,hide_top_toolbar:false,hide_side_toolbar:false,save_image:false,calendar:false,support_host:'https://www.tradingview.com'});
    script.onerror=()=>{
      if(destroyed)return;
      canvas.replaceChildren();
      message.textContent=text('چارت TradingView بارگذاری نشد. اتصال مرورگر را بررسی کنید؛ می‌توانید نماد را با لینک زیر باز کنید یا چارت را دوباره بارگذاری کنید.','TradingView did not load. Check your browser connection; open the symbol below or reload the chart.');
      canvas.append(message);
    };
    // A script load does not prove that a symbol has live data. Availability stays inside the widget.
    wrapper.append(canvas,attribution,script);
    return {supported:true,destroy(){destroyed=true;script.onerror=null;wrapper.remove();}};
  }
  root.ArashTradingViewChart={mount,intervals:[...INTERVALS]};
})(typeof window!=='undefined'?window:globalThis);
