/* Resize the existing chart surface; its data, viewport and signal levels stay mounted. */
(function(root){
  'use strict';
  function attach({chart,button,document:doc=root.document,window:win=root}){
    if(!chart||!button)return null;
    let expanded=false,nativeSeen=false,disposed=false,previousFocus=null;
    const home=button.parentNode,next=button.nextSibling;
    const header=chart.querySelector?.('.chartHeader');
    const external=home&&!chart.contains(button);
    const listeners=[];
    const listen=(target,name,fn)=>{target.addEventListener(name,fn);listeners.push(()=>target.removeEventListener(name,fn));};
    const resize=()=>win.requestAnimationFrame(()=>{if(!disposed)win.dispatchEvent(new win.Event('resize'));});
    function placeControl(inside){
      if(!external||!header)return;
      if(inside)header.append(button);
      else home.insertBefore(button,next?.parentNode===home?next:null);
    }
    function translate(){
      const english=(win.ArashStorage?.local || win.localStorage)?.getItem('arash-language')==='en';
      const fa=expanded?'بازگشت به اندازهٔ عادی':'بزرگ‌کردن چارت';
      const en=expanded?'Restore chart size':'Enlarge chart';
      button.dataset.fa=fa;button.dataset.en=en;button.textContent=english?en:fa;
      button.setAttribute('aria-label',button.textContent);
      button.setAttribute('title',expanded?(english?'Restore size (Esc)':'بازگشت به اندازهٔ عادی (Esc)'):button.textContent);
      button.setAttribute('aria-pressed',String(expanded));
    }
    function collapse(exitNative=true){
      if(!expanded)return;
      expanded=false;chart.classList.remove('chartExpanded');doc.body.classList.remove('chartExpandedPage');
      placeControl(false);
      translate();resize();
      if(exitNative&&doc.fullscreenElement===chart)Promise.resolve(doc.exitFullscreen()).catch(()=>{});
      const focus=previousFocus;previousFocus=null;
      if(focus?.isConnected!==false)focus?.focus?.({preventScroll:true});
    }
    function expand(){
      if(expanded||disposed)return;
      previousFocus=doc.activeElement;expanded=true;
      chart.classList.add('chartExpanded');doc.body.classList.add('chartExpandedPage');
      placeControl(true);
      translate();button.focus({preventScroll:true});resize();
      if(doc.fullscreenEnabled&&typeof chart.requestFullscreen==='function'){
        // Browsers without the Fullscreen API retain the same viewport-sized layout.
        try{Promise.resolve(chart.requestFullscreen()).then(()=>{
          if(!expanded&&doc.fullscreenElement===chart)Promise.resolve(doc.exitFullscreen()).catch(()=>{});
        }).catch(()=>{});}catch(_error){}
      }
    }
    listen(button,'click',()=>expanded?collapse():expand());
    listen(doc,'fullscreenchange',()=>{
      if(doc.fullscreenElement===chart){nativeSeen=true;resize();}
      else if(nativeSeen){nativeSeen=false;collapse(false);}
    });
    listen(doc,'keydown',event=>{
      if(!expanded)return;
      if(event.key==='Escape'){event.preventDefault();collapse();return;}
      if(event.key!=='Tab')return;
      const visible=[...chart.querySelectorAll('button:not([disabled]),a[href],input:not([disabled]),select:not([disabled]),summary,iframe,[tabindex]:not([tabindex="-1"])')]
        .filter(node=>node.getClientRects().length&&!node.closest('[hidden],[inert]'));
      const first=visible[0],last=visible.at(-1);
      if(event.shiftKey&&(doc.activeElement===first||!chart.contains(doc.activeElement))){event.preventDefault();last?.focus();}
      else if(!event.shiftKey&&(doc.activeElement===last||!chart.contains(doc.activeElement))){event.preventDefault();first?.focus();}
    });
    listen(doc,'arash-language-change',translate);translate();
    return {expand,collapse,isExpanded:()=>expanded,destroy(){collapse();disposed=true;for(const remove of listeners)remove();}};
  }
  function install(){
    const doc=root.document;if(!doc)return;
    const button=doc.getElementById('chartSizeToggle');
    if(button&&!button.dataset.chartSizeAttached){
      button.dataset.chartSizeAttached='true';attach({chart:doc.getElementById('marketChart'),button});
    }
  }
  if(typeof module!=='undefined'&&module.exports)module.exports={attach};
  else if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',install,{once:true});
  else install();
})(typeof window==='undefined'?globalThis:window);
