(function(root){
  'use strict';
  function levels(price){
    price=Number(price);
    if(!Number.isFinite(price)||price<=0)return null;
    // Preserve the reference's $5 spacing for larger dollar-priced markets;
    // use a proportional spacing for FX/small prices so every level is positive.
    const step=price>=50?5:10**Math.floor(Math.log10(price*.001));
    const digits=Math.min(10,Math.max(2,-Math.floor(Math.log10(step))+1));
    return {step,digits,rows:Array.from({length:15},(_,index)=>({
      value:price+(7-index)*step,offset:7-index,state:index===7?'current':index<7?'above':'below'
    }))};
  }
  function render({price,exact,language,document:doc=root.document}){
    const host=doc.getElementById('priceLadder'),list=doc.getElementById('priceLadderRows');
    if(!host||!list)return;
    const en=language==='en',model=levels(price),state=model?(exact?'direct':'saved'):'unavailable';
    // Keep the DOM stable while the current price has not changed.
    const key=JSON.stringify([price,exact,en]);if(host.dataset.renderKey===key)return;
    host.dataset.renderKey=key;host.dataset.state=state;
    const format=value=>Number(value).toLocaleString('en-US',{minimumFractionDigits:model?.digits||2,maximumFractionDigits:model?.digits||2});
    const step=doc.getElementById('priceLadderStep'),note=doc.getElementById('priceLadderNote');
    if(step)step.textContent=model?(en?'Step: ':'گام: ')+format(model.step):en?'Waiting for price':'در انتظار قیمت';
    if(note)note.textContent=!model?(en?'Waiting for the selected market data.':'در انتظار دادهٔ بازار انتخابی.'):
      !exact?(en?'Reference levels from saved data; not a live quote.':'سطوح مرجع از دادهٔ ذخیره‌شده؛ قیمت زنده نیست.'):
      en?'Reference levels around the latest received price; not an order book.':'سطوح مرجع اطراف آخرین قیمت دریافتی؛ دفتر سفارش نیست.';
    list.replaceChildren(...Array.from({length:15},(_,index)=>{
      const level=model?.rows[index],row=doc.createElement('p'),label=doc.createElement('span'),value=doc.createElement('b');
      row.className=level?.state||'';
      label.textContent=level?.offset===0?(en?'Price':'قیمت'):level?(level.offset>0?'+':'−')+Math.abs(level.offset):'—';
      value.textContent=level?format(level.value):'—';
      row.append(label,value);return row;
    }));
  }
  const api={levels,render};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ArashPriceLadder=api;
})(typeof window==='undefined'?globalThis:window);
