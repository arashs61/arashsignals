(function(root){'use strict';
function evidence(ml,news,lang='fa'){
 const en=lang==='en',q=ml?.validation?.quality_target||{},pct=n=>Number.isFinite(n)?(100*n).toFixed(1)+'%':'—';
 const models={boosting:en?'Boosting':'Boosting',logistic:en?'Logistic regression':'Logistic Regression',ensemble:en?'Ensemble':'Ensemble'};
 const lines=[en?'Selected model: '+(models[ml?.selected_model]||'Not selected yet'):'مدل منتخب: '+(models[ml?.selected_model]||'هنوز انتخاب نشده')];
 lines.push(en?`Held-out directional hits: ${pct(q.observed_rate)} across ${q.samples||0} forecasts; statistical interval ${pct(q.lower_95)}–${pct(q.upper_95)}.`:`Directional Accuracy در Out-of-Sample Test: ${pct(q.observed_rate)} از ${q.samples||0} پیش‌بینی؛ بازه آماری ${pct(q.lower_95)} تا ${pct(q.upper_95)}.`);
 const validationSamples=ml?.validation?.samples;
 if(Number.isSafeInteger(validationSamples)&&validationSamples>0&&Number(q.samples||0)===0)
  lines.push(en?`Validation contains ${validationSamples} test examples; zero eligible forecasts does not mean zero test examples.`:`${validationSamples} نمونهٔ Validation موجود است؛ صفر پیش‌بینی واجد شرایط به معنی نبود دادهٔ آزمون نیست.`);
 lines.push(q.supported?(en?'80% audit screen passed; future accuracy and trade profits remain unproven.':'شرط آزمون ۸۰٪ برقرار است؛ دقت آینده و سود معاملات تضمین نشده است.'):(en?'80% target is not supported by this audit. No quality approval.':'هدف ۸۰٪ با این آزمون پشتیبانی نشده؛ تأیید کیفیت صادر نمی‌شود.'));
 const skill=ml?.validation?.forecast_skill;
 if(skill){
  const status=skill.supported===true?(en?'the learned model passed this comparison; other entry checks must still pass.':'شرط برتری مدل آموزش‌دیده برقرار است؛ سایر شروط ورود نیز باید تأیید شوند.'):skill.supported===false?(en?'the learned model has no supported advantage; this check blocks new entry.':'برتری مدل آموزش‌دیده تأیید نشده است؛ این شرط ورود تازه را متوقف می‌کند.'):(en?'comparison evidence is unavailable.':'شواهد این مقایسه در دسترس نیست.');
  let line=(en?'Comparison with a reference based on long, short and wait frequencies in past training data: ':'مقایسه با Causal Reference (Baseline ساخته‌شده فقط از داده‌های گذشته): ')+status;
  if(Number.isFinite(skill.audit_model_log_loss)&&Number.isFinite(skill.audit_reference_log_loss))line+=en?` Audit probability loss (lower is better): model ${skill.audit_model_log_loss.toFixed(3)}, reference ${skill.audit_reference_log_loss.toFixed(3)}.`:` Log Loss در Out-of-Sample Test (کمتر بهتر است): مدل ${skill.audit_model_log_loss.toFixed(3)}، مرجع ${skill.audit_reference_log_loss.toFixed(3)}.`;
  lines.push(line);
 }
 const states={clear:['در منابع بررسی‌شده هشدار پیدا نشد؛ پوشش کامل نیست.','No alert found in checked feeds; coverage is incomplete.'],risk:['عنوان خبری مرتبط با ریسک پیدا شد؛ ورود تازه متوقف است.','A relevant risk headline was found; new entry blocked.'],event_pause:['خبر مهم اقتصادی تازه منتشر شده؛ ورود تازه موقتاً متوقف است.','A fresh macro headline triggered a temporary entry pause.'],unavailable:['خبر تازهٔ قابل بررسی دریافت نشد؛ ورود تازه متوقف است.','Fresh news coverage unavailable; new entry blocked.']};
 lines.push((en?'News: ':'خبر: ')+(states[news?.state||'unavailable']||states.unavailable)[en?1:0]);
 lines.push(en?'Directional accuracy is not TP/SL trade win rate. News uses risk rules, not trained sentiment AI.':'دقت جهت با Win Rate معامله در TP/SL فرق دارد. خبر با قواعد ریسک بررسی می‌شود، نه مدل آموزش‌دیدهٔ احساسات.');
 return lines.join('\n');
}
function safeLink(value){try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null;}catch{return null;}}
const api={evidence,safeLink};root.ArashIntelligenceEvidence=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
