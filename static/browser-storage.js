/* Browser preferences remain usable when storage is blocked or full. */
(function(root){
'use strict';
if(root.ArashStorage)return;
function createStore(name){
 const values=new Map();
 function remember(key,value){
  values.set(key,value);
  if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;
 }
 const api={
  getItem(key){
   key=String(key);
   if(name==='localStorage'&&key==='arash-language'){
    const language=root.document?.documentElement?.dataset?.arashLanguage;
    if(language==='fa'||language==='en')return language;
   }
   if(values.has(key))return values.get(key);
   try{const value=root[name]?.getItem(key)??null;remember(key,value);return value;}catch(_){return null;}
  },
  setItem(key,value){
   key=String(key);value=String(value);remember(key,value);
   try{if(root[name]){root[name].setItem(key,value);return true;}}catch(_){}
   return false;
  },
  removeItem(key){
   key=String(key);remember(key,null);
   if(name==='localStorage'&&key==='arash-language'&&root.document?.documentElement)delete root.document.documentElement.dataset.arashLanguage;
   try{if(root[name]){root[name].removeItem(key);return true;}}catch(_){}
   return false;
  },
  clear(){
   for(const key of values.keys())remember(key,null);
   if(name==='localStorage'&&root.document?.documentElement)delete root.document.documentElement.dataset.arashLanguage;
   try{if(root[name]){root[name].clear();return true;}}catch(_){}
   return false;
  },
  receive(key,value){
   if(key===null)values.clear();else remember(String(key),value===null?null:String(value));
   if(name==='localStorage'&&root.document?.documentElement&&(key===null||key==='arash-language'&&value!=='fa'&&value!=='en'))delete root.document.documentElement.dataset.arashLanguage;
  }
 };
 return api;
}
const api={local:createStore('localStorage'),session:createStore('sessionStorage')};
root.ArashStorage=api;
root.addEventListener?.('storage',event=>{
 try{if(event.storageArea===root.localStorage)api.local.receive(event.key,event.newValue);}catch(_){}
});
if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
