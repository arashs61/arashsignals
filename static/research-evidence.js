/* Render measured research, separately from entry approval. No network or AI calls. */
(function(root){
 'use strict';
 function describe(value,language='fa',scope){
  const en=language==='en',t=(fa,eng)=>en?eng:fa,n=v=>typeof v==='number'&&Number.isFinite(v)?v.toLocaleString(en?'en-US':'fa-IR',{maximumFractionDigits:5}):'—';
  const title=t('آزمایش مدل‌ها و اثر بررسی‌ها','Model experiments and review measurements');
  if(!value||scope&&(value.symbol!==scope.symbol||value.timeframe!==scope.frame))return {title,lines:[t('در انتظار گزارش همین ارز و تایم‌فریم.','Awaiting a report for this exact market and timeframe.')]};
  const lines=[t('این بخش نتیجهٔ پژوهش را نشان می‌دهد؛ مجوز ورود یا درصد سود تضمینی نیست.','Research evidence; this is not entry approval or a guaranteed profit percentage.')];
  const d=value.direction||{},o=value.outcome||{},c=value.calendar||{},g=value.gate_impact||{},a=g.context_ablation||{},news=value.news_semantics||{};
  if(d.available){
   const b=d.arms?.['5000']?.metrics||{},ch=d.arms?.['12000']?.metrics||{};
   lines.push(t(`آزمون تاریخی ۵۰۰۰ / ۱۲۰۰۰ کندل: Log Loss برابر ${n(b.log_loss)} / ${n(ch.log_loss)}؛ مقدار کمتر بهتر است. این معیار Win Rate معامله نیست.`,`Historical 5,000 / 12,000-bar test: Log Loss ${n(b.log_loss)} / ${n(ch.log_loss)}; lower is better. This is not trade Win Rate.`));
   lines.push(t(`پیش‌بینی جهت‌دار مستقل با شروط ثابت: ${n(b.independent_directional_predictions)} / ${n(ch.independent_directional_predictions)}. مدل اصلی خودکار عوض نشده است.`,`Independent directional forecasts passing fixed thresholds: ${n(b.independent_directional_predictions)} / ${n(ch.independent_directional_predictions)}. No automatic model replacement.`));
  }else lines.push(t('مقایسهٔ پنجرهٔ آموزش: برای منبع فعلی این بازار گزارش منطبق نداریم.','Training-window comparison: no matching experiment for the current market source.'));
  if(o.available){
   const b=o.baseline||{},ch=o.challenger||{},bm=b.selected_metrics||{},cm=ch.selected_metrics||{};
   lines.push(t(`مدل نتیجهٔ معامله، روی ${n(o.independent_audit_samples)} نمونهٔ مستقل Audit: Log Loss مدل فعلی ${n(b.log_loss)}، مدل پیشنهادی ${n(ch.log_loss)}.`,`Trade-outcome model on ${n(o.independent_audit_samples)} independent Audit samples: baseline Log Loss ${n(b.log_loss)}, challenger ${n(ch.log_loss)}.`));
   lines.push(t(`معاملات انتخاب‌شده با شرط ثابت: ${n(bm.samples)} / ${n(cm.samples)}؛ Win Rate: ${bm.samples?n(bm.win_rate*100)+'٪':'نامعلوم'} / ${cm.samples?n(cm.win_rate*100)+'٪':'نامعلوم'}. برتری و سوددهی برای اجرای واقعی تأیید نشده است.`,`Trades selected by fixed thresholds: ${n(bm.samples)} / ${n(cm.samples)}; Win Rate: ${bm.samples?n(bm.win_rate*100)+'%':'unknown'} / ${cm.samples?n(cm.win_rate*100)+'%':'unknown'}. Superiority and live profitability are unverified.`));
  }else lines.push(t('مدل پیشنهادی نتیجهٔ معامله: گزارش منطبق هنوز آماده نیست.','Trade-outcome challenger: a matching report is not ready yet.'));
  if(d.available||o.available)lines.push(t('دادهٔ تاریخی قبلاً بررسی شده؛ این نتایج تأیید مستقل تازه یا Forward نیستند.','This historical archive was previously inspected; these results are not fresh independent confirmation or Forward evidence.'));
  lines.push(c.available?t(`تقویم رسمی FOMC: ${(c.events||[]).map(e=>e.start_date+' تا '+e.end_date).join(' · ')}؛ ساعت انتشار در این منبع مشخص نیست.`,`Official FOMC calendar: ${(c.events||[]).map(e=>e.start_date+' to '+e.end_date).join(' · ')}; the release hour is unspecified in this source.`):t('تقویم FOMC: دادهٔ رسمی تازه در دسترس نیست؛ وضعیت نامعلوم است.','FOMC calendar: fresh official data unavailable; status is unknown.'));
  if(news.revision)lines.push(t(`تفکیک خبر و دارایی: ${n(news.direct_risks)} رخداد مستقیم، ${n(news.uncertain_relationships)} رابطهٔ نامشخص. این دسته‌بندی بر پایهٔ قواعد عنوان خبر است و جایگزین News Gate نشده است.`,`News/entity classification: ${n(news.direct_risks)} direct risks, ${n(news.uncertain_relationships)} uncertain relations. Headline rules; the native News Gate is unchanged.`));
  lines.push(t(`ثبت Forward اثر بررسی‌ها: ${n(g.frozen_observations)} طرح، ${n(g.qualified_closed_outcomes)} نتیجهٔ بسته‌شده و مستقل قابل استفاده. نبود نظر با مخالفت برابر نیست.`,`Prospective review measurements: ${n(g.frozen_observations)} frozen plans, ${n(g.qualified_closed_outcomes)} usable independent closed outcomes. Missing review does not mean rejection.`));
  if(g.groups)for(const [key,labelFa,labelEn] of [['technical','تحلیل فنی','Technical'],['model','مدل داخلی','Internal model'],['news','خبر','News'],['agents','ایجنت‌ها','Agents'],['final_selection','انتخاب نهایی','Final selection']]){
   const group=g.groups[key]||{};
   lines.push(t(`${labelFa}: عبور ${n(group.PASS?.observations)}، رد ${n(group.REJECT?.observations)}، نامعلوم ${n(group.UNKNOWN?.observations)}، اجرا نشده ${n(group.NOT_REACHED?.observations)}.`,`${labelEn}: pass ${n(group.PASS?.observations)}, reject ${n(group.REJECT?.observations)}, unknown ${n(group.UNKNOWN?.observations)}, not reached ${n(group.NOT_REACHED?.observations)}.`));
  }
  if(g.agent_role_groups)for(const [key,fa,enName] of [['news','ایجنت خبر','News agent'],['research','ایجنت پژوهش','Research agent'],['critic','ایجنت منتقد','Critic agent'],['coordinator','ایجنت هماهنگ‌کننده','Coordinator agent']]){
   const group=g.agent_role_groups[key]||{},p=group.PASS?.metrics||{},r=group.REJECT?.metrics||{};
   lines.push(t(`${fa}: نتیجه‌های مستقل همراه با موافقت ${n(p.samples)}، میانگین Net R ${n(p.expectancy_r)}؛ همراه با مخالفت ${n(r.samples)}، میانگین Net R ${n(r.expectancy_r)}. این مقایسه اثر علّی یا سود حساب نیست.`,`${enName}: independent supported outcomes ${n(p.samples)}, mean Net R ${n(p.expectancy_r)}; opposed outcomes ${n(r.samples)}, mean Net R ${n(r.expectancy_r)}. This is not causal impact or account profit.`));
  }
  lines.push(a.available?t(`آزمون Funding/OI روی Forward انجام شد؛ تغییر مجموع Net R در فرصت‌های مشترک: ${n(a.paired_opportunity_net_r_delta)}. این اختلاف اثبات سود آینده نیست.`,`Funding/OI Forward ablation completed; paired opportunity Net R delta: ${n(a.paired_opportunity_net_r_delta)}. This does not prove future profit.`):t(`آزمون Funding/OI: ${n(a.mature_complete_cases)} نتیجه با دادهٔ کامل؛ منتظر حداقل ۶۰ Train، ۲۰ Calibration و ۳۰ Audit در بازه‌های جدا هستیم.`,`Funding/OI ablation: ${n(a.mature_complete_cases)} mature complete cases; awaiting at least 60 Train, 20 Calibration and 30 Audit samples in separate periods.`));
  lines.push(t('BTC و Spread بدون ثبت معتبر زمان دریافت وارد آزمون نمی‌شوند. نظر دیرهنگام AI به ورود قبلی نسبت داده نمی‌شود.','BTC and Spread need valid receipt-time observations before inclusion. Late AI opinions are not credited with earlier entries.'));
  return {title,lines};
 }
 function render(container,value,language,scope){
  if(!container)return;const v=describe(value,language,scope),doc=container.ownerDocument;
  let details=container.querySelector('details');
  if(!details){details=doc.createElement('details');details.className='agentLabTrace';const summary=doc.createElement('summary'),body=doc.createElement('div');details.append(summary,body);container.append(details);}
  details.firstElementChild.textContent=v.title;const body=details.lastElementChild;body.replaceChildren();
  for(const line of v.lines){const p=doc.createElement('p');p.textContent=line;body.append(p);}
 }
 const api={describe,render};root.ArashResearch=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='undefined'?globalThis:window);
