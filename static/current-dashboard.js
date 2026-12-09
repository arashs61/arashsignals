/* A single visible signal card; move existing controls without replacing their handlers. */
function installClearDecisionUi(){
 const $=s=>document.querySelector(s),main=$('main'),chart=$('#marketChart'),card=$('#finalDecisionBox');
 if(!main||!chart||!card)return;
 const label=(n,fa,en)=>{n.dataset.fa=fa;n.dataset.en=en;n.textContent=dataText(fa,en);};
 document.body.classList.add('clearDashboard');
 card.innerHTML=`<div class="signalHead"><div><span id="signalSummaryScope" class="kicker" data-fa="جمع‌بندی وضعیت ورود" data-en="Entry status summary">جمع‌بندی وضعیت ورود</span><h2 id="finalDecisionTitle">در حال بررسی…</h2><p id="signalIdentity"></p></div><b id="signalPositionStatus" class="signalStateBadge">—</b></div>
 <div class="signalTimes"><div><span data-fa="زمان ثبت طرح" data-en="Plan registered">زمان ثبت طرح</span><b id="signalIssuedAt">—</b></div><div><span data-fa="آخرین مهلت ورود" data-en="Entry deadline">آخرین مهلت ورود</span><b id="signalDeadline">—</b></div><div><span data-fa="کندل ورود در شبیه‌سازی" data-en="System simulated entry candle">کندل ورود در شبیه‌سازی</span><b id="signalOpenedAt">—</b></div><div><span data-fa="زمان پایان / انقضا" data-en="End / expiry time">زمان پایان / انقضا</span><b id="signalClosedAt">—</b></div></div>
 <section id="entryWindowBanner" class="entryWindowBanner" data-state="unconfirmed" hidden><strong id="entryWindowTitle" role="status" aria-live="polite">ورود تأیید نشده</strong><b id="entryWindowClock" class="entryTimer" aria-live="off">—</b><p id="entryWindowDetail"></p><p id="entryWindowDeadline" class="entryDeadline"></p></section><p id="signalEntryAvailability" class="signalEntryAvailability" hidden></p><p id="signalTrackingMeaning" class="signalSmall"></p>
 <section id="signalPlanProgress" class="signalPlanProgress" hidden><h3 data-fa="پیشرفت همین طرح با Entry ثابت" data-en="This plan’s progress with fixed Entry">پیشرفت همین طرح با Entry ثابت</h3><p id="signalOriginalEntry"></p><p id="signalPaperFill" class="signalSmall"></p><p id="signalTargetProgress" class="signalTargetProgress"></p><p id="signalPartialResult"></p><p id="signalHoldingProgress" class="signalSmall"></p><p id="signalCompletionReason"></p></section>
 <section id="signalSpacing" class="signalSpacing" hidden><b id="signalSpacingTitle"></b><p id="signalSpacingDetail"></p><strong id="freshSpacingTitle"></strong><p id="freshSpacingDetail" role="status"></p></section>
 <section id="previousCompletedPlan" class="previousCompletedPlan" hidden><b id="previousCompletedTitle"></b><p id="previousCompletedLevels"></p><p id="previousCompletedResult"></p></section>
 <div class="unifiedAssessment"><h3 data-fa="جمع‌بندی موتور و هوش مصنوعی" data-en="Combined engine and AI assessment">جمع‌بندی موتور و هوش مصنوعی</h3><b id="signalNextAction">—</b><p id="finalDecisionReason"></p><p id="signalTechnicalExplanation"></p><p id="signalModelExplanation"></p><p id="signalExternalExplanation"></p><small id="signalAnalysisTime"></small></div>
 <div class="signalFooter"><p id="signalTimeZone" class="signalSmall"></p><p id="signalCheckedAt" class="signalSmall"></p></div>
 <div class="hidden" aria-hidden="true"><span id="finalDecisionDirection"></span><span id="finalDecisionStatus"></span><span id="currentForecast"></span><span id="forecastHorizon"></span><span id="forecastAsOf"></span><span id="forecastMeaning"></span><span id="forecastProbabilities"></span><p id="finalDecisionHistory"></p></div>`;
 chart.after(card);
 const plan=$('#tradePlan');if(plan){card.append(plan);const title=plan.querySelector('.tradeInstruction > span');if(title)label(title,'قیمت‌های همین طرح','Prices for this plan');}
 const controls=document.createElement('div');controls.className='chartPlanControls';
 controls.innerHTML='<div class="chartSignalActions"><button id="showSignalOnChart" type="button" data-fa="محل طرح روی چارت" data-en="Locate plan on chart">محل طرح روی چارت</button><label><span data-fa="خطوط" data-en="Levels">خطوط</span><select id="chartPlanView"><option value="auto" data-fa="طرح ثبت‌شدهٔ جاری" data-en="Current recorded plan">طرح ثبت‌شدهٔ جاری</option><option value="hidden" data-fa="فقط کندل‌ها" data-en="Candles only">فقط کندل‌ها</option></select></label></div><p id="chartSignalLocation" class="signalSmall" aria-live="polite"></p>';
 chart.prepend(controls);
 $('#chartPlanView').addEventListener('change',()=>{
  const view=$('#chartPlanView');
  $('#chartSignalLocation').textContent='';
  renderSignal();
  if(view.value==='auto'&&$('#recordedPlanDetails')&&!$('#recordedPlanDetails').hidden)$('#recordedPlanDetails').open=true;
 });
 $('#showSignalOnChart').addEventListener('click',()=>focusCurrentSignalOnChart());
 const details=(id,fa,en)=>{const box=document.createElement('details');box.id=id;box.className='clearDetails panel';const summary=document.createElement('summary');label(summary,fa,en);box.append(summary);return box;};
 const recorded=details('recordedPlanDetails','سطوح و سابقهٔ طرح ثبت‌شده','Recorded plan levels and history');
 recorded.hidden=true;
 const paperResult=document.createElement('p');paperResult.id='paperTrackingResult';paperResult.className='signalSmall';paperResult.hidden=true;card.append(paperResult);
 const recordedTitle=document.createElement('b');recordedTitle.id='recordedPlanTitle';
 const recordedExplanation=document.createElement('p');recordedExplanation.id='recordedPlanExplanation';
 const scoreMeaning=document.createElement('p');scoreMeaning.id='recordedScoreMeaning';scoreMeaning.className='signalSmall';
 const assessment=details('recordedEntryAssessment','ارزیابی مدل هنگام ثبت طرح','Model assessment at plan registration');
 assessment.hidden=true;
 const assessmentDetail=document.createElement('p');assessmentDetail.id='recordedEntryAssessmentDetail';
 assessment.append(assessmentDetail);
 recorded.append(recordedTitle,recordedExplanation,scoreMeaning,assessment);
 for(const selector of ['.signalTimes','#signalTrackingMeaning','#signalPlanProgress','#signalSpacing','#previousCompletedPlan','.signalFooter','#tradePlan']){const node=$(selector);if(node)recorded.append(node);}
 card.append(recorded);
 const analysis=details('analysisDetails','جزئیات تخصصی تحلیل و سابقه','Technical analysis details and history');
 const tracking=details('trackingDetails','من واقعاً معامله کردم؛ ثبت و نتیجهٔ حساب من','I actually traded: record my position and result');
 const manual=$('.manualOutcome');if(manual)tracking.append(manual);
 for(const selector of ['.signalLifecycle','.mlPanel','.aiReview','#conditionalSetupPanel']){const node=$(selector);if(node)analysis.append(node);}
 card.after(tracking);tracking.after(analysis);
 const modelReview=$('#internalModelAiReview');if(modelReview)card.after(modelReview);
 const risk=details('positionDetails','محاسبهٔ حجم، سود و زیان احتمالی','Position size and estimated profit or loss');
 for(const selector of ['.positionSettings','.brokerQuickSelect','.contractAudit','#profits','#profitNotice']){const node=$(selector);if(node)risk.append(node);}
 analysis.after(risk);const scanner=$('#tradeRecommendations');if(scanner)risk.after(scanner);
 const title=$('.secondaryReview .kicker');if(title)label(title,'بازبین نهایی ورود تازه','Final selector for new entry');
 const sub=$('.secondaryReview .reviewTitle small');if(sub)label(sub,'تحلیل تازهٔ این بازار؛ سطوح سناریوی قبلی جداست','Fresh market analysis; earlier scenario levels are separate');
 const footer=$('main .notice');if(footer)label(footer,'مدل داخلی در تأیید ورود نقش دارد. پیش‌بینی می‌تواند اشتباه باشد؛ نتیجهٔ پیگیری خودکار از شبیه‌سازی سیستم است و سفارش واقعی ارسال نمی‌شود.','The internal model gates entry. Predictions can be wrong; automated tracking reports a system simulation and sends no real orders.');
 const notice=$('.accessNotice');if(notice)notice.classList.add('advancedOnly');
}
