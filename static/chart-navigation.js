(function(root) {
  'use strict';
  const LIVE_RIGHT_OFFSET=12;

  function closestIndex(candles,timestamp) {
    let from=0,to=candles.length-1;
    while(from<to){
      const middle=Math.floor((from+to)/2);
      if(Number(candles[middle].time)<timestamp)from=middle+1;
      else to=middle;
    }
    if(from>0&&timestamp-Number(candles[from-1].time)<Number(candles[from].time)-timestamp)return from-1;
    return from;
  }

  // Indices can shift when history grows or the provider replaces its window.
  // Use a visible candle as the anchor when possible, otherwise the closest
  // available date. A faraway shared candle can have a different index shift.
  function rebaseRange(range, previous, next) {
    if(!range||!previous.length||!next.length)return null;
    const first=Math.max(0,Math.floor(range.from));
    const last=Math.min(previous.length-1,Math.ceil(range.to));
    const middle=(range.from+range.to)/2;
    const anchor=Math.max(0,Math.min(previous.length-1,Math.round(middle)));
    const indices=new Map(next.map((bar,index)=>[Number(bar.time),index]));
    let best=null;
    for(let index=first;index<=last;index++){
      const replacement=indices.get(Number(previous[index].time));
      if(replacement!==undefined&&(!best||Math.abs(index-middle)<Math.abs(best.index-middle))){
        best={index,replacement};
      }
    }
    const offset=best?best.replacement-best.index:closestIndex(next,Number(previous[anchor].time))-anchor;
    const width=range.to-range.from;
    const nextFrom=range.from+offset,nextTo=range.to+offset;
    if(nextTo<0)return {from:0,to:width};
    if(nextFrom>next.length-1)return {from:next.length-1-width,to:next.length-1};
    return {from:nextFrom,to:nextTo};
  }

  function liveRange(range,previous,next){
    if(!range||!previous.length||!next.length)return null;
    const width=range.to-range.from;
    const offset=range.to-(previous.length-1);
    const right=offset>=0&&offset<width?offset:LIVE_RIGHT_OFFSET;
    const to=next.length-1+right;
    return {from:to-width,to};
  }
  const interactionOptions={
    handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:true},
    handleScale:{mouseWheel:true,pinch:true,axisPressedMouseMove:{time:true,price:true},axisDoubleClickReset:{time:true,price:true}},
    kineticScroll:{mouse:true,touch:true}
  };
  function attach({host,chart,series,getCandles,document:doc=root.document}) {
    let detached=false,destroyed=false;
    const removers=[],scale=series.priceScale(),time=chart.timeScale();
    const buttons={free:doc.getElementById('chartFreeMove'),auto:doc.getElementById('chartAutoScale'),live:doc.getElementById('chartGoLive')};
    function listen(target,event,handler,options){
      if(!target)return;
      target.addEventListener(event,handler,options);
      removers.push(()=>target.removeEventListener(event,handler,options));
    }
    function render(){
      if(destroyed)return;
      const automatic=scale.options().autoScale;
      if(buttons.free)buttons.free.setAttribute('aria-pressed',String(!automatic));
      if(buttons.auto)buttons.auto.setAttribute('aria-pressed',String(automatic));
      if(buttons.live)buttons.live.dataset.detached=String(detached);
    }
    function detach(){
      detached=true;
      time.applyOptions({shiftVisibleRangeOnNewBar:false});
    }
    function setAuto(value){scale.applyOptions({autoScale:value});render();}
    function goLive(initial=false){
      const length=getCandles().length;if(!length)return;
      const current=time.getVisibleLogicalRange();
      const width=!initial&&current?Math.max(10,current.to-current.from):Math.min(125,length)+LIVE_RIGHT_OFFSET;
      detached=false;
      time.applyOptions({shiftVisibleRangeOnNewBar:true,rightOffset:LIVE_RIGHT_OFFSET});
      scale.applyOptions({autoScale:true});
      const to=length-1+LIVE_RIGHT_OFFSET;
      time.setVisibleLogicalRange({from:to-width,to});
      render();
    }
    listen(host,'pointerdown',event=>{
      if(event.pointerType==='mouse'&&event.button!==0)return;
      const box=host.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top;
      detach();
      // Freeze the fitted price range before the chart receives the drag,
      // making vertical dragging work immediately as well as horizontal drag.
      if(x>=0&&x<box.width-chart.priceScale('right').width()&&y>=0&&y<box.height-time.height())setAuto(false);
    },{capture:true});
    listen(host,'wheel',()=>{detach();render();},{capture:true,passive:true});
    listen(host,'pointerup',()=>setTimeout(render,0));
    listen(host,'dblclick',()=>setTimeout(render,0));
    listen(buttons.free,'click',()=>{detach();setAuto(false);});
    listen(buttons.auto,'click',()=>setAuto(true));
    listen(buttons.live,'click',()=>goLive());
    for(const button of Object.values(buttons))if(button)button.disabled=false;
    const hint=doc.getElementById('chartInteractionHint');
    function translate(){
      const english=(root.ArashStorage?.local || root.localStorage)?.getItem('arash-language')==='en';
      for(const button of Object.values(buttons))if(button)button.textContent=english?button.dataset.en:button.dataset.fa;
      if(hint)hint.textContent=english?'Drag: move · Mouse wheel: zoom · Drag price axis: vertical scale':'کشیدن چارت: جابه‌جایی · چرخ ماوس: زوم · کشیدن محور قیمت: تغییر مقیاس عمودی';
    }
    listen(doc,'arash-language-change',translate);translate();goLive(true);
    return {
      preserveDataUpdate(previous,next,write,force=false){
        const current=time.getVisibleLogicalRange();
        const range=detached||force?rebaseRange(current,previous,next):liveRange(current,previous,next);
        write();
        const after=time.getVisibleLogicalRange();
        if(range&&(!after||Math.abs(after.from-range.from)>1e-6||Math.abs(after.to-range.to)>1e-6)){
          time.setVisibleLogicalRange(range);
        }
        render();
      },
      goLive,
      focusRange(range){detach();scale.applyOptions({autoScale:true});time.setVisibleLogicalRange(range);render();},
      destroy(){destroyed=true;for(const remove of removers)remove();for(const b of Object.values(buttons))if(b)b.disabled=true;}
    };
  }
  const api={attach,rebaseRange,interactionOptions};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.ArashChartNavigation=api;
})(typeof window==='undefined'?globalThis:window);
