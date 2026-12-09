(() => {
  const lang=()=>(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa';
  const t=(fa,en)=>lang()==='en'?en:fa;
  const node=(tag,text,cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
  const admin=document.querySelector('#centralMessage');
  if(admin){
    const button=node('button','','primary');button.type='button';
    const output=node('p','');output.setAttribute('role','status');
    const label=()=>button.textContent=t('آزمون پاسخ AI؛ مصرف کم اعتبار API','Test AI response; uses API credit');
    label();admin.after(button,output);
    document.addEventListener('arash-language-change',label);
    button.addEventListener('click',async()=>{
      button.disabled=true;output.textContent=t('در حال ارسال درخواست آزمایشی با مدل ذخیره‌شده…','Sending a test request using the saved model…');
      try{
        const response=await fetch('/api/admin/ai-test',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
        const data=await response.json();
        if(!response.ok)throw new Error(data.error);
        const c=data.connection;
        output.textContent=c.ok?t(`پاسخ معتبر دریافت شد: ${c.provider} / ${c.model}. زمان بررسی: ${new Date(c.checked_at*1000).toLocaleTimeString()}. این آزمون اتصال است، نه ارزیابی کیفیت سیگنال.`,`Valid response received: ${c.provider} / ${c.model}. Checked ${new Date(c.checked_at*1000).toLocaleTimeString()}. This tests connectivity, not signal quality.`):window.ArashGuidance.aiError(c.error,lang());
        if(data.cached)output.textContent+=' '+t('نتیجه آزمون کمتر از یک دقیقه قبل نمایش داده شد.','Showing the result from less than a minute ago.');
      }catch(e){output.textContent=window.ArashGuidance.aiError(e.message,lang());}
      finally{button.disabled=false;}
    });
  }
  function installAdminReadiness(){
  const panel=document.querySelector('#adminReadiness');
  if(!panel)return;
  const controls=node('form','','readinessControls');
  const symbolLabel=node('label',''),frameLabel=node('label','');
  const symbolText=node('span',''),frameText=node('span','');
  const symbolInput=Object.assign(node('input',''),{value:'OANDA:XAUUSD',required:true,maxLength:80,dir:'ltr'});
  symbolInput.pattern='[A-Za-z0-9._-]+:[A-Za-z0-9._-]+';
  const frameInput=node('select','');frameInput.dir='ltr';
  for(const value of ['1','5','15','30','45','60','120','240','480','D']){
    const option=node('option',value==='D'?'1D':value+'m');option.value=value;frameInput.append(option);
  }
  frameInput.value='30';
  symbolLabel.append(symbolText,symbolInput);frameLabel.append(frameText,frameInput);
  controls.append(symbolLabel,frameLabel);
  const identity=()=>symbolInput.value.trim().toUpperCase()+'|'+frameInput.value;
  const heading=node('h2',''), intro=node('p',''),button=node('button','','secondary');button.type='submit';
  controls.append(button);
  const stamp=node('p','','muted'),list=node('div','','readinessRows');
  panel.append(heading,intro,controls,stamp,list);
  let last=null,busy=false;
  const row=(label,value)=>{const el=node('article','');el.append(node('strong',label),node('p',value));list.append(el);};
  function render(){
    heading.textContent=t('وضعیت فنی و شواهد عملکرد','Technical status and performance evidence');
    symbolText.textContent=t('نماد کامل بازار','Full market symbol');
    frameText.textContent=t('بازه زمانی','Timeframe');
    intro.textContent=t('این گزارش مخصوص مدیر و بر اساس آخرین تحلیل سرور است؛ برای به‌روزرسانی تحلیل، همان نماد و بازه را در داشبورد باز کنید. سالم‌بودن اتصال با سودده‌بودن روش یکی نیست. سفارش واقعی در این سایت ارسال نمی‌شود؛ ثبت خودکار، آزمایشی است.','This admin report uses the latest server analysis. Open the same symbol and timeframe on the dashboard to update that analysis. Working connections do not establish a profitable strategy. This site does not send real orders; automatic tracking is paper trading.');
    button.textContent=t('بررسی دوباره','Check again');list.replaceChildren();
    if(!last)return;
    stamp.textContent=t('زمان بررسی: ','Checked: ')+new Date(last.checked_at*1000).toLocaleTimeString()+' · '+last.symbol+' / '+last.timeframe;
    row(t('داده سه بازه زمانی','Data across three timeframes'),last.data.map(f=>`${f.timeframe}: ${f.provider||'—'} · ${f.fresh?t('تازه و مستقیم','fresh and direct'):t('نیازمند بررسی اتصال','check connectivity')}${f.age_seconds==null?'':` (${f.age_seconds}s)`}`).join(' | '));
    const e=last.engine;
    row(t('تاریخچه بازه‌های تأیید','Confirmation timeframe history'),e.confirmation_history?.length?window.ArashGuidance.confirmationHistory(e.confirmation_history,lang(),true):t('هنوز ارزیابی نشده؛ همین نماد و تایم‌فریم را در داشبورد باز کنید.','Not evaluated yet. Open this symbol and timeframe on the dashboard.'));
    const d=e.entry_diagnostics;
    row(t('جهت فیلترهای بالاتر','Higher timeframe filters'),d?.higher_timeframes?.length?window.ArashGuidance.higherTrends(d.higher_timeframes,lang(),true):t('هنوز محاسبه‌ای برای این انتخاب ثبت نشده است.','No calculation has been recorded for this selection yet.'));
    row(t('شرط‌های مسیرهای ورود','Entry-route conditions'),d?window.ArashGuidance.entryChecklist(d,lang(),true):t('پس از تحلیل داشبورد، شرط‌های برقرار و باقی‌مانده نمایش داده می‌شوند.','Passed and outstanding conditions appear after dashboard analysis.'));
    const budget=e.cost_budget||{},basis={configured_fallback:t('فرض پایهٔ تنظیمات','configured fallback'),declared_execution_profile:t('هزینه‌های اعلام‌شدهٔ حساب','declared account costs'),measured_spread_plus_declared:t('Spread مشاهده‌شده و هزینه‌های اعلام‌شده','observed spread plus declared costs')}[budget.basis]||t('شاهد هزینه مشخص نیست','cost evidence is unknown');
    let costText=Number.isFinite(e.cost_bps)?t(`بودجهٔ مدل در همین تحلیل: ${e.cost_bps} واحد پایه = ${(e.cost_bps/100).toFixed(3)}٪ رفت‌وبرگشت. مبنا: ${basis}.`,`Model budget for this analysis: ${e.cost_bps} bps = ${(e.cost_bps/100).toFixed(3)}% round trip. Basis: ${basis}.`):Number.isFinite(budget.at_analysis_bps)?t(`بودجهٔ آخرین تحلیل ${budget.at_analysis_bps} واحد پایه بود؛ تطبیق آن با تنظیمات فعلی تأیید نشده است. تحلیل همین بازار را تازه‌سازی کنید.`,`The last analysis budget was ${budget.at_analysis_bps} bps; its match with current settings is unverified. Refresh this market’s analysis.`):t('هنوز بودجهٔ معتبرِ همین تحلیل گزارش نشده است.','A verified budget for this analysis has not been reported.');
    if(Number.isFinite(e.configured_cost_bps))costText+=' '+t(`فرض پایه در تنظیمات: ${e.configured_cost_bps} واحد پایه.`,`Configured fallback: ${e.configured_cost_bps} bps.`);
    costText+=' '+t('این اعداد بودجهٔ محاسبات مدل هستند؛ هزینهٔ Fill واقعی حساب بروکر اندازه‌گیری نشده است.','These figures are model cost budgets; actual broker fill costs have not been measured.');
    row(t('بودجهٔ هزینهٔ تحلیل','Analysis cost budget'),costText);
    const native=last.signal_counts?.server_native||{},paper=last.signal_counts?.server_shadow||{};
    row(t('ثبت واقعی در پایگاه داده','Database signal records'),t(`برای همین نماد و بازه: ${native.recorded||0} سیگنال تأییدشده موتور (${native.closed||0} نتیجه آزمایشی بسته)؛ ${paper.recorded||0} سناریوی تأییدنشده ثبت‌شده (${paper.closed||0} نتیجه آزمایشی بسته). این‌ها سفارش واقعی کارگزار نیستند.`,`For this symbol and timeframe: ${native.recorded||0} confirmed engine signals (${native.closed||0} closed paper outcomes); ${paper.recorded||0} recorded unconfirmed scenarios (${paper.closed||0} closed paper outcomes). These are not real broker orders.`)+(native.last_signal_time?t(` آخرین صدور: ${new Date(native.last_signal_time*1000).toISOString()}.`,` Last issuance: ${new Date(native.last_signal_time*1000).toISOString()}.`):''));
    row(t('مدل جهت قیمت','Price-direction model'),window.ArashGuidance.modelStatus(e,lang()));
    const entry=e.trade_entry_model||{},qualification=entry.qualified_for_candidate_at_analysis;
    let routeText=e.entry_route==='trade_outcome'?
      t('مسیر منتخب: مدل نتیجهٔ معامله پس از هزینه برای همین سطوح. ','Selected route: the after-cost trade-outcome model for these exact levels. ')+(qualification===true?t('تأیید این مدل برای طرح هنگام تحلیل برقرار بود؛ نتیجهٔ آزمون جهت مستقل گزارش می‌شود.','This model qualified the plan at analysis time; direction validation is reported separately.'):qualification===false?t('این مدل برای همین طرح تأیید نداده است.','This model did not qualify this plan.'):t('شاهد تأیید این مدل گزارش نشده است.','Qualification evidence for this model was not reported.')):
      e.entry_route==='direction'?(e.gate_mode==='strict'?t('مسیر مدل جهت؛ تأیید معتبر و هم‌جهت مدل لازم است.','Direction-model route; an approved, aligned prediction is required.'):t('مسیر مدل جهت با سیاست متعادل؛ وضعیت نهایی موتور و شروط دیگر جدا بررسی می‌شوند.','Direction-model route with balanced policy; the final engine state and other conditions are checked separately.')):
      t('مسیر اثر مدل برای این انتخاب هنوز گزارش نشده است.','The model route for this selection has not been reported.');
    const current=e.current_entry;
    if(current)routeText+=' '+t('وضعیت ورود تازهٔ سیگنال ثبت‌شده اکنون: ','Current new-entry status of the recorded signal: ')+(current.new_entry_allowed===true?t('طبق شروط سرور تأیید دارد؛ این وضعیت تضمین سود نیست.','qualified by the server checks; this is not a profit guarantee.'):t('تأیید ندارد؛ تأیید یک مدل به‌تنهایی مجوز ورود نیست.','not qualified; one model’s qualification alone does not authorize entry.'));
    row(t('روش اثر مدل روی سیگنال','How ML affects signals'),routeText);
    const a=last.ai;
    row(t('بازبین بیرونی AI','External AI reviewer'),a.free_only?window.ArashGuidance.aiError('external_ai_disabled_free_mode',lang()):!a.configured?t('تنظیم نشده؛ مدیر باید کلید و مدل را ذخیره کند.','Not configured; the admin must save a key and model.'):!a.tested?t('تنظیم شده، اما در اجرای فعلی پاسخ واقعی تأیید نشده؛ مدیر آزمون پاسخ AI را اجرا کند.','Configured, but no response has been verified in this server run. The admin should run the AI response test.'):a.ok?t(`پاسخ معتبر با ${a.model} در ${new Date(a.checked_at*1000).toLocaleTimeString()} دریافت شد؛ دسترسی لحظه‌ای را تضمین نمی‌کند.`,`Valid response from ${a.model} at ${new Date(a.checked_at*1000).toLocaleTimeString()}; this does not guarantee ongoing availability.`):window.ArashGuidance.aiError(a.error,lang()));
    const b=last.backtest;
    row(t('آزمون تاریخی همین نماد و بازه','Backtest for this symbol and timeframe'),!b.exists?t('هنوز گزارشی ندارید؛ Backtest را با هزینه‌های حساب خود اجرا کنید.','No report yet. Run a backtest with your account costs.'):t(`گزارش ${b.run_id}: ${b.closed} معامله بسته، بازده ${b.net_r??'—'}R. ${b.policy_matches?'':'تنظیمات یا نسخه گزارش با موتور فعلی یکسان نیست؛ آزمون را تکرار کنید.'} نتیجه گذشته تضمین آینده نیست.`,`Report ${b.run_id}: ${b.closed} closed trades, ${b.net_r??'—'}R. ${b.policy_matches?'':'The report policy or revision differs from the current engine; rerun it.'} Past results do not guarantee future returns.`));
    if(b.exists && Object.keys(b.technical_reasons||{}).length)row(t('علت‌های رد در Backtest','Backtest rejection reasons'),Object.entries(b.technical_reasons).sort((a,b)=>b[1]-a[1]).map(([code,n])=>`${n}: ${window.ArashGuidance.pendingCondition(code,lang())}`).join(' | '));
    row(t('پیگیری پس از صدور سیگنال','Forward tracking'),t(`${last.forward_closed} معامله آزمایشی معتبر بسته شده است. این تعداد به‌تنهایی آمادگی ترید واقعی را اثبات نمی‌کند؛ هزینه، Drawdown و نتایج دوره‌های مختلف را بررسی کنید.`,`${last.forward_closed} eligible paper trades have closed. This count alone does not establish live readiness; review costs, drawdown and performance across different periods.`));
  }
  async function check(){
    if(busy||document.hidden)return;busy=true;button.disabled=true;
    const requestIdentity=identity();
    try{
      const r=await fetch(`/api/admin/readiness?symbol=${encodeURIComponent(symbolInput.value.trim().toUpperCase())}&timeframe=${encodeURIComponent(frameInput.value)}`,{cache:'no-store'});
      const d=await r.json();
      if(requestIdentity!==identity())return;
      if(!r.ok)throw new Error();last=d;render();
    }catch(_){if(requestIdentity!==identity())return;last=null;list.replaceChildren();stamp.textContent=t('بررسی انجام نشد؛ اتصال به سرور را بررسی کنید.','Check failed. Verify the server connection.');}
    finally{busy=false;button.disabled=false;}
  }
  controls.addEventListener('submit',event=>{event.preventDefault();check();});
  controls.addEventListener('change',()=>{last=null;list.replaceChildren();stamp.textContent=t('برای این انتخاب، بررسی دوباره را بزنید.','Click Check again for this selection.');});
  document.addEventListener('arash-language-change',render);
  render();check();setInterval(check,30000);
  }
  installAdminReadiness();
})();
