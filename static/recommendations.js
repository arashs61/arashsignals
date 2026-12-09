'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
(function(root){
  'use strict';
  const frames=['5','15','30','60','240'];
  const pick=(lang,fa,en)=>lang==='en'?en:fa;
  function safeNewsLink(value){
    try{const u=new URL(value);return u.protocol==='https:'&&!u.username&&!u.password&&(!u.port||u.port==='443')&&['coindesk.com','cointelegraph.com','decrypt.co'].some(host=>u.hostname===host||u.hostname.endsWith('.'+host))?u.href:null;}catch(_){return null;}
  }
  function chartLink(row){
    if(!/^(AUTO|BINANCE|BYBIT|OKX|KUCOIN|KRAKEN|COINBASE):[A-Z0-9]{2,20}USDT$/.test(row.chart_symbol||'')||!frames.includes(row.timeframe))return null;
    return '/dashboard?market='+encodeURIComponent(row.chart_symbol)+'&timeframe='+encodeURIComponent(row.timeframe)+'#marketChart';
  }
  function currentRows(data,now){
    return {
      recommendations:(data?.recommendations||[]).filter(r=>r.state==='eligible'&&Number(r.valid_until)>now),
      watchlist:(data?.watchlist||[]).filter(r=>r.state==='watch'&&Number(r.valid_until)>now)
    };
  }
  function explanation(row,lang,guidance=root.ArashGuidance){
    if(row.reason==='ready'&&(row.analysis_scope==='screening'||row.entry_authority===false))return pick(lang,'شروط بررسی اولیه کامل است؛ ورود نهایی باید روی چارت بررسی شود.','Preliminary screening passed; final entry must be checked on the chart.');
    const map={
      liquidity_unavailable:['اطلاعات تازه حجم و Spread این صرافی در دسترس نیست.','Fresh venue volume and spread are unavailable.'],
      low_liquidity:['حجم روزانه این بازار کمتر از حد لازم است.','This market has insufficient daily quote volume.'],
      wide_spread:['فاصله خرید و فروش برای ورود سریع زیاد است.','The bid/ask spread is too wide for a quick entry.'],
      extreme_daily_move:['جهش یا ریزش روزانه بسیار بزرگ است؛ این نوبت کنار گذاشته شد.','The daily move is extreme; excluded from this scan.'],
      market_price_disagreement:['قیمت بررسی نقدشوندگی با قیمت تحلیل اختلاف دارد.','Liquidity and analysis prices disagree.'],
      news_evidence_missing:['در منابع بررسی‌شده خبر مرتبط و تازه پیدا نشد؛ این به معنی نبود خبر در کل اینترنت نیست.','No recent matching headline was found in the checked feeds; coverage is not exhaustive.'],
      news_risk_alert:['تیتر مرتبط دارای هشدار هک، سوءاستفاده یا حذف بازار است؛ خبر را خودتان بررسی کنید.','A matching headline contains a hack, exploit or delisting warning. Check the source.'],
      external_ai_pending:['در انتظار بازبینی خبری AI بیرونی.','Waiting for external AI news review.'],
      external_ai_not_reviewed:['بازبینی بیرونی در سقف این نوبت کامل نشد.','External review did not complete within this scan limit.'],
      external_ai_unavailable:['پاسخ معتبر AI بیرونی دریافت نشد؛ این مورد تأیید خبری ندارد.','No valid external AI review was received.'],
      external_ai_caution:['بازبین بیرونی درباره شواهد موجود احتیاط خواسته است.','The external reviewer requests caution about the evidence.'],
      external_ai_rejected:['بازبین بیرونی این نامزد را با شواهد موجود رد کرد.','The external reviewer rejected this candidate on the supplied evidence.'],

      active_signal_in_progress:['برای این ارز و بازه، سیگنال ثبت‌شده هنوز در حال پیگیری است؛ تحلیل تازه جای آن را نمی‌گیرد.','A recorded signal for this market and timeframe is still being tracked; fresh analysis does not replace it.'],
      ready:['شروط ورود موتور کامل است و مدل داخلی با همین جهت موافق است.','Engine entry checks passed and the internal model agrees with this direction.'],
      analysis_unavailable:['تحلیل این ارز کامل نشد؛ در اسکن بعدی دوباره بررسی می‌شود.','Analysis did not complete; retry in the next scan.'],
      ai_model_unavailable:['داده یا تنوع آموزشی برای آماده‌شدن مدل داخلی کافی نیست.','The internal model lacks enough training data or target diversity.'],
      ai_validation_gate:['مدل هنوز آزمون کیفیت، اطمینان یا شرایط بازار را برای این پیشنهاد نگذرانده است.','The model has not passed its quality, confidence or market-condition checks.'],
      ai_direction_disagreement:['مدل داخلی جهت این سناریو را تأیید نمی‌کند.','The internal model does not confirm this scenario’s direction.'],
      entry_expired:['مهلت بررسی ورود گذشته است؛ به تحلیل تازه نیاز دارد.','The entry window has passed; fresh analysis is needed.'],
      entry_moved:['قیمت از نقطه ورود فاصله گرفته؛ این فرصت برای ورود تازه انتخاب نشد.','Price has moved away from entry; this opportunity was not selected for a new entry.'],
      stop_already_crossed:['قیمت از حد ضرر این طرح عبور کرده است.','Price has already crossed this plan’s stop.'],
      snapshot_expired:['این بررسی قدیمی شده است؛ دوباره بازار را بررسی کنید.','This snapshot has expired; scan the market again.'],
      invalid_signal_geometry:['قیمت‌های ورود و خروج قابل تأیید نیستند.','Entry and exit levels could not be verified.'],
      invalid_market_identity:['نماد پاسخ با نماد انتخابی یکسان نبود.','The returned market did not match the requested one.'],
      invalid_engine_configuration:['مدیر باید تنظیم هزینه موتور را بررسی کند.','Ask the administrator to check the engine cost setting.']
    };
    if(map[row.reason])return pick(lang,...map[row.reason]);
    return guidance?.reason(row.reason,lang)||pick(lang,'شروط این فرصت هنوز کامل نیست.','This opportunity has incomplete conditions.');
  }
  function mount({document:doc=root.document,fetcher=root.fetch?.bind(root),
                  storage,clock=()=>Date.now(),schedule=root.setTimeout?.bind(root),
                  cancel=root.clearTimeout?.bind(root)}={}){
    const host=doc?.getElementById('tradeRecommendations');
    if(!host||host.dataset.mounted==='1')return null;
    host.dataset.mounted='1';
    const get=id=>doc.getElementById(id),locale=()=>{
      const sessionLanguage=doc.documentElement?.dataset?.arashLanguage;
      if(sessionLanguage==='en'||sessionLanguage==='fa')return sessionLanguage;
      try{return (storage===undefined?root.localStorage:storage)?.getItem('arash-language')==='en'?'en':'fa';}
      catch(_){return doc.documentElement?.lang==='en'?'en':'fa';}
    };
    const select=get('recommendationFrame'),button=get('recommendationScan'),status=get('recommendationStatus');
    const initialFrame=new URLSearchParams(root.location?.search||'').get('timeframe');
    if(frames.includes(initialFrame))select.value=initialFrame;
    let payload=null,error='',timer=null,requestTimer=null,generation=0,requesting=false,controller=null,stopped=false,offset=0,cardsKey='';
    const text=(fa,en)=>pick(locale(),fa,en);
    const now=()=> (clock()+offset)/1000;
    const price=value=>Number.isFinite(Number(value))&&value!==null?Number(value).toLocaleString('en-US',{maximumSignificantDigits:10}):'—';
    const stamp=value=>value?new Date(value*1000).toLocaleTimeString(locale()==='en'?'en-GB':'fa-IR',{hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
    const element=(tag,content,className)=>{
      const node=doc.createElement(tag);if(content!=null)node.textContent=content;if(className)node.className=className;return node;
    };
    function card(row,watch=false,index=0){
      const screening=row.analysis_scope==='screening'||row.entry_authority===false;
      const article=element('article',null,'recommendationCard '+(watch?'watch':row.side==='LONG'?'long':'short'));
      const header=element('div',null,'recommendationCardHead');
      header.append(element('b',`${index+1}. ${row.asset}/USDT`),element('span',watch?text('زیر نظر؛ ورود تأیید نشده','Watch only; entry unconfirmed'):screening?(row.side==='LONG'?text('نامزد خرید؛ بررسی نهایی روی چارت','Long screening candidate; final chart review required'):text('نامزد فروش؛ بررسی نهایی روی چارت','Short screening candidate; final chart review required')):row.side==='LONG'?text('پیشنهاد خرید','Long candidate'):text('پیشنهاد فروش / شورت','Short candidate'),'recommendationBadge'));
      article.append(header,element('p',explanation(row,locale()),'recommendationReason'));
      if(screening)article.append(element('p',text('این بررسی اولیه مجوز ورود نیست؛ شروط نهایی موتور و AI در چارت دوباره بررسی می‌شوند.','This preliminary scan does not authorize entry. Final engine and AI checks run again on the chart.'),'muted'));
      if(watch)article.append(element('p',text('جهت سناریو: ','Scenario direction: ')+(row.side==='LONG'?text('خرید','Long'):text('فروش','Short')),'muted'));
      const metrics=element('div',null,'recommendationMetrics');
      const metric=(label,value)=>{const cell=element('div');cell.append(element('small',label),element('b',value));return cell;};
      metrics.append(metric(text('امتیاز رتبه‌بندی','Ranking score'),row.rank_score===null?'—':`${Math.round(row.rank_score)} / 100`),
        metric(text('Model Confidence به جهت','Model direction confidence'),row.ml?.confidence===null||row.ml?.confidence===undefined?'—':`${Math.round(row.ml.confidence*100)}%`));
      article.append(metrics);
      if(row.plan){
        const plan=element('dl',null,'recommendationPlan');
        for(const [label,key] of [[watch||screening?text('ورود احتمالی','Provisional entry'):text('ورود طرح','Planned entry'),'entry'],[text('حد ضرر','Stop loss'),'stop'],[text('هدف ۱','Target 1'),'tp1'],[text('هدف ۲','Target 2'),'tp2'],[text('هدف ۳','Target 3'),'tp3']]){
          const item=element('div');item.append(element('dt',label),element('dd',price(row.plan[key])));plan.append(item);
        }
        article.append(plan,element('p',text('نسبت هدف اول به حد ضرر: ','Target 1 / stop distance: ')+row.plan.rr1,'recommendationMeta'));
      }
      article.append(element('p',text('قیمت زمان بررسی: ','Price when checked: ')+price(row.current_price)+' · '+row.provider,'recommendationMeta'),
        element('p',text('بررسی: ','Checked: ')+stamp(row.checked_at)+' · '+text('نیاز به بازبینی تا ','Recheck by ')+stamp(row.valid_until),'recommendationMeta'));
      const evidence=element('details',null,'recommendationEvidence');
      evidence.append(element('summary',text('نقش مدل و دلیل رتبه','Model evidence and ranking')),
        element('p',text('مدل داخلی از کندل‌های بسته‌شده آموزش دیده است. امتیاز رتبه از ترکیب امتیاز فنی، خروجی مدل و تعدیل حافظه تطبیقی می‌آید و بابت Spread و نوسان روزانه کاهش می‌یابد؛ Win Rate نیست.','The internal model learns from closed bars. Ranking uses technical strength, the model output and the existing adaptive-memory adjustment, with spread and daily-volatility penalties; it is not a win rate.')),
        element('p',text('نمونه آموزشی: ','Training samples: ')+(row.ml?.training_samples??'—')+' · '+text('نمونه آزمون زمانی: ','Time-ordered validation samples: ')+(row.ml?.validation_samples??'—')));
      if(row.ml?.horizon_bars)evidence.append(element('p',text('افق مدل: ','Model horizon: ')+row.ml.horizon_bars+text(' کندل همین بازه',' candles of this timeframe')));
      if(row.cost_bps!==null&&row.cost_bps!==undefined)evidence.append(element('p',text('هزینه فرضی رفت‌وبرگشت موتور: ','Engine assumed round-trip cost: ')+(row.cost_bps/100).toFixed(3)+'%'));
      article.append(evidence);
      if(row.liquidity){
        article.append(element('p',text('حجم ۲۴ ساعت این صرافی: ','Venue 24h quote volume: ')+price(row.liquidity.quote_volume_24h)+' USDT · '+text('Spread: ','Spread: ')+(row.liquidity.spread_bps/100).toFixed(3)+'%','recommendationMeta'));
      }
      const news=element('details',null,'newsEvidence');news.append(element('summary',text('خبرها و منبع بررسی','News evidence and sources')));
      const newsList=element('ul');
      for(const a of row.news?.articles||[]){
        const href=safeNewsLink(a.url);if(!href)continue;
        const item=element('li'),link=element('a',a.title);link.href=href;link.target='_blank';link.rel='noopener noreferrer';
        item.append(link,element('small',' · '+a.publisher+' · '+new Date(a.published_at*1000).toLocaleString(locale()==='en'?'en-GB':'fa-IR')));newsList.append(item);
      }
      news.append(newsList,element('p',text('این بخش تیترهای مرتبط منابع مشخص را بررسی می‌کند؛ جست‌وجوی کامل اینترنت یا بررسی قرارداد توکن انجام نشده است.','This checks matching headlines from named feeds; it is not an exhaustive web search or a token-contract audit.')));article.append(news);
      const review=row.external_ai;
      if(review?.status==='reviewed'){
        const box=element('div',null,'externalReview');
        const decision=review.decision==='APPROVE'?text('موافقت با نامزد','Candidate approved'):review.decision==='REJECT'?text('رد نامزد','Candidate rejected'):text('نیازمند احتیاط','Caution');
        box.append(element('b',text('بازبینی خبری AI: ','AI news review: ')+decision),element('p',review.reason));
        for(const w of review.warnings||[])box.append(element('p',w));
        box.append(element('small',review.model||''));article.append(box);
      }else article.append(element('p',text('مدل داخلی: بررسی قیمت. AI خبری بیرونی: ','Local model: price analysis. External news AI: ')+(review?.status==='not_requested'||!review?text('درخواست نشده','not requested'):text('پاسخ معتبر نداریم','no valid response')),'muted'));
      const href=chartLink(row);
      if(href){
        const link=element('a',text('بررسی روی چارت','Review on chart'),'recommendationChartLink');link.href=href;
        link.addEventListener('click',event=>{if(now()>=Number(row.valid_until)){event.preventDefault();error='snapshot_expired';render();load();}});
        article.append(link);
      }
      return article;
    }
    function render(){
      const lang=locale(),data=payload||{status:'idle',examined:0,total:12},rows=currentRows(data,now());
      get('recommendationTitle').textContent=text('پیشنهاد معامله میم‌کوین‌ها','Meme coin trade ideas');
      get('recommendationIntro').textContent=text('بررسی ۱۲ میم‌کوین منتخب؛ تا ۵ نامزد با تأیید موتور و مدل داخلی، نقدشوندگی و خبر مرتبط. ارزهای اصلی در این فهرست نیستند. این بررسی تضمین سود ندارد.','Scan 12 selected meme coins for up to 5 candidates passing engine, local ML, liquidity and relevant-news checks. Major coins are excluded. Profit is not guaranteed.');
      get('recommendationFrameLabel').textContent=text('بازه بررسی','Scan timeframe');
      get('recommendationGuide').textContent=text('اسکن پایه از داده عمومی صرافی‌ها، مدل داخلی و تیترهای ۷۲ ساعت اخیر ناشران مشخص استفاده می‌کند. بازبینی بیرونی AI فقط با انتخاب گزینه بالا اجرا می‌شود. پیش از معامله، قیمت و شرایط را روی چارت دوباره بررسی کنید.','The base scan uses public exchange data, local ML and up to 72 hours of headlines from named publishers. External AI review runs only when selected above. Recheck the chart and current entry conditions before acting.');
      get('recommendationWatchTitle').textContent=text('زیر نظر؛ هنوز پیشنهاد ورود نیست','Watchlist; entry not confirmed');
      get('recommendationDiagnosticsTitle').textContent=text('نتیجه بررسی همه ارزها','All scanned market results');
      get('recommendationRankingNote').textContent=text('ترتیب کارت‌ها بر اساس امتیاز ترکیبی است. عدد Model Confidence، احتمال سود معامله نیست. قیمت‌ها مربوط به زمان بررسی‌اند؛ پایان اعتبار کارت به معنی پایان معامله نیست. جهت فروش به امکان شورت در حساب شما نیاز دارد.','Cards are ordered by their combined score. Model confidence is not a trade’s chance of profit. Prices are snapshots; card expiry does not close a trade. Short ideas require a short-capable account.');
      for(const option of select.options)option.textContent=({'5':text('۵ دقیقه','5 minutes'),'15':text('۱۵ دقیقه','15 minutes'),'30':text('۳۰ دقیقه','30 minutes'),'60':text('۱ ساعت','1 hour'),'240':text('۴ ساعت','4 hours')})[option.value];
      const remaining=Math.max(0,Math.ceil(Number(data.next_scan_at||0)-now()));
      button.disabled=requesting||Boolean(data.busy)||remaining>0;
      select.disabled=requesting;
      button.textContent=requesting?text('در حال ارسال…','Submitting…'):data.busy?text('اسکن در حال انجام است','Scan in progress'):remaining>0?text(`بررسی بعدی تا ${remaining} ثانیه دیگر`,`Rescan available in ${remaining}s`):text('بررسی بازار و پیشنهاد معامله','Scan for trade ideas');
      const errors={scan_busy:text('یک اسکن دیگر روی سرور در حال اجراست؛ پس از پایان دوباره بررسی کنید.','Another scan is running; retry when it finishes.'),
        scan_cooldown:text('برای جلوگیری از درخواست تکراری، تا فعال‌شدن دکمه صبر کنید.','Wait for the button to become available before rescanning.'),
        unauthorized:text('نشست ورود تمام شده است؛ دوباره وارد حساب شوید.','Your session has expired; sign in again.'),
        scan_unavailable:text('اسکن شروع نشد؛ دوباره تلاش کنید.','The scan could not start; retry.'),
        connection:text('پاسخ سرور دریافت نشد؛ اتصال را بررسی و دوباره تلاش کنید.','The server did not respond; check connectivity and retry.'),
        external_ai_disabled:text('بازبین بیرونی در تنظیمات مدیر فعال نیست؛ گزینه AI بیرونی را خاموش کنید یا مدیر آن را فعال کند.','External AI is disabled in admin settings. Uncheck external review or ask the administrator to enable it.'),
        snapshot_expired:text('پیشنهاد قبلی قدیمی شده است؛ اسکن تازه لازم است.','The previous idea has expired; start a fresh scan.')};
      let message=data.status==='idle'?text('برای دریافت پیشنهادها، دکمه بررسی بازار را بزنید.','Press Scan for trade ideas to start.'):
        data.status==='cancelled'?text('تنظیمات تحلیل تغییر کرده است؛ یک اسکن تازه شروع کنید.','Analysis settings changed; start a fresh scan.'):
        data.status==='failed'?text('اسکن کامل نشد؛ دوباره تلاش کنید.','The scan did not complete; retry.'):
        text(`${data.examined} از ${data.total} ارز بررسی شده · ${rows.recommendations.length} پیشنهاد فعلی`,`${data.examined} of ${data.total} markets checked · ${rows.recommendations.length} current ideas`);
      if(data.status==='running'&&data.active_asset)message+=' · '+text(`در حال بررسی ${data.active_asset}`,`Checking ${data.active_asset}`);
      if(data.status==='partial')message+=' · '+text('مهلت این نوبت تمام شد؛ ارزهای باقی‌مانده در نوبت بعد در اولویت‌اند.','This scan reached its time budget; remaining assets are checked first next time.');
      if(error)message=errors[error]||errors.connection;
      status.textContent=message;
      const sourceStatus=get('recommendationSources');
      if(sourceStatus)sourceStatus.textContent=(data.sources||[]).map(source=>source.name+': '+(source.status==='ok'?text('دریافت شد','received'):source.status==='no_recent_items'?text('خبر تازه ندارد','no recent news'):text('در دسترس نیست','unavailable'))).join(' · ');
      const aiChoice=get('recommendationExternalAI');if(aiChoice)aiChoice.disabled=requesting||Boolean(data.busy);
      const empty=get('recommendationEmpty');
      empty.hidden=rows.recommendations.length>0||data.status==='idle';
      empty.textContent=text('فعلاً موردی با همهٔ شروط موتور، مدل، نقدشوندگی و شواهد خبری پیدا نشده است. علت‌ها را در فهرست زیر ببینید؛ فهرست زیر نظر مجوز ورود نیست.','No current idea passes all engine, model, liquidity and news checks. See the reasons below; watchlist items are not entry approvals.');
      const key=JSON.stringify([data.id,data.examined,lang,rows.recommendations,rows.watchlist,data.status]);
      if(key!==cardsKey){
        cardsKey=key;
        get('recommendationCards').replaceChildren(...rows.recommendations.map((r,i)=>card(r,false,i)));
        get('recommendationWatchCards').replaceChildren(...rows.watchlist.map((r,i)=>card(r,true,i)));
        get('recommendationWatch').hidden=!rows.watchlist.length;
        get('recommendationDiagnostics').hidden=!(data.diagnostics||[]).length;
        get('recommendationDiagnosticsRows').replaceChildren(...(data.diagnostics||[]).map(row=>element('li',row.asset+' — '+explanation(row,lang))));
      }
    }
    function later(){
      if(stopped)return;cancel(timer);
      const data=payload||{};
      if(error==='unauthorized')return;
      if(data.status==='idle'&&!data.busy&&!error)return;
      timer=schedule(()=>{if(!doc.hidden)load();else later();},data.busy?3000:15000);
    }
    async function load(start=false){
      if(stopped)return;
      const token=++generation,activeFrame=select.value,requestStarted=clock();
      cancel(timer);cancel(requestTimer);controller?.abort();controller=new AbortController();
      const requestController=controller;let timedOut=false;
      const timeout=schedule(()=>{timedOut=true;requestController.abort();},15000);requestTimer=timeout;
      requesting=true;error='';render();
      try{
        const response=await fetcher('/api/recommendations'+(start?'':'?timeframe='+encodeURIComponent(activeFrame)),{
          method:start?'POST':'GET',cache:'no-store',signal:controller.signal,
          ...(start?{headers:{'Content-Type':'application/json'},body:JSON.stringify({timeframe:activeFrame,...(get('recommendationExternalAI')?.checked?{external_ai:true,language:locale()}:{})})}:{})});
        const data=await response.json();
        if(token!==generation||stopped)return;
        // Slow transport consumes snapshot validity; it must not start a fresh validity window on receipt.
        if(data.timeframe===activeFrame){payload=data;if(Number.isFinite(data.server_time)&&data.server_time>0)offset=data.server_time*1000-requestStarted;}
        else if(response.ok)error='connection';
        if(!response.ok){
          error=response.status===401?'unauthorized':data.error||'connection';
          if(response.status===401){payload=null;cardsKey='';}
        }
      }catch(e){if(token===generation&&!stopped&&(e.name!=='AbortError'||timedOut))error='connection';}
      finally{cancel(timeout);if(token===generation&&!stopped){requesting=false;render();later();}}
    }
    button.addEventListener('click',()=>load(true));
    select.addEventListener('change',()=>{payload=null;cardsKey='';load();});
    const languageChanged=()=>{cardsKey='';render();};
    const visible=()=>{if(!doc.hidden)load();};
    doc.addEventListener('arash-language-change',languageChanged);
    doc.addEventListener('visibilitychange',visible);
    render();load();
    return {load,render,destroy(){stopped=true;generation++;cancel(timer);cancel(requestTimer);controller?.abort();doc.removeEventListener('arash-language-change',languageChanged);doc.removeEventListener('visibilitychange',visible);}};
  }
  const api={chartLink,safeNewsLink,currentRows,explanation,mount};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else{
    root.ArashRecommendations=api;
    if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',()=>mount(),{once:true});else mount();
  }
})(typeof window==='undefined'?globalThis:window);
