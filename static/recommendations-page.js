'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
(function(){
  const button=document.querySelector('#ideasLanguage');
  let language='fa';
  try{language=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';}catch(_){}
  function apply(){
    const en=language==='en';
    document.documentElement.lang=en?'en':'fa';document.documentElement.dir=en?'ltr':'rtl';
    document.documentElement.dataset.arashLanguage=language;
    document.body.classList.toggle('languageEn',en);button.textContent=en?'فارسی':'English';
    document.querySelectorAll('[data-fa][data-en]').forEach(node=>node.textContent=en?node.dataset.en:node.dataset.fa);
    document.title=en?'Meme coin trade ideas | Arash AI':'پیشنهاد میم‌کوین | Arash AI';
    document.dispatchEvent(new CustomEvent('arash-language-change'));
  }
  button.addEventListener('click',()=>{language=language==='en'?'fa':'en';try{(globalThis.ArashStorage?.local || localStorage).setItem('arash-language',language);}catch(_){}apply();});
  apply();
})();
