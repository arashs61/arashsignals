'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
const market = document.querySelector("#market");
const source = document.querySelector("#source");
const custom = document.querySelector("#customSymbol");
const capital = document.querySelector("#capital");
const risk = document.querySelector("#risk");
const maxLossPercent = document.querySelector("#maxLossPercent");
const contractLeverage = document.querySelector("#contractLeverage");
const specContractSize = document.querySelector("#specContractSize");
const specMinLot = document.querySelector("#specMinLot");
const specLotStep = document.querySelector("#specLotStep");
const specMaxLot = document.querySelector("#specMaxLot");
const specSpread = document.querySelector("#specSpread");
const specSlippage = document.querySelector("#specSlippage");
const specCommission = document.querySelector("#specCommission");
const specCommissionPercent = (() => {
  let input = document.querySelector("#specCommissionPercent");
  if (input) return input;
  const label = document.createElement("label");
  label.textContent = "کارمزد رفت‌وبرگشت درصدی از ارزش معامله";
  input = Object.assign(document.createElement("input"), {
    id: "specCommissionPercent", type: "number", min: "0", step: "any", placeholder: "طبق سطح حساب"
  });
  label.appendChild(input);
  specCommission.closest("label")?.after(label);
  return input;
})();
const specQuoteRate = document.querySelector("#specQuoteRate");
const confirmContractSpecs = document.querySelector("#confirmContractSpecs");
const brokerProfile = document.querySelector("#brokerProfile");
const brokerAccount = document.querySelector("#brokerAccount");
const brokerApplyButton = document.querySelector("#applyBrokerProfile");
const brokerProfileStatus = document.querySelector("#brokerProfileStatus");
const brokerProfileSource = document.querySelector("#brokerProfileSource");
const realizedPnl = document.querySelector("#realizedPnl");
const markTradeOpened = (() => {
  let button = document.querySelector("#markTradeOpened");
  if (button) return button;
  button = Object.assign(document.createElement("button"), {
    id: "markTradeOpened", type: "button", textContent: "این معامله را باز کردم", disabled: true
  });
  button.className = "primary";
  document.querySelector(".outcomeEntry .realizedResult")?.before(button);
  return button;
})();
const virtualField = (value = "") => Object.assign(document.createElement("input"), { value });
const aiProvider = document.querySelector("#aiProvider") || virtualField("none");
const externalApiKey = document.querySelector("#externalApiKey") || virtualField();
const externalModel = document.querySelector("#externalModel") || virtualField();
const externalBaseUrl = document.querySelector("#externalBaseUrl") || virtualField();
let frame = "5";
let sourceManual = false;
let signal = null;
let signalTracking = null;
let signalSource = "";
let signalMessage = "";
let serverEngineStatus = null;
let lastIssuedSignal = null;
let previousCompletedPlan = null;
let machineLearningState = null;
let machineLearningGateMode = "strict";
let automaticPaperState = null;
let nativeChart = null;
let candleSeries = null;
let levelSeriesRefs = [];
let entryMarkerSeries = null;
let chartCandles = [];
// Display history can grow while strategy inputs remain the latest REST window.
let liveAnalysisCandles = [];
let chartDisplayLength = 0;
let chartResizeObserver = null;
let chartNavigation = null;
let chartHistory = null;
let chartMode = 'site';
let hostedChart = null;
let displayAbortController = null;
let signalAbortController = null;
let analysisRefreshBusy = false;
let liveAnalysisNeedsReload = false;
let analysisLatestPrice = NaN;
let analysisLatestCandleTime = 0;
let usingFallbackChart = false;
let lastAIReviewKey = "";
let lastAIReviewAttemptAt = 0;
let latestAIReview = null;
let latestMemoryReview = null;
let latestAIState = null;
let currentUsername = "";
let currentUserRole = "user";
let enginePolicy = null;
let centralAiEnabled = false;
let centralAiConfigured = false;
let gonkaModelReviewAvailable = false;
let freeOnlyMode = false;
let centralAiProvider = "deepseek";
let centralAiModel = "deepseek-chat";
let modelReviewState = null;
let modelReviewKey = '';
let modelReviewAbort = null;
let modelReviewRetryTimer = null;
let modelReviewAttempts = 0;
let liveRefreshTimer = null;
let livePriceTimer = null;
let liveRefreshBusy = false;
let lastHistoryBarTime = 0;
let refreshGeneration = 0;
let chartPlanViewContext = "";
let marketDecisionBoard = null;
let lastNotifiedSignalKey = "";
let lastEntryTimingNotificationKey = "";
let lastConditionalSetupIdentity = "";
let candleCountdownTimer = null;
let manualLots = 0;
let contractSpecsCustomized = false;
let lastTerminalSignalStatus = "";
let lastCalculation = { ready: false, stopLoss: 0, tp1: 0, tp2: 0, tp3: 0 };
let savingOutcome = false;
let outcomeSignalId = 0;
let trackedTrade = null;
let lastExecutionSnapshotKey = "";
let marketDataExact = false;
let marketDataProvider = "";
let marketDataStatus = {};
let preferencesLoaded = false;
let preferenceSaveTimer = null;
let confirmationDataExact = false;
let lastMarketDataAt = 0;
const SIGNAL_MODEL_PREFIX = "v12.";
const TRUSTED_SIGNAL_SOURCES = new Set(["server_native", "tradingview_webhook"]);
const SIGNAL_MODEL_VERSION = "v12.19 RSI Timeframe Ensemble";
const LIVE_REFRESH_MS = 5000;
const LIVE_PRICE_MS = 1000;
const CHART_REQUEST_TIMEOUT_MS = 10000;
const PREVIEW_DISPLAY_MIN_SCORE = 45;

const money = (number) => new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD"
}).format(number);
const marketPrice = (number) => Number(number).toLocaleString("en-US", {
  minimumFractionDigits: Number(number) < 1 ? 6 : Number(number) < 100 ? 4 : 2,
  maximumFractionDigits: Number(number) < 1 ? 6 : Number(number) < 100 ? 4 : 2
});

function marketProviderLabel(provider = marketDataProvider) {
  const raw = String(provider || "").trim();
  const directBackup = raw.includes("پشتیبان مستقیم");
  let label = raw
    .replace("Binance Spot", "بازار نقدی بایننس")
    .replace("Bybit Spot", "بازار نقدی بای‌بیت")
    .replace("Coinbase Exchange", "صرافی کوین‌بیس")
    .replace("Twelve Data", "دوازده‌دیتا")
    .replace("server_native", "موتور مستقل سرور")
    .replace("server_shadow", "معامله آزمایشی خودکار")
    .replace("tradingview_webhook", "هشدار تریدینگ‌ویو")
    .replace(/Yahoo Finance proxy for .*/i, "یاهو فایننس؛ منبع پشتیبان");
  if (!label) label = "نامشخص";
  if (directBackup && !label.includes("پشتیبان مستقیم")) label += " · پشتیبان مستقیم";
  return label;
}

function setupReasonFa(reason = "", history = null) {
  if(reason==='higher_timeframes_incomplete'&&history?.length)return window.ArashGuidance.confirmationHistory(history,(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
  return window.ArashGuidance.reason(reason, (globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
}

function serverPreviewCandidate(data) {
  if (data?.scenario?.signal_source === 'server_shadow') {
    const saved=data.scenario;
    return {...saved,scenario_id:saved.id,id:0,status:'preview',data_exact:true,
      signal_key:`paper:${saved.id}`,setup_reason:'recorded_paper_scenario'};
  }
  const candidate = data?.engine?.candidate;
  if(!window.ArashSignalSummary.previewGeometryAllowed(data?.engine))return null;
  if (!candidate || !String(candidate.model_version || "").startsWith(SIGNAL_MODEL_PREFIX)) return null;
  return { ...candidate, setup_reason: data.engine.reason || candidate.setup_reason, id: 0, status: "preview" };
}

function acceptServerSignalContext(data) {
  const previousReversalWatch = serverEngineStatus?.reversal_watch;
  serverEngineStatus=data.engine || null;
  if(previousReversalWatch || serverEngineStatus?.reversal_watch)drawSignalLevels();
  const previousPlan=data.previous_plan,previousRecord=previousPlan?.signal;
  previousCompletedPlan=previousRecord&&String(previousRecord.source_symbol||previousRecord.symbol||'').toUpperCase()===selectedChartSymbol().toUpperCase()
    &&String(previousRecord.timeframe)===String(frame)?previousPlan:null;
  renderTradeOutcomeEvidence(data.trade_outcome_model || null);
  if (chartMode === 'tradingview') {
    const analysis=data.analysis_data || {exact_source:false,data_status:{status:'unavailable',usable_for_signal:false}};
    acceptMarketPayload(analysis);
    analysisLatestPrice=Number(analysis.latest_price) || NaN;
    analysisLatestCandleTime=Number(analysis.latest_candle_time) || 0;
    setLiveStatus(marketDataExact);
  }
  const previous=data.last_issued_signal || (data.signal?{...data.signal,tracking_status:data.tracking?.status}:null);
  lastIssuedSignal=window.ArashGuidance.issuedSignalMatches(previous,previous?.signal_source || data.source,selectedChartSymbol(),frame)?previous:null;
  if(typeof queueModelReview==='function')queueModelReview();
}

let signalRequestSequence = 0;
function beginSignalRequest() {
  return {sequence:++signalRequestSequence,generation:refreshGeneration,
    symbol:selectedChartSymbol(),timeframe:String(frame),chartMode};
}

function signalRequestIsCurrent(request) {
  return request.sequence===signalRequestSequence && request.generation===refreshGeneration
    && request.symbol===selectedChartSymbol() && request.timeframe===String(frame) && request.chartMode===chartMode;
}

function signalRecordMatchesContext(record, symbol, timeframe) {
  if (!record) return true;
  const normalizeFrame=value=>String(value).toUpperCase().replace(/M$/,'').replace(/^1D$/,'D');
  const boundSymbol=record.source_symbol || record.symbol;
  return (!boundSymbol || String(boundSymbol).toUpperCase()===String(symbol).toUpperCase())
    && (!record.timeframe || normalizeFrame(record.timeframe)===normalizeFrame(timeframe));
}

function signalResponseMatchesContext(data, request) {
  if (!data || typeof data!=='object' || Array.isArray(data)) return false;
  // Queued and unavailable responses can omit identity. Every identity that is
  // present must belong to the requested market, including historical records.
  const records=[data,data.signal,data.scenario,data.last_issued_signal,data.previous_plan?.signal,
    data.engine,data.engine?.candidate,data.analysis_data,data.analysis_data?.data_status];
  if (!records.every(record=>signalRecordMatchesContext(record,request.symbol,request.timeframe))) return false;
  const trackingMatches=(record,tracking)=>tracking?.signal_id==null || Number(tracking.signal_id)===Number(record?.id);
  if (!trackingMatches(data.signal,data.tracking) || !trackingMatches(data.scenario,data.scenario_tracking)
      || !trackingMatches(data.previous_plan?.signal,data.previous_plan?.tracking)) return false;
  const displayed=data.display_phase==='paper_scenario'?data.scenario:data.signal;
  if (data.authoritative_display_id!=null && Number(data.authoritative_display_id)!==Number(displayed?.id)) return false;
  return !data.authoritative_display_source || data.authoritative_display_source===(displayed?.signal_source || data.source);
}

function storedMachineLearning(signalData) {
  if (!signalData?.ai_payload) return null;
  if (typeof signalData.ai_payload === "object") return signalData.ai_payload;
  try { return JSON.parse(signalData.ai_payload); } catch (_) { return null; }
}

function ensureMachineLearningPanel() {
  if (document.querySelector("#mlPanelTitle")) return;
  const reviewPanel = document.querySelector(".aiReview");
  if (!reviewPanel) return;
  const panel = document.createElement("section");
  panel.className = "mlPanel panel";
  panel.setAttribute("aria-labelledby", "mlPanelTitle");
  panel.innerHTML = `<div class="mlPanelHeader"><div><span class="kicker">هسته پیش‌بینی واقعی نسخه ۱۲</span><h2 id="mlPanelTitle">XGBoost و تشخیص Market Regime</h2><p id="mlAnalysisScope" class="muted"></p><p id="mlEngineStatus" class="mlEngineStatus">در حال آموزش روی کندل‌های بسته‌شده…</p></div><span class="mlSafety">Model Confidence، احتمال قطعی برد نیست</span></div><div class="mlMetrics"><article><small>جهت مدل</small><b id="mlDirection">—</b></article><article><small>Model Confidence</small><b id="mlConfidence">—</b></article><article><small>Market Regime</small><b id="mlRegime">—</b></article><article><small>Balanced Accuracy (Out-of-Sample)</small><b id="mlValidation">—</b></article><article><small>Net Expectancy پس از هزینه</small><b id="mlExpectancy">—</b></article><article><small>اندازه داده</small><b id="mlSamples">—</b></article></div><div class="mlDetails"><p><span>مهم‌ترین عوامل</span><b id="mlFeatures">در حال محاسبه…</b></p><p><span>Validation Gates</span><b id="mlGateSummary">در حال آزمون Walk-Forward…</b></p></div>`;
  reviewPanel.before(panel);
}

function renderMachineLearning(state = machineLearningState) {
  const status=document.querySelector('#mlEngineStatus');if(!status)return;
  let audit=document.querySelector('#intelligenceAudit');
  if(!audit){audit=document.createElement('p');audit.id='intelligenceAudit';audit.className='intelEvidence';audit.style.whiteSpace='pre-line';status.after(audit);}
  audit.textContent=window.ArashIntelligenceEvidence?.evidence(state,serverEngineStatus?.news,(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa')||'';
  let newsLinks=document.querySelector('#intelligenceNewsLinks');
  if(!newsLinks){newsLinks=document.createElement('ul');newsLinks.id='intelligenceNewsLinks';audit.after(newsLinks);}
  newsLinks.replaceChildren();
  for(const item of [...(serverEngineStatus?.news?.asset_articles||[]),...(serverEngineStatus?.news?.macro_articles||[])].slice(0,6)){
    const href=window.ArashIntelligenceEvidence?.safeLink(item.url);if(!href)continue;
    const li=document.createElement('li'),a=document.createElement('a');a.href=href;a.target='_blank';a.rel='noopener noreferrer';a.textContent=item.title+' · '+item.publisher+' · '+new Date(item.published_at*1000).toISOString();li.append(a);newsLinks.append(li);
  }
  const set=(id,value)=>{const el=document.querySelector(id);if(el)el.textContent=value;};
  set('#mlAnalysisScope',dataText('خروجی این کارت برای تحلیل تازه بازار است؛ جهت و سطح‌های سیگنال ثبت‌شده را تغییر نمی‌دهد.','This card describes fresh market analysis; it does not change a recorded signal’s direction or levels.'));
  const mode=dataText('در نسخهٔ فعلی، ورود تازه به تأیید مدل معتبر و هم‌جهت نیاز دارد.','In this version, a new entry requires a validated, aligned model.');
  if(!state?.available){
    const n=Number(state?.training_samples)||0, required=Number(state?.minimum_training_samples)||260;
    const dataReason=['latest_features_unavailable','invalid_candle_timestamp'].includes(state?.reason);
    const dataDetail=dataReason?(window.ArashGuidance?.modelStatus({ml_available:false,ml_reason:state.reason,training_samples:state.training_samples},(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa')||dataText('دادهٔ کندل معتبر نیست؛ پیش‌بینی تازه تا دریافت داده معتبر متوقف است.','Candle data is unusable; current prediction is paused until valid data is available.')):'';
    const detail=dataReason?dataDetail:state?.reason==='not_enough_target_classes'?dataText('تعداد کندل کافی است، اما نمونه‌های خرید، فروش و خنثی تنوع کافی ندارند؛ بازه طولانی‌تر یا شرایط تازه بازار لازم است.','There are enough bars, but long, short and neutral examples lack diversity. More varied history is needed.'):state?.reason==='not_enough_training_data'?dataText(`${n} نمونه قابل آموزش از حداقل ${required} آماده است؛ همه کندل‌های دریافتی قابل آموزش نیستند.`,`${n} usable training samples; at least ${required} required. Not every downloaded candle is a usable training example.`):dataText('مدل هنوز نتیجه‌ای نداده؛ وضعیت داده و نصب کتابخانه‌ها را بررسی کنید.','No model result yet. Check data and model dependencies.');
    status.textContent=detail+' '+mode;status.className='mlEngineStatus warning';
    ['#mlDirection','#mlConfidence','#mlRegime','#mlValidation','#mlExpectancy'].forEach(id=>set(id,'—'));
    set('#mlSamples',dataReason?String(n):`${n}/${required}`);set('#mlFeatures',dataText('هنوز نتیجه قابل استفاده نداریم.','No usable result yet.'));set('#mlGateSummary',dataReason?dataText('داده بازار قابل استفاده نیست','Market data unusable'):dataText('آموزش کامل نشده','Training incomplete'));return;
  }
  const names={LONG:dataText('گرایش خرید','Long bias'),SHORT:dataText('گرایش فروش','Short bias'),WAIT:dataText('بدون جهت کافی','No clear direction')};
  const regimes={TREND:dataText('Trend','Trending'),RANGE:dataText('Range','Ranging'),VOLATILE:dataText('Volatile','Volatile')};
  const v=state.validation||{},g=state.gates||{};
  status.textContent=(state.approved?dataText('مدل آزمون کیفیت را گذرانده است. ','The model quality gate passed. '):dataText('مدل محاسبه شد، ولی هنوز تأیید کیفیت ندارد. ','The model ran, but its quality gate did not pass. '))+mode;
  status.className='mlEngineStatus '+(state.approved?'approved':'caution');
  set('#mlDirection',names[state.signal]||'—');set('#mlConfidence',`${(100*Number(state.confidence||0)).toFixed(1)}%`);
  set('#mlRegime',regimes[state.regime]||'—');set('#mlValidation',Number.isFinite(Number(v.balanced_accuracy))?`${(100*Number(v.balanced_accuracy)).toFixed(1)}%`:'—');
  const expectancy=state.approved===true&&Number(v.samples)>0&&typeof v.net_expectancy_bps==='number'&&Number.isFinite(v.net_expectancy_bps)?`${v.net_expectancy_bps.toFixed(2)} bps`:'—';
  set('#mlExpectancy',expectancy);
  set('#mlSamples',dataText(`${state.training_samples||0} آموزش / ${v.samples||0} آزمون`,`${state.training_samples||0} train / ${v.samples||0} validation`));
  set('#mlFeatures',dataText('مدل از تغییر قیمت، روند، نوسان و حجم کندل‌های بسته‌شده استفاده می‌کند.','The model uses price changes, trend, volatility and volume from closed candles.'));
  set('#mlGateSummary',[[g.confidence,dataText('Confidence','Prediction strength')],[g.validation,dataText('Out-of-Sample Validation','Held-out validation')],[g.regime,dataText('شرایط بازار','Market conditions')]].map(([ok,label])=>`${ok?'✓':'×'} ${label}`).join(' · '));
}

function updateExecutionBrokerBadge() {
  const badge = document.querySelector("#executionBroker");
  if (!badge || !window.ArashBrokers) return;
  const selected = window.ArashBrokers.broker(brokerProfile?.value || "opo");
  badge.textContent = `اجرای معامله: ${selected.name}`;
  badge.title = "این کارگزار محل اجرای سفارش است و الزاماً منبع قیمت نمودار نیست.";
}

async function loadUser() {
  const response = await fetch("/api/me");
  if (!response.ok) return;
  const data = await response.json();
  enginePolicy=data.engine_policy || null;
  currentUsername = data.user.username;
  currentUserRole = data.user.role;
  centralAiEnabled = Boolean(data.ai_enabled);
  centralAiConfigured = Boolean(data.central_ai?.configured ?? data.ai_enabled);
  gonkaModelReviewAvailable = data.model_review_fallback_available === true;
  freeOnlyMode = Boolean(data.central_ai?.free_only);
  centralAiProvider = data.central_ai?.provider || "deepseek";
  centralAiModel = data.central_ai?.model || "";
  const centralProviderNames = { deepseek: "دیپ‌سیک", openai: "اوپن‌ای‌آی", openrouter: "اوپن‌روتر", custom: "سرویس دلخواه" };
  document.querySelector("#displayName").textContent = data.user.display_name;
  loadPersonalSettings();
  await loadAccountPreferences();
  if (freeOnlyMode) aiProvider.value='none';
  if (data.user.role === "admin") document.querySelector("#adminPanel").classList.remove("hidden");
  const centralStatus = document.querySelector("#centralAiStatus");
  if (centralStatus) {
    centralStatus.textContent = centralAiEnabled
      ? `بازبین نهایی ورود با ${centralProviderNames[data.central_ai?.provider] || "سرویس انتخابی مدیر"} فعال است؛ فقط پس از عبور شروط فنی، مدل داخلی و خبرها درخواست ارسال می‌شود.`
      : centralAiConfigured ? "تنظیمات بازبین ذخیره شده، اما بازبین نهایی ورود خاموش است." : "بازبین نهایی ورود هنوز تنظیم نشده است.";
    centralStatus.className = centralAiEnabled ? "green" : "muted";
  }
  renderExternalSelectionCard();
  renderModelReviewCard();
  queueModelReview();
  if (freeOnlyMode) renderReviewCards();
}


function loadPersonalSettings() {
  if (!currentUsername) return;
  try {
    const saved = JSON.parse((globalThis.ArashStorage?.local || localStorage).getItem(`arash-settings-${currentUsername}`) || "{}");
    const savedSource = String(saved.source || "").toUpperCase();
    sourceManual = saved.sourceManual === true;
    if ([...source.options].some((item) => item.value === savedSource)) source.value = savedSource;
    const savedMarket = String(saved.market || "").trim().toUpperCase().replace(/^MT5:/,'OANDA:');
    const marketSource = savedMarket.includes(":") ? savedMarket.split(":", 1)[0] : "";
    // Older builds copied the market's venue into the source selector. Migrate
    // that stale value once, while preserving a source the user chose manually.
    if (savedSource === 'MT5' || (!sourceManual && savedSource && savedSource === marketSource)) source.value='AUTO';
    if (/^[A-Z0-9._-]+:[A-Z0-9._-]+$/.test(savedMarket)) {
      const presetMarket = [...market.options].some((item) => item.value === savedMarket);
      if (!presetMarket) market.add(new Option(savedMarket, savedMarket));
      market.value = savedMarket;
      custom.value = String(saved.customSymbol || (!presetMarket ? savedMarket : "")).trim().toUpperCase();
    }
    const savedFrame = String(saved.frame || "").toUpperCase();
    if (window.ArashTimeframes?.signal_timeframes?.includes(savedFrame)) setActiveTimeframe(savedFrame);
    if (saved.capital != null) capital.value = saved.capital;
    if (saved.risk != null) risk.value = saved.risk;
    if (saved.maxLossPercent != null) maxLossPercent.value = Math.min(Math.max(Number(saved.maxLossPercent) || 2, .1), 10);
    if (saved.contractLeverage != null) contractLeverage.value = String(saved.contractLeverage);
    else if (saved.leverage != null && ["100", "200", "500", "2000"].includes(String(saved.leverage))) contractLeverage.value = String(saved.leverage);
    aiProvider.value = saved.aiProvider || (saved.useDeepSeek ? "deepseek" : "none");
    externalModel.value = saved.externalModel || "";
    externalBaseUrl.value = saved.externalBaseUrl || "";
    if (saved.brokerProfile && window.ArashBrokers.broker(saved.brokerProfile).id === saved.brokerProfile) {
      brokerProfile.value = saved.brokerProfile;
    }
    populateBrokerAccounts(saved.brokerAccount);
    applyDefaultContractSpecification(false);
    applySelectedBrokerProfile({ persist: false, recalculate: false });
    contractSpecsCustomized = Boolean(saved.contractSpecsCustomized);
    if (saved.contractSymbol === selectedChartSymbol() && (contractSpecsCustomized || brokerProfile.value === "custom")) {
      if (saved.specContractSize != null) specContractSize.value = saved.specContractSize;
      if (saved.specMinLot != null) specMinLot.value = saved.specMinLot;
      if (saved.specLotStep != null) specLotStep.value = saved.specLotStep;
      if (saved.specMaxLot != null) specMaxLot.value = saved.specMaxLot;
      if (saved.specSpread != null) specSpread.value = saved.specSpread;
      if (saved.specSlippage != null) specSlippage.value = saved.specSlippage;
      if (saved.specCommission != null) specCommission.value = saved.specCommission;
      if (saved.specCommissionPercent != null) specCommissionPercent.value = saved.specCommissionPercent;
      if (saved.specQuoteRate != null) specQuoteRate.value = saved.specQuoteRate;
      confirmContractSpecs.checked = Boolean(saved.confirmContractSpecs);
    }
    refreshBrokerProfileStatus();
    externalApiKey.value = (globalThis.ArashStorage?.session || sessionStorage).getItem(`arash-ai-key-${currentUsername}`) || "";
    updateAiProviderFields();
    calculate();
  } catch (_) { /* ignore invalid local preferences */ }
}

function persistPersonalSettings() {
  if (!currentUsername) return;
  try {
    (globalThis.ArashStorage?.local || localStorage).setItem(`arash-settings-${currentUsername}`, JSON.stringify({
      market: market.value, source: source.value, sourceManual, frame,
      customSymbol: custom.value.trim().toUpperCase(),
      capital: capital.value, risk: risk.value, maxLossPercent: maxLossPercent.value,
      contractLeverage: contractLeverage.value, aiProvider: aiProvider.value,
      externalModel: externalModel.value.trim(), externalBaseUrl: externalBaseUrl.value.trim(),
      brokerProfile: brokerProfile.value, brokerAccount: brokerAccount.value,
      contractSymbol: selectedChartSymbol(), specContractSize: specContractSize.value,
      specMinLot: specMinLot.value, specLotStep: specLotStep.value, specMaxLot: specMaxLot.value,
      specSpread: specSpread.value, specSlippage: specSlippage.value,
      specCommission: specCommission.value, specCommissionPercent: specCommissionPercent.value,
      specQuoteRate: specQuoteRate.value,
      confirmContractSpecs: confirmContractSpecs.checked, contractSpecsCustomized
    }));
  } catch (_) { /* browsing can continue even if local storage is unavailable */ }
  if (preferencesLoaded) {
    clearTimeout(preferenceSaveTimer);
    preferenceSaveTimer = setTimeout(() => {
      const preferences = {market:market.value,source:source.value,sourceManual,frame,
        capital:Number(capital.value),risk:Number(risk.value),maxLossPercent:Number(maxLossPercent.value)};
      fetch("/api/account/settings", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({preferences})})
        .catch(() => {}); // Local preferences remain usable during a connection loss.
    }, 500);
  }
}

async function loadAccountPreferences() {
  try {
    const response = await fetch("/api/account/settings", {cache:"no-store"});
    if (!response.ok) return;
    const data = await response.json(), p = data.preferences || {};
    if (data.has_saved_preferences) {
      const key = `arash-settings-${currentUsername}`;
      let old = {}; try {old=JSON.parse((globalThis.ArashStorage?.local || localStorage).getItem(key)||"{}");} catch (_) {}
      const merged={...old,...p,customSymbol:""};
      if(old.sourceManual===true&&p.sourceManual!==true)merged.sourceManual=true;
      (globalThis.ArashStorage?.local || localStorage).setItem(key,JSON.stringify(merged));
      (globalThis.ArashStorage?.local || localStorage).setItem(`arash-view-${currentUsername}`,p.view);
      (globalThis.ArashStorage?.local || localStorage).setItem("arash-language",p.language);
      loadPersonalSettings();
      window.ArashI18n?.apply(p.language);
    }
    preferencesLoaded = true;
  } catch (_) { /* Retain browser settings if account settings cannot be fetched. */ }
}

function currentContractSpecification() {
  const defaults = window.ArashRisk.defaultSpecification(selectedChartSymbol());
  return {
    contractSize: Math.max(Number(specContractSize.value) || defaults.contractSize, 0.000001),
    minLot: Math.max(Number(specMinLot.value) || defaults.minLot, 0.000001),
    step: Math.max(Number(specLotStep.value) || defaults.step, 0.000001),
    maxLot: Math.max(Number(specMaxLot.value) || defaults.maxLot, 0.000001),
    unit: defaults.unit
  };
}

function currentIssuedSignal(data) {
  if (!data || typeof data !== 'object') return null;
  if (!TRUSTED_SIGNAL_SOURCES.has(data.source)
      || !String(data.signal?.model_version || '').startsWith(SIGNAL_MODEL_PREFIX)) return null;
  if (data.display_phase === 'recorded') return {...data.signal, display_phase:'recorded'};
  const activeTracking = ['PENDING_ENTRY','OPEN','PARTIAL'].includes(String(data.tracking?.status || '').toUpperCase());
  const currentPhase = data.display_phase ? data.display_phase === 'tracking' : activeTracking;
  return currentPhase ? data.signal : null;
}

function applyDefaultContractSpecification(force = true) {
  const defaults = window.ArashRisk.defaultSpecification(selectedChartSymbol());
  if (force || !specContractSize.value) specContractSize.value = defaults.contractSize;
  if (force || !specMinLot.value) specMinLot.value = defaults.minLot;
  if (force || !specLotStep.value) specLotStep.value = defaults.step;
  if (force || !specMaxLot.value) specMaxLot.value = defaults.maxLot;
  if (force) {
    specSpread.value = 0;
    specSlippage.value = 0;
    specCommission.value = 0;
    specCommissionPercent.value = 0;
    specQuoteRate.value = "";
    confirmContractSpecs.checked = false;
  }
}

function fillBrokerSelect(select, items, preferred) {
  if (window.ArashBrokerPicker?.fillSelect) return window.ArashBrokerPicker.fillSelect(select, items, preferred);
  select.textContent = "";
  for (const item of items) select.appendChild(new Option(item.name, item.id));
  if (items.some((item) => item.id === preferred)) select.value = preferred;
}

function populateBrokerAccounts(preferredAccount = "") {
  const selectedBroker = window.ArashBrokers.broker(brokerProfile.value || "opo");
  fillBrokerSelect(brokerAccount, selectedBroker.accounts, preferredAccount);
}

function currentBrokerRecommendation() {
  const defaults = window.ArashRisk.defaultSpecification(selectedChartSymbol());
  return window.ArashBrokers.recommendation(
    brokerProfile.value || "opo", brokerAccount.value, selectedChartSymbol(), defaults
  );
}

function refreshBrokerProfileStatus(recommendation = currentBrokerRecommendation()) {
  brokerProfileStatus.textContent = recommendation.status;
  brokerProfileStatus.className = `brokerProfileStatus ${recommendation.completeness === "manual" ? "warning" : "estimated"}`;
  if (recommendation.broker.sourceUrl) {
    brokerProfileSource.href = recommendation.broker.sourceUrl;
    brokerProfileSource.textContent = `${recommendation.broker.source} ↗`;
    brokerProfileSource.classList.remove("hidden");
  } else {
    brokerProfileSource.classList.add("hidden");
  }
}

function applySelectedBrokerProfile({ persist = true, recalculate = true } = {}) {
  const recommendation = currentBrokerRecommendation();
  specContractSize.value = recommendation.contractSize;
  specMinLot.value = recommendation.minLot;
  specLotStep.value = recommendation.step;
  specMaxLot.value = recommendation.maxLot;
  specSpread.value = recommendation.spread == null ? "" : recommendation.spread;
  specSlippage.value = recommendation.slippage == null ? "" : recommendation.slippage;
  specCommission.value = recommendation.commission == null ? "" : recommendation.commission;
  specCommissionPercent.value = recommendation.commissionPercent == null ? "" : recommendation.commissionPercent;
  specQuoteRate.value = recommendation.quoteRate == null ? "" : recommendation.quoteRate;
  if (recommendation.leverage && [...contractLeverage.options].some((option) => Number(option.value) === recommendation.leverage)) {
    contractLeverage.value = String(recommendation.leverage);
  }
  contractSpecsCustomized = false;
  confirmContractSpecs.checked = false;
  refreshBrokerProfileStatus(recommendation);
  updateExecutionBrokerBadge();
  applySelectedBrokerProfile.lastAppliedSelection = `${brokerProfile.value}:${brokerAccount.value}`;
  if (recalculate) calculate();
  if (persist) persistPersonalSettings();
}

function initializeBrokerProfiles() {
  if (!window.ArashBrokers?.BROKERS?.length) {
    window.ArashBrokerPicker?.fail();
    return false;
  }
  const initialBroker = brokerProfile.value || "opo", initialAccount = brokerAccount.value || "standard";
  fillBrokerSelect(brokerProfile, window.ArashBrokers.BROKERS, initialBroker);
  populateBrokerAccounts(initialAccount);
  applySelectedBrokerProfile({ persist: false, recalculate: false });
  updateExecutionBrokerBadge();
  return true;
}

function selectedChartSymbol() {
  const raw = market.value.toUpperCase();
  const ticker = raw.includes(":") ? raw.split(":").pop() : raw;
  if (source.value === "AUTO") return raw;
  const cryptoBase = ticker.replace(/USDT?$/, "");
  const isCrypto = ticker.endsWith("USDT") || ["BINANCE", "BYBIT", "OKX", "KUCOIN", "KRAKEN", "COINBASE"].includes(raw.split(":")[0]) || ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "BNB"].includes(cryptoBase);
  const cryptoSource = ["BINANCE", "COINBASE", "BYBIT", "OKX", "KUCOIN", "KRAKEN"].includes(source.value);
  const forexSource = ["OANDA", "FOREXCOM", "FXCM"].includes(source.value);
  if ((cryptoSource && !isCrypto) || (forexSource && isCrypto)) return raw;
  let adjusted = ticker;
  // Keep the requested quote currency when selecting another exchange.
  if (["OANDA", "FOREXCOM", "FXCM"].includes(source.value)) adjusted = ticker.replace(/USDT$/, "USD");
  return `${source.value}:${adjusted}`;
}

function intervalSeconds(value = frame) {
  const seconds=window.ArashTimeframes.seconds[value];
  if(!seconds)throw new Error('unsupported_timeframe');
  return seconds;
}

function confirmedCandles(candles, timeframe) {
  if (!candles?.length) return [];
  const seconds = intervalSeconds(timeframe);
  return candles.filter(candle => Number(candle.time) + seconds <= Math.floor(Date.now() / 1000));
}

function confirmationFrames(timeframe) {
  const frames=window.ArashTimeframes.confirmations[timeframe];
  if(!frames)throw new Error('unsupported_signal_timeframe');
  return frames;
}

async function loadConfirmationCandles() {
  const [midFrame, highFrame] = confirmationFrames(frame);
  const symbol = selectedChartSymbol();
  const minimum=Math.max(30,Math.min(200,Math.round(200*900/intervalSeconds(frame))));
  const load = async (timeframe) => {
    const response = await fetch(`/api/candles?symbol=${encodeURIComponent(symbol)}&timeframe=${timeframe}&min_closed=${minimum}&confirm=${Date.now()}`, { cache: "no-store", signal: chartRequestSignal(signalAbortController) });
    if (!response.ok) return { candles: [], exact: false, provider: "" };
    const data = await response.json();
    return {
      candles: confirmedCandles(data.candles || [], timeframe),
      exact: Boolean(data.exact_source),
      provider: String(data.provider || "")
    };
  };
  const [midResult, highResult] = await Promise.all([load(midFrame), load(highFrame)]);
  return {
    mid: midResult.candles, high: highResult.candles, midFrame, highFrame,
    exact: midResult.exact && highResult.exact,
    providers: [midResult.provider, highResult.provider].filter(Boolean)
  };
}

function chartDataWithFutureSpace(candles) {
  if (!candles.length) return [];
  return candles; // rightOffset supplies empty space without future data points.
}

function updateLegendConnection(ok) {
  const state = document.querySelector("#legendLiveState");
  if (!state) return;
  state.classList.toggle("offline", !ok);
  state.lastChild.textContent = ok ? " زنده" : " قطع ارتباط";
}

function updatePriceLadder(exact=marketDataExact) {
  window.ArashPriceLadder?.render({price:chartCandles.at(-1)?.close,exact,
    language:(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'),document});
}

function updateChartLegend(candle, previousCandle = null) {
  updatePriceLadder();
  if (!candle) return;
  const selectedOption = market?.options?.[market.selectedIndex];
  const marketName = selectedOption?.textContent?.trim() || "بازار انتخابی";
  const intervalLabel = String(frame).toUpperCase() === "D" ? "1D" : `${frame}m`;
  const open = Number(candle.open), close = Number(candle.close);
  const change = close - open;
  const percent = open ? change / open * 100 : 0;
  const directionClass = change >= 0 ? "positive" : "negative";
  document.querySelector("#legendSymbol").textContent = `${selectedChartSymbol()} · ${intervalLabel}`;
  document.querySelector("#legendMarketName").textContent = marketName;
  document.querySelector("#legendOpen").textContent = marketPrice(open);
  document.querySelector("#legendHigh").textContent = marketPrice(candle.high);
  document.querySelector("#legendLow").textContent = marketPrice(candle.low);
  document.querySelector("#legendClose").textContent = marketPrice(close);
  const changeNode = document.querySelector("#legendChange");
  changeNode.textContent = `${change >= 0 ? "+" : ""}${marketPrice(change)} (${percent >= 0 ? "+" : ""}${percent.toFixed(2)}%)`;
  changeNode.classList.remove("positive", "negative");
  changeNode.classList.add(directionClass);
  const epoch = Number(candle.time) * 1000;
  document.querySelector("#legendCandleTime").textContent = Number.isFinite(epoch)
    ? new Date(epoch).toLocaleString("fa-IR", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
    : "—";
}

const dataText = (fa, en) => {
  try { return (globalThis.ArashStorage?.local || localStorage).getItem("arash-language") === "en" ? en : fa; }
  catch (_) { return document.documentElement.lang === "en" ? en : fa; }
};
function installDataStatusPanel() {
  if (document.querySelector("#dataSourcesPanel")) return;
  const panel = document.createElement("details");
  panel.id = "dataSourcesPanel"; panel.className = "panel dataSourcesPanel";
  const summary = document.createElement("summary"); summary.id="dataSourcesSummary";
  const description = document.createElement("p"); description.id="dataSourcesReason";
  const list = document.createElement("ul"); list.id="dataSourcesList";
  panel.append(summary,description,list);
  document.querySelector(".hero")?.after(panel);
}
function renderDataDiagnostics() {
  const host=document.querySelector("#dataSourcesList"); if (!host) return;
  document.querySelector("#dataSourcesSummary").textContent=dataText("وضعیت منابع داده و تعویض خودکار","Data sources and automatic failover");
  const reason=marketDataStatus.reason;
  document.querySelector("#dataSourcesReason").textContent=reason==="no_direct_provider"
    ? dataText("برای این بازار منبع مستقیم تنظیم نشده است. مدیر می‌تواند Twelve Data یا OANDA را در تنظیمات داده فعال کند. مجوز دسترسی به نماد باید روی حساب سرویس موجود باشد.","No direct source is configured for this market. An administrator can configure Twelve Data or OANDA. The service account must include access to the instrument.")
    : marketDataStatus.status==="direct"
    ? dataText("داده از منبع مستقیم دریافت شد. در صورت قطع، منابع دیگر با همان جفت‌ارز بررسی می‌شوند. منبع قیمت سایت ممکن است با کارگزار شما متفاوت باشد.","Direct data received. If it fails, other sources for the same currency pair are checked. The chart source may differ from your broker.")
    : marketDataStatus.status==="practice"
    ? dataText("منبع انتخاب‌شده حساب آزمایشی OANDA است. برای استفاده موتور سیگنال، منبع مستقیم حساب واقعی یا Twelve Data را فعال کنید.","This source is an OANDA practice account. Configure a live-account feed or Twelve Data for the signal engine.")
    : dataText("دریافت داده مستقیم کامل نشده است. علت‌های زیر از پاسخ سرویس‌ها ثبت شده‌اند؛ تلاش خودکار ادامه دارد.","Direct data is not available yet. The service results below show why. Automatic retries continue.");
  const reasons={local_daily_quota:["سقف روزانه تنظیم‌شده برای منبع پر شده است","Configured daily source quota reached"],dns:["مشکل DNS","DNS failure"],timeout:["پاسخ دیر رسید","Timeout"],connection:["اتصال برقرار نشد","Connection failed"],authentication:["کلید پذیرفته نشد","Authentication failed"],access_denied:["دسترسی رد شد","Access denied"],region_restricted:["محدودیت منطقه‌ای سرویس","Service region restriction"],rate_limit:["سقف درخواست سرویس","Service rate limit"],entitlement:["نماد در اشتراک موجود نیست","Instrument not included in subscription"],stale_candles:["کندل تازه نیست یا بازار بسته است","Stale candles or closed market"],missing_candles:["کندل‌های اخیر ناقص‌اند","Recent candles have gaps"],insufficient_history:["تعداد کندل کافی نیست","Insufficient history"],invalid_ohlc:["پاسخ قیمت نامعتبر","Invalid OHLC data"],unsupported_market:["نماد پشتیبانی نمی‌شود","Unsupported market"],provider_rejected:["درخواست توسط سرویس رد شد","Request rejected by provider"]};
  host.replaceChildren();
  const attempts=marketDataStatus.attempts || [];
  attempts.forEach(attempt=>{
    const item=document.createElement("li");
    const code=reasons[attempt.reason];
    item.textContent=`${attempt.provider}: ${attempt.state==="ok" ? dataText("متصل","Connected") : code ? dataText(...code) : dataText("خطای پاسخ سرویس","Service response error")}${attempt.retry_in ? dataText(` · تلاش مجدد پس از حدود ${attempt.retry_in} ثانیه`,` · Retry after about ${attempt.retry_in}s`) : ""}`;
    host.append(item);
  });
}
function acceptMarketPayload(payload) {
  const previousProvider=marketDataStatus.provider_key;
  marketDataStatus={...payload.data_status,plan_source:payload.plan_source};
  marketDataExact=Boolean(payload.exact_source && marketDataStatus.usable_for_signal !== false);
  marketDataProvider=payload.provider || marketDataStatus.provider || "";
  if (previousProvider !== marketDataStatus.provider_key || !marketDataExact) {
    if (priceSocket) priceSocket.close();
    priceSocket=null;priceSocketKey="";lastTickAt=0;lastTickTime=0;lastTickMode="";
  }
  document.querySelector("#chartSource").textContent=chartMode === 'tradingview' ? 'TradingView' : marketDataProvider || dataText("در انتظار منبع مستقیم","Waiting for direct source");
  renderDataDiagnostics();
}
function setLiveStatus(ok, updatedAt = new Date()) {
  if (chartMode === 'tradingview') ok=marketDataExact;
  updatePriceLadder(ok && marketDataExact);
  if (ok && marketDataStatus.received_at) lastMarketDataAt = Number(marketDataStatus.received_at)*1000;
  const text = document.querySelector("#liveStatusText");
  const dot = document.querySelector("#liveStatusDot");
  updateLegendConnection(ok && marketDataExact);
  if (!text || !dot) return;
  dot.classList.toggle("offline", !ok);
  const status=marketDataStatus.status;
  const label=ok && marketDataExact ? (chartMode==='tradingview'
    ? dataText('آخرین قیمت دادهٔ تحلیل','Last analysis-data price') : dataText("دادهٔ مستقیم","Direct data"))
    : status==="practice" ? dataText("دادهٔ حساب آزمایشی OANDA","OANDA practice data") : status==="stale" ? dataText("آخرین دادهٔ ذخیره‌شده؛ اتصال تازه برقرار نیست","Last saved data; fresh connection unavailable") : dataText("دادهٔ مستقیم در دسترس نیست؛ تلاش خودکار ادامه دارد","Direct data unavailable; retrying automatically");
  const timestamp=marketDataStatus.received_at ? new Date(Number(marketDataStatus.received_at)*1000).toLocaleTimeString((globalThis.ArashStorage?.local || localStorage).getItem("arash-language")==="en"?"en-GB":"fa-IR") : "";
  text.textContent = `${chartMode === 'tradingview' ? dataText('دادهٔ تحلیل سایت: ','Site analysis data: ') : ''}${label}${marketDataProvider ? ` · ${marketDataProvider}` : ""}${timestamp ? ` · ${timestamp}` : ""}`;
  dot.classList.toggle("warning", ok && !marketDataExact);
}

function currentSignalProgress() {
  if (!signal || (chartMode !== 'tradingview' && !chartCandles.length)) return { label: lastTerminalSignalStatus || "در انتظار سیگنال", className: lastTerminalSignalStatus ? "waiting" : "waiting" };
  if (!signalWasIssued()) return { label: dataText("سناریو در حال بررسی؛ ثبت معامله انجام‌شده شما مستقل است", "Scenario under review; logging an actual trade is independent"), className: "waiting" };
  if (signalTracking) {
    const stage = Number(signalTracking.target_stage) || 0;
    const states = {
      PENDING_ENTRY: { label: "ثبت خودکار انجام شد؛ در انتظار قیمت اجرای نظری", className: "waiting" },
      OPEN: { label: "ورود نظری ثبت شد؛ پیگیری خودکار فعال است", className: "active" },
      PARTIAL: { label: `هدف ${stage.toLocaleString("fa-IR")} ثبت شد؛ باقی معامله خودکار پیگیری می‌شود`, className: "active" },
      TARGET_COMPLETE: { label: "هر سه هدف در پیگیری خودکار تکمیل شدند", className: "completed" },
      STOPPED: { label: "حد ضرر در پیگیری خودکار ثبت شد", className: "stopped" },
      TIME_EXIT: { label: "حداکثر زمان نگهداری تمام شد و خروج زمانی ثبت گردید", className: "completed" },
      EXPIRED: { label: "فرصت ورود بدون معامله منقضی شد", className: "stopped" },
      INVALIDATED: { label: "قیمت بازشدن بعدی خارج از محدوده مجاز بود؛ معامله‌ای ثبت نشد", className: "stopped" }
    };
    if (states[signalTracking.status]) return states[signalTracking.status];
  }
  if (!signalIsReady()) return { label: dataText("سیگنال قبلاً صادر شده؛ وضعیت ورود جدید را در جمع‌بندی ببینید", "Signal previously issued; see the summary for new entry status"), className: "waiting" };
  const bars = chartCandles.filter((item) => Number(item.time) >= Number(signal.anchored_at || signal.signal_time || 0));
  if (!bars.length) return { label: dataText("سیگنال فعال؛ سفارش واقعی ارسال نشده","Active signal; no real order sent"), className: "active" };
  const long = signal.side === "LONG";
  const hit = (price, field) => bars.some((item) => long
    ? (field === "stop" ? Number(item.low) <= price : Number(item.high) >= price)
    : (field === "stop" ? Number(item.high) >= price : Number(item.low) <= price));
  const stopWasTouched = hit(Number(signal.stop), "stop");
  const anyTargetWasTouched = hit(Number(signal.tp1), "target");
  if (stopWasTouched && anyTargetWasTouched) return { label: "حد ضرر و هدف در دادهٔ شمعی لمس شده‌اند؛ ترتیب نامشخص است", className: "waiting" };
  if (stopWasTouched) return { label: "حد ضرر در دادهٔ شمعی لمس شد؛ نتیجه را با کارگزار تطبیق دهید", className: "stopped" };
  if (hit(Number(signal.tp3), "target")) return { label: "هدف سه کامل شد", className: "completed" };
  if (hit(Number(signal.tp2), "target")) return { label: "هدف دو زده شد", className: "active" };
  if (hit(Number(signal.tp1), "target")) return { label: "هدف یک زده شد", className: "active" };
  const entryTiming = currentEntryTimingStatus();
  if (entryTiming.state === "late") return { label: "فرصت ورود جدید تمام شده؛ فقط معامله‌ای را که قبلاً باز شده مدیریت کنید", className: "stopped" };
  if (entryTiming.state === "warning") return { label: "فرصت ورود رو به پایان است", className: "waiting" };
  return { label: signalIsReady() ? dataText("سیگنال فعال؛ سفارش واقعی ارسال نشده","Active signal; no real order sent") : "ستاپ در حال تکمیل", className: signalIsReady() ? "active" : "waiting" };
}

function updateEnhancedStatus() {
  const status = currentSignalProgress();
  const node = document.querySelector("#tradeLiveStatus");
  if (node) { node.textContent = status.label; node.className = `tradeLiveStatus ${status.className}`; }
  const quality = document.querySelector("#dataQuality");
  if (quality && chartMode === 'tradingview') {
    quality.textContent=dataText('چارت: TradingView · وضعیت دادهٔ تحلیل سایت جداگانه گزارش می‌شود.','Chart: TradingView · Site analysis data status is reported separately.');
    quality.className='helpGold';
  }
  if (quality && chartCandles.length) {
    const lag = Math.max(0, Math.round(Date.now() / 1000 - Number(chartCandles.at(-1).time) - intervalSeconds()));
    const analysisExact = signalSource === "native_chart" ? signal?.data_exact === true : marketDataExact;
    const sourceState = analysisExact
      ? (marketDataProvider.includes("پشتیبان مستقیم")
        ? "دادهٔ مستقیم دریافت شده؛ دست‌کم یک بازه از صرافی پشتیبان است"
        : "بازه فعلی و بازه‌های بالاتر مطابق انتخاب")
      : marketDataExact ? "دادهٔ مستقیم یکی از بازه‌های بالاتر کامل نیست" : "دادهٔ مستقیم تازه دریافت نشده است";
    quality.textContent = `منبع قیمت: ${marketProviderLabel()} · ${sourceState} · تأخیر تقریبی: ${lag} ثانیه · ${isMarketLikelyOpen() ? "بازار فعال" : "بازار احتمالاً بسته"}`;
    quality.className = analysisExact ? "green" : "helpGold";
  }
  updateLateEntryWarning();
  applyFinalTradeRecommendation();
}

function isMarketLikelyOpen() {
  if (isCryptoMarketSymbol()) return true;
  const day = new Date().getUTCDay();
  return day !== 0 && day !== 6;
}

function isCryptoMarketSymbol() {
  return /BTC|ETH|SOL|XRP|DOGE|ADA|BNB/.test(selectedChartSymbol().toUpperCase());
}

function directDataProblemText() {
  return marketDataStatus.reason === "no_direct_provider"
    ? dataText("منبع مستقیم این بازار تنظیم نشده است؛ در تنظیمات مدیر Twelve Data یا OANDA را فعال کنید.","No direct feed is configured. Configure Twelve Data or OANDA in admin settings.")
    : dataText("داده تازه و معتبر برای بازه فعلی یا یکی از بازه‌های تأیید در دسترس نیست. جزئیات را در «وضعیت منابع داده» ببینید؛ تلاش خودکار ادامه دارد.","Fresh, validated data is unavailable for this timeframe or a confirmation timeframe. See Data sources for details; retries continue.");
}

function currentEntryTimingStatus() {
  const nowSeconds=Date.now()/1000;
  const receivedAt=Math.max(Number(marketDataStatus.received_at)||0,chartMode==='tradingview'?0:lastTickAt/1000);
  const price=chartMode==='tradingview'?analysisLatestPrice:Number(chartCandles.at(-1)?.close);
  const quoteFresh=receivedAt>0&&nowSeconds>=receivedAt-5&&nowSeconds-receivedAt<=90&&Number.isFinite(price)&&price>0;
  const currentPrice=marketDataExact&&quoteFresh?price:NaN;
  const timing=window.ArashRisk.entryTimingStatus({
    signal,
    currentPrice,
    nowSeconds,
    timeframeSeconds: intervalSeconds()
  });
  return quoteFresh||timing.state==='late'?timing:{...timing,state:'unavailable',reason:'stale_analysis_price'};
}

function timeframePersianLabel() {
  return ({ "1": "یک‌دقیقه‌ای", "5": "پنج‌دقیقه‌ای", "15": "پانزده‌دقیقه‌ای", "30": "سی‌دقیقه‌ای",
    "45": "چهل‌وپنج‌دقیقه‌ای", "60": "یک‌ساعته", "240": "چهارساعته", D: "روزانه" })[String(frame).toUpperCase()] || "انتخاب‌شده";
}

function entryTimingMessage(timing) {
  if (timing.state === "warning") {
    const remainingMinutes = Math.max(1, Math.ceil(Number(timing.remainingSeconds || 0) / 60));
    return `هشدار زمان ورود: یک کندل ${timeframePersianLabel()} از صدور سیگنال گذشته است؛ حدود ${remainingMinutes.toLocaleString("fa-IR")} دقیقه تا پایان فرصت ورود جدید باقی مانده است.`;
  }
  if (timing.reason === "time_and_price") {
    return `برای ورود جدید دیر شده است؛ دو کندل ${timeframePersianLabel()} گذشته و قیمت نیز بیش از ۳۵٪ فاصله ورود تا حد ضرر حرکت کرده است. اگر قبلاً وارد نشده‌اید، معامله باز نکنید.`;
  }
  if (timing.reason === "time") {
    return `برای ورود جدید دیر شده است؛ دو کندل ${timeframePersianLabel()} از زمان صدور گذشته است. اگر قبلاً وارد نشده‌اید، منتظر سیگنال تازه بمانید.`;
  }
  return "برای ورود جدید دیر شده است؛ قیمت بیش از ۳۵٪ فاصله ورود تا حد ضرر از نقطه ورود دور شده است. اگر قبلاً وارد نشده‌اید، منتظر برگشت قیمت یا سیگنال تازه بمانید.";
}

function playAlertTone(frequency = 560) {
  try {
    const context = new (window.AudioContext || window.webkitAudioContext)();
    const oscillator = context.createOscillator(), gain = context.createGain();
    oscillator.frequency.value = frequency; gain.gain.value = .04;
    oscillator.connect(gain); gain.connect(context.destination); oscillator.start(); oscillator.stop(context.currentTime + .22);
  } catch (_) { /* sound may require a prior user gesture */ }
}

function maybeNotifyEntryTiming(timing, message) {
  if (!signal || !["warning", "late"].includes(timing.state)) return;
  const signalKey = `${signal.id || 0}|${signal.symbol}|${signal.timeframe}|${signal.signal_time || signal.anchored_at || 0}`;
  const notificationKey = `${signalKey}|${timing.state}`;
  if (notificationKey === lastEntryTimingNotificationKey) return;
  lastEntryTimingNotificationKey = notificationKey;
  const storageKey = `arash-entry-time-${currentUsername}-${notificationKey}`;
  if ((globalThis.ArashStorage?.session || sessionStorage).getItem(storageKey) === "sent") return;
  (globalThis.ArashStorage?.session || sessionStorage).setItem(storageKey, "sent");
  if ((globalThis.ArashStorage?.local || localStorage).getItem(`arash-notify-${currentUsername}`) !== "on") return;
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification(timing.state === "late" ? "فرصت ورود تمام شد" : "فرصت ورود رو به پایان است", { body: message });
  }
  playAlertTone(timing.state === "late" ? 430 : 610);
}

function maybeNotifyConditionalSetup(setup, message) {
  if (!setup.visible) return;
  const identity = currentSignalReviewIdentity();
  const notificationKey = `${identity}|conditional|${setup.state}`;
  const storageKey = `arash-conditional-${currentUsername}-${notificationKey}`;
  if ((globalThis.ArashStorage?.session || sessionStorage).getItem(storageKey) === "sent") return;
  (globalThis.ArashStorage?.session || sessionStorage).setItem(storageKey, "sent");
  if ((globalThis.ArashStorage?.local || localStorage).getItem(`arash-notify-${currentUsername}`) !== "on") return;
  const direction = setup.side === "LONG" ? "خرید" : "فروش";
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification(`سناریوی در حال بررسی ${direction} · قدرت شرایط ${setup.score} از ۱۰۰`, { body: message });
  }
  playAlertTone(setup.state === "blocked" ? 430 : 610);
}

function updateConditionalSetupPanel() {
  const panel=document.querySelector('#conditionalSetupPanel');
  if(!panel)return;
  const recordedPaper=Number(signal?.scenario_id)>0;
  const paperView=recordedPaper?window.ArashSignalSummary.paperLifecycle({signal,tracking:signalTracking,
    symbol:selectedChartSymbol(),timeframe:frame,provider:marketDataStatus?.provider_key,source_id:serverEngineStatus?.source_id,
    valid:window.ArashRisk.validGeometry(signal),connected:marketDataExact&&confirmationDataExact,frameSeconds:intervalSeconds()},(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')):null;
  const visible=signalIsPreviewReady() && marketDataExact && confirmationDataExact && signal?.data_exact===true && (!recordedPaper||paperView?.contextMatches);
  panel.classList.toggle('hidden',!visible);
  if(!visible)return;
  const put=(id,text)=>{const el=document.querySelector(id);if(el)el.textContent=text;};
  const direction=signal.side==='LONG'?dataText('خرید','Long'):dataText('فروش','Short');
  const kicker=panel.querySelector('.kicker');
  if(kicker){
    kicker.dataset.fa=recordedPaper?'طرح ثبت‌شده؛ سطوح ثابت‌اند':'سناریوی در حال بررسی؛ سطح‌ها احتمالی‌اند';
    kicker.dataset.en=recordedPaper?'Recorded paper scenario; fixed levels':'Scenario under review; provisional levels';
    kicker.textContent=dataText(kicker.dataset.fa,kicker.dataset.en);
  }
  panel.dataset.state=recordedPaper?paperView.phase:'wait';
  put('#conditionalSetupTitle',recordedPaper?paperView.title:dataText(`ستاپ ${direction} در حال تکمیل؛ هنوز سیگنال ورود نیست`,`${direction} setup developing; no entry signal yet`));
  put('#conditionalSetupStatus',recordedPaper?paperView.status:dataText('سطوح احتمالی برای بررسی','Provisional levels for review'));
  put('#conditionalSetupSummary',recordedPaper?paperView.detail:setupReasonFa(signal.setup_reason,serverEngineStatus?.confirmation_history));
  put('#conditionalDirection',direction);put('#conditionalScore',`${signal.score}/100`);
  put('#conditionalEntry',marketPrice(signal.entry));put('#conditionalStop',marketPrice(signal.stop));
  put('#conditionalTargets',[signal.tp1,signal.tp2,signal.tp3].map(marketPrice).join(' · '));
  const warnings=[recordedPaper?dataText('خطوط این سناریوی ثبت‌شده برای پیگیری آزمایشی ثابت‌اند؛ تحلیل تازه آن‌ها را تغییر نمی‌دهد و ورود را تأیید نمی‌کند.','These recorded scenario levels stay fixed for paper tracking. Fresh analysis neither changes them nor confirms entry.'):dataText('این خطوط با تکمیل شرایط ممکن است تغییر کنند. اقدام بعدی در کادر جمع‌بندی آمده است.','These levels may change as conditions develop. Use the next step in the decision summary.')];
  if(recordedPaper)warnings.push(dataText('ارزیابی مدل هنگام ثبت این طرح در بخش سابقهٔ طرح قابل مشاهده است.','The model assessment at registration is available in the plan history.'));
  if(automaticPaperState?.created)warnings.push(dataText('طرح در پیگیری خودکار ثبت شده است؛ سفارش واقعی ارسال نشده است.','An automatic paper trade was recorded; no real order was sent.'));
  document.querySelector('#conditionalWarnings')?.replaceChildren(...warnings.map(text=>Object.assign(document.createElement('li'),{textContent:text})));
  document.querySelector('#conditionalAcknowledge')?.closest('label')?.classList.add('hidden');
  put('#conditionalAcknowledgeNote',dataText('ثبت معامله‌ای که قبلاً باز کرده‌اید از بخش ثبت معاملات امکان‌پذیر است.','You can record a trade you already opened in the trade log.'));
}

function updateLateEntryWarning() {
  const node = document.querySelector("#lateEntryWarning");
  if (!node) return;
  if (!signal || !signalIsReady()) { node.classList.add("hidden"); return; }
  const timing = currentEntryTimingStatus();
  if (!["warning", "late"].includes(timing.state)) { node.classList.add("hidden"); return; }
  const message = entryTimingMessage(timing);
  node.className = `lateEntryWarning ${timing.state}`;
  node.style.color = timing.state === "late" ? "#ff8794" : "#ffcf72";
  node.style.background = timing.state === "late" ? "#391820" : "#3a2a0d";
  node.style.borderColor = timing.state === "late" ? "#8b3340" : "#76571e";
  node.textContent = message;
  maybeNotifyEntryTiming(timing, message);
}

function updateCandleCountdown() {
  const node = document.querySelector("#candleCountdown");
  if (!node) return;
  const seconds = intervalSeconds();
  const now = Math.floor(Date.now() / 1000);
  const remaining = seconds - now % seconds;
  const hours = Math.floor(remaining / 3600), minutes = Math.floor((remaining % 3600) / 60), secs = remaining % 60;
  node.textContent = `${hours ? `${hours} ساعت و ` : ""}${minutes ? `${minutes} دقیقه و ` : ""}${secs} ثانیه تا بسته‌شدن کندل`;
  
}

function stopChartDisplay() {
  if(typeof cancelModelReviewRequest==='function')cancelModelReviewRequest();
  if(liveRefreshTimer)clearInterval(liveRefreshTimer);
  if(livePriceTimer)clearInterval(livePriceTimer);
  liveRefreshTimer=null;livePriceTimer=null;
  displayAbortController?.abort();displayAbortController=null;
  signalAbortController?.abort();signalAbortController=null;
  analysisRefreshBusy=false;liveAnalysisNeedsReload=false;liveRefreshBusy=false;priceBusy=false;
  if(priceSocket)priceSocket.close();priceSocket=null;priceSocketKey='';
  hostedChart?.destroy();hostedChart=null;
  chartHistory?.destroy();chartHistory=null;
  chartNavigation?.destroy();chartNavigation=null;
  chartResizeObserver?.disconnect();chartResizeObserver=null;
  if(typeof drawSignalLevels==='function'){
    if(drawSignalLevels.previewTimer)clearTimeout(drawSignalLevels.previewTimer);
    drawSignalLevels.previewTimer=null;
    drawSignalLevels.cache=null;
  }
  clearTimeout(updateChartReversalWatch.timer);
  updateChartReversalWatch.timer=null;
  updateChartReversalWatch.markerKey=null;
  updateChartReversalWatch.series=null;
  if(nativeChart)nativeChart.remove();nativeChart=null;
  candleSeries=null;levelSeriesRefs=[];entryMarkerSeries=null;usingFallbackChart=false;
}

function chartRequestSignal(controller, timeoutMs=CHART_REQUEST_TIMEOUT_MS) {
  const parent = controller?.signal;
  if (typeof AbortSignal.timeout==='function' && (!parent || typeof AbortSignal.any==='function')) {
    const timeout = AbortSignal.timeout(timeoutMs);
    return parent ? AbortSignal.any([parent, timeout]) : timeout;
  }
  const request = new AbortController();
  if (parent?.aborted) {
    request.abort();
    return request.signal;
  }
  const abort = () => request.abort();
  const timer = setTimeout(abort, timeoutMs);
  parent?.addEventListener('abort', abort, {once:true});
  request.signal.addEventListener('abort', () => {
    clearTimeout(timer);
    parent?.removeEventListener('abort', abort);
  }, {once:true});
  return request.signal;
}

function updateChartModeUi() {
  const hosted=chartMode==='tradingview';
  document.querySelector('#marketChart')?.classList.toggle('hostedChartMode',hosted);
  const select=document.querySelector('#chartDisplayMode');if(select)select.value=chartMode;
  const note=document.querySelector('#chartDisplayNote');
  if(note)note.textContent=hosted
    ? dataText('نمایش نمودار از TradingView است و اعتبار Twelve Data مصرف نمی‌کند. دسترسی و تأخیر هر نماد را داخل نمودار ببینید. تحلیل و Backtest سایت همچنان به منبع دادهٔ جداگانه نیاز دارند. نماد و بازه را از کنترل‌های سایت انتخاب کنید؛ تغییر ابزارهای داخل چارت، تحلیل سایت را تغییر نمی‌دهد.', 'The chart comes from TradingView without using Twelve Data credits. Check symbol availability and delays inside the chart. Site analysis and backtests still need their own data source. Select symbol and interval using the site controls; changes inside the chart do not change site analysis.')
    : dataText('چارت تحلیل سایت از منبع دادهٔ تنظیم‌شده استفاده می‌کند و ممکن است اعتبار آن را مصرف کند. خطوط ورود، حد ضرر و هدف‌ها فقط در این حالت روی نمودار رسم می‌شوند.', 'Site analysis chart uses your configured data source and may consume its credits. Entry, stop and target overlays are available in this mode.');
}

async function changeChartMode(mode) {
  chartMode=mode==='site'?'site':'tradingview';
  await refresh();
}

async function refreshHostedAnalysis() {
  if(chartMode!=='tradingview'||analysisRefreshBusy||document.hidden)return;
  analysisRefreshBusy=true;
  const generation=refreshGeneration;
  try { await loadSignal([]); }
  catch (_) {
    if(generation!==refreshGeneration)return;
    marketDataExact=false;confirmationDataExact=false;
    setLiveStatus(false);updateEnhancedStatus();
  } finally {
    if (generation === refreshGeneration) {
      analysisRefreshBusy = false;
      flushMarketResume(generation);
    }
  }
}

async function renderChart(existingPayload = null) {
  updateChartModeUi();
  if(chartMode==='tradingview') {
    hostedChart?.destroy();
    const symbol=selectedChartSymbol(),host=document.querySelector('#tvChart');
    document.querySelector('#chartSymbol').textContent=symbol;
    document.querySelector('#chartSource').textContent='TradingView';
    hostedChart=window.ArashTradingViewChart.mount({host,symbol,timeframe:frame,language:(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa'});
    return [];
  }
  chartHistory?.destroy();chartHistory=null;
  const historyStatus=document.querySelector('#chartHistoryStatus');
  if(historyStatus)historyStatus.textContent=dataText('در حال آماده‌سازی تاریخچه چارت…','Preparing chart history…');
  const generation = refreshGeneration, activeFrame = frame;
  const symbol = selectedChartSymbol();
  const host = document.querySelector("#tvChart");
  document.querySelector("#chartSymbol").textContent = symbol;
  document.querySelector("#chartSource").textContent = source.options[source.selectedIndex].text;
  host.innerHTML = '<div class="chartLoading">در حال دریافت کندل‌ها…</div>';
  let payload=existingPayload;
  if (!payload) {
    const planQuery=chartPlanQuery();
    const response = await fetch(`/api/candles?symbol=${encodeURIComponent(symbol)}&timeframe=${activeFrame}${planQuery}`, {cache:"no-store",signal:chartRequestSignal(displayAbortController)});
    if (response.status === 401) { location.href = "/login"; return []; }
    payload = await response.json();
  }
  if (generation!==refreshGeneration || symbol!==selectedChartSymbol() || activeFrame!==frame) return [];
  acceptMarketPayload(payload);
  if (!payload.candles?.length) {
    setLiveStatus(false);
    host.replaceChildren();
    const warning=document.createElement("div");warning.className="chartLoading chartError";
    warning.textContent=dataText("دادهٔ مستقیم دریافت نشد. جزئیات را در «وضعیت منابع داده» ببینید؛ اتصال دوباره خودکار انجام می‌شود.","Direct data unavailable. See Data sources for details. Reconnection is automatic.");host.append(warning);
    if(historyStatus)historyStatus.textContent=dataText('برای دریافت تاریخچه، اتصال به منبع مستقیم لازم است.','History requires a connection to a direct data source.');
    return [];
  }
  liveAnalysisCandles=payload.candles;
  if (!window.LightweightCharts) {
    chartNavigation?.destroy();chartNavigation=null;
    if (chartResizeObserver) chartResizeObserver.disconnect();
    if (nativeChart) nativeChart.remove();
    nativeChart = null;
    candleSeries = null;
    entryMarkerSeries = null;
    levelSeriesRefs = [];
    chartCandles = payload.candles.slice();
    updateChartLegend(chartCandles.at(-1), chartCandles.at(-2));
    usingFallbackChart = true;
    const hint=document.querySelector('#chartInteractionHint');
    if(hint)hint.textContent=dataText('ابزار حرکت چارت بارگذاری نشد؛ صفحه را با Ctrl+F5 تازه‌سازی کنید.','Chart navigation did not load. Refresh with Ctrl+F5.');
    if(historyStatus)historyStatus.textContent=hint?.textContent||'';
    renderFallbackChart(chartCandles);
    chartResizeObserver = new ResizeObserver(() => renderFallbackChart(chartCandles));
    chartResizeObserver.observe(host);
    return payload.candles;
  }
  usingFallbackChart = false;
  chartNavigation?.destroy();chartNavigation=null;
  if (chartResizeObserver) chartResizeObserver.disconnect();
  if (nativeChart) nativeChart.remove();
  entryMarkerSeries = null;
  host.innerHTML = "";
  nativeChart = LightweightCharts.createChart(host, {
    ...window.ArashChartNavigation.interactionOptions,
    width: host.clientWidth, height: host.clientHeight,
    layout: { background: { color: "#090f18" }, textColor: "#a9b6c8" },
    grid: { vertLines: { color: "rgba(140,155,175,.08)" }, horzLines: { color: "rgba(140,155,175,.08)" } },
    rightPriceScale: { borderColor: "#263348", scaleMargins: { top: .12, bottom: .12 } },
    timeScale: { borderColor: "#263348", timeVisible: frame !== "D", secondsVisible: false, rightOffset: 12, lockVisibleTimeRangeOnResize:true, fixLeftEdge:false, fixRightEdge:false },
    crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
    localization: { locale: "en-US" }
  });
  candleSeries = nativeChart.addCandlestickSeries({
    upColor: "#00b99a", downColor: "#ff4057", borderVisible: false,
    wickUpColor: "#00b99a", wickDownColor: "#ff4057", priceLineVisible: true,
    autoscaleInfoProvider:original=>{
      const {plan}=chartLevelPlan(chartCandles);
      return window.ArashSignalSummary.chartRange(original(),plan,Boolean(plan));
    }
  });
  const displayCandles = chartDataWithFutureSpace(payload.candles);
  candleSeries.setData(displayCandles);
  chartCandles = payload.candles.slice();
  updateChartLegend(chartCandles.at(-1), chartCandles.at(-2));
  updateLegendConnection(marketDataExact);
  nativeChart.subscribeCrosshairMove(param => {
    updateChartLegend(param?.seriesData?.get(candleSeries) || chartCandles.at(-1));
  });
  chartDisplayLength = displayCandles.length;
  levelSeriesRefs = [];
  chartNavigation=window.ArashChartNavigation.attach({host,chart:nativeChart,series:candleSeries,getCandles:()=>chartCandles});
  chartHistory=window.ArashChartHistory.attach({host,chart:nativeChart,getCandles:()=>chartCandles,
    getContext:()=>({symbol:selectedChartSymbol(),timeframe:frame,provider_key:marketDataStatus.provider_key,
      history_source_id:marketDataStatus.history_source_id}),
    fetch:(url,options)=>{
      const source=marketDataStatus.plan_source;
      return fetch(url+(source?.state==='matched'?recordedChartPlanQuery(source.plan_id):''),options);
    },
    prepend:older=>{
      const previous=chartCandles;
      chartCandles=window.ArashChartHistory.mergeOlder(previous,older);
      const display=chartDataWithFutureSpace(chartCandles);
      chartNavigation.preserveDataUpdate(previous,chartCandles,()=>{
        candleSeries.setData(display);
      },true);
      chartDisplayLength=display.length;
      drawSignalLevels();
    }
  });
  let chartWidth = host.clientWidth, chartHeight = host.clientHeight;
  chartResizeObserver = new ResizeObserver(() => {
    const width = host.clientWidth, height = host.clientHeight;
    if (!nativeChart || width <= 0 || height <= 0 || (width === chartWidth && height === chartHeight)) return;
    chartWidth = width; chartHeight = height;
    nativeChart.resize(width, height);
  });
  chartResizeObserver.observe(host);
  return payload.candles;
}

async function updateLiveCandle() {
  if(chartMode==='tradingview')return;
  if (liveRefreshBusy || document.hidden) return;
  liveRefreshBusy = true;
  const generation = refreshGeneration;
  const symbol = selectedChartSymbol();
  const activeFrame = frame;
  const planQuery=chartPlanQuery();
  try {
    const response = await fetch(`/api/candles?symbol=${encodeURIComponent(symbol)}&timeframe=${activeFrame}${planQuery}&live=${Date.now()}`, { cache: "no-store",signal:chartRequestSignal(displayAbortController) });
    if (response.status === 401) { location.href = "/login"; return; }
    const payload = await response.json();
    if (generation !== refreshGeneration || symbol !== selectedChartSymbol() || activeFrame !== frame || planQuery!==chartPlanQuery()) return;
    const previousProvider=marketDataStatus.provider_key;
    const previousHistorySource=marketDataStatus.history_source_id;
    const previouslyUsable=marketDataExact;
    if (!response.ok || !payload.candles?.length) throw new Error("live_data_unavailable");
    acceptMarketPayload(payload);
    if (!candleSeries && !usingFallbackChart) {
      await renderChart(payload);
      if (generation!==refreshGeneration) return;
      setLiveStatus(true);
      liveAnalysisNeedsReload = true;
      void refreshSiteAnalysis(generation, true);
      return;
    }

    const previousBarTime = lastHistoryBarTime || Number(chartCandles.at(-1)?.time || 0);
    const latestBarTime = Number(payload.candles.at(-1).time);
    lastHistoryBarTime = latestBarTime;
    const recentTick = chartCandles.at(-1);
    const previousCandles=chartCandles;
    liveAnalysisCandles=payload.candles;
    const sourceChanged = previousProvider!==marketDataStatus.provider_key ||
      previousHistorySource!==marketDataStatus.history_source_id;
    if (sourceChanged) {
      signalRequestSequence++;
      signalAbortController?.abort();
      signalAbortController = new AbortController();
      confirmationDataExact = false;
      lastTickAt=0;lastTickTime=0;lastTickMode="";
    }
    chartCandles = !sourceChanged && previousHistorySource
      ? window.ArashChartHistory.mergeLive(previousCandles,payload.candles) : payload.candles.slice();
    if (!sourceChanged && marketDataExact && lastTickAt && Date.now() - lastTickAt < 5000 && recentTick && Number(recentTick.time) >= Number(chartCandles.at(-1).time)) {
      if (Number(recentTick.time) > Number(chartCandles.at(-1).time)) chartCandles.push(recentTick);
      else { const bar = chartCandles.at(-1); chartCandles[chartCandles.length - 1] = { ...bar, close: recentTick.close, high: Math.max(bar.high, recentTick.high), low: Math.min(bar.low, recentTick.low) }; }
    }
    if (candleSeries) {
      const displayCandles = chartDataWithFutureSpace(chartCandles);
      window.ArashChartHistory.updateSeries(candleSeries, previousCandles, displayCandles, chartNavigation, {sourceChanged});
      chartDisplayLength = displayCandles.length;
    }
    chartHistory?.sync();
    drawSignalLevels();
    updateChartLegend(chartCandles.at(-1), chartCandles.at(-2));
    setLiveStatus(true);
    updateEnhancedStatus();
    if (latestBarTime > previousBarTime || sourceChanged || previouslyUsable!==marketDataExact) liveAnalysisNeedsReload = true;
    void refreshSiteAnalysis(generation);
  } catch (_) {
    if (generation!==refreshGeneration) return;
    marketDataExact=false;
    if (priceSocket) priceSocket.close();priceSocket=null;
    if(document.querySelector('#chartPlanView')?.value==='preview' || serverEngineStatus?.reversal_watch)drawSignalLevels();
    setLiveStatus(false);
    updateEnhancedStatus();
  } finally {
    if (generation === refreshGeneration) {
      liveRefreshBusy = false;
      flushMarketResume(generation);
    }
  }
}

function chartPlanQuery() {
  const view=document.querySelector('#chartPlanView')?.value || 'auto';
  if (view==='recorded') return recordedChartPlanQuery(Number(signal?.scenario_id || signal?.id)) || '&chart_plan=auto';
  return view==='auto' ? '&chart_plan=auto' : '';
}

function recordedChartPlanQuery(id) {
  return Number.isSafeInteger(id) && id>0 ? '&chart_plan=recorded&plan_id='+id : '';
}

async function refreshSiteAnalysis(generation, initial=false) {
  if (generation!==refreshGeneration || analysisRefreshBusy || document.hidden) return;
  analysisRefreshBusy = true;
  const reload = initial || liveAnalysisNeedsReload;
  liveAnalysisNeedsReload = false;
  try {
    if (initial) {
      await loadSignal(liveAnalysisCandles);
      return;
    }
    const changed = await pollVerifiedSignal();
    if (generation!==refreshGeneration) return;
    if (reload && !changed && signalSource!=="tradingview_webhook") await loadSignal(liveAnalysisCandles);
  } catch (_) {
    if (generation!==refreshGeneration) return;
    liveAnalysisNeedsReload ||= reload;
    confirmationDataExact = false;
    if (initial) {
      serverEngineStatus = {state:'market_data_unavailable'};
      machineLearningState = null;
      renderMachineLearning();
    }
    applyFinalTradeRecommendation();
  } finally {
    if (generation === refreshGeneration) {
      analysisRefreshBusy = false;
      flushMarketResume(generation);
    }
  }
}

let pendingMarketResume = null;
let lastMarketResume = null;

function flushMarketResume(generation) {
  if (pendingMarketResume !== generation || generation !== refreshGeneration
      || document.hidden || liveRefreshBusy || analysisRefreshBusy) return;
  pendingMarketResume = null;
  if (chartMode === 'tradingview') {
    void refreshHostedAnalysis();
    return;
  }
  liveAnalysisNeedsReload = true;
  void updateLiveCandle();
  void updateLivePrice();
}

function requestMarketResume() {
  if (document.hidden || !liveRefreshTimer || window.ArashWorkspace?.needsMarket() === false) return;
  const generation = refreshGeneration;
  const now = Date.now();
  // Browsers often dispatch several lifecycle events for the same return.
  if (lastMarketResume?.generation === generation && now - lastMarketResume.at < 1000) return;
  lastMarketResume = {generation, at: now};
  pendingMarketResume = generation;
  flushMarketResume(generation);
}

function startLiveRefresh() {
  if (liveRefreshTimer) clearInterval(liveRefreshTimer);
  if (livePriceTimer) clearInterval(livePriceTimer);
  livePriceTimer=null;
  if(chartMode==='tradingview') {
    liveRefreshTimer=setInterval(refreshHostedAnalysis,15000);
    return;
  }
  liveRefreshTimer = setInterval(updateLiveCandle, LIVE_REFRESH_MS);
  livePriceTimer = setInterval(updateLivePrice, LIVE_PRICE_MS);
}

let priceBusy = false;
let priceSocket = null;
let priceSocketKey = "";
let priceRetryAt = 0;
let lastTickAt = 0;
let lastTickTime = 0;
let lastTickMode = "";

function applyLiveTick(price, timestamp, mode) {
  if(chartMode==='tradingview')return;
  if (!marketDataExact) return;
  if (!Number.isFinite(price) || price <= 0 || !Number.isFinite(timestamp)) return;
  if (timestamp < lastTickTime || Date.now() - timestamp > 15000 || timestamp > Date.now() + 5000) return;
  const prior = chartCandles.at(-1);
  if (!prior) return;
  const bucket = Math.floor(timestamp / 1000 / intervalSeconds()) * intervalSeconds();
  if (bucket < Number(prior.time)) return;
  const latest = bucket > Number(prior.time)
    ? { time: bucket, open: price, high: price, low: price, close: price, volume: 0 }
    : { ...prior, high: Math.max(Number(prior.high), price), low: Math.min(Number(prior.low), price), close: price };
  if (bucket > Number(prior.time)) chartCandles.push(latest);
  else chartCandles[chartCandles.length - 1] = latest;
  if (candleSeries) candleSeries.update(latest);
  else if (usingFallbackChart) renderFallbackChart(chartCandles);
  updateChartLegend(latest, chartCandles.at(-2));
  lastTickAt = Date.now(); lastTickTime = timestamp; lastTickMode = mode;
  lastMarketDataAt = lastTickAt;
}

function maintainPriceSocket() {
  if(chartMode==='tradingview')return;
  const symbol = selectedChartSymbol();
  const key = `${symbol}/${frame}/${marketDataProvider}`;
  if (key !== priceSocketKey) {
    if (priceSocket) priceSocket.close();
    priceSocket = null; priceSocketKey = key; priceRetryAt = 0;
    lastTickAt = 0; lastTickTime = 0; lastHistoryBarTime = 0;
  }
  // Never mix Binance prices into a different exchange or a forex proxy chart.
  if (!marketDataExact || !/binance/i.test(marketDataProvider) || priceSocket || Date.now() < priceRetryAt) return;
  const ticker = symbol.split(":").pop().replace(/[^a-z0-9]/gi, "").toLowerCase();
  if (!ticker.endsWith("usdt")) return;
  const socket = new WebSocket(`wss://data-stream.binance.vision/ws/${ticker}@aggTrade`);
  priceSocket = socket;
  socket.onmessage = event => {
    if (key !== priceSocketKey || symbol !== selectedChartSymbol() || !marketDataExact || priceSocket!==socket) return;
    try { const tick = JSON.parse(event.data); applyLiveTick(Number(tick.p), Number(tick.T), "WebSocket"); } catch (_) {}
  };
  socket.onerror = () => socket.close();
  socket.onclose = () => { if (priceSocket === socket) { priceSocket = null; priceRetryAt = Date.now() + 5000; } };
}

async function updateLivePrice() {
  if(chartMode==='tradingview')return;
  if (document.hidden || !chartCandles.length) return;
  maintainPriceSocket();
  const state = document.querySelector("#legendLiveState");
  if (state) {
    const received=lastTickAt || Number(marketDataStatus.received_at || 0)*1000;
    const age = received ? Math.floor((Date.now() - received) / 1000) : null;
    state.classList.toggle("offline", !marketDataExact || age === null || age > 15);
    state.lastChild.textContent = age === null ? dataText(" منتظر قیمت مستقیم"," Waiting for direct quote") : `${lastTickMode || dataText("قیمت کندل؛ به‌روزرسانی دوره‌ای","Candle price; periodic updates")} · ${dataText(`${age} ثانیه از دریافت`,`${age}s since received`)}`;
  }
  if (priceBusy || (lastTickMode === "WebSocket" && Date.now() - lastTickAt < 3000)) return;
  if (!marketDataExact || !["BINANCE","BYBIT","OKX","KUCOIN","KRAKEN","COINBASE"].includes(marketDataStatus.provider_key)) return;
  priceBusy = true;
  const generation=refreshGeneration;
  const symbol = selectedChartSymbol(), activeFrame = frame, provider = marketDataStatus.provider_key;
  const requestAt = Date.now();
  try {
    const response = await fetch(`/api/live-price?symbol=${encodeURIComponent(symbol)}&provider=${encodeURIComponent(provider)}&tick=${requestAt}`, { cache: "no-store", signal: chartRequestSignal(displayAbortController, 4500) });
    if (!response.ok) return;
    const payload = await response.json();
    if (generation!==refreshGeneration || chartMode!=='site' || symbol !== selectedChartSymbol() || activeFrame !== frame || provider !== marketDataStatus.provider_key || lastTickAt > requestAt) return;
    if (provider !== payload.provider_key) return;
    applyLiveTick(Number(payload.price), Number(payload.source_time || payload.time) * 1000, "REST");
  } catch (_) { /* The age indicator remains stale until a fresh quote arrives. */ }
  finally {if(generation===refreshGeneration)priceBusy = false;}
}

window.ArashMarketClockContext = () => ({
  symbol: selectedChartSymbol(),
  timeframe: frame,
  exact: marketDataExact,
  provider: marketDataProvider,
  lastDataAt: lastMarketDataAt,
  lastCandleAt: (chartMode==='tradingview'?analysisLatestCandleTime:Number(chartCandles.at(-1)?.time || 0)) * 1000,
  displayMode: chartMode
});

function renderFallbackChart(candles) {
  const host = document.querySelector("#tvChart");
  if (!candles?.length) return;
  const shown = candles.slice(-140);
  const width = Math.max(host.clientWidth || 900, 320);
  const height = Math.max(host.clientHeight || 500, 300);
  const margin = { top: 24, right: 92, bottom: 28, left: 12 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const {plan:activeSignal, issued, ended, preview, identity} = chartLevelPlan(candles);
  const showFallbackLevels = Boolean(activeSignal);
  const levels = showFallbackLevels ? [
    { name: "TP3", price: Number(activeSignal.tp3), color: "#4e7cff" },
    { name: "TP2", price: Number(activeSignal.tp2), color: "#17bcb0" },
    { name: "TP1", price: Number(activeSignal.tp1), color: "#18d3a0" },
    { name: "ENTRY", price: Number(activeSignal.entry), color: "#9aa7ba" },
    { name: "STOP", price: Number(activeSignal.stop), color: "#ff5265" }
  ] : [];
  const prices = shown.flatMap((item) => [Number(item.high), Number(item.low)]).concat(levels.map((item) => item.price));
  let lowest = Math.min(...prices), highest = Math.max(...prices);
  const padding = Math.max((highest - lowest) * .08, Math.abs(highest || 1) * .0005);
  lowest -= padding;
  highest += padding;
  const y = (price) => margin.top + (highest - price) / Math.max(highest - lowest, 1e-9) * plotHeight;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "fallbackChart");
  const add = (name, attributes, text = "") => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, String(value)));
    if (text) node.textContent = text;
    svg.appendChild(node);
    return node;
  };
  for (let index = 0; index <= 6; index += 1) {
    const gy = margin.top + plotHeight * index / 6;
    const price = highest - (highest - lowest) * index / 6;
    add("line", { x1: margin.left, y1: gy, x2: width - margin.right, y2: gy, stroke: "#253044", "stroke-width": 1, opacity: .65 });
    add("text", { x: width - margin.right + 8, y: gy + 4, fill: "#9eabba", "font-size": 11, "font-family": "Consolas,monospace" }, marketPrice(price));
  }
  for (let index = 0; index <= 7; index += 1) {
    const gx = margin.left + plotWidth * index / 7;
    add("line", { x1: gx, y1: margin.top, x2: gx, y2: height - margin.bottom, stroke: "#253044", "stroke-width": 1, opacity: .45 });
  }
  const step = plotWidth / Math.max(shown.length, 1);
  const bodyWidth = Math.max(1.2, Math.min(step * .68, 8));
  shown.forEach((item, index) => {
    const x = margin.left + step * (index + .5);
    const color = item.close >= item.open ? "#00b99a" : "#ff4057";
    add("line", { x1: x, y1: y(item.high), x2: x, y2: y(item.low), stroke: color, "stroke-width": 1 });
    const top = Math.min(y(item.open), y(item.close));
    const bodyHeight = Math.max(Math.abs(y(item.open) - y(item.close)), 1);
    add("rect", { x: x - bodyWidth / 2, y: top, width: bodyWidth, height: bodyHeight, fill: color });
  });
  const entryPoint=preview?null:window.ArashSignalSummary.entryMarker(activeSignal,shown,intervalSeconds());
  if (showFallbackLevels && (issued || activeSignal.scenario_id) && entryPoint) {
    const markerIndex = shown.findIndex((item) => Number(item.time) === entryPoint.time);
    const markerX = margin.left + step * (markerIndex + .5);
    const isLong = activeSignal.side === "LONG";
    const markerY = y(entryPoint.value);
    const markerColor = ended ? "#b0bdcf" : activeSignal.scenario_id ? "#f4b64b" : (isLong ? "#18d3a0" : "#ff5265");
    add("circle",{cx:markerX,cy:markerY,r:5,fill:markerColor,"data-entry-marker":"true"});
    add("text", { x: markerX, y: markerY - 12, fill: markerColor, "font-size": 10, "font-weight": 800, "text-anchor": "middle" }, `${issued?'ENTRY':'PLAN ENTRY'} ${identity}`);
  }
  const reversal = chartReversalMarker(currentReversalWatch(), shown);
  if (reversal) {
    const index = shown.findIndex(item => Number(item.time) === reversal.time);
    const candle = shown[index];
    const x = margin.left + step * (index + .5);
    const isLong = reversal.shape === 'arrowUp';
    const markerY = isLong ? Math.min(y(candle.low) + 10, height - margin.bottom + 5)
      : Math.max(y(candle.high) - 10, margin.top - 5);
    const baseY = markerY + (isLong ? 8 : -8);
    add("polygon", {points:`${x},${markerY} ${x-5},${baseY} ${x+5},${baseY}`,fill:reversal.color,"data-reversal-marker":reversal.text});
  }
  levels.forEach((item) => {
    if(ended)item.color="#8695ad";
    if(preview)item.color="#b6a4ec";
    const levelY = y(item.price);
    add("line", { x1: margin.left, y1: levelY, x2: width - margin.right, y2: levelY, stroke: item.color, "stroke-width": item.name === "ENTRY" ? 2 : 1.5, "stroke-dasharray": !preview && item.name === "ENTRY" ? "0" : "7 5" });
    add("rect", { x: width - margin.right, y: levelY - 10, width: margin.right - 4, height: 20, rx: 3, fill: item.color });
    add("text", { x: width - 7, y: levelY + 4, fill: "#071019", "font-size": 10, "font-weight": 800, "text-anchor": "end", "font-family": "Consolas,monospace" }, `${item.name}  ${marketPrice(item.price)}`);
    add("text", {x:width-margin.right-8,y:levelY-5,fill:item.color,"font-size":10,"font-family":"Consolas,monospace","text-anchor":"end"}, chartLevelTitle(item.name,{issued,preview,identity}));
  });
  const firstTime = new Date(shown[0].time * 1000);
  const lastTime = new Date(shown.at(-1).time * 1000);
  add("text", { x: margin.left, y: height - 8, fill: "#8290a3", "font-size": 10 }, firstTime.toLocaleString("fa-IR"));
  add("text", { x: width - margin.right, y: height - 8, fill: "#8290a3", "font-size": 10, "text-anchor": "end" }, lastTime.toLocaleString("fa-IR"));
  host.replaceChildren(svg);
}

async function loadSignal(candles = []) {
  const request=beginSignalRequest();
  let response,data;
  try {
    response = await fetch(`/api/signals?symbol=${encodeURIComponent(request.symbol)}&timeframe=${request.timeframe}`, {cache:'no-store',signal:chartRequestSignal(signalAbortController)});
    if (!signalRequestIsCurrent(request)) return false;
    if (response.status === 401) { location.href = "/login"; return false; }
    data = await response.json();
  } catch (error) {
    if (!signalRequestIsCurrent(request)) return false;
    throw error;
  }
  if (!signalRequestIsCurrent(request)) return false;
  if (!response.ok) throw new Error('signal_fetch_failed');
  if (!signalResponseMatchesContext(data,request)) return false;
  acceptServerSignalContext(data);
  machineLearningState = data.engine?.ml || null;
  machineLearningGateMode=data.engine?.ml_gate_mode||"strict";
  confirmationDataExact=data.engine?.exact===true;
  automaticPaperState = data.engine?.automatic_paper || null;
  renderMachineLearning();
  signal = currentIssuedSignal(data);
  signalTracking = signal ? (data.tracking || null) : null;
  signalSource = signal ? data.source : "native_preview";
  signalMessage = data.message || "";
  if (!signal) {
    const candidate = serverPreviewCandidate(data);
    if (candidate) {
      signal = candidate;
      signalSource = "server_preview";
      signalTracking = data.scenario_tracking || null;
      signalMessage = "";
    }
  }
  const analysisCandles = confirmedCandles(candles, frame);
  if (!signal && analysisCandles.length >= 60) {
    let confirmations = { mid: [], high: [], midFrame: "", highFrame: "", exact: false, providers: [] };
    try { confirmations = await loadConfirmationCandles(); } catch (_) { /* setup remains incomplete */ }
    if (!signalRequestIsCurrent(request)) return false;
    confirmationDataExact = Boolean(confirmations.exact);
    signal = buildSignalFromCandles(analysisCandles, confirmations);
    signalSource = "native_chart";
    signalTracking = null;
    signalMessage = "";
  }
  renderSignal();
  calculate();
  updateEnhancedStatus();
  maybeNotifySignal();
  return true;
}

async function pollVerifiedSignal() {
  const request=beginSignalRequest();
  let response,data;
  try {
    response = await fetch(`/api/signals?symbol=${encodeURIComponent(request.symbol)}&timeframe=${request.timeframe}&poll=${Date.now()}`, { cache: "no-store",signal:chartRequestSignal(signalAbortController) });
    if (!signalRequestIsCurrent(request) || !response.ok) return false;
    data = await response.json();
  } catch (error) {
    if (!signalRequestIsCurrent(request)) return false;
    throw error;
  }
  if (!signalRequestIsCurrent(request) || !signalResponseMatchesContext(data,request)) return false;
  const previousReady=signalIsReady();
  acceptServerSignalContext(data);
  machineLearningState = data.engine?.ml || null;
  machineLearningGateMode=data.engine?.ml_gate_mode||"strict";
  confirmationDataExact=data.engine?.exact===true;
  automaticPaperState = data.engine?.automatic_paper || null;
  renderMachineLearning();
  const verified = currentIssuedSignal(data);
  if (verified) {
    const previousTrackingStatus = `${signalTracking?.status || ""}|${signalTracking?.target_stage || 0}`;
    const previousIdentity=currentSignalReviewIdentity();
    signal = verified;
    signalTracking = data.tracking || null;
    signalSource = data.source;
    signalMessage = "";
    const changed=previousIdentity!==currentSignalReviewIdentity() || previousReady!==signalIsReady()
      || previousTrackingStatus!==`${signalTracking?.status || ""}|${signalTracking?.target_stage || 0}`;
    if (changed) {
      renderSignal();
      calculate();
      updateEnhancedStatus();
      maybeNotifySignal();
    }
    if (`${signalTracking?.status || ""}|${signalTracking?.target_stage || 0}` !== previousTrackingStatus) {
      updateEnhancedStatus();
      loadHistoryReport();
    }
    applyFinalTradeRecommendation();
    return changed;
  }
  const candidate = serverPreviewCandidate(data);
  if (candidate) {
    const previousIdentity = currentSignalReviewIdentity();
    const previousTracking = `${signalTracking?.status}|${signalTracking?.target_stage}`;
    signal = candidate;
    signalTracking = data.scenario_tracking || null;
    signalSource = "server_preview";
    signalMessage = "";
    const changed = previousIdentity !== currentSignalReviewIdentity() || previousTracking !== `${signalTracking?.status}|${signalTracking?.target_stage}`;
    if (changed) {
      renderSignal();
      calculate();
      updateEnhancedStatus();
      maybeNotifySignal();
    }
    applyFinalTradeRecommendation();
    return changed;
  }
  if (TRUSTED_SIGNAL_SOURCES.has(signalSource)) {
    return Boolean(await loadSignal(liveAnalysisCandles));
  }
  // A previous candidate must not linger when the server no longer returns it.
  if (signalSource === 'server_preview') {
    signal=null;signalTracking=null;signalSource='native_preview';
    renderSignal();calculate();updateEnhancedStatus();
  } else applyFinalTradeRecommendation();
  return false;
}

function buildSignalFromCandles(candles, confirmations = {}) {
  // A local preview must not recreate the shortened 1m EMA the server rejects.
  if (frame === '1') {
    if (candles.length < 3000) return null;
    candles = candles.slice(-3000);
  }
  const chartSeconds = intervalSeconds(frame);
  const clamp = (value, minimum, maximum) => Math.max(minimum, Math.min(maximum, value));
  const scaleLen = (base, minimum, maximum) => clamp(Math.round(base * 900 / chartSeconds), minimum, maximum);
  const profile = chartSeconds <= 60
    ? { name: "Micro / 1m", buffer: .10, adxMin: 22, adxStrong: 32, vol: 1.10, body: .40, candleAtr: 2, emaAtr: 1, room: 1.2, minScore: 72, edge: 5, votes: 4, stFactor: 3.5, minSep: .08, rr: [1.2, 2, 3] }
    : chartSeconds <= 300
      ? { name: "Scalp 2m-5m", buffer: .08, adxMin: 20, adxStrong: 30, vol: 1.05, body: .38, candleAtr: 2.2, emaAtr: 1.1, room: 1, minScore: 70, edge: 4, votes: 4, stFactor: 3.2, minSep: .07, rr: [1.3, 2.2, 3.5] }
      : chartSeconds <= 900
        ? { name: "Baseline 15m", buffer: .05, adxMin: 18, adxStrong: 28, vol: 1, body: .35, candleAtr: 2.5, emaAtr: 1.35, room: .8, minScore: 65, edge: 3, votes: 3, stFactor: 3, minSep: .05, rr: [1.5, 2.5, 4] }
        : chartSeconds <= 1800
          ? { name: "Intraday 30m", buffer: .05, adxMin: 17, adxStrong: 27, vol: .95, body: .33, candleAtr: 2.8, emaAtr: 1.5, room: .8, minScore: 63, edge: 3, votes: 3, stFactor: 3, minSep: .04, rr: [1.4, 2.4, 3.8] }
          : chartSeconds <= 3600
            ? { name: "Intraday 1h", buffer: .05, adxMin: 16, adxStrong: 26, vol: .90, body: .30, candleAtr: 3, emaAtr: 1.6, room: .7, minScore: 62, edge: 2, votes: 3, stFactor: 3, minSep: .03, rr: [1.4, 2.3, 3.6] }
            : chartSeconds < 86400
              ? { name: "Swing 2h-12h", buffer: .04, adxMin: 15, adxStrong: 25, vol: .85, body: .28, candleAtr: 3.2, emaAtr: 1.75, room: .7, minScore: 60, edge: 2, votes: 3, stFactor: 3, minSep: .03, rr: [1.5, 2.5, 4] }
              : { name: "Daily", buffer: .03, adxMin: 15, adxStrong: 24, vol: .8, body: .25, candleAtr: 3.5, emaAtr: 2, room: .65, minScore: 60, edge: 2, votes: 3, stFactor: 3, minSep: .02, rr: [1.5, 2.5, 4] };
  const closes = candles.map((item) => item.close), highs = candles.map((item) => item.high), lows = candles.map((item) => item.low);
  const ema = (values, period) => {
    const usable = clamp(period, 2, Math.max(2, values.length)), factor = 2 / (usable + 1), result = [values[0]];
    for (let index = 1; index < values.length; index += 1) result.push(values[index] * factor + result[index - 1] * (1 - factor));
    return result;
  };
  const rma = (values, period) => {
    const usable = clamp(period, 1, Math.max(1, values.length)), result = [values[0]];
    for (let index = 1; index < values.length; index += 1) result.push((result[index - 1] * (usable - 1) + values[index]) / usable);
    return result;
  };
  const fastLen = Math.min(scaleLen(21, 2, 600), candles.length), slowLen = Math.min(scaleLen(200, 20, 3000), candles.length), atrLen = Math.min(scaleLen(14, 3, 210), candles.length);
  const diLen = Math.min(scaleLen(14, 3, 210), candles.length), adxSmooth = Math.min(scaleLen(14, 3, 210), candles.length), volLen = Math.min(scaleLen(20, 5, 300), candles.length), regimeLen = Math.min(scaleLen(20, 5, 300), candles.length - 1);
  const fastSeries = ema(closes, fastLen), slowSeries = ema(closes, slowLen);
  const leadLen = Math.max(2, Math.round(fastLen * .55)), leadSeries = ema(closes, leadLen);
  const trueRanges = candles.map((item, index) => index === 0 ? item.high - item.low : Math.max(item.high - item.low, Math.abs(item.high - closes[index - 1]), Math.abs(item.low - closes[index - 1])));
  const atrSeries = rma(trueRanges, atrLen), atr = Math.max(atrSeries.at(-1), 1e-9);
  const plusDm = candles.map((item, index) => index === 0 ? 0 : Math.max(item.high - candles[index - 1].high, 0) > Math.max(candles[index - 1].low - item.low, 0) ? Math.max(item.high - candles[index - 1].high, 0) : 0);
  const minusDm = candles.map((item, index) => index === 0 ? 0 : Math.max(candles[index - 1].low - item.low, 0) > Math.max(item.high - candles[index - 1].high, 0) ? Math.max(candles[index - 1].low - item.low, 0) : 0);
  const trDi = rma(trueRanges, diLen), plusRma = rma(plusDm, diLen), minusRma = rma(minusDm, diLen);
  const pdiSeries = trDi.map((value, index) => 100 * plusRma[index] / Math.max(value, 1e-9));
  const mdiSeries = trDi.map((value, index) => 100 * minusRma[index] / Math.max(value, 1e-9));
  const dx = pdiSeries.map((value, index) => 100 * Math.abs(value - mdiSeries[index]) / Math.max(value + mdiSeries[index], 1e-9));
  const adx = rma(dx, adxSmooth).at(-1), pdi = pdiSeries.at(-1), mdi = mdiSeries.at(-1);
  const supertrendDirection = (factor) => {
    let finalUpper = 0, finalLower = 0, trendLine = 0, direction = 1;
    candles.forEach((bar, index) => {
      const middle = (bar.high + bar.low) / 2;
      const basicUpper = middle + factor * atrSeries[index], basicLower = middle - factor * atrSeries[index];
      if (index === 0) { finalUpper = basicUpper; finalLower = basicLower; trendLine = finalUpper; return; }
      const previousUpper = finalUpper, previousLower = finalLower, previousTrend = trendLine;
      finalUpper = basicUpper < previousUpper || closes[index - 1] > previousUpper ? basicUpper : previousUpper;
      finalLower = basicLower > previousLower || closes[index - 1] < previousLower ? basicLower : previousLower;
      trendLine = previousTrend === previousUpper
        ? (bar.close > finalUpper ? finalLower : finalUpper)
        : (bar.close < finalLower ? finalUpper : finalLower);
      direction = trendLine === finalLower ? -1 : 1;
    });
    return direction;
  };
  const entry = closes.at(-1), fast = fastSeries.at(-1), slow = slowSeries.at(-1), last = candles.at(-1);
  const barRange = Math.max(last.high - last.low, 1e-9), bodyRatio = Math.abs(last.close - last.open) / barRange;
  const closeLocation = (last.close - last.low) / barRange;
  const bullBody = last.close > last.open && bodyRatio >= profile.body && closeLocation >= .60;
  const bearBody = last.close < last.open && bodyRatio >= profile.body && closeLocation <= .40;
  const volumeWindow = candles.slice(-Math.min(volLen, candles.length));
  const hasVolume = volumeWindow.some((item) => Number(item.volume) > 0);
  const avgVolume = volumeWindow.reduce((sum, item) => sum + (Number(item.volume) || 0), 0) / volumeWindow.length;
  const volumePass = !hasVolume || (Number(last.volume) || 0) >= avgVolume * profile.vol;
  const normalCandle = barRange <= atr * profile.candleAtr, nearEma = Math.abs(entry - fast) <= atr * profile.emaAtr;
  const lead = leadSeries.at(-1), nearLeadEma = Math.abs(entry - lead) <= atr * profile.emaAtr * 1.15;
  const emaSeparationOK = Math.abs(fast - slow) / atr >= profile.minSep;
  const trendLong = entry > fast && fast > slow && fast > fastSeries.at(-2) && emaSeparationOK;
  const trendShort = entry < fast && fast < slow && fast < fastSeries.at(-2) && emaSeparationOK;
  const momentumLong = entry > fast && fast > fastSeries.at(-2), momentumShort = entry < fast && fast < fastSeries.at(-2);
  const efficiencyLookback = Math.min(regimeLen, closes.length - 1);
  const netMove = Math.abs(entry - closes.at(-(efficiencyLookback + 1)));
  let pathMove = 0;
  for (let index = closes.length - efficiencyLookback; index < closes.length; index += 1) pathMove += Math.abs(closes[index] - closes[index - 1]);
  const trendEfficiency = pathMove > 0 ? netMove / pathMove : 0;
  const efficiencyMin = chartSeconds < 900 ? (chartSeconds <= 300 ? .28 : .24) : chartSeconds === 900 ? 0 : chartSeconds <= 3600 ? .18 : chartSeconds < 86400 ? .15 : .12;
  const regimePass = trendEfficiency >= efficiencyMin;
  const pivotLeft = scaleLen(3, 2, 12), pivotRight = scaleLen(3, 2, 4);
  const pullbackBars = scaleLen(12, 3, 180), holdBars = scaleLen(12, 4, 180);
  const pivotHighByIndex = new Map(), pivotLowByIndex = new Map();
  for (let index = pivotLeft; index < candles.length - pivotRight; index += 1) {
    const highWindow = highs.slice(index - pivotLeft, index + pivotRight + 1), lowWindow = lows.slice(index - pivotLeft, index + pivotRight + 1);
    if (highs[index] === Math.max(...highWindow)) pivotHighByIndex.set(index, highs[index]);
    if (lows[index] === Math.min(...lowWindow)) pivotLowByIndex.set(index, lows[index]);
  }
  const pivotHighs = [], pivotLows = [];
  let lastPH = null, lastPL = null, usedLongBreakLevel = null, usedShortBreakLevel = null;
  let brokenLongLevel = null, brokenShortLevel = null, longBreakBar = null, shortBreakBar = null;
  let lastLongStructureBar = null, lastShortStructureBar = null, longBreak = false, shortBreak = false;
  let longPullback = false, shortPullback = false, longStructureActive = false, shortStructureActive = false;
  for (let barIndex = 0; barIndex < candles.length; barIndex += 1) {
    const confirmedPivotIndex = barIndex - pivotRight;
    if (pivotHighByIndex.has(confirmedPivotIndex)) {
      lastPH = { price: pivotHighByIndex.get(confirmedPivotIndex), index: confirmedPivotIndex };
      pivotHighs.push(lastPH);
    }
    if (pivotLowByIndex.has(confirmedPivotIndex)) {
      lastPL = { price: pivotLowByIndex.get(confirmedPivotIndex), index: confirmedPivotIndex };
      pivotLows.push(lastPL);
    }
    const currentAtr = Math.max(atrSeries[barIndex] || 0, 1e-9), previousAtr = Math.max(atrSeries[barIndex - 1] || currentAtr, 1e-9);
    const previousClose = closes[barIndex - 1];
    longBreak = Boolean(barIndex > 0 && lastPH && lastPH.price !== usedLongBreakLevel && closes[barIndex] > lastPH.price + currentAtr * profile.buffer && previousClose <= lastPH.price + previousAtr * profile.buffer);
    shortBreak = Boolean(barIndex > 0 && lastPL && lastPL.price !== usedShortBreakLevel && closes[barIndex] < lastPL.price - currentAtr * profile.buffer && previousClose >= lastPL.price - previousAtr * profile.buffer);
    if (longBreak) {
      usedLongBreakLevel = lastPH.price; brokenLongLevel = lastPH.price; longBreakBar = barIndex;
      brokenShortLevel = null; shortBreakBar = null; lastShortStructureBar = null;
    }
    if (shortBreak) {
      usedShortBreakLevel = lastPL.price; brokenShortLevel = lastPL.price; shortBreakBar = barIndex;
      brokenLongLevel = null; longBreakBar = null; lastLongStructureBar = null;
    }
    const range = Math.max(highs[barIndex] - lows[barIndex], 1e-9);
    const ratio = Math.abs(closes[barIndex] - candles[barIndex].open) / range;
    const location = (closes[barIndex] - lows[barIndex]) / range;
    const bullish = closes[barIndex] > candles[barIndex].open && ratio >= profile.body && location >= .60;
    const bearish = closes[barIndex] < candles[barIndex].open && ratio >= profile.body && location <= .40;
    const longAge = longBreakBar == null ? null : barIndex - longBreakBar, shortAge = shortBreakBar == null ? null : barIndex - shortBreakBar;
    longPullback = Boolean(longAge > 0 && longAge <= pullbackBars && brokenLongLevel != null && lows[barIndex] <= brokenLongLevel + currentAtr * .25 && lows[barIndex] >= brokenLongLevel - currentAtr * .35 && closes[barIndex] > brokenLongLevel && bullish);
    shortPullback = Boolean(shortAge > 0 && shortAge <= pullbackBars && brokenShortLevel != null && highs[barIndex] >= brokenShortLevel - currentAtr * .25 && highs[barIndex] <= brokenShortLevel + currentAtr * .35 && closes[barIndex] < brokenShortLevel && bearish);
    if (brokenLongLevel != null && (closes[barIndex] < brokenLongLevel - currentAtr * .35 || longAge > pullbackBars)) {
      brokenLongLevel = null; longBreakBar = null; lastLongStructureBar = null;
    }
    if (brokenShortLevel != null && (closes[barIndex] > brokenShortLevel + currentAtr * .35 || shortAge > pullbackBars)) {
      brokenShortLevel = null; shortBreakBar = null; lastShortStructureBar = null;
    }
    const longTrigger = longBreak || longPullback, shortTrigger = shortBreak || shortPullback;
    if (longTrigger) { lastLongStructureBar = barIndex; lastShortStructureBar = null; }
    if (shortTrigger) { lastShortStructureBar = barIndex; lastLongStructureBar = null; }
    const longStructureAge = lastLongStructureBar == null ? 100000 : barIndex - lastLongStructureBar;
    const shortStructureAge = lastShortStructureBar == null ? 100000 : barIndex - lastShortStructureBar;
    longStructureActive = longTrigger || (longStructureAge > 0 && longStructureAge <= holdBars && brokenLongLevel != null && closes[barIndex] >= brokenLongLevel - currentAtr * .35);
    shortStructureActive = shortTrigger || (shortStructureAge > 0 && shortStructureAge <= holdBars && brokenShortLevel != null && closes[barIndex] <= brokenShortLevel + currentAtr * .35);
  }
  const stDirection = supertrendDirection(profile.stFactor), stLong = stDirection < 0, stShort = stDirection > 0;
  const adxLong = adx >= profile.adxMin && pdi > mdi, adxShort = adx >= profile.adxMin && mdi > pdi;
  const htfEmaLen = scaleLen(200, 20, 200);
  const htfState = (set) => {
    if (!set?.length || set.length < htfEmaLen) return { long: false, short: false, available: false };
    const values = set.map((item) => Number(item.close)), average = ema(values, htfEmaLen).at(-1), price = values.at(-1);
    return { long: price > average, short: price < average, available: true };
  };
  const midState = htfState(confirmations.mid), highState = htfState(confirmations.high);
  const midLong = midState.long, midShort = midState.short, highLong = highState.long, highShort = highState.short;
  const scoreMax = 90 + (hasVolume ? 10 : 0);
  const longScoreRaw = (stLong ? 10 : 0) + (adxLong ? 20 : 0) + (adx >= profile.adxStrong && pdi > mdi ? 5 : 0) + (momentumLong ? 15 : 0) + (hasVolume && volumePass ? 10 : 0) + (bullBody ? 10 : 0) + (fast > fastSeries.at(-4) ? 10 : 0) + (midLong ? 10 : 0) + (highLong ? 10 : 0);
  const shortScoreRaw = (stShort ? 10 : 0) + (adxShort ? 20 : 0) + (adx >= profile.adxStrong && mdi > pdi ? 5 : 0) + (momentumShort ? 15 : 0) + (hasVolume && volumePass ? 10 : 0) + (bearBody ? 10 : 0) + (fast < fastSeries.at(-4) ? 10 : 0) + (midShort ? 10 : 0) + (highShort ? 10 : 0);
  const longScore = Math.round(longScoreRaw / scoreMax * 100), shortScore = Math.round(shortScoreRaw / scoreMax * 100);
  const obstacleHighs = pivotHighs.slice(-25), obstacleLows = pivotLows.slice(-25);
  const nearestSupport = [...obstacleLows].reverse().find((item) => item.price < entry)?.price;
  const nearestResistance = [...obstacleHighs].reverse().find((item) => item.price > entry)?.price;
  const smartLocalLookback = Math.max(3, pivotRight + 2);
  const smartMinAtr = chartSeconds <= 60 ? 1.35 : chartSeconds <= 300 ? 1.25 : chartSeconds <= 900 ? 1.10 : chartSeconds <= 3600 ? 1 : chartSeconds < 86400 ? .95 : .90;
  const smartMaxAtr = chartSeconds <= 60 ? 3.2 : chartSeconds <= 300 ? 3 : chartSeconds <= 900 ? 2.8 : chartSeconds <= 3600 ? 2.7 : chartSeconds < 86400 ? 2.8 : 3;
  const longStructureStopRef = brokenLongLevel != null && brokenLongLevel < entry ? brokenLongLevel : lastPL?.price < entry ? lastPL.price : nearestSupport;
  const shortStructureStopRef = brokenShortLevel != null && brokenShortLevel > entry ? brokenShortLevel : lastPH?.price > entry ? lastPH.price : nearestResistance;
  const stopBars=candles.slice(-8);
  const stopWicks=stopBars.map(c=>Math.max(Math.min(c.open,c.close)-c.low,c.high-Math.max(c.open,c.close),0)).sort((a,b)=>a-b);
  const middle=Math.floor(stopWicks.length/2);
  const medianWick=stopWicks.length%2?stopWicks[middle]:(stopWicks[middle-1]+stopWicks[middle])/2;
  const stopBuffer=Math.max(.35*atr,Math.min(.7*atr,.75*medianWick),entry*.001);
  const longRefs=[longStructureStopRef,Math.min(...stopBars.map(c=>c.low))].filter(x=>Number.isFinite(x)&&x>0&&x<entry);
  const shortRefs=[shortStructureStopRef,Math.max(...stopBars.map(c=>c.high))].filter(x=>Number.isFinite(x)&&x>entry);
  const longStop=Math.min(entry-atr*smartMinAtr,(longRefs.length?Math.min(...longRefs):entry)-stopBuffer);
  const shortStop=Math.max(entry+atr*smartMinAtr,(shortRefs.length?Math.max(...shortRefs):entry)+stopBuffer);
  const longStopOK=longStop>0&&entry-longStop<=atr*smartMaxAtr+atr*1e-9;
  const shortStopOK=shortStop-entry<=atr*smartMaxAtr+atr*1e-9;
  const longRisk = Math.max(entry - longStop, entry * 1e-8), shortRisk = Math.max(shortStop - entry, entry * 1e-8);
  const longObstacle = obstacleHighs.map((item) => item.price).filter((price) => price > entry).sort((a, b) => a - b)[0];
  const shortObstacle = obstacleLows.map((item) => item.price).filter((price) => price < entry).sort((a, b) => b - a)[0];
  const earlyLongObstacleRef = lastPH ? Math.max(entry, lastPH.price) : entry;
  const earlyShortObstacleRef = lastPL ? Math.min(entry, lastPL.price) : entry;
  const earlyLongObstacle = obstacleHighs.map((item) => item.price).filter((price) => price > earlyLongObstacleRef).sort((a, b) => a - b)[0];
  const earlyShortObstacle = obstacleLows.map((item) => item.price).filter((price) => price < earlyShortObstacleRef).sort((a, b) => b - a)[0];
  const roomLongHardOK = longObstacle == null || (longObstacle - entry) / longRisk >= 1;
  const roomShortHardOK = shortObstacle == null || (entry - shortObstacle) / shortRisk >= 1;
  const earlyRoomLongHardOK = earlyLongObstacle == null || (earlyLongObstacle - entry) / longRisk >= 1;
  const earlyRoomShortHardOK = earlyShortObstacle == null || (entry - earlyShortObstacle) / shortRisk >= 1;
  const activeQualityCount = 3 + Number(hasVolume);
  const effectiveQualityNeed = Math.max(1, Math.min(activeQualityCount, Math.round(activeQualityCount * profile.votes / 5)));
  const longVotes = Number(stLong) + Number(adxLong) + Number(hasVolume && volumePass) + Number(bullBody);
  const shortVotes = Number(stShort) + Number(adxShort) + Number(hasVolume && volumePass) + Number(bearBody);
  const longCostOK = entry * .001 / longRisk <= .35, shortCostOK = entry * .001 / shortRisk <= .35;
  let longReady = midLong && highLong && trendLong && longStructureActive && normalCandle && nearEma && roomLongHardOK && regimePass && longCostOK && longVotes >= effectiveQualityNeed && longScore >= profile.minScore && longScore - shortScore >= profile.edge;
  let shortReady = midShort && highShort && trendShort && shortStructureActive && normalCandle && nearEma && roomShortHardOK && regimePass && shortCostOK && shortVotes >= effectiveQualityNeed && shortScore >= profile.minScore && shortScore - longScore >= profile.edge;
  const freshLongPivot = Boolean(lastPH && lastPH.price !== usedLongBreakLevel), freshShortPivot = Boolean(lastPL && lastPL.price !== usedShortBreakLevel);
  const earlyLongApproach = freshLongPivot && entry >= lastPH.price - atr * .22 && entry <= lastPH.price + atr * profile.buffer;
  const earlyShortApproach = freshShortPivot && entry <= lastPL.price + atr * .22 && entry >= lastPL.price - atr * profile.buffer;
  const earlyTrendLong = entry > lead && lead > leadSeries.at(-2) && entry > slow;
  const earlyTrendShort = entry < lead && lead < leadSeries.at(-2) && entry < slow;
  const earlyQualityNeed = Math.max(1, effectiveQualityNeed - 1), earlyScoreNeed = Math.max(50, profile.minScore - 6), earlyEdgeNeed = Math.max(1, profile.edge - 1);
  let earlyLongReady = earlyLongApproach && earlyTrendLong && midLong && normalCandle && nearLeadEma && earlyRoomLongHardOK && regimePass && longCostOK && longVotes >= earlyQualityNeed && longScore >= earlyScoreNeed && longScore - shortScore >= earlyEdgeNeed;
  let earlyShortReady = earlyShortApproach && earlyTrendShort && midShort && normalCandle && nearLeadEma && earlyRoomShortHardOK && regimePass && shortCostOK && shortVotes >= earlyQualityNeed && shortScore >= earlyScoreNeed && shortScore - longScore >= earlyEdgeNeed;
  const continuationBars = Math.max(3, Math.min(12, scaleLen(8, 3, 12)));
  const recentStart = Math.max(1, candles.length - continuationBars);
  let recentLongRetest = false, recentShortRetest = false;
  for (let index = recentStart; index < candles.length; index += 1) {
    recentLongRetest ||= lows[index] <= fastSeries[index] + atrSeries[index] * .35 && closes[index] >= leadSeries[index];
    recentShortRetest ||= highs[index] >= fastSeries[index] - atrSeries[index] * .35 && closes[index] <= leadSeries[index];
  }
  const previousHigh = Math.max(...highs.slice(-(continuationBars + 1), -1));
  const previousLow = Math.min(...lows.slice(-(continuationBars + 1), -1));
  const rollingLongBreak = bullBody && entry > previousHigh + atr * profile.buffer * .50;
  const rollingShortBreak = bearBody && entry < previousLow - atr * profile.buffer * .50;
  const continuationMomentumLong = entry > closes.at(-2) && entry > lead && lead > leadSeries.at(-2);
  const continuationMomentumShort = entry < closes.at(-2) && entry < lead && lead < leadSeries.at(-2);
  const continuationLongTrigger = rollingLongBreak || (recentLongRetest && continuationMomentumLong);
  const continuationShortTrigger = rollingShortBreak || (recentShortRetest && continuationMomentumShort);
  const maximumExtension = Math.max(1.8, profile.emaAtr * 1.50);
  const continuationLongExtensionOK = entry >= fast && (entry - fast) / atr <= maximumExtension;
  const continuationShortExtensionOK = entry <= fast && (fast - entry) / atr <= maximumExtension;
  const continuationQualityNeed = Math.max(2, effectiveQualityNeed - 1);
  const continuationScoreNeed = Math.max(58, profile.minScore - 5), continuationEdgeNeed = Math.max(2, profile.edge - 1);
  const continuationLongReady = continuationLongTrigger && continuationLongExtensionOK && trendLong && midLong && highLong && normalCandle && roomLongHardOK && regimePass && longCostOK && longVotes >= continuationQualityNeed && longScore >= continuationScoreNeed && longScore - shortScore >= continuationEdgeNeed;
  const continuationShortReady = continuationShortTrigger && continuationShortExtensionOK && trendShort && midShort && highShort && normalCandle && roomShortHardOK && regimePass && shortCostOK && shortVotes >= continuationQualityNeed && shortScore >= continuationScoreNeed && shortScore - longScore >= continuationEdgeNeed;
  const longMode = earlyLongReady && !longReady ? "EARLY" : continuationLongReady && !longReady && !earlyLongReady ? "CONTINUATION" : "FULL";
  const shortMode = earlyShortReady && !shortReady ? "EARLY" : continuationShortReady && !shortReady && !earlyShortReady ? "CONTINUATION" : "FULL";
  const longSignalKey = `${longMode}:LONG:${longMode === "EARLY" ? lastPH?.index : longMode === "CONTINUATION" ? last.time : lastLongStructureBar}:${longMode === "EARLY" ? lastPH?.price : longMode === "CONTINUATION" ? previousHigh : brokenLongLevel}`;
  const shortSignalKey = `${shortMode}:SHORT:${shortMode === "EARLY" ? lastPL?.index : shortMode === "CONTINUATION" ? last.time : lastShortStructureBar}:${shortMode === "EARLY" ? lastPL?.price : shortMode === "CONTINUATION" ? previousLow : brokenShortLevel}`;
  let finalLongReady = longStopOK && (longReady || earlyLongReady || continuationLongReady);
  let finalShortReady = shortStopOK && (shortReady || earlyShortReady || continuationShortReady);
  const ambiguousDirection = finalLongReady && finalShortReady;
  if (ambiguousDirection) {
    finalLongReady = false;
    finalShortReady = false;
  }
  const side = finalLongReady ? "LONG" : finalShortReady ? "SHORT" : longScore >= shortScore ? "LONG" : "SHORT";
  const direction = side === "LONG" ? 1 : -1, stop = side === "LONG" ? longStop : shortStop;
  const riskDistance = side === "LONG" ? longRisk : shortRisk, score = side === "LONG" ? longScore : shortScore;
  let tp1 = entry + direction * riskDistance * profile.rr[0];
  const isEarly = side === "LONG" ? earlyLongReady && !longReady : earlyShortReady && !shortReady;
  const isContinuation = side === "LONG" ? continuationLongReady && !longReady && !earlyLongReady : continuationShortReady && !shortReady && !earlyShortReady;
  const entryMode = isEarly ? "EARLY" : isContinuation ? "CONTINUATION" : "FULL";
  const obstacle = side === "LONG" ? (isEarly ? earlyLongObstacle : longObstacle) : (isEarly ? earlyShortObstacle : shortObstacle);
  const selectedRoomOK = side === "LONG" ? (isEarly ? earlyRoomLongHardOK : roomLongHardOK) : (isEarly ? earlyRoomShortHardOK : roomShortHardOK);
  if (obstacle != null && selectedRoomOK) tp1 = side === "LONG" ? Math.min(tp1, obstacle) : Math.max(tp1, obstacle);
  const activeStructure = side === "LONG" ? longStructureActive : shortStructureActive;
  const activeHtf = side === "LONG" ? midLong && highLong : midShort && highShort;
  const activeTrend = side === "LONG" ? trendLong : trendShort;
  const activeEarlyApproach = side === "LONG" ? earlyLongApproach : earlyShortApproach;
  const activeContinuation = side === "LONG" ? continuationLongTrigger : continuationShortTrigger;
  const activeContinuationExtension = side === "LONG" ? continuationLongExtensionOK : continuationShortExtensionOK;
  const activeRoom = side === "LONG" ? (activeEarlyApproach ? earlyRoomLongHardOK : roomLongHardOK) : (activeEarlyApproach ? earlyRoomShortHardOK : roomShortHardOK);
  const activeCost = side === "LONG" ? longCostOK : shortCostOK;
  const activeVotes = side === "LONG" ? longVotes : shortVotes;
  const activeQualityNeed = isContinuation ? continuationQualityNeed : isEarly ? earlyQualityNeed : effectiveQualityNeed;
  const setupReason = ambiguousDirection ? "شرایط خرید و فروش هم‌زمان و مبهم است"
    : !midState.available || !highState.available ? "دادهٔ بازه‌های زمانی بالاتر کامل نیست"
      : !activeStructure && !isEarly && !activeContinuation ? "ساختار شکست، اصلاح یا ادامهٔ روند هنوز تأیید نشده"
      : !activeHtf ? "روند تایم‌فریم‌های بالاتر هم‌جهت نیست"
        : !activeTrend ? "روند محلی کامل نیست"
          : !normalCandle ? "کندل سیگنال غیرعادی است"
            : !activeRoom ? "فضای کافی تا مانع بعدی وجود ندارد"
              : !regimePass ? "بازار در وضعیت رنج قرار دارد"
                : !activeCost ? "هزینه معامله نسبت به فاصله حد ضرر زیاد است"
                  : activeContinuation && !activeContinuationExtension ? "قیمت از میانگین سریع بیش‌ازحد دور شده است؛ ورود دیر است"
                    : activeVotes < activeQualityNeed ? `کیفیت فعلی ${activeVotes} است و حداقل ${activeQualityNeed} لازم است` : "امتیاز یا برتری جهت هنوز کافی نیست";
  const candidate = {
    id: 0, symbol: selectedChartSymbol(), timeframe: frame, side, entry, stop, tp1,
    tp2: entry + direction * riskDistance * profile.rr[1], tp3: entry + direction * riskDistance * profile.rr[2],
    score, regime: regimePass ? "TREND" : "RANGE",
    rationale: `${SIGNAL_MODEL_VERSION} · ${finalLongReady || finalShortReady ? entryMode : "SETUP"} · ${profile.name} · HTF ${confirmations.midFrame || "-"}/${confirmations.highFrame || "-"} · EMA ${leadLen}/${fastLen}/${slowLen} · ATR ${atrLen} · ADX ${adx.toFixed(1)} · ER ${trendEfficiency.toFixed(2)} · Q ${side === "LONG" ? longVotes : shortVotes}/${activeQualityCount} · Score ${longScore}/${shortScore}`,
    model_version: SIGNAL_MODEL_VERSION, status: "preview",
    preview_complete: Boolean(finalLongReady || finalShortReady),
    entry_mode: entryMode, setup_reason: setupReason,
    signal_key: `${side === "LONG" ? longSignalKey : shortSignalKey}:${last.time}`,
    data_exact: Boolean(marketDataExact && confirmations.exact),
    data_providers: [marketDataProvider, ...(confirmations.providers || [])].filter(Boolean),
    max_hold_bars: scaleLen(80, 10, 1200), anchored_at: last.time,
    signal_time: last.time + chartSeconds,
    checks: {
      higher_timeframes: Boolean(activeHtf), trend: Boolean(activeTrend), structure: Boolean(activeStructure),
      continuation: Boolean(activeContinuation), extension: Boolean(activeContinuationExtension),
      quality: activeVotes, quality_needed: activeQualityNeed, room: Boolean(activeRoom),
      regime: Boolean(regimePass), cost: Boolean(activeCost)
    }
  };
  return candidate;
}

function renderSignal() {
  const badge = document.querySelector("#signalBadge");
  const empty = document.querySelector("#emptySignal");
  if (!signal) {
    drawSignalLevels();
    badge.classList.add("hidden");
    empty.classList.remove("hidden");
    const condition = signalMessage === "live_market_data_unavailable" ? "داده بازار دریافت نشد" : "در حال بررسی";
    empty.innerHTML = `<span class="analysisMetric"><small>قدرت شرایط</small><b>—</b></span><span class="analysisMetric"><small>شرایط</small><b>${condition}</b></span><span class="analysisMetric"><small>گرایش</small><b>—</b></span>`;
    document.querySelector("#tradeSide").textContent = "در انتظار تحلیل";
    document.querySelector("#tradeHint").textContent = "پس از دریافت کندل‌ها، نوع معامله نمایش داده می‌شود.";
    ["#planEntry", "#planStop", "#planTp1", "#planTp2", "#planTp3"].forEach((selector) => {
      document.querySelector(selector).textContent = "—";
    });
    const internalNextAction = document.querySelector("#internalNextAction");
    const externalNextAction = document.querySelector("#externalNextAction");
    if (internalNextAction) {
      internalNextAction.textContent = "اقدام بعدی: فعلاً معامله‌ای باز نکنید و منتظر وضعیت جهت‌دار یا سیگنال معتبر بمانید.";
      internalNextAction.dataset.state = "wait";
    }
    if (externalNextAction) {
      externalNextAction.textContent = "اقدام بعدی: هنوز مورد معتبری برای بررسی وجود ندارد؛ معامله‌ای باز نکنید.";
      externalNextAction.dataset.state = "wait";
    }
    updateOutcomeButtons();
    renderReviewCards();applyFinalTradeRecommendation();
    return;
  }
  empty.classList.add("hidden");
  const setupClass = signalHasRecordedPlan() ? signal.side.toLowerCase() : Number(signal.score) >= PREVIEW_DISPLAY_MIN_SCORE ? "preview" : "weak";
  badge.className = `signalBadge analysisSummary ${setupClass}`;
  const sideFa = signal.side === "LONG" ? "خرید" : "فروش";
  badge.replaceChildren();
  const tradeReady = signalIsReady();
  const previewReady = signalIsPreviewReady();
  const entryTiming = tradeReady ? currentEntryTimingStatus() : { state: "unavailable" };
  const entryLate = entryTiming.state === "late";
  const entryWarning = entryTiming.state === "warning";
  const metric = (label, value, className = "") => {
    const item = document.createElement("span");
    item.className = `analysisMetric ${className}`.trim();
    item.dataset.metric = label;
    const title = document.createElement("small");
    const result = document.createElement("b");
    title.textContent = label;
    result.textContent = value;
    item.append(title, result);
    return item;
  };
  const planDataValid=Boolean(signal?.scenario_id) || signalHasRecordedPlan() || (marketDataExact && confirmationDataExact && signal?.data_exact===true);
  const condition = !planDataValid
    ? "فقط مشاهده"
    : entryLate ? "ورود دیر شده" : entryWarning ? "فرصت محدود" : tradeReady
      ? (signal.entry_mode === "HYBRID_V4" ? "تأیید ترکیبی" : signalSource === "server_native" ? "سیگنال سرور" : "سیگنال کمکی")
      : previewReady ? "ستاپ در حال تکمیل" : "در حال بررسی";
  badge.append(
    metric("قدرت شرایط", `${signal.score} از ۱۰۰`, "scoreMetric"),
    metric("شرایط", condition, tradeReady && !entryLate && !entryWarning ? "readyMetric" : "conditionMetric"),
    metric(planDataValid ? "گرایش" : "گرایش خام", sideFa, signal.side === "LONG" ? "longMetric" : "shortMetric")
  );
  applyFinalTradeRecommendation();
  // Recorded levels are historical facts, including during a data outage.
  // Provisional levels still require fresh, verified market data.
  const showPlan = signalPlanVisible();
  const planValues = (signalHasRecordedPlan() || signal?.scenario_id || showPlan) ? [signal.entry, signal.stop, signal.tp1, signal.tp2, signal.tp3].map(marketPrice) : ["—", "—", "—", "—", "—"];
  ["#planEntry", "#planStop", "#planTp1", "#planTp2", "#planTp3"].forEach((selector, index) => {
    document.querySelector(selector).textContent = planValues[index];
  });
  drawSignalLevels();
  // Calculation runs immediately after rendering. Keep outcome actions locked
  // until a non-zero, validated position calculation is available.
  updateOutcomeButtons();
  renderReviewCards();
  requestInternalReview();
  if ((signalIsReady() || signalIsPreviewReady())
      && (centralAiEnabled || (aiProvider.value !== "none" && externalApiKey.value.trim()))) requestAIReview();
}

function clearSignalLevels() {
  drawSignalLevels.cache=null;
  if(entryMarkerSeries&&nativeChart)nativeChart.removeSeries(entryMarkerSeries);
  entryMarkerSeries=null;
  if(candleSeries){
    for(const line of levelSeriesRefs)candleSeries.removePriceLine(line);
  }
  levelSeriesRefs=[];
}

function currentChartPreview(candles, now = Date.now()/1000) {
  const engine=serverEngineStatus, candidate=engine?.candidate;
  if(chartMode!=='site'||!marketDataExact||engine?.exact!==true||engine.sources_consistent!==true
      ||engine.confirmation_history_complete!==true||engine.entry_authority!==false||candidate?.data_exact!==true
      ||!engine.source_id||engine.source_id!==marketDataStatus?.history_source_id
      ||!engine.provider_key||engine.provider_key!==marketDataStatus.provider_key||candidate.data_provider!==engine.provider_key
      ||String(candidate.source_symbol||candidate.symbol||'').toUpperCase()!==selectedChartSymbol().toUpperCase()
      ||String(candidate.timeframe)!==String(frame)||!String(candidate.model_version||'').startsWith(SIGNAL_MODEL_PREFIX)
      ||!Number.isFinite(Number(candidate.score))||Number(candidate.score)<PREVIEW_DISPLAY_MIN_SCORE
      ||!window.ArashRisk.validGeometry(candidate)||!window.ArashSignalSummary.previewGeometryAllowed(engine))return null;
  const seconds=intervalSeconds(), closed=Number(engine.last_closed_time), end=Number(engine.entry_freshness?.window_ends_at);
  if(!Number.isInteger(closed)||closed<=0||!(seconds>0)||Number(candidate.signal_time)!==closed+seconds
      ||end!==closed+2*seconds||engine.entry_freshness.expired!==false||now<closed+seconds||now>=end)return null;
  const latest=candles.findLast(candle=>Number(candle.time)+seconds<=now);
  return Number(latest?.time)===closed?candidate:null;
}

function chartLevelPlan(candles) {
  if(document.querySelector('#chartPlanView')?.value==='preview'){
    return {plan:currentChartPreview(candles),preview:true,issued:false,ended:false,identity:''};
  }
  if(!signalPlanVisible())return {plan:null};
  const issued=signalHasRecordedPlan();
  const ended=signal.display_phase==='recorded'||['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED'].includes(signalTracking?.status);
  const ref=issued?`#${signal.id}`:`P#${signal.scenario_id}`;
  return {plan:signal,issued,ended,preview:false,identity:ref+(ended?' [ENDED]':'')};
}

function chartLevelTitle(name,{issued,preview,identity}) {
  return preview?`PREVIEW ${name}`:`${issued?'':'PLAN '}${name} ${identity}`;
}

function currentReversalWatch(now = Date.now()/1000) {
  const watch = serverEngineStatus?.reversal_watch;
  const seconds = intervalSeconds();
  if(chartMode !== 'site' || watch?.state !== 'watch' || watch.reason !== 'confirmed_local_reversal'
    || !['LONG','SHORT'].includes(watch.side) || !seconds
    || watch.symbol !== selectedChartSymbol() || String(watch.timeframe) !== String(frame)
    || !/^[A-Z0-9_]{2,24}$/.test(watch.data_provider || '') || typeof watch.source_id !== 'string' || !watch.source_id
    || !Number.isSafeInteger(watch.signal_time) || watch.signal_time <= 0
    || !Number.isSafeInteger(watch.expires_at) || watch.expires_at - watch.signal_time > 3*seconds
    || now < watch.signal_time || now >= watch.expires_at
    || ![watch.entry, watch.stop, watch.tp1].every(value => Number.isFinite(value) && value > 0))return null;
  const validLevels = watch.side === 'LONG'
    ? watch.stop < watch.entry && watch.entry < watch.tp1
    : watch.tp1 < watch.entry && watch.entry < watch.stop;
  return validLevels ? watch : null;
}

function chartReversalMarker(watch, candles) {
  if(!watch || !marketDataExact || document.querySelector('#chartPlanView')?.value === 'hidden'
    || watch.data_provider !== marketDataStatus?.provider_key || watch.source_id !== marketDataStatus?.history_source_id)return null;
  const time = watch.signal_time - intervalSeconds();
  if(!candles.some(candle => Number(candle.time) === time))return null;
  const long = watch.side === 'LONG';
  return {time, position:long?'belowBar':'aboveBar', shape:long?'arrowUp':'arrowDown', color:'#b6a4ec', text:`REV ${watch.side}`};
}

function updateChartReversalWatch() {
  const watch = currentReversalWatch();
  const notice = document.querySelector('#chartReversalWatch');
  if(notice) {
    notice.hidden = !watch;
    if(watch) {
      const direction = watch.side === 'LONG' ? dataText('لانگ','Long') : dataText('شورت','Short');
      const until = new Date(watch.expires_at*1000).toLocaleTimeString(dataText('fa-IR','en-GB'),
        {timeZone:'Asia/Tehran',hour:'2-digit',minute:'2-digit'});
      const title = dataText(`هشدار زودهنگام برگشت · ${direction} · ورود تأیید نشده`,
        `Early reversal watch · ${direction} · entry unconfirmed`);
      const details = dataText(
        `سطح بررسی ${marketPrice(watch.entry)} · ابطال ${marketPrice(watch.stop)} · هدف احتمالی ${marketPrice(watch.tp1)} · اعتبار تا ${until} تهران · ${watch.data_provider}`,
        `Reference ${marketPrice(watch.entry)} · Invalidation ${marketPrice(watch.stop)} · Potential target ${marketPrice(watch.tp1)} · Until ${until} Tehran · ${watch.data_provider}`);
      if(notice.firstElementChild.textContent !== title)notice.firstElementChild.textContent=title;
      if(notice.lastElementChild.textContent !== details)notice.lastElementChild.textContent=details;
    }
  }
  const render = updateChartReversalWatch;
  clearTimeout(render.timer);
  render.timer=watch?setTimeout(drawSignalLevels,Math.max(1,watch.expires_at*1000-Date.now())):null;
  const marker = chartReversalMarker(watch, chartCandles);
  const key = marker ? `${marker.time}|${marker.text}` : null;
  if(render.series === candleSeries && render.markerKey === key)return;
  if(marker || (render.series === candleSeries && render.markerKey))candleSeries?.setMarkers?.(marker?[marker]:[]);
  render.series=candleSeries;
  render.markerKey=key;
}

function drawSignalLevels() {
  updateChartReversalWatch();
  const levelsPlan=chartLevelPlan(chartCandles);
  const {plan,issued,ended,preview,identity}=levelsPlan;
  if(drawSignalLevels.previewTimer)clearTimeout(drawSignalLevels.previewTimer);
  drawSignalLevels.previewTimer=null;
  if(preview){
    const message=document.querySelector('#chartSignalLocation');
    if(message)message.textContent=chartMode!=='site'
      ?dataText('پیش‌نمایش فنی را در چارت تحلیل سایت ببینید.','Use the site analysis chart for technical previews.')
      :plan?dataText(`پیش‌نمایش فنی ${plan.side==='LONG'?'خرید':'فروش'} · ورود تأیید نشده`,`Technical ${plan.side==='LONG'?'BUY':'SELL'} preview · entry unconfirmed`)
      :dataText('پیش‌نمایش فنی معتبر برای کندل فعلی در دسترس نیست.','No valid technical preview for the current candle.');
    if(plan)drawSignalLevels.previewTimer=setTimeout(drawSignalLevels,Math.max(1,serverEngineStatus.entry_freshness.window_ends_at*1000-Date.now()));
  }
  if(usingFallbackChart&&chartCandles.length){renderFallbackChart(chartCandles);return;}
  if(!plan || !nativeChart || !candleSeries || !chartCandles.length){
    if(levelSeriesRefs.length || entryMarkerSeries)clearSignalLevels();
    return;
  }
  const styles=window.LightweightCharts?.LineStyle||{Dashed:2,Solid:0};
  const point=!preview&&(issued||plan.scenario_id)
    ? window.ArashSignalSummary.entryMarker(plan,chartCandles,intervalSeconds()) : null;
  const key=JSON.stringify([preview,issued,ended,identity,plan.side,plan.entry,plan.stop,plan.tp1,plan.tp2,plan.tp3,point?.time]);
  if(drawSignalLevels.cache?.series===candleSeries && drawSignalLevels.cache.key===key)return;
  clearSignalLevels();
  drawSignalLevels.cache={series:candleSeries,key};
  const levels=[['ENTRY',plan.entry,'#d8e2f1'],['STOP',plan.stop,'#ff5265'],['TP1',plan.tp1,'#18d3a0'],['TP2',plan.tp2,'#17bcb0'],['TP3',plan.tp3,'#4e7cff']];
  levelSeriesRefs=levels.map(([name,price,color])=>candleSeries.createPriceLine({price:Number(price),
    color:preview?'#b6a4ec':ended?'#8695ad':color,lineWidth:2,lineStyle:name==='ENTRY'&&!ended&&issued?styles.Solid:styles.Dashed,
    lineVisible:true,axisLabelVisible:true,title:chartLevelTitle(name,levelsPlan)}));
  if(point){
    // A one-point series places the marker at the actual recorded Entry price.
    entryMarkerSeries=nativeChart.addLineSeries({priceScaleId:'right',lineVisible:false,
      pointMarkersVisible:true,pointMarkersRadius:5,crosshairMarkerVisible:false,
      priceLineVisible:false,lastValueVisible:false,
      color:ended?'#b0bdcf':plan.scenario_id?'#f4b64b':plan.side==='LONG'?'#18d3a0':'#ff5265'});
    entryMarkerSeries.setData([point]);
  }
}

async function focusCurrentSignalOnChart() {
  const message=document.querySelector('#chartSignalLocation');
  if(chartMode==='tradingview') {
    if(message)message.textContent=dataText('برای رسم همین طرح، «چارت تحلیل سایت» را انتخاب کنید؛ این حالت از منبع دادهٔ سایت استفاده می‌کند.','Select Site analysis chart to draw this plan; that mode uses the site data source.');
    return;
  }
  if(document.querySelector('#chartPlanView')?.value==='preview'){
    const preview=currentChartPreview(chartCandles);
    drawSignalLevels();
    const range=preview&&window.ArashSignalSummary.focusRange(preview,chartCandles,intervalSeconds());
    if(range&&nativeChart&&candleSeries){
      if(chartNavigation?.focusRange)chartNavigation.focusRange(range);
      else{candleSeries.priceScale().applyOptions({autoScale:true});nativeChart.timeScale().setVisibleLogicalRange(range);}
    }
    return;
  }
  if(!signal||!window.ArashRisk.validGeometry(signal)){
    if(message)message.textContent=dataText('هنوز سیگنالی با قیمت‌های کامل نداریم.','There is no signal with complete price levels yet.');return;
  }
  const view=document.querySelector('#chartPlanView');
  const ended=signal.display_phase==='recorded'||['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED'].includes(String(signalTracking?.status||'').toUpperCase());
  if(view&&(signalWasIssued()||signal?.scenario_id))view.value=ended?'recorded':'auto';
  const planGeneration=refreshGeneration, planIdentity=currentSignalReviewIdentity();
  if(!signalPlanVisible() && signal?.data_provider && signal.data_provider!==marketDataStatus?.provider_key){
    if(message)message.textContent=dataText('در حال دریافت کندل‌های منبع ثبت این طرح…','Loading candles from the plan’s recorded source…');
    await updateLiveCandle();
    if(planGeneration!==refreshGeneration||planIdentity!==currentSignalReviewIdentity())return;
  }
  if(!signalPlanVisible()){
    if(message)message.textContent=dataText('سطوح این طرح برای بازار، تایم‌فریم یا منبع دادهٔ فعلی قابل نمایش نیستند.','The levels for this plan are unavailable for the current market, timeframe, or data source.');
    return;
  }
  const generation=refreshGeneration,identity=currentSignalReviewIdentity();
  drawSignalLevels();applyFinalTradeRecommendation();
  if((signalWasIssued()||signal.scenario_id)&&window.ArashSignalSummary.markerTime(signal,chartCandles,intervalSeconds())===null&&chartHistory){
    if(message)message.textContent=dataText('در حال دریافت کندل‌های قدیمی‌تر برای محل سیگنال…','Loading older candles for the signal location…');
    await chartHistory.load(true);
    if(generation!==refreshGeneration||identity!==currentSignalReviewIdentity()||!signalPlanVisible())return;
    drawSignalLevels();
  }
  const range=window.ArashSignalSummary.focusRange(signal,chartCandles,intervalSeconds());
  if(range&&nativeChart&&candleSeries){
    if(chartNavigation?.focusRange)chartNavigation.focusRange(range);
    else{candleSeries.priceScale().applyOptions({autoScale:true});nativeChart.timeScale().setVisibleLogicalRange(range);}
    if(message)message.textContent=signalWasIssued()?dataText('محل همین سیگنال و سطوح آن نمایش داده شد. برای قیمت فعلی «بازگشت به اکنون» را بزنید.','This signal and its levels are in view. Use Go live to return to current prices.'):dataText('سطوح احتمالی سناریو نمایش داده شد؛ این سیگنال ورود تأییدشده نیست.','Provisional scenario levels are shown; this is not a confirmed entry signal.');
  }else if(nativeChart&&candleSeries){
    candleSeries.priceScale().applyOptions({autoScale:true});
    if(message)message.textContent=signalWasIssued()?dataText('سطوح قیمت نمایش داده می‌شوند، اما کندل نشانهٔ سیگنال هنوز بارگذاری نشده است؛ برای رسیدن به آن «کندل‌های قدیمی‌تر» را بزنید.','Price levels are shown, but the signal marker candle is not loaded yet. Use Older candles to reach it.'):dataText('سطوح احتمالی سناریو نمایش داده شد؛ این سیگنال ورود تأییدشده نیست.','Provisional scenario levels are shown; this is not a confirmed entry signal.');
  }else if(message)message.textContent=dataText('برای رفتن به محل سیگنال، ابتدا چارت باید بارگذاری شود.','The chart must load before it can focus on a signal.');
}

function signalWasIssued() {
  return window.ArashGuidance.issuedSignalMatches(signal,signalSource,selectedChartSymbol(),frame);
}

function signalHasRecordedPlan() {
  return signalWasIssued() && window.ArashRisk.validGeometry(signal);
}

function signalPlanVisible() {
  const view=document.querySelector('#chartPlanView');
  const requested=view?.value||'auto';
  const ended=signal?.display_phase==='recorded'||['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED'].includes(String(signalTracking?.status||'').toUpperCase());
  if(requested==='preview')return false;
  if(ended&&requested!=='recorded')return false;
  const same=String(signal?.source_symbol||signal?.symbol||'').toUpperCase()===selectedChartSymbol().toUpperCase()
    && String(signal?.timeframe)===String(frame)
    && (!signal?.data_provider||!marketDataStatus?.provider_key||signal.data_provider===marketDataStatus.provider_key)
    && (!signal?.source_id||!marketDataStatus?.history_source_id||signal.source_id===marketDataStatus.history_source_id);
  return window.ArashCurrentDecision.levelsVisible({issued:signalWasIssued()&&same,
    valid:window.ArashRisk.validGeometry(signal),tracking:signalTracking?.status,
    requested,recorded:Boolean(signal?.scenario_id)&&same});
}

function signalIsReady() {
  if (signal?.display_phase === 'recorded') return false;
  const timing = currentEntryTimingStatus();
  if(timing.state==='late'||timing.reason==='stale_analysis_price')return false;
  if (signal?.data_provider && typeof marketDataStatus!=="undefined" && marketDataStatus.provider_key!==signal.data_provider) return false;
  if (signal?.data_provider && serverEngineStatus?.provider_key && serverEngineStatus.provider_key!==signal.data_provider) return false;
  const decision=serverEngineStatus?.decision;
  if(decision && Number(decision.signal_id)===Number(signal?.id)) {
    return decision.new_entry_allowed===true && marketDataExact && confirmationDataExact
      && window.ArashRisk.validGeometry(signal) && window.ArashGuidance.timestamp(signal.expires_at)>Date.now();
  }
  if (!signalWasIssued() || !["active", "ready"].includes(String(signal.status))) return false;
  if (['TARGET_COMPLETE','STOPPED','TIME_EXIT','EXPIRED','INVALIDATED'].includes(signalTracking?.status)) return false;
  if (!marketDataExact || !confirmationDataExact) return false;
  const e=serverEngineStatus, m=e?.ml, c=e?.candidate;
  const tradeApproved=window.ArashCurrentDecision.tradeEntryApproved(e,{...signal,signal_source:signalSource});
  if(tradeApproved)return e.state==='ready' && Number(c?.signal_time)===Number(signal.signal_time);
  if(e?.entry_model?.basis==='trade_outcome')return false;
  if (!m?.available || !m.approved || !m.gates?.validation || e.state!=='ready'
      || m.signal!==signal.side || c?.side!==signal.side
      || Number(m.last_candle_time)!==Number(e.last_closed_time)
      || Number(c?.signal_time)!==Number(signal.signal_time)) return false;
  if (signal.expires_at && (!Number.isFinite(window.ArashGuidance.timestamp(signal.expires_at)) || window.ArashGuidance.timestamp(signal.expires_at) <= Date.now())) return false;
  return window.ArashRisk.validGeometry(signal);
}

function trustedSignalLabel() {
  return signalSource === "server_native" ? "سیگنال مستقل موتور سرور" : "سیگنال کمکی تریدینگ‌ویو";
}

function signalIsPreviewReady() {
  if (!signal || signalWasIssued() || Number(signal.score) < PREVIEW_DISPLAY_MIN_SCORE) return false;
  if(!signal.scenario_id&&!window.ArashSignalSummary.previewGeometryAllowed(serverEngineStatus))return false;
  const entry = Number(signal.entry), stop = Number(signal.stop);
  const tp1 = Number(signal.tp1), tp2 = Number(signal.tp2), tp3 = Number(signal.tp3);
  if (![entry, stop, tp1, tp2, tp3].every((value) => Number.isFinite(value) && value > 0)) return false;
  return signal.side === "LONG"
    ? stop < entry && entry < tp1 && tp1 <= tp2 && tp2 <= tp3
    : signal.side === "SHORT" && stop > entry && entry > tp1 && tp1 >= tp2 && tp2 >= tp3;
}

function currentSignalReviewIdentity() {
  if (!signal) return "";
  return [selectedChartSymbol(),frame,(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'),signalSource,signal.id||0,signal.symbol,signal.timeframe,signal.side,signal.fingerprint||signal.signal_key,signal.signal_time||signal.anchored_at,signal.entry,signal.stop,signal.tp1,signal.tp2,signal.tp3,signal.score,signal.status].join('|');
}

function applyFinalTradeRecommendation() {
  const identity=currentSignalReviewIdentity(), ready=signalIsReady();
  const review=latestAIReview?.signalIdentity===identity && latestAIReview.scope===(ready?'verified':'preview')?latestAIReview:null;
  const memory=latestMemoryReview?.signalIdentity===identity?latestMemoryReview.review:null;
  const aiState=latestAIState?.signalIdentity===identity?latestAIState.status:'idle';
  const issued=signalWasIssued();
  const engineProblem=['market_data_unavailable','confirmation_data_unavailable','not_enough_candles','stale_market_data','invalid_engine_configuration'].includes(serverEngineStatus?.state)?serverEngineStatus.state:null;
  const result=window.ArashGuidance.decision({
    dataExact:Boolean(marketDataExact && confirmationDataExact),signalReady:ready,
    signalIssued:issued,hasSignal:Boolean(signal),trackingStatus:issued?signalTracking?.status:null,
    trackingError:signalTracking?.last_error,
    side:signal?.side,reason:engineProblem || (signalSource==='native_chart'?'awaiting_server_confirmation':signal?.setup_reason || serverEngineStatus?.reason),timing:signal?currentEntryTimingStatus().state:'unavailable',
    history:serverEngineStatus?.confirmation_history,
    entryEvidence:signalSource==='server_preview'?signal?.entry_evidence:null,
    entryDiagnostics:signalSource==='server_preview'?signal?.entry_diagnostics:null,
    expired:Boolean(issued && signal?.expires_at && window.ArashGuidance.timestamp(signal.expires_at)<=Date.now()),
    contractConfirmed:Boolean(confirmContractSpecs?.checked),review:review?.decision,aiStatus:aiState,
    memoryReject:Number(memory?.related_count)>=5 && memory?.decision==='REJECT'
  },(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
  const put=(id,value)=>{const el=document.querySelector(id);if(el)el.textContent=value;};
  put('#tradeSide',issued?dataText(`طرح ثبت‌شده ${signal.side==='LONG'?'خرید':'فروش'} #${signal.id}`,`Recorded ${signal.side==='LONG'?'LONG':'SHORT'} plan #${signal.id}`):dataText('سناریوی تأییدنشده','Unconfirmed scenario'));put('#tradeHint',issued?dataText('این سطوح متعلق به همین طرح ثبت‌شده هستند؛ وضعیت ورود تازه را زیر چارت بخوانید.','These levels belong to this recorded plan. See the current entry status below the chart.'):dataText('این قیمت‌ها برای بررسی سناریو هستند؛ هنوز ورود تأیید نشده است.','These prices describe a scenario; entry is not confirmed.'));
  const current=window.ArashCurrentDecision.build({engine:serverEngineStatus,signal,signalSource,symbol:selectedChartSymbol(),timeframe:frame,
    issued,signalReady:ready,trackingStatus:signalTracking?.status,
    dataExact:marketDataExact,frameSeconds:intervalSeconds(),
    timing:signal?currentEntryTimingStatus().state:'unavailable',
    contractConfirmed:Boolean(confirmContractSpecs?.checked),
    reasonText:setupReasonFa(serverEngineStatus?.reason,serverEngineStatus?.confirmation_history),
    technicalReasonText:setupReasonFa(serverEngineStatus?.technical_reason,serverEngineStatus?.confirmation_history)
  },(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
  const trialStatus=serverEngineStatus?.entry_filter_trial?.applied===true
    ? dataText(' · آزمایش شرط ورود',' · Entry-filter trial') : '';
  put('#finalDecisionDirection',current.direction);put('#finalDecisionStatus',current.status+trialStatus);
  put('#currentForecast',current.forecast);put('#forecastHorizon',current.horizon);
  put('#forecastProbabilities',current.probabilities);put('#forecastMeaning',current.modelNote);
  put('#forecastAsOf',current.asOf);
  const trackingInProgress=issued&&['PENDING_ENTRY','OPEN','PARTIAL'].includes(signalTracking?.status);
  put('#finalDecisionHistory',trackingInProgress?'':window.ArashGuidance.issuedHistory(lastIssuedSignal,(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')));
  const historyNote=document.querySelector('#finalDecisionHistory');if(historyNote)historyNote.classList.toggle('hidden',!lastIssuedSignal||trackingInProgress);
  window.ArashWorkspace?.updateHint(serverEngineStatus);
  const box=document.querySelector('#finalDecisionBox');if(box)box.dataset.state=current.state;
  const title=document.querySelector('#tradeSide');if(title)title.className=result.state==='buy'?'green':result.state==='sell'?'red':'helpGold';
  const badge=document.querySelector('#signalBadge [data-metric="شرایط"] b');if(badge)badge.textContent=result.status;
  const entryLabel=document.querySelector('#planEntry')?.previousElementSibling;
  if(entryLabel)entryLabel.textContent=issued?dataText('قیمت ورود سیگنال','Signal entry'):dataText('ورود احتمالی سناریو','Provisional scenario entry');
  const stopLabel=document.querySelector('#planStop')?.previousElementSibling;
  if(stopLabel)stopLabel.textContent=issued?dataText('حد ضرر سیگنال','Signal stop'):dataText('حد ضرر احتمالی','Provisional stop');
  const context=window.ArashGuidance.lifecycle({signal,issued,tracking:signalTracking,engine:serverEngineStatus,
    dataExact:marketDataExact&&confirmationDataExact,frameSeconds:intervalSeconds()},(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
  for(const [id,key] of [['#signalLifecycleTitle','title'],['#signalLifecycleDetail','detail'],
      ['#signalLiveBias','liveTitle'],['#signalLiveDetail','liveDetail'],
      ['#signalEntryWindow','entry'],['#signalHoldingWindow','holding']])put(id,context[key]);
  updateConditionalSetupPanel();
  renderUnifiedSignalSummary(current);
  if(window.ArashSimpleChartOutlook){
    try{
      const language=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa';
      const view=window.ArashSimpleChartOutlook.build({engine:serverEngineStatus||{},candles:chartCandles,
        symbol:selectedChartSymbol(),timeframe:frame,seconds:intervalSeconds(),now:Date.now()/1000,
        market:marketDataStatus,current,exact:marketDataExact,mode:chartMode});
      window.ArashSimpleChartOutlook.render(view,{document,chart:chartMode==='site'&&!usingFallbackChart?nativeChart:null,
        lang:language,format:marketPrice,mode:chartMode,symbol:selectedChartSymbol(),timeframe:frame,seconds:intervalSeconds()});
    }catch(error){console.warn('Simple chart outlook unavailable',error);}
  }
  if(typeof renderExternalSelectionCard==='function')renderExternalSelectionCard();
  if(typeof renderModelReviewCard==='function')renderModelReviewCard();
}

function renderUnifiedSignalSummary(current) {
  const identity=currentSignalReviewIdentity(),lang=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language');
  const summary=window.ArashSignalSummary.describe({signal,issued:signalWasIssued(),
    symbol:selectedChartSymbol(),timeframe:frame,provider:marketDataStatus?.provider_key,source_id:marketDataStatus?.history_source_id,
    previousPlan:previousCompletedPlan,
    valid:Boolean(signal&&window.ArashRisk.validGeometry(signal)),tracking:signalTracking,
    connected:marketDataExact,engine:serverEngineStatus,current,frameSeconds:intervalSeconds(),
    timing:currentEntryTimingStatus(),newEntryAllowed:signalIsReady(),
    linesVisible:signalPlanVisible(),technicalReason:setupReasonFa(serverEngineStatus?.technical_reason,serverEngineStatus?.confirmation_history),
    externalOff:typeof freeOnlyMode!=='undefined'&&freeOnlyMode,
    review:latestAIReview?.signalIdentity===identity?latestAIReview:null,
    externalState:latestAIState?.signalIdentity===identity?latestAIState.status:'idle'},lang);
  const put=(id,text)=>{const node=document.querySelector(id);if(node&&node.textContent!==text)node.textContent=text;};
  if(typeof renderPriceForecastEvidence==='function')renderPriceForecastEvidence(serverEngineStatus?.price_forecast);
  if(window.ArashEvidenceLab)window.ArashEvidenceLab.refresh({symbol:selectedChartSymbol(),timeframe:String(frame),
    provider:serverEngineStatus?.provider_key,source_id:serverEngineStatus?.source_id});
  window.ArashPlatformLab?.refresh({symbol:selectedChartSymbol(),timeframe:String(frame),engine:serverEngineStatus});
  window.ArashOutcomeResearch?.render(serverEngineStatus,lang,current?.analysisFresh===true);
  const issued=signalWasIssued(),paper=Boolean(signal?.scenario_id);
  const hasCurrentPlan=(issued||paper)&&!summary.closed;
  put('#signalSummaryScope',paper&&hasCurrentPlan?dataText('وضعیت طرح ثبت‌شده و پیگیری اهداف','Recorded plan and target tracking'):dataText('جمع‌بندی وضعیت ورود','Entry status summary'));
  const freshTitle=summary.closed&&current.analysisFresh===true?dataText('فعلاً سیگنال تازه‌ای نیست','No new signal yet'):current.title;
  put('#finalDecisionTitle',hasCurrentPlan?summary.title:(freshTitle||dataText('ورود تأیید نشده','Entry unconfirmed')));
  put('#finalDecisionReason',hasCurrentPlan?summary.explanation:current.detail||'');
  put('#recordedPlanTitle',summary.title+' · '+summary.status);
  put('#recordedPlanExplanation',summary.explanation);
  put('#recordedScoreMeaning',signal?dataText(`Setup Score: ${signal.score} از ۱۰۰؛ امتیاز شرایط است، نه احتمال سود یا تأیید ورود.`,`Setup Score: ${signal.score}/100; a setup score, not win probability or entry approval.`):'');
  const details=document.querySelector('#recordedPlanDetails');
  if(details){
    const key=window.ArashCurrentDecision.planKey(signal,selectedChartSymbol(),frame,signalSource,marketDataStatus?.provider_key||'',serverEngineStatus?.source_id||'');
    details.hidden=!signal;
    if(details.dataset.planIdentity!==key){details.open=issued;details.dataset.planIdentity=key;}
    details.dataset.kind=issued?'issued':'paper';
  }
  const assessment=document.querySelector('#recordedEntryAssessment');
  if(assessment){
    assessment.hidden=!paper;
    const identity=details?.dataset.planIdentity||currentSignalReviewIdentity();
    if(assessment.dataset.planIdentity!==identity){assessment.open=false;assessment.dataset.planIdentity=identity;}
  }
  put('#recordedEntryAssessmentDetail',paper?summary.historicalAssessment?.detail||'':'');
  put('#signalIdentity',`${selectedChartSymbol()} · ${['D','1D'].includes(frame)?'1D':frame+'m'}`);
  const recordedPlan=summary.recordedPlan;
  document.querySelector('#signalPositionStatus')?.classList.toggle('hidden',(issued||paper)&&!recordedPlan);
  put('#signalPositionStatus',recordedPlan&&summary.closed?recordedPlan.reference+' · '+recordedPlan.status:
    issued||paper?summary.status:dataText('ورود تأیید نشده','Entry unconfirmed'));put('#signalIssuedAt',summary.issuedAt);
  put('#signalDeadline',summary.deadline);put('#signalOpenedAt',summary.entryAt);put('#signalClosedAt',summary.endAt);
  put('#signalEntryAvailability',summary.window);put('#signalNextAction',paper?`${summary.freshEntry.title}: ${summary.freshEntry.detail}`:issued?summary.action:current.title||'');
  const spacing=summary.spacing,spacingBox=document.querySelector('#signalSpacing');
  if(spacingBox)spacingBox.hidden=!spacing?.visible;
  put('#signalSpacingTitle',spacing?.originalTitle||'');put('#signalSpacingDetail',spacing?.originalDetail||'');
  put('#freshSpacingTitle',spacing?.freshTitle||'');put('#freshSpacingDetail',spacing?.freshDetail||'');
  if(summary.entryWindow){
    const entry=summary.entryWindow,banner=document.querySelector('#entryWindowBanner');
    if(banner){banner.dataset.state=entry.state;banner.hidden=!issued;banner.setAttribute?.('aria-hidden',String(!issued));}
    put('#entryWindowTitle',issued?entry.label:'');put('#entryWindowClock',issued?entry.clock:'');put('#entryWindowDetail',issued?entry.detail:'');
    put('#entryWindowDeadline',issued&&entry.deadline?dataText(`پایان اعتبار زمانی: ${summary.deadline} تهران`,`Time limit: ${summary.deadline} Tehran`):'');
  }
  put('#signalTrackingMeaning',summary.trackingNote);put('#signalTimeZone',summary.timeLabel);
  let guide=document.querySelector('#tradeExecutionGuide');
  if(!guide){guide=document.createElement('section');guide.id='tradeExecutionGuide';document.querySelector('#entryWindowBanner')?.after(guide);}
  guide.hidden=!recordedPlan;
  if(recordedPlan){
    const readOnly=recordedPlan.readOnly||(issued&&summary.phase!=='active'&&summary.entryWindow?.state!=='available');
    window.ArashTradeGuide?.render(guide,{signal,tracking:recordedPlan.showTracking?signalTracking:null,
      issued,recordedPlan:{...recordedPlan,readOnly},frameSeconds:intervalSeconds()},lang);
  }else guide.replaceChildren();
  if(typeof renderCapitalExitAmounts==='function')renderCapitalExitAmounts();
  const progress=summary.progress,progressBox=document.querySelector('#signalPlanProgress');
  if(progressBox)progressBox.hidden=!progress;
  for(const [id,key] of [['#signalOriginalEntry','originalEntry'],['#signalPaperFill','fill'],['#signalTargetProgress','targets'],['#signalPartialResult','partial'],['#signalHoldingProgress','holding'],['#signalCompletionReason','completion']])put(id,progress?.[key]||'');
  const previous=summary.previousPlan,previousBox=document.querySelector('#previousCompletedPlan');
  if(previousBox)previousBox.hidden=!previous;
  put('#previousCompletedTitle',previous?.title||'');put('#previousCompletedLevels',previous?.levels||'');put('#previousCompletedResult',previous?.result||'');
  const paperResult=document.querySelector('#paperTrackingResult');
  if(paperResult){
    paperResult.hidden=issued||!paper||(!previous&&!(recordedPlan&&summary.closed));
    put('#paperTrackingResult',recordedPlan&&summary.closed?`${recordedPlan.reference} · ${summary.progress?.completion||recordedPlan.status} ${summary.progress?.partial||''}`:
      previous?`${previous.reference} · ${previous.result}`:'');
  }
  put('#signalCheckedAt',dataText(`آخرین بررسی پیگیری: ${summary.checkedAt}`,`Tracking last checked: ${summary.checkedAt}`));
  put('#signalTechnicalExplanation',summary.technical);put('#signalModelExplanation',summary.model);
  put('#signalExternalExplanation',summary.external);
  put('#signalAnalysisTime',dataText(`زمان کندل تحلیل تازه: ${summary.analysisAt} تهران`,`Fresh analysis candle: ${summary.analysisAt} Tehran`));
  const card=document.querySelector('#finalDecisionBox');if(card){card.dataset.phase=summary.closed&&recordedPlan?'closed':issued?summary.phase:paper?'tracking':'scenario';card.dataset.stale=String(summary.stale);card.dataset.issued=String(issued);}
  const button=document.querySelector('#showSignalOnChart');if(button){
    const canLoadSource=(issued||paper)&&signalRecordMatchesContext(signal,selectedChartSymbol(),frame)
      && signal.data_provider&&signal.data_provider!==marketDataStatus?.provider_key;
    button.disabled=!signal||!window.ArashRisk.validGeometry(signal)||(!issued&&!signalPlanVisible()&&!canLoadSource)||(chartMode!=='tradingview'&&!chartCandles.length);
    button.dataset.fa='محل طرح روی چارت';
    button.dataset.en='Locate plan on chart';
    put('#showSignalOnChart',dataText(button.dataset.fa,button.dataset.en));
  }
  const conditionalLink = document.querySelector('#chartConditionalSetups');
  if (conditionalLink) conditionalLink.hidden = signalPlanVisible();
}

function renderReviewCards() {
  const identity=currentSignalReviewIdentity(),lang=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language');
  const put=(id,text)=>{const el=document.querySelector(id);if(el)el.textContent=text;};
  const memory=latestMemoryReview?.signalIdentity===identity?latestMemoryReview.review:null;
  const failedMemory=latestMemoryReview?.signalIdentity===identity && latestMemoryReview.error;
  const m=failedMemory?{state:'wait',title:dataText('دریافت سابقه شخصی انجام نشد','Personal history could not be loaded'),detail:dataText('ارتباط با سرور را بررسی کنید؛ نبود پاسخ به معنی رد معامله یا نبود سابقه نیست.','Check the server connection. A missing response does not reject a trade or mean there is no history.')} : window.ArashGuidance.memory(memory,lang);
  put('#aiDecision',m.title);put('#aiSummary',m.detail);
  put('#internalNextAction',dataText('برای اقدام بعدی، کادر جمع‌بندی موتور را بخوانید.','For the next step, read the engine decision summary.'));
  put('#aiReason',memory && Number(memory.related_count)>=5 ? dataText(memory.reason||m.detail,m.detail):m.detail);
  const memoryTitle=document.querySelector('#aiDecision');if(memoryTitle)memoryTitle.className=m.state==='stop'?'red':'';
  renderExternalSelectionCard();
}

function renderExternalSelectionCard() {
  const lang=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language');
  const view=window.ArashGuidance.externalSelection({engine:serverEngineStatus,
    enabled:centralAiEnabled,configured:centralAiConfigured,freeOnly:freeOnlyMode,
    symbol:selectedChartSymbol(),timeframe:frame},lang);
  const put=(selector,value)=>{const node=document.querySelector(selector);if(node)node.textContent=value;};
  const scopeFrame=String(frame).toUpperCase(),scopeLabel=scopeFrame.endsWith('D')?(scopeFrame==='D'?'1D':scopeFrame):scopeFrame+'m';
  const scope=dataText('تحلیل تازهٔ این بازار: ','Fresh analysis for this market: ')+selectedChartSymbol()+' · '+scopeLabel;
  put('#externalDecision',view.title);put('#externalSummary',view.detail);
  put('#externalReason',scope+' — '+view.detail);put('#externalNextAction',view.action);
  const title=document.querySelector('#externalDecision');if(title)title.className=view.state==='approved'?'green':['rejected','error','invalid'].includes(view.state)?'red':'';
  const card=document.querySelector('.secondaryReview');if(card){card.dataset.state=view.state;card.dataset.scope='fresh_market_analysis';}
  const next=document.querySelector('#externalNextAction');if(next)next.dataset.state=view.state;
}

function currentModelReviewContext() {
  if(!gonkaModelReviewAvailable && (!centralAiEnabled || !centralAiConfigured || freeOnlyMode))return null;
  if(typeof location!=='undefined' && !['/dashboard','/analysis','/'].includes(location.pathname))return null;
  const e=serverEngineStatus,bar=Number(e?.last_closed_time),digest=e?.input_digest;
  if(e?.exact!==true || !Number.isFinite(bar) || bar<=0 || typeof digest!=='string' || !digest)return null;
  const symbol=selectedChartSymbol(),timeframe=String(frame),language=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';
  if(e.candidate && (String(e.candidate.symbol||symbol).toUpperCase()!==String(symbol).toUpperCase() || String(e.candidate.timeframe||timeframe)!==timeframe))return null;
  return {symbol,timeframe,language,bar,digest,
    key:JSON.stringify([symbol,timeframe,language,bar,digest,e.configuration_id||'',centralAiProvider,centralAiModel,centralAiEnabled,gonkaModelReviewAvailable])};
}

function cancelModelReviewRequest(clearState=true) {
  if(modelReviewRetryTimer!==null)clearTimeout(modelReviewRetryTimer);
  modelReviewRetryTimer=null;modelReviewAbort?.abort();modelReviewAbort=null;
  if(clearState){modelReviewKey='';modelReviewAttempts=0;modelReviewState=null;}
}

function placeModelReviewPanel() {
  const panel=document.querySelector('#internalModelAiReview');if(!panel)return;
  if(location.pathname==='/analysis')document.querySelector('#analysisDetails')?.before(panel);
  else if(['/dashboard','/'].includes(location.pathname))document.querySelector('#finalDecisionBox')?.after(panel);
}

function renderModelReviewCard() {
  const panel=document.querySelector('#internalModelAiReview');if(!panel)return;
  panel.classList.toggle('hidden',!gonkaModelReviewAvailable && (Boolean(window.ArashIndependentAI)||serverEngineStatus?.agent_lab_enabled===true));
  const context=currentModelReviewContext(),active=context && modelReviewState?.key===context.key;
  let value=active?modelReviewState.value:{state:'waiting',reason:'analysis_required'};
  if(!gonkaModelReviewAvailable && !centralAiConfigured)value={state:'unconfigured'};
  else if(!gonkaModelReviewAvailable && (!centralAiEnabled || freeOnlyMode))value={state:'disabled'};
  else if(!context)value={state:'blocked',reason:serverEngineStatus?.exact===false?'untrusted_market_data':'analysis_required'};
  const view=window.ArashGuidance.modelReview(value,(globalThis.ArashStorage?.local || localStorage).getItem('arash-language'));
  const put=(selector,text)=>{const node=document.querySelector(selector);if(node)node.textContent=text;};
  put('#modelReviewTitle',dataText('نظر هوش مصنوعی درباره وضعیت فعلی','AI review of the current setup'));
  put('#modelReviewStatus',view.title);put('#modelReviewReason',view.detail);
  put('#modelReviewWarnings',view.warnings.join(' · '));put('#modelReviewMeaning',view.meaning);
  const selectedFrame=String(frame).toUpperCase(),label=selectedFrame.endsWith('D')?(selectedFrame==='D'?'1D':selectedFrame):selectedFrame+'m';
  let scope=selectedChartSymbol()+' · '+label;
  if(context){
    const when=new Date(context.bar*1000).toLocaleString((globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en-GB':'fa-IR',{timeZone:'Asia/Tehran',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
    scope+=' · '+dataText('آغاز کندل بسته‌شدهٔ بررسی‌شده: ','Reviewed closed candle opened: ')+when+dataText(' تهران',' Tehran');
  }
  if(active && value.state==='complete' && typeof value.model==='string')scope+=' · '+dataText('مدل بازبین: ','Reviewer model: ')+value.model.slice(0,120);
  put('#modelReviewScope',scope);panel.dataset.state=view.state;
}

function queueModelReview() {
  window.ArashIndependentAI?.update(selectedChartSymbol(),String(frame),serverEngineStatus);
  window.ArashAgents?.update(selectedChartSymbol(),String(frame),serverEngineStatus);
  if(!gonkaModelReviewAvailable && (window.ArashIndependentAI || serverEngineStatus?.agent_lab_enabled===true)){
    cancelModelReviewRequest();renderModelReviewCard();return;
  }
  const context=currentModelReviewContext();
  if(!context){cancelModelReviewRequest();renderModelReviewCard();return;}
  if(context.key===modelReviewKey)return;
  const corrected=modelReviewState?.context?.bar===context.bar && modelReviewState.context.digest!==context.digest;
  cancelModelReviewRequest(false);modelReviewKey=context.key;modelReviewAttempts=0;
  modelReviewState={key:context.key,context,value:{state:'pending',reason:corrected?'analysis_input_changed':''}};
  renderModelReviewCard();return requestModelReview(context);
}

async function requestModelReview(context) {
  if(currentModelReviewContext()?.key!==context.key || modelReviewKey!==context.key || modelReviewAbort)return;
  const generation=refreshGeneration,controller=new AbortController();modelReviewAbort=controller;modelReviewAttempts++;
  let timedOut=false;
  // Allow time for the verified snapshot and the bounded provider chain.
  const timeout=setTimeout(()=>{timedOut=true;controller.abort();},18000);
  try {
    const response=await fetch('/api/ai/model-review',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},signal:controller.signal,
      body:JSON.stringify({symbol:context.symbol,timeframe:context.timeframe,language:context.language})});
    const data=await response.json();
    if(generation!==refreshGeneration || currentModelReviewContext()?.key!==context.key || modelReviewAbort!==controller)return;
    const value=data?.model_review;
    if(!value && [400,401,403].includes(response.status)){
      const reason={400:'invalid_model_review_request',401:'model_review_auth_required',403:'model_review_forbidden'}[response.status];
      modelReviewState={key:context.key,context,value:{state:'error',reason}};renderModelReviewCard();return;
    }
    const states=['complete','pending','blocked','error','disabled','unconfigured','limit','busy','stale'];
    if(!value || !states.includes(value.state) || value.scope!=='internal_model_analysis' || value.entry_authority!==false)throw new Error('invalid_provider_response');
    if((value.symbol && String(value.symbol).toUpperCase()!==String(context.symbol).toUpperCase()) || (value.timeframe && String(value.timeframe)!==context.timeframe))throw new Error('invalid_provider_response');
    // A blocked/queued server snapshot can carry 0/empty evidence identities.
    // Those statuses have no opinion to attach; only concrete identities can disagree.
    const hasBar=Number(value.closed_candle_time)>0,hasDigest=typeof value.input_digest==='string' && value.input_digest.length>0;
    const mismatched=(hasBar && Number(value.closed_candle_time)!==context.bar) || (hasDigest && value.input_digest!==context.digest);
    if(mismatched){modelReviewState={key:context.key,context,value:{state:'stale',reason:'analysis_input_changed'}};renderModelReviewCard();return;}
    if(value.state==='complete' && (Number(value.closed_candle_time)!==context.bar || value.input_digest!==context.digest || !['APPROVE','REJECT','CAUTION'].includes(value.review?.decision) || typeof value.review?.reason!=='string' || !value.review.reason.trim()))throw new Error('invalid_provider_response');
    modelReviewState={key:context.key,context,value};renderModelReviewCard();
    const minuteLimit=value.state==='limit' && value.reason==='ai_user_minute';
    const retry=value.state==='pending' || value.state==='busy' || (value.state==='blocked' && value.reason==='analysis_required') || minuteLimit;
    const delays=[5000,10000,20000,30000,45000,60000];
    if(retry && modelReviewAttempts<=delays.length){
      const seconds=Number(value.retry_after_seconds),delay=minuteLimit?Math.min(60000,Math.max(1000,(Number.isFinite(seconds) && seconds>0?seconds:60)*1000)):delays[modelReviewAttempts-1];
      modelReviewRetryTimer=setTimeout(()=>{modelReviewRetryTimer=null;if(currentModelReviewContext()?.key===context.key)return requestModelReview(context);},delay);
    }
  } catch(error) {
    if(generation!==refreshGeneration || currentModelReviewContext()?.key!==context.key || modelReviewAbort!==controller || (controller.signal.aborted && !timedOut))return;
    modelReviewState={key:context.key,context,value:{state:'error',reason:error?.message==='invalid_provider_response'?'invalid_provider_response':'provider_connection_failed'}};
    renderModelReviewCard();
  } finally {
    clearTimeout(timeout);if(modelReviewAbort===controller)modelReviewAbort=null;
  }
}

function trackedTradeIsReady() {
  return Boolean(
    trackedTrade && Number(trackedTrade.id) > 0
    && String(trackedTrade.model_version || "").startsWith(SIGNAL_MODEL_PREFIX)
    && window.ArashRisk.validGeometry(trackedTrade)
  );
}

async function loadTrackedTrade() {
  try {
    const response = await fetch("/api/trades/open");
    const data = await response.json();
    trackedTrade = response.ok && data.trade ? data.trade : null;
  } catch (_) {
    trackedTrade = null;
  }
  updateOutcomeButtons();
}

function tradeOpenBlockerMessage() {
  if (trackedTradeIsReady()) return "یک معامله واقعی باز قبلاً ثبت شده است؛ ابتدا پس از بسته‌شدن آن، سود یا زیان خالص را ثبت کنید.";
  if (!signal || !window.ArashRisk.validGeometry(signal)) return "برای ثبت معامله، ابتدا باید یک وضعیت جهت‌دار با Entry، حد ضرر و هدف‌های مشخص روی صفحه وجود داشته باشد.";
  return "";
}

async function markCurrentTradeOpened() {
  const availability = document.querySelector("#outcomeAvailability");
  const blocker = tradeOpenBlockerMessage();
  if (blocker) {
    availability.textContent = blocker;
    availability.className = "outcomeAvailability warning";
    return;
  }
  markTradeOpened.disabled = true;
  try {
    const response = await fetch("/api/trades/open", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        signal_id: Number(signal.id) || 0, symbol: signal.symbol || selectedChartSymbol(),
        timeframe: signal.timeframe || frame, side: signal.side, entry: signal.entry,
        stop: signal.stop, tp1: signal.tp1, tp2: signal.tp2, tp3: signal.tp3,
        score: Number(signal.score) || 0, regime: signal.regime || ""
      })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const messages = {
        open_trade_exists: "یک معامله بازشده دیگر هنوز تعیین تکلیف نشده است؛ ابتدا نتیجه همان معامله را ثبت کنید.",
        trade_already_recorded: "این سیگنال قبلاً ثبت یا تعیین تکلیف شده است.",
        manual_trade_details_missing: "جزئیات جهت، Entry، حد ضرر یا هدف‌ها کامل نیست و ثبت معامله ممکن نیست."
      };
      availability.textContent = messages[data.error] || "ثبت معامله بازشده انجام نشد.";
      availability.className = "outcomeAvailability warning";
      return;
    }
    await loadTrackedTrade();
  } catch (_) {
    availability.textContent = "ثبت معامله بازشده انجام نشد؛ ارتباط با سرور را بررسی کنید.";
    availability.className = "outcomeAvailability warning";
  } finally {
    updateOutcomeButtons();
  }
}

function outcomeRecordIsReady() {
  const actualPnl = Number(realizedPnl?.value);
  return Boolean(
    trackedTradeIsReady()
    && Number.isFinite(actualPnl) && Math.abs(actualPnl) > 0
  );
}

function updateOutcomeButtons() {
  const trustedSignal = signalIsReady();
  const recordableSetup = Boolean(signal && window.ArashRisk.validGeometry(signal));
  const currentSignalId = trackedTradeIsReady() ? Number(trackedTrade.id) || 0 : 0;
  if (currentSignalId !== outcomeSignalId) {
    realizedPnl.value = "";
    outcomeSignalId = currentSignalId;
  }
  const timing = trustedSignal ? currentEntryTimingStatus() : { state: "unavailable" };
  const canMark = recordableSetup && !trackedTradeIsReady() && !savingOutcome;
  // Keep this button clickable so an unmet requirement produces a clear
  // explanation instead of a silent disabled control.
  markTradeOpened.disabled = savingOutcome;
  markTradeOpened.classList.toggle("notReady", !canMark);
  markTradeOpened.title = canMark
    ? "فقط زمانی بزنید که همین معامله را واقعاً در کارگزار باز کرده‌اید."
    : tradeOpenBlockerMessage();
  const baseEnabled = outcomeRecordIsReady() && !savingOutcome;
  const actualPnl = Number(realizedPnl?.value);
  const availability = document.querySelector("#outcomeAvailability");
  realizedPnl.disabled = !trackedTradeIsReady() || savingOutcome;
  if (availability) {
    if (trackedTradeIsReady()) {
      const side = trackedTrade.side === "LONG" ? "خرید" : "فروش";
      availability.textContent = `معامله ${side} ${trackedTrade.symbol} در بازه ${trackedTrade.timeframe} ثبت شده است. پس از بسته‌شدن کامل در کارگزار، مبلغ خالص نهایی را وارد کنید؛ منقضی‌شدن سیگنال این ثبت را حذف نمی‌کند.`;
      availability.className = "outcomeAvailability ready";
    } else if (!signal) {
      availability.textContent = "هنوز وضعیت قابل ثبت وجود ندارد؛ این قسمت فعلاً غیرفعال است.";
      availability.className = "outcomeAvailability waiting";
    } else if (!recordableSetup) {
      availability.textContent = "برای ثبت، جهت معامله و قیمت‌های Entry، حد ضرر و هدف‌ها باید روی صفحه موجود باشند.";
      availability.className = "outcomeAvailability waiting";
    } else {
      availability.textContent = trustedSignal
        ? "اگر این معامله را واقعاً باز کرده‌اید، ثبتش کنید؛ نظر موتور مانع ثبت واقعیت شما نمی‌شود."
        : "این وضعیت تأیید موتور نیست؛ بااین‌حال اگر واقعاً معامله را باز کرده‌اید، برای ثبت نتیجه دکمه را بزنید.";
      availability.className = "outcomeAvailability ready";
    }
  }
  const title = baseEnabled
    ? "مبلغ واردشده را در حافظه شخصی ثبت می‌کند."
    : "ابتدا سیگنال معتبر، تأیید مشخصات و مبلغ خالص نهایی لازم است.";
  const winButton = document.querySelector("#recordWin");
  const lossButton = document.querySelector("#recordLoss");
  winButton.disabled = !(baseEnabled && actualPnl > 0);
  lossButton.disabled = !(baseEnabled && actualPnl < 0);
  winButton.title = actualPnl < 0 ? "برای مبلغ منفی، نتیجه ضرر را ثبت کنید." : title;
  lossButton.title = actualPnl > 0 ? "برای مبلغ مثبت، نتیجه موفق را ثبت کنید." : title;
}

async function requestInternalReview() {
  if(!signal)return;
  const identity=currentSignalReviewIdentity();
  try {
    const response=await fetch('/api/internal/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({signal})});
    const data=await response.json();
    if(!window.ArashGuidance.currentReply(identity,currentSignalReviewIdentity()))return;
    if(!response.ok)throw new Error('memory_unavailable');
    latestMemoryReview={signalIdentity:identity,review:data.review};
  } catch(_) {
    if(!window.ArashGuidance.currentReply(identity,currentSignalReviewIdentity()))return;
    latestMemoryReview={signalIdentity:identity,error:true};
  }
  renderReviewCards();applyFinalTradeRecommendation();
}

async function requestAIReview() {
  // ready25: the server owns paid entry selection; no duplicate browser review.
  return;
  if (freeOnlyMode) { renderReviewCards(); return; }
  const usesCentralKey=centralAiEnabled,provider=usesCentralKey?centralAiProvider:aiProvider.value;
  const apiKey=usesCentralKey?'':externalApiKey.value.trim();
  const verified=signalIsReady();
  if(!signal||(!verified&&!signalIsPreviewReady())||!marketDataExact||!confirmationDataExact||provider==='none'||(!usesCentralKey&&!apiKey)){renderReviewCards();return;}
  const model=usesCentralKey?centralAiModel:externalModel.value.trim();
  const scope=verified?'verified':'preview',identity=currentSignalReviewIdentity();
  const key=[provider,model,scope,identity].join('|');
  if(key===lastAIReviewKey && Date.now()-lastAIReviewAttemptAt<60000)return;
  lastAIReviewKey=key;lastAIReviewAttemptAt=Date.now();
  latestAIState={signalIdentity:identity,status:'pending'};
  latestAIReview=null;renderReviewCards();applyFinalTradeRecommendation();
  try {
    const response=await fetch('/api/ai/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({signal,provider,api_key:apiKey,model,base_url:usesCentralKey?'':externalBaseUrl.value.trim(),review_scope:scope,signal_source:signalSource,language:(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa'})});
    const data=await response.json();
    if(!window.ArashGuidance.currentReply(identity,currentSignalReviewIdentity()))return;
    if(!response.ok)throw new Error(data.error||'ai_error');
    latestAIReview={...data.review,scope:data.review_scope,signalIdentity:identity};
    latestAIState={signalIdentity:identity,status:'complete'};
  }catch(error){
    if(!window.ArashGuidance.currentReply(identity,currentSignalReviewIdentity()))return;
    latestAIReview=null;latestAIState={signalIdentity:identity,status:'error',error:error.message};
  }
  renderReviewCards();applyFinalTradeRecommendation();
}

async function saveOutcome(outcome) {
  if (!outcomeRecordIsReady() || savingOutcome) {
    document.querySelector("#aiReason").textContent = "نتیجه ثبت نشد؛ ابتدا باید معامله واقعی را هنگام ورود با دکمه مخصوص علامت بزنید و سپس مبلغ خالص را وارد کنید.";
    updateOutcomeButtons();
    return;
  }
  const actualPnl = Number(realizedPnl.value);
  if ((outcome === "WIN" && actualPnl <= 0) || (outcome === "LOSS" && actualPnl >= 0)) {
    document.querySelector("#aiReason").textContent = outcome === "WIN"
      ? "برای ثبت نتیجه موفق، مبلغ واقعی باید مثبت باشد."
      : "برای ثبت ضرر، مبلغ واقعی باید منفی باشد.";
    return;
  }
  savingOutcome = true;
  updateOutcomeButtons();
  const note = outcome === "LOSS" ? "این ترکیب برای جلوگیری از تکرار در حافظه ثبت شد." : "نتیجه موفق ثبت شد.";
  try {
    const response = await fetch("/api/outcomes", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ signal: trackedTrade, outcome, note, realized_pnl: actualPnl })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      document.querySelector("#aiReason").textContent = data.error === "already_recorded"
        ? "برای این سیگنال قبلاً نتیجه ثبت شده است؛ ثبت نتیجه دوم مجاز نیست."
        : data.error === "trade_not_marked_open"
          ? "نتیجه ثبت نشد؛ این معامله به‌عنوان معامله بازشده علامت نخورده است."
          : "نتیجه ثبت نشد؛ اطلاعات معامله یا مبلغ واقعی کامل و معتبر نیست.";
      return;
    }
    document.querySelector("#aiReason").textContent = outcome === "LOSS"
      ? "اشتباه ثبت شد؛ در بازبینی‌های بعدی این نماد، تایم‌فریم و جهت با حساسیت بیشتری بررسی می‌شود."
      : "نتیجه موفق در حافظه ثبت شد.";
    const memorySummary = document.querySelector("#aiSummary");
    if (memorySummary) memorySummary.textContent = outcome === "LOSS"
      ? "زیان واقعی ثبت شد و حافظه شخصی در بررسی‌های بعدی آن را در نظر می‌گیرد."
      : "سود واقعی ثبت شد و به سابقه شخصی شما اضافه گردید.";
    realizedPnl.value = "";
    trackedTrade = null;
    outcomeSignalId = 0;
    lastAIReviewKey = "";
    renderReviewCards();
  requestInternalReview();
    loadHistoryReport();
  } catch (_) {
    document.querySelector("#aiReason").textContent = "نتیجه ثبت نشد؛ ارتباط با سرور برقرار نیست. پس از بررسی اتصال دوباره تلاش کنید.";
  } finally {
    savingOutcome = false;
    updateOutcomeButtons();
  }
}


async function persistExecutionSnapshot(result, specification) {
  if (!signalIsReady() || !confirmContractSpecs.checked || !result?.tradable || !Number(signal?.id)) return;
  const payload = {
    signal_id: Number(signal.id), contract_confirmed: true,
    account: Number(capital.value), margin_percent: Number(risk.value),
    max_loss_percent: Number(maxLossPercent.value), leverage: Number(contractLeverage.value),
    contract_size: Number(specification.contractSize), min_lot: Number(specification.minLot),
    lot_step: Number(specification.step), max_lot: Number(specification.maxLot),
    spread: Number(specSpread.value), slippage: Number(specSlippage.value),
    commission_per_lot: Number(specCommission.value), commission_percent: Number(specCommissionPercent.value),
    quote_rate: Number(window.ArashRisk.quoteToUsdRate(selectedChartSymbol(), Number(signal.entry), Number(specQuoteRate.value))),
    lots: Number(result.lots), quantity: Number(result.quantity),
    exposure_usd: Number(result.exposureUsd), margin_used: Number(result.marginUsed),
    total_cost: Number(result.totalCost), stop_loss: Number(result.stopLoss),
    target1_profit: Number(result.targetProfits[0]), target2_profit: Number(result.targetProfits[1]),
    target3_profit: Number(result.targetProfits[2]), broker_profile: brokerProfile?.value || "",
    broker_account: brokerAccount?.value || ""
  };
  const snapshotKey = `${payload.signal_id}|${JSON.stringify(payload)}`;
  if (snapshotKey === lastExecutionSnapshotKey) return;
  try {
    const response = await fetch("/api/signals/execution-snapshot", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
    });
    if (response.ok) lastExecutionSnapshotKey = snapshotKey;
  } catch (_) { /* automatic tracking remains available without a personal cost snapshot */ }
}


function renderCapitalExitAmounts() {
  if(!window.ArashExitAmounts)return;
  const guide=document.querySelector('#tradeExecutionGuide');
  const fallback=document.querySelector('#profitNotice');
  if(!guide&&!fallback)return;
  let host=document.querySelector('#capitalExitGuide');
  if(!host){host=document.createElement('section');host.id='capitalExitGuide';}
  if(guide){if(host.parentNode!==guide)guide.append(host);}
  else if(!host.parentNode)fallback.after(host);
  const symbol=selectedChartSymbol();
  const boundSymbol=String(signal?.source_symbol||signal?.symbol||'').trim().toUpperCase();
  const sameMarket=signal&&boundSymbol===symbol.toUpperCase()&&
    String(signal.timeframe||'').toUpperCase()===String(frame).toUpperCase();
  const costsDeclared=confirmContractSpecs.checked&&[specSpread,specSlippage,specCommission,specCommissionPercent].every(
    field=>field.value.trim()!==''&&Number.isFinite(Number(field.value))&&Number(field.value)>=0);
  const terminal=['STOPPED','TARGET_COMPLETE','TIME_EXIT','EXPIRED','INVALIDATED'].includes(signalTracking?.status);
  window.ArashExitAmounts.render(host,{
    signal:sameMarket&&signal.data_exact!==false?signal:null,symbol,
    sizing:{account:Number(capital.value),marginPercent:Number(risk.value),maxLossPercent:Number(maxLossPercent.value),
      leverage:Number(contractLeverage.value),specification:{
        contractSize:Number(specContractSize.value),minLot:Number(specMinLot.value),
        step:Number(specLotStep.value),maxLot:Number(specMaxLot.value),unit:currentContractSpecification().unit},manualLots,
      spread:Number(specSpread.value),slippagePerSide:Number(specSlippage.value),
      commissionPerLot:Number(specCommission.value),commissionPercent:Number(specCommissionPercent.value),
      quoteToUsdRate:Number(specQuoteRate.value)},
    contractConfirmed:confirmContractSpecs.checked,costsDeclared,
    contextState:terminal?'ended':signalIsReady()?'active':'unapproved'
  },(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa');
}

function calculate() {
  lastCalculation = { ready: false, stopLoss: 0, tp1: 0, tp2: 0, tp3: 0 };
  updateOutcomeButtons();
  const account = Math.max(Number(capital.value) || 0, 0);
  const specification = currentContractSpecification();
  const result = signal ? window.ArashRisk.calculatePosition({
    signal, symbol: selectedChartSymbol(), account,
    marginPercent: Number(risk.value), maxLossPercent: Number(maxLossPercent.value),
    leverage: Number(contractLeverage.value), specification, manualLots,
    spread: Number(specSpread.value), slippagePerSide: Number(specSlippage.value),
    commissionPerLot: Number(specCommission.value), commissionPercent: Number(specCommissionPercent.value),
    quoteToUsdRate: Number(specQuoteRate.value),
    targetWeights: [0.40, 0.35, 0.25]
  }) : null;
  renderCapitalExitAmounts();
  document.querySelector("#pCapital").textContent = money(account);
  document.querySelector("#pRiskLabel").textContent = "Margin مجاز";
  document.querySelector("#pRisk").textContent = money(result?.allocatedCash || account * Math.min(Math.max(Number(risk.value) || 0, 0), 100) / 100);
  document.querySelector("#pContract").textContent = `${specification.contractSize.toLocaleString("en-US")} ${specification.unit}`;
  const previewReady = signalIsPreviewReady();
  if (!signal || (!signalIsReady() && (!previewReady || signal.data_exact !== true))) {
    ["#pLots", "#pExposure", "#pQty", "#pStopLoss", "#p1", "#p2", "#p3"].forEach((selector) => document.querySelector(selector).textContent = "—");
    document.querySelector("#profitNotice").textContent = signal?.data_exact === false
      ? `${directDataProblemText()} برای جلوگیری از محاسبه گمراه‌کننده، حجم و سود احتمالی نمایش داده نمی‌شود.`
      : signal
        ? signalWasIssued() ? dataText('این سیگنال برای ورود جدید فعال نیست؛ جزئیات و نتیجه قبلی را در سابقه ببینید.','This signal is not active for a new entry; see history for its details and outcome.') : dataText('برنامه ورود قابل محاسبه آماده نیست؛ دلیل را در جمع‌بندی وضعیت ورود بخوانید.','An entry plan is not ready for sizing; read the entry status summary for the reason.')
      : "تا آماده‌شدن کامل سیگنال، سود و زیان احتمالی نمایش داده نمی‌شود.";
    updateOutcomeButtons();
    return;
  }
  if (!result?.ok) {
    ["#pLots", "#pExposure", "#pQty", "#pStopLoss", "#p1", "#p2", "#p3"].forEach((selector) => document.querySelector(selector).textContent = "—");
    document.querySelector("#profitNotice").textContent = result?.error === "quote_conversion_required"
      ? "نرخ تبدیل ارز مظنه به دلار مشخص نیست؛ نرخ معتبر را در مشخصات قرارداد وارد کنید."
      : "هندسه سیگنال یا مشخصات قرارداد معتبر نیست؛ ورود، حد ضرر، هدف‌ها و اندازه قرارداد را بررسی کنید.";
    return;
  }
  document.querySelector("#pLots").textContent = result.tradable ? `${result.lots.toFixed(result.decimals)} لات` : "کمتر از حداقل";
  document.querySelector("#pExposure").textContent = result.tradable ? money(result.exposureUsd) : "—";
  document.querySelector("#pQty").textContent = result.tradable ? `${result.quantity.toFixed(Math.min(4, result.decimals + 2))} ${specification.unit}` : "—";
  if (!result.tradable) {
    ["#pStopLoss", "#p1", "#p2", "#p3"].forEach((selector) => document.querySelector(selector).textContent = "—");
    document.querySelector("#profitNotice").textContent =
      `با سقف زیان ${money(result.lossBudget)}، حجم امن از حداقل ${specification.minLot.toFixed(result.decimals)} لات کمتر است. حداقل حجم به حدود ${money(result.minimumLotMargin)} Margin نیاز دارد و با هزینه‌ها حدود ${money(result.minimumLotLoss)} زیان می‌دهد؛ این معامله برای تنظیمات فعلی مناسب نیست.`;
    updateOutcomeButtons();
    return;
  }
  lastCalculation.stopLoss = result.stopLoss;
  document.querySelector("#pStopLoss").textContent = `-${money(result.stopLoss)}`;
  result.targetProfits.forEach((profit, index) => {
    lastCalculation[`tp${index + 1}`] = profit;
    const returnPercent = account > 0 ? profit / account * 100 : 0;
    document.querySelector(`#p${index + 1}`).textContent = `${profit >= 0 ? "+" : ""}${money(profit)} · ${returnPercent.toFixed(1)}٪`;
  });
  lastCalculation.ready = signalIsReady() && confirmContractSpecs.checked;
  if (lastCalculation.ready) persistExecutionSnapshot(result, specification);
  const manualNotice = result.manualWasCapped
    ? "حجم دستی برای رعایت سقف زیان یا Margin کاهش یافت. "
    : manualLots > 0 ? "حجم دستی از هر دو سقف زیان و Margin عبور نکرد. " : "حجم خودکار از کوچک‌ترین سقف زیان و Margin انتخاب شد. ";
  const confirmationNotice = confirmContractSpecs.checked
    ? "مشخصات قرارداد توسط کاربر تأیید شده است. "
    : "مشخصات قرارداد هنوز با کارگزار تأیید نشده و این فقط برآورد آزمایشی است. ";
  document.querySelector("#profitNotice").textContent =
    `${previewReady ? "این برآورد برای سناریوی تأییدنشده است؛ شرایط ورود هنوز کامل نشده. " : ""}${confirmationNotice}${manualNotice}حجم نهایی ${result.lots.toFixed(result.decimals)} لات، Margin حدود ${money(result.marginUsed)}، هزینهٔ برآوردی رفت‌وبرگشت ${money(result.totalCost)} و زیان حد ضرر ${money(result.stopLoss)}، معادل ${result.riskPercentOfAccount.toFixed(1)}٪ کل سرمایه است. سود هدف‌ها تجمعی و بر پایه خروج ۴۰، ۳۵ و ۲۵ درصدی است. مسئولیت تمام سود یا زیان بر عهده خود کاربر است.`;
  updateOutcomeButtons();
}

function resetAnalysisEvidence() {
  window.ArashIndependentAI?.invalidate();
  window.ArashAgents?.invalidate();
  renderTradeOutcomeEvidence(null);
  renderPriceForecastEvidence(null);
}

async function refresh() {
  refreshGeneration += 1;
  marketDecisionBoard?.refresh();
  const generation=refreshGeneration;
  const chartContext=`${selectedChartSymbol()}|${frame}`;
  if(chartContext!==chartPlanViewContext){
    chartPlanViewContext=chartContext;
    const planView=document.querySelector('#chartPlanView');
    if(planView)planView.value='auto';
  }
  resetAnalysisEvidence();
  stopChartDisplay();
  signalAbortController=new AbortController();
  if(chartMode==='site')displayAbortController=new AbortController();
  analysisLatestPrice=NaN;analysisLatestCandleTime=0;
  if (priceSocket) priceSocket.close();priceSocket=null;priceSocketKey="";
  lastTickAt=0;lastTickTime=0;lastHistoryBarTime=0;lastMarketDataAt=0;
  chartHistory?.destroy();chartHistory=null;
  chartCandles=[];liveAnalysisCandles=[];marketDataExact=false;marketDataStatus={};marketDataProvider='';
  updatePriceLadder(false);
  chartNavigation?.destroy();chartNavigation=null;
  if (chartResizeObserver) chartResizeObserver.disconnect();
  if (nativeChart) nativeChart.remove();
  nativeChart=null;candleSeries=null;levelSeriesRefs=[];entryMarkerSeries=null;usingFallbackChart=false;
  signal = null;signalTracking=null;signalSource='';serverEngineStatus=null;lastIssuedSignal=null;previousCompletedPlan=null;confirmationDataExact=false;
  machineLearningState=null;renderMachineLearning();
  renderSignal();updateEnhancedStatus();
  let candles=[];
  try { candles=await renderChart(); }
  catch (_) {
    if(generation!==refreshGeneration)return;
    const host=document.querySelector('#tvChart');host.replaceChildren();
    const warning=document.createElement('p');warning.className='chartLoading chartError';
    warning.textContent=dataText('بارگذاری چارت کامل نشد. «تلاش دوباره» را بزنید؛ اگر تکرار شد، وضعیت منابع داده را بررسی کنید.','Chart loading failed. Select Retry; if it repeats, check Data sources.');
    const retry=document.createElement('button');retry.type='button';retry.textContent=dataText('تلاش دوباره','Retry');retry.onclick=()=>refresh();host.append(warning,retry);
  }
  if(generation!==refreshGeneration)return;
  setLiveStatus(Boolean(candles.length));
  startLiveRefresh();
  if (chartMode==='tradingview') await refreshHostedAnalysis();
  else await refreshSiteAnalysis(generation, true);
}
document.querySelector('#chartDisplayMode')?.addEventListener('change',event=>changeChartMode(event.target.value));
document.querySelector('#reloadHostedChart')?.addEventListener('click',()=>refresh());
market.addEventListener("change", () => { applyDefaultContractSpecification(true); applySelectedBrokerProfile({ persist: false }); syncDashboardUrlContext(); persistPersonalSettings(); refresh(); });
source.addEventListener("change", () => { sourceManual=true; applyDefaultContractSpecification(true); applySelectedBrokerProfile({ persist: false }); syncDashboardUrlContext(); persistPersonalSettings(); refresh(); });
document.querySelector("#applySymbol").addEventListener("click", () => {
  const value = custom.value.trim().toUpperCase();
  if (!value) return;
  let option = [...market.options].find((item) => item.value === value);
  if (!option) { option = new Option(value, value); market.add(option); }
  market.value = value;
  applyDefaultContractSpecification(true);
  applySelectedBrokerProfile({ persist: false });
  syncDashboardUrlContext();
  persistPersonalSettings();
  refresh();
});
document.querySelectorAll("[data-frame]").forEach((button) => button.addEventListener("click", () => {
  selectDashboardTimeframe(button.dataset.frame);
}));
capital.addEventListener("input", () => { calculate(); persistPersonalSettings(); });
risk.addEventListener("input", () => { calculate(); persistPersonalSettings(); });
maxLossPercent.addEventListener("input", () => { calculate(); persistPersonalSettings(); });
contractLeverage.addEventListener("change", () => { calculate(); persistPersonalSettings(); });
brokerProfile.addEventListener("change", () => {
  if (window.ArashBrokerPicker?.isReady?.() === false) return;
  populateBrokerAccounts();
  applySelectedBrokerProfile();
});
brokerAccount.addEventListener("change", () => {
  if (window.ArashBrokerPicker?.isReady?.() === false) return;
  applySelectedBrokerProfile();
});
brokerApplyButton.addEventListener("click", () => applySelectedBrokerProfile());
[specContractSize, specMinLot, specLotStep, specMaxLot, specSpread, specSlippage, specCommission, specCommissionPercent, specQuoteRate]
  .forEach((field) => field.addEventListener("input", () => {
    contractSpecsCustomized = true;
    confirmContractSpecs.checked = false;
    refreshBrokerProfileStatus();
    calculate();
    persistPersonalSettings();
  }));
confirmContractSpecs.addEventListener("change", () => {
  const required = [specContractSize, specMinLot, specLotStep, specMaxLot, specSpread, specSlippage, specCommission, specCommissionPercent];
  if (confirmContractSpecs.checked && required.some((field) => field.value.trim() === "" || !Number.isFinite(Number(field.value)))) {
    confirmContractSpecs.checked = false;
    brokerProfileStatus.textContent = "تأیید انجام نشد؛ اندازه قرارداد، محدودیت حجم، Spread، Slippage و هر دو نوع کمیسیون را کامل کنید.";
    brokerProfileStatus.className = "brokerProfileStatus warning";
  }
  calculate();
  persistPersonalSettings();
});
realizedPnl.addEventListener("input", updateOutcomeButtons);
function updateAiProviderFields() {
  const enabled = aiProvider.value !== "none";
  document.querySelector("#aiProviderSettings")?.classList.toggle("hidden", !enabled);
  document.querySelector("#externalBaseUrlLabel")?.classList.toggle("hidden", aiProvider.value !== "custom");
  const defaults = { deepseek: "deepseek-chat", openai: "gpt-4o-mini", openrouter: "openrouter/free" };
  if (enabled && !externalModel.value.trim()) externalModel.value = defaults[aiProvider.value] || "";
}

aiProvider.addEventListener("change", () => {
  externalModel.value = "";
  updateAiProviderFields();
  persistPersonalSettings();
  lastAIReviewKey = "";
  latestAIReview = null;
  applyFinalTradeRecommendation();
  if (aiProvider.value === "none") {
    document.querySelector("#externalDecision").textContent = "بازبینی دوم غیرفعال است";
    document.querySelector("#externalReason").textContent = "مدل داخلی از کندل‌های بسته‌شده تحلیل می‌سازد؛ وضعیت اعتبار آن در جمع‌بندی نمایش داده می‌شود.";
  }
});
document.querySelector("#applyAiProvider")?.addEventListener("click", () => {
  if (!externalApiKey.value.trim()) {
    document.querySelector("#externalDecision").textContent = "کلید سرویس را وارد کنید";
    return;
  }
  (globalThis.ArashStorage?.session || sessionStorage).setItem(`arash-ai-key-${currentUsername}`, externalApiKey.value.trim());
  persistPersonalSettings();
  lastAIReviewKey = "";
  latestAIReview = null;
  applyFinalTradeRecommendation();
  requestAIReview();
});
document.querySelector("#recordWin").addEventListener("click", () => saveOutcome("WIN"));
document.querySelector("#recordLoss").addEventListener("click", () => saveOutcome("LOSS"));
markTradeOpened.addEventListener("click", markCurrentTradeOpened);

const helpDialog = document.querySelector("#helpDialog");
const closeHelp = () => helpDialog.close();
document.querySelector("#helpButton").addEventListener("click", () => {location.href=window.ArashWorkspace?.link('/guide')||'/guide';});
document.querySelector("#closeHelp").addEventListener("click", closeHelp);
document.querySelector("#understoodHelp").addEventListener("click", closeHelp);
helpDialog.addEventListener("click", (event) => {
  if (event.target === helpDialog) closeHelp();
});

document.querySelector("#passwordForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#passwordMessage");
  const response = await fetch("/api/account/password", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(Object.fromEntries(new FormData(form)))
  });
  const data = await response.json();
  if (response.ok) {
    form.reset();
    message.className = "green";
    message.textContent = "رمز عبور با موفقیت تغییر کرد. نشست‌های دیگر این حساب بسته شدند.";
  } else {
    message.className = "red";
    message.textContent = data.error === "current_password_incorrect"
      ? "رمز فعلی صحیح نیست."
      : data.error === "password_too_short" ? "رمز جدید باید حداقل هشت نویسه باشد." : "تغییر رمز انجام نشد.";
  }
});

document.querySelector("#newUserForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#userMessage");
  const payload = Object.fromEntries(new FormData(form));
  const response = await fetch("/api/admin/users", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  });
  if (response.ok) {
    form.reset();
    [...form.querySelectorAll("input")].forEach((input) => input.value = "");
    message.textContent = "حساب کاربر با موفقیت ساخته شد و فرم خالی شد.";
    form.querySelector("input").focus();
  } else {
    const data = await response.json();
    message.textContent = data.error === "username_exists" ? "این نام کاربری قبلاً استفاده شده است." : "نام کاربری یا رمز عبور کوتاه است.";
  }
});

document.querySelector("#centralAiForm")?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#centralAiMessage");
  const formData = new FormData(form);
  const apiKey = formData.get("api_key")?.toString().trim() || "";
  const provider = formData.get("provider")?.toString() || "deepseek";
  const model = formData.get("model")?.toString().trim() || "";
  const baseUrl = formData.get("base_url")?.toString().trim() || "";
  const response = await fetch("/api/admin/deepseek-key", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, api_key: apiKey, model, base_url: baseUrl })
  });
  const data = await response.json();
  if (response.ok) {
    centralAiEnabled = data.config?.enabled===true;
    centralAiConfigured = data.config?.configured!==false;
    freeOnlyMode = data.config?.free_only===true;
    centralAiProvider = provider;
    centralAiModel = data.config?.model || model;
    form.reset();
    message.className = "green";
    message.textContent = "تنظیمات مرکزی در سرور ذخیره شد؛ دریافت پاسخ AI هنوز تأیید نشده است.";
    document.querySelector("#centralAiStatus").textContent = centralAiEnabled ? "بازبین نهایی ورود فعال است؛ پس از تأیید شروط فنی، مدل داخلی و خبرها بررسی انجام می‌شود." : "تنظیمات بازبین ذخیره شده، اما بازبین نهایی ورود خاموش است.";
    document.querySelector("#centralAiStatus").className = centralAiEnabled ? "green" : "muted";
    lastAIReviewKey = "";
    latestAIReview = null;
    applyFinalTradeRecommendation();
    queueModelReview();
    if (signal) requestAIReview();
  } else {
    message.className = "red";
    message.textContent = data.error === "invalid_api_key" ? "ساختار کلید واردشده معتبر نیست." : "ذخیرهٔ کلید انجام نشد.";
  }
});

function maybeNotifySignal() {
  if (!signal || !signalIsReady()) return;
  const key = `${signal.id || 0}|${signal.symbol}|${signal.timeframe}|${signal.side}|${signal.anchored_at || signal.signal_time || 0}`;
  if (key === lastNotifiedSignalKey) return;
  lastNotifiedSignalKey = key;
  fetch("/api/notifications/signal", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ signal }) }).catch(() => {});
  if ((globalThis.ArashStorage?.local || localStorage).getItem(`arash-notify-${currentUsername}`) !== "on") return;
  const side = signal.side === "LONG" ? "خرید" : "فروش";
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification(`سیگنال جدید ${side}`, { body: `${signal.symbol} · قدرت شرایط ${signal.score} از ۱۰۰ · ورود ${marketPrice(signal.entry)}` });
  }
  playAlertTone(740);
}

function loadHistoryReport() {
  // Reports have their own authenticated page; chart polling does not reload them.
}

function installEnhancedUi() {
  const contractNotice = document.querySelector(".contractAudit > .muted");
  if (contractNotice) {
    contractNotice.textContent = "با انتخاب کارگزار، نوع حساب و نماد، همه مقادیر پایه خودکار پر می‌شوند. اختلاف قیمت، Slippage، کارمزد درصدی صرافی و محدودیت‌های شناور را پیش از معامله با پنل همان حساب تطبیق دهید.";
  }
  const outcomeHelp = [...document.querySelectorAll("#helpDialog section")]
    .find((section) => section.querySelector("h3")?.textContent.includes("موتور یادگیری و ثبت نتیجه"));
  if (outcomeHelp?.querySelector("p")) {
    outcomeHelp.querySelector("p").textContent = "پس از بسته‌شدن کامل معامله، مبلغ واقعی درج‌شده در کارگزار را وارد کنید. فقط نتیجه‌های کامل همان کاربر وارد حافظه و نرخ موفقیت می‌شوند؛ برآورد سایت جای نتیجه واقعی کارگزار را نمی‌گیرد.";
  }
  const css = document.createElement("link");
  css.rel = "stylesheet"; css.href = "/static/enhancements.css?v=34b3c759c4f02a67"; document.head.append(css);
  const hero = document.querySelector(".hero");
  const modeBar = document.createElement("section");
  modeBar.className = "modeBar panel";
  modeBar.innerHTML = '<div><button id="simpleMode" class="active" type="button">نمای ساده</button><button id="proMode" type="button">نمای حرفه‌ای</button></div><div class="enhancedActions"><button id="notificationButton" type="button">فعال‌کردن اعلان و صدا</button><a href="/admin" id="adminLink" class="hidden">تنظیمات مدیر</a></div>';
  hero.after(modeBar);
  const recommendationsLink=document.createElement('a');
  recommendationsLink.href='/recommendations';recommendationsLink.className='recommendationsNav';
  recommendationsLink.dataset.fa='پیشنهاد معامله';recommendationsLink.dataset.en='Trade ideas';
  recommendationsLink.textContent=dataText('پیشنهاد معامله','Trade ideas');
  recommendationsLink.addEventListener('click',()=>{recommendationsLink.href='/recommendations?'+new URLSearchParams({timeframe:frame});});
  modeBar.querySelector('.enhancedActions')?.prepend(recommendationsLink);
  if (currentUserRole === "admin") document.querySelector("#adminLink").classList.remove("hidden");
  const setMode = (mode) => {
    document.body.classList.toggle("simpleMode", mode === "simple");
    document.querySelector("#simpleMode").classList.toggle("active", mode === "simple");
    document.querySelector("#proMode").classList.toggle("active", mode === "pro");
    (globalThis.ArashStorage?.local || localStorage).setItem(`arash-view-${currentUsername}`, mode);
  };
  const changeMode = (mode) => {
    setMode(mode);
    fetch('/api/account/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({preferences:{view:mode}})}).catch(()=>{});
  };
  document.querySelector("#simpleMode").onclick = () => changeMode("simple");
  document.querySelector("#proMode").onclick = () => changeMode("pro");
  setMode((globalThis.ArashStorage?.local || localStorage).getItem(`arash-view-${currentUsername}`) || "simple");
  document.querySelector("#notificationButton").onclick = async () => {
    if (!("Notification" in window)) return;
    const permission = await Notification.requestPermission();
    (globalThis.ArashStorage?.local || localStorage).setItem(`arash-notify-${currentUsername}`, permission === "granted" ? "on" : "off");
    document.querySelector("#notificationButton").textContent = permission === "granted" ? "اعلان و صدا فعال است" : "اعلان اجازه داده نشد";
  };

  candleCountdownTimer = setInterval(updateCandleCountdown, 1000); updateCandleCountdown();

  const tradePlan = document.querySelector("#tradePlan");
  const tradeInstructionLabel = tradePlan?.querySelector(".tradeInstruction > span");
  if (tradeInstructionLabel) tradeInstructionLabel.textContent = "جزئیات برنامه معامله";
  const outcomeConnectionNote = document.querySelector(".outcomeTradingviewNote");
  if (outcomeConnectionNote) outcomeConnectionNote.textContent = "انقضای سیگنال، معامله علامت‌خورده را پاک نمی‌کند. موتور مستقل سرور بدون تریدینگ‌ویو کار می‌کند و نتیجه حساب کارگزار همچنان باید دستی ثبت شود.";
  const finalDecisionStyle = document.createElement("style");
  finalDecisionStyle.textContent = `
    .finalDecisionBox{position:relative;display:grid;grid-template-columns:minmax(0,1fr) minmax(260px,.34fr);gap:22px;align-items:center;margin:16px 0;padding:22px 24px;overflow:hidden;border:1px solid var(--line);border-inline-start-width:5px;transition:border-color .2s,background .2s}
    .finalDecisionBox .kicker{display:block;margin-bottom:8px}.finalDecisionBox h2{margin:0 0 9px;font-size:clamp(20px,2.2vw,32px);line-height:1.5}.finalDecisionBox p{margin:0;color:var(--muted);font-size:13px;line-height:2}
    .finalDecisionMeta{display:grid;grid-template-columns:1fr 1fr;gap:10px}.finalDecisionMeta>div{display:grid;gap:7px;min-height:76px;padding:13px;border:1px solid var(--line);border-radius:12px;background:#080e17}.finalDecisionMeta span{color:var(--muted);font-size:11px}.finalDecisionMeta b{font-size:15px}
    .finalDecisionBox[data-state="buy"]{border-inline-start-color:var(--green);background:linear-gradient(270deg,rgba(24,211,160,.09),rgba(10,17,27,.98) 34%)}.finalDecisionBox[data-state="buy"] h2,.finalDecisionBox[data-state="buy"] #finalDecisionStatus{color:var(--green)}
    .finalDecisionBox[data-state="sell"],.finalDecisionBox[data-state="wait"]{border-inline-start-color:var(--red);background:linear-gradient(270deg,rgba(255,82,101,.09),rgba(10,17,27,.98) 34%)}.finalDecisionBox[data-state="sell"] h2,.finalDecisionBox[data-state="sell"] #finalDecisionStatus,.finalDecisionBox[data-state="wait"] h2,.finalDecisionBox[data-state="wait"] #finalDecisionStatus{color:var(--red)}
    .finalDecisionBox[data-state="review"]{border-inline-start-color:var(--gold);background:linear-gradient(270deg,rgba(242,169,59,.1),rgba(10,17,27,.98) 34%)}.finalDecisionBox[data-state="review"] h2,.finalDecisionBox[data-state="review"] #finalDecisionStatus{color:var(--gold)}
    .finalDecisionBox #finalDecisionHistory{margin-top:12px;border-top:1px solid var(--line);padding-top:12px;font-size:12px}.finalDecisionBox[data-state="closed"]{border-inline-start-color:#7faacd}
    .finalDecisionBox[data-state="waiting"]{border-inline-start-color:#506078}
    .conditionalSetupPanel{margin:0 0 16px;padding:20px 22px;border:1px solid #71561f;border-inline-start:5px solid var(--gold);background:linear-gradient(270deg,rgba(242,169,59,.09),rgba(10,17,27,.98) 34%)}.conditionalSetupPanel[data-state="blocked"]{border-inline-start-color:var(--red);background:linear-gradient(270deg,rgba(255,82,101,.08),rgba(10,17,27,.98) 34%)}
    .conditionalSetupHead{display:flex;align-items:flex-start;justify-content:space-between;gap:18px}.conditionalSetupHead h2{margin:5px 0 8px;font-size:clamp(18px,2vw,27px)}.conditionalSetupHead p{margin:0;color:var(--muted);line-height:1.9}.conditionalSetupStatus{min-width:210px;padding:12px 14px;border:1px solid #71561f;border-radius:11px;color:var(--gold);background:#171309;text-align:center;font-weight:800}.conditionalSetupPanel[data-state="blocked"] .conditionalSetupStatus{border-color:#75313a;color:var(--red);background:#211015}
    .conditionalSetupGrid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:9px;margin-top:16px}.conditionalSetupGrid>div{display:grid;gap:7px;padding:12px;border:1px solid var(--line);border-radius:10px;background:#080e17}.conditionalSetupGrid span{font-size:10px;color:var(--muted)}.conditionalSetupGrid b{font-size:13px;overflow-wrap:anywhere}
    .conditionalWarnings{margin:16px 0 12px;padding:14px 30px 14px 14px;border-radius:11px;background:#080e17;color:#c8d1df;line-height:2}.conditionalWarnings li::marker{color:var(--gold)}.conditionalCheck{display:flex;align-items:flex-start;gap:9px;color:#f1d79a;font-size:12px}.conditionalCheck input{margin-top:5px}.conditionalAcknowledgeNote{margin:7px 28px 0;color:var(--muted);font-size:11px}
    @media(max-width:760px){.finalDecisionBox{grid-template-columns:1fr;padding:17px}.finalDecisionMeta{grid-template-columns:1fr 1fr}}
    @media(max-width:900px){.conditionalSetupHead{display:grid}.conditionalSetupStatus{min-width:0}.conditionalSetupGrid{grid-template-columns:repeat(2,minmax(0,1fr))}.conditionalSetupGrid>div:last-child{grid-column:1/-1}}
  `;
  document.head.append(finalDecisionStyle);
  const finalDecisionBox = document.createElement("section");
  finalDecisionBox.id = "finalDecisionBox";
  finalDecisionBox.className = "finalDecisionBox panel";
  finalDecisionBox.dataset.state = "waiting";
  finalDecisionBox.setAttribute("aria-live", "polite");
  finalDecisionBox.innerHTML = '<div><span class="kicker" data-fa="جمع‌بندی وضعیت ورود" data-en="Entry status summary">جمع‌بندی وضعیت ورود</span><h2 id="finalDecisionTitle">در انتظار وضعیت جدید بازار</h2><p id="finalDecisionReason">در حال دریافت وضعیت موتور…</p><p id="finalDecisionHistory" class="hidden"></p></div><div class="finalDecisionMeta"><div><span data-fa="جهت بررسی‌شده" data-en="Direction under review">جهت بررسی‌شده</span><b id="finalDecisionDirection">—</b></div><div><span data-fa="وضعیت ورود جدید" data-en="New entry status">وضعیت ورود جدید</span><b id="finalDecisionStatus">در انتظار</b></div></div>';
  tradePlan.before(finalDecisionBox);
  const conditionalSetupPanel = document.createElement("section");
  conditionalSetupPanel.id = "conditionalSetupPanel";
  conditionalSetupPanel.className = "conditionalSetupPanel panel hidden";
  conditionalSetupPanel.dataset.state = "caution";
  conditionalSetupPanel.setAttribute("aria-live", "polite");
  conditionalSetupPanel.innerHTML = '<div class="conditionalSetupHead"><div><span class="kicker" data-fa="سناریوی در حال بررسی؛ سطح‌ها احتمالی‌اند" data-en="Scenario under review; provisional levels">سناریوی در حال بررسی؛ سطح‌ها احتمالی‌اند</span><h2 id="conditionalSetupTitle">پیش‌نمایش جهت‌دار</h2><p id="conditionalSetupSummary">دلیل تکمیل‌نشدن تأیید ورود در این قسمت نمایش داده می‌شود.</p></div><b id="conditionalSetupStatus" class="conditionalSetupStatus">بررسی شخصی الزامی</b></div><div class="conditionalSetupGrid"><div><span>جهت اولیه</span><b id="conditionalDirection">—</b></div><div><span>قدرت شرایط</span><b id="conditionalScore">—</b></div><div><span data-fa="ورود احتمالی" data-en="Provisional entry">ورود احتمالی</span><b id="conditionalEntry">—</b></div><div><span>حد ضرر</span><b id="conditionalStop">—</b></div><div><span>هدف‌های یک تا سه</span><b id="conditionalTargets">—</b></div></div><ul id="conditionalWarnings" class="conditionalWarnings"></ul><label class="conditionalCheck"><input id="conditionalAcknowledge" type="checkbox"> نمودار، روند بزرگ‌تر، قیمت فعلی، هزینه معامله، خبرهای مهم، حجم و حد ضرر را شخصاً بررسی کرده‌ام و مسئولیت تصمیم خود را می‌پذیرم.</label><p id="conditionalAcknowledgeNote" class="conditionalAcknowledgeNote">مسئولیت تصمیم ورود و تمام سود یا زیان بر عهده خود کاربر است.</p>';
  finalDecisionBox.after(conditionalSetupPanel);
  document.querySelector("#conditionalAcknowledge").addEventListener("change", updateConditionalSetupPanel);
  applyFinalTradeRecommendation();
  const liveStatus = document.createElement("div");
  liveStatus.id = "tradeLiveStatus"; liveStatus.className = "tradeLiveStatus waiting"; liveStatus.textContent = "در انتظار سیگنال";
  const late = document.createElement("div");
  late.id = "lateEntryWarning"; late.className = "lateEntryWarning hidden";
  tradePlan.prepend(liveStatus, late);

  const calculator = document.createElement("section");
  calculator.className = "calculatorPanel panel advancedOnly";
  calculator.innerHTML = '<div><span class="kicker">ماشین‌حساب پیش از ورود</span><h2>آزمایش حجم معامله</h2><p class="muted">صفر یعنی محاسبه خودکار؛ با تغییر حجم، سود و زیان همان لحظه محاسبه می‌شود.</p></div><label>حجم دلخواه به لات<input id="manualLots" type="number" min="0" step="0.001" value="0"></label><button id="resetLots" type="button">بازگشت به حجم خودکار</button>';
  document.querySelector("#profits").before(calculator);
  document.querySelector("#manualLots").oninput = (event) => { manualLots = Math.max(0, Number(event.target.value) || 0); calculate(); };
  document.querySelector("#resetLots").onclick = () => { manualLots = 0; document.querySelector("#manualLots").value = 0; calculate(); };

  const reportsLink=document.createElement('a');
  reportsLink.href='/reports';reportsLink.dataset.fa='معاملات و گزارش‌ها';reportsLink.dataset.en='Trades & reports';
  reportsLink.textContent=dataText(reportsLink.dataset.fa,reportsLink.dataset.en);
  reportsLink.addEventListener('click',()=>{reportsLink.href='/reports?'+new URLSearchParams({symbol:selectedChartSymbol(),timeframe:frame});});
  modeBar.querySelector('.enhancedActions')?.prepend(reportsLink);
  const researchLink=document.createElement('a');researchLink.href='/model-research';researchLink.dataset.fa='پژوهش مدل معامله';researchLink.dataset.en='Trade model research';researchLink.textContent=dataText(researchLink.dataset.fa,researchLink.dataset.en);
  researchLink.addEventListener('click',()=>{researchLink.href='/model-research?'+new URLSearchParams({symbol:selectedChartSymbol(),timeframe:frame});});modeBar.querySelector('.enhancedActions')?.append(researchLink);
  const marketLink=document.createElement('a');marketLink.href='/intelligence';marketLink.dataset.fa='پایش بازار';marketLink.dataset.en='Market scan';marketLink.textContent=dataText(marketLink.dataset.fa,marketLink.dataset.en);modeBar.querySelector('.enhancedActions')?.prepend(marketLink);

  document.querySelector("#adminPanel")?.classList.add("dashboardAdminLegacy");
  renderHelpGuide();
  updateEnhancedStatus();
}

function renderHelpGuide() {
  const host=document.querySelector('.helpContent');if(!host)return;
  const sections=[
    ['هر کار در کدام صفحه است؟','Where to perform each task',
     'از منوی «بخش‌های سایت» بالای صفحه استفاده کنید: چارت و وضعیت ورود؛ تحلیل موتور و AI؛ محاسبهٔ حجم و ریسک؛ ثبت معامله و نتیجهٔ من؛ سابقهٔ سیگنال‌ها؛ سابقهٔ حساب من؛ Backtest؛ پیشنهاد میم‌کوین‌ها و تنظیمات حساب. هر بخش نشانی جدا دارد و دکمهٔ بازگشت مرورگر کار می‌کند. نماد و بازهٔ انتخابی در رفتن به صفحهٔ بعد همراه شما می‌ماند.',
     'Use Site sections at the top: chart and entry status; engine and AI analysis; position size and risk; log my trade and result; signal history; my account history; backtests; meme coin ideas; account settings. Each section has its own address and browser Back works. Your selected market and timeframe travel with you.'],
    ['مهلت ورود تمام شد یعنی چه؟','What does an expired entry window mean?',
     'شمارندهٔ زیر چارت فقط برای سیگنال تأییدشده است. مهلت، زودترِ انقضای ثبت‌شده یا پایان دو کندل از زمان صدور است. با پایان آن پیام «مهلت ورود تمام شد» نمایش داده می‌شود؛ این به معنی بسته‌شدن معاملهٔ قبلی نیست. اگر قیمت زودتر از محدودهٔ مجاز دور شود، همان موقع پیام دیرشدن ورود می‌آید. باقی‌بودن زمان به‌تنهایی تأیید ورود نیست.',
     'The timer is only for a confirmed signal. The limit is the earlier of its saved expiry and two bars after issuance. Expiry shows Entry window expired; it does not close an existing trade. If price moves beyond the allowed entry range first, the app shows that entry is late. Time remaining alone is not entry approval.'],
    ['چرا طرح تأییدنشده است؟','Why is a plan unconfirmed?',
     'برچسب P# یعنی شروط ورود هنگام ثبت کامل نبوده و سایت نتیجهٔ فرضی آن را برای ارزیابی پیگیری می‌کند. این نام دربارهٔ اعتبار ورود است، نه ساختگی‌بودن قیمت. کیفیت و منبع قیمت کنار چارت مشخص است. سیگنال تأییدشده با شمارهٔ # جدا نمایش داده می‌شود. پیگیری خودکار هر دو نوع در سایت شبیه‌سازی است؛ سفارش واقعی برای کارگزار ارسال نمی‌شود.',
     'P# means entry conditions were incomplete when the plan was recorded, so the app tracks a simulated outcome for evaluation. It describes entry approval, not whether the prices are fabricated. Price source and quality are shown beside the chart. Confirmed signals have their own # ID. Automatic tracking of either type is simulated and sends no broker orders.'],
    ['خواندن نتیجهٔ اصلی','Reading the main result',
     'کارت زیر چارت سه چیز را مشخص می‌کند: پیش‌بینی مدل برای پایان چند کندل آینده، وضعیت ورود تازه و دلیل انتظار. ورود تازه تنها با تأیید مدل داخلی معتبر و موتور فنی ممکن است. پایین‌رفتن یک کندل به‌تنهایی پیش‌بینی چند کندل آینده را رد یا تأیید نمی‌کند. برآوردهای مدل احتمال برد معامله نیستند. اطلاعات کم یا آزمون ناموفق به معنی نبود پیش‌بینی قابل اتکا است.',
     'The card below the chart shows the forecast horizon, new-entry status and the reason to wait. A new entry requires a validated internal model and the technical engine to agree. One downward candle alone cannot confirm or refute a multi-bar forecast. Model estimates are not trade win probabilities. Missing data or failed validation means no reliable forecast is available.'],
    ['خطوط چارت و سابقه','Chart lines and history',
     'به‌طور پیش‌فرض فقط طرح فعال یا در حال پیگیری روی چارت است. برای دیدن آخرین طرح پایان‌یافته، از منوی خطوط گزینه «طرح ثبت‌شده؛ حتی اگر پایان‌یافته» را انتخاب کنید. با تغییر نماد یا تایم‌فریم، چارت به حالت طرح فعال برمی‌گردد. نمایش سابقه به معنی سیگنال تازه نیست. سایت سفارش واقعی نمی‌فرستد.',
     'By default, the chart shows only an active or tracked plan. To view the latest ended plan, select “Recorded plan, including ended plans” from Levels. Changing symbol or timeframe returns the chart to active-plan mode. Historical display is not a new signal. This site sends no real orders.'],
    ['شروع و منبع قیمت','Getting started and price source',
     'نماد و بازه زمانی را انتخاب کنید. نام منبع واقعی و سن آخرین قیمت کنار نمودار دیده می‌شود. هنگام خرابی یک مسیر، منابع مستقیم دیگر امتحان می‌شوند. برای طلا و فارکس، مدیر باید منبع مجاز Twelve Data یا OANDA Live را تنظیم کند. قیمت سایت را با قیمت حساب کارگزار خود تطبیق دهید.',
     'Select a symbol and timeframe. The actual source and quote age appear beside the chart. Other direct sources are tried when one fails. For gold and forex the admin must configure an entitled Twelve Data or OANDA Live source. Compare site prices with your broker account.'],
    ['زمان بازار و بسته‌شدن کندل','Market time and candle close',
     'قیمت کندل در حال تشکیل به‌روزرسانی می‌شود، ولی تصمیم موتور از کندل بسته‌شده است. دریافت ثانیه‌ای به شبکه و منبع بستگی دارد. سشن زمان فعالیت یک مرکز مالی است؛ پایان آن لزوماً پایان بازار نیست. ساعت طلا، CFD و تعطیلات را با کارگزار تطبیق دهید.',
     'The forming candle updates as prices arrive, while engine decisions use closed bars. Second-by-second delivery depends on the network and source. A session is one financial center’s operating period; its close does not necessarily close the market. Check broker hours for gold, CFDs and holidays.'],
    ['نتیجه موتور و قدم بعدی','Engine result and next step',
     'کادر جمع‌بندی درباره ورود جدید است؛ نتیجه معامله قبلی در سابقه می‌ماند. آخرین سیگنال تأییدشده با شماره و زمان جدا نمایش داده می‌شود. سطح‌های سناریوی در حال بررسی ممکن است به هدف برسند، ولی این به معنی عبور از شروط ورود در آن لحظه نیست. داده نامعتبر یعنی اتصال نیازمند بررسی است. ستاپ در حال تکمیل یعنی شرط ورود هنوز کامل نیست؛ امتیاز ۵۵ فقط می‌تواند ثبت آزمایشی را فعال کند. سیگنال موتور: خرید یا فروش یعنی شرایط فنی با سیاست مدل انتخابی گذرانده شده؛ Entry، حد ضرر، هدف‌ها و حجم را با حساب خود کنترل کنید. رد خرید به معنی تأیید فروش نیست.',
     'The summary concerns a new entry; past trade outcomes remain in history. The last confirmed signal has its own ID and time. A developing scenario may reach its target without having passed the entry conditions at that time. Invalid data means connectivity needs attention. A developing setup has incomplete entry conditions; a score of 55 may only enable paper tracking. An engine Long or Short signal has passed technical checks under the selected ML policy. Check entry, stop, targets and size against your account. Rejecting a long is not approval for a short.'],
    ['نقش مدل، AI و حافظه','The model, AI and memory',
     'مدل داخلی از کندل‌ها آموزش می‌بیند. در نسخهٔ فعلی، ورود تازه به تأیید مدل معتبر و هم‌جهت نیاز دارد. AI بیرونی فقط بازبین است و قیمت‌ها یا جهت را عوض نمی‌کند. Model Confidence Win Rate نیست. حافظه شخصی با کمتر از پنج نتیجه مشابه خنثی است؛ حافظه تطبیقی آزمایشی حداقل نمونه جداگانه دارد که پیش‌فرض آن ۳۰ است.',
     'The internal model learns from candles. In this version, a new entry requires a validated, aligned model. External AI only reviews and does not change prices or direction. Model confidence is not a win rate. Personal memory is neutral below five related outcomes; adaptive paper memory uses a separate minimum, 30 by default.'],
    ['حجم، هزینه و ثبت معامله','Size, costs and trade logging',
     'سرمایه، حداکثر زیان، اندازه قرارداد، کارمزد، Spread و Leverage را با حساب کارگزار تطبیق دهید. دکمه «این معامله را باز کردم» اقدام انجام‌شده شما را ثبت می‌کند و به موافقت AI وابسته نیست؛ جزئیات معتبر و نبود ثبت تکراری لازم است. سود یا زیان واقعی پس از خروج در سابقه شخصی ثبت می‌شود. ثبت خودکار سیگنال و ستاپ، معامله آزمایشی است؛ این سایت سفارش واقعی ارسال نمی‌کند.',
     'Match capital, maximum loss, contract size, fees, spread and leverage to your broker account. “I opened this trade” records an action already taken and does not require AI agreement; valid details and duplicate checks still apply. Record actual net profit or loss after exit. Automatic setup and signal tracking is paper trading; the site sends no real orders.'],
    ['Backtest و کمبود کندل','Backtests and insufficient history',
     'تعداد انتخابی، کندل‌های آزمون است؛ برای ML تعداد ۷۰۰ کندل آماده‌سازی جدا گرفته می‌شود. منابع محدود ممکن است تاریخچه کوتاه بدهند؛ تعداد واقعی و قدم بعدی در پیام مشخص است. کمبود تنوع داده با کمبود تعداد متفاوت است. هزینه‌ها را به bps وارد کنید؛ ۱۰ bps برابر ۰٫۱٪ است. صفر برای سقف روزانه یعنی بدون سقف روزانه. گزارش، تعداد رد توسط مدل و دلایل نبود معامله را نشان می‌دهد. AI بیرونی در گذشته بازسازی نمی‌شود.',
     'The selected count is evaluation bars; ML adds 700 warmup bars. Limited sources may return shorter history; the message gives actual counts and the next step. Missing class diversity differs from too few samples. Enter costs in bps: 10 bps = 0.1%. A daily limit of zero removes that cap. Reports explain ML rejections and missing trades. External AI opinions are not replayed.'],
    ['آزمون اتصال و آمادگی','Connection tests and readiness',
     'بخش «وضعیت فنی و شواهد عملکرد» فقط در پنل مدیر قرار دارد؛ کاربران وضعیت ورود و دلیل آماده‌نبودن آن را در جمع‌بندی می‌بینند. مدیر از دکمه آزمون پاسخ AI در تنظیمات استفاده می‌کند؛ درخواست کوچک دارای مصرف اعتبار API است. موفقیت اتصال یا Backtest، سوددهی آینده را اثبات نمی‌کند. قبل از اتکا با پول واقعی، هزینه‌ها، Drawdown و نتایج آزمایشی در چند دوره بازار را بررسی کنید. تنظیمات حساب و تغییر رمز از بالای صفحه در دسترس‌اند.',
     'The technical status and performance evidence panel is available only in admin settings; users see entry status and the outstanding condition in their summary. The admin can run the AI response test in settings; its small request uses API credit. Working connections or a successful backtest do not establish future profitability. Review costs, drawdown and paper results across market periods before relying on the tool with real funds. Account settings and password changes are available at the top.']
  ];
  host.replaceChildren(...sections.map(([fa,en,bodyFa,bodyEn],i)=>{
    const section=document.createElement('section');if(en==='Market time and candle close')section.id='marketClockHelpSection';
    const h=document.createElement('h3'),p=document.createElement('p');
    h.textContent=dataText(fa,en);p.textContent=dataText(bodyFa,bodyEn);section.append(h,p);return section;
  }));
}

function prepareCentralAiForm() {
  const form = document.querySelector("#centralAiForm");
  if (!form) return;
  form.previousElementSibling.querySelector("h2").textContent = "ارائه‌دهنده مرکزی";
  form.previousElementSibling.querySelector("p").textContent = "مدیر سرویس را انتخاب می‌کند؛ کلید فقط روی سرور ذخیره می‌شود و کاربران آن را نمی‌بینند.";
  form.replaceChildren();
  const provider = document.createElement("select");
  provider.name = "provider";
  provider.id = "centralProvider";
  [["deepseek", "دیپ‌سیک"], ["openai", "اوپن‌ای‌آی"], ["openrouter", "اوپن‌روتر"], ["custom", "سرویس سازگار دلخواه"]]
    .forEach(([value, label]) => provider.add(new Option(label, value)));
  const key = Object.assign(document.createElement("input"), { name: "api_key", type: "password", required: true, placeholder: "کلید مرکزی", autocomplete: "new-password" });
  const model = Object.assign(document.createElement("input"), { name: "model", placeholder: "نام مدل" });
  model.dir = "ltr";
  const baseUrl = Object.assign(document.createElement("input"), { name: "base_url", type: "url", placeholder: "https://example.com/v1" });
  baseUrl.dir = "ltr";
  baseUrl.className = "hidden";
  const button = Object.assign(document.createElement("button"), { type: "submit", textContent: "ذخیره و فعال‌سازی" });
  button.className = "primary";
  const defaults = { deepseek: "deepseek-chat", openai: "gpt-4o-mini", openrouter: "openrouter/free", custom: "" };
  const sync = () => { model.value = defaults[provider.value]; baseUrl.classList.toggle("hidden", provider.value !== "custom"); };
  provider.addEventListener("change", sync);
  form.append(provider, key, model, baseUrl, button);
  sync();
}

function setActiveTimeframe(value) {
  const selected = String(value || "");
  if (!window.ArashTimeframes?.signal_timeframes?.includes(selected)) return false;
  frame = selected;
  document.querySelectorAll("[data-frame]").forEach((item) => {
    const active = item.dataset.frame === frame;
    item.classList.toggle("active", active);
    item.setAttribute("aria-pressed", String(active));
  });
  return true;
}

function syncDashboardUrlContext() {
  const symbol = selectedChartSymbol();
  if (!/^[A-Z0-9._-]+:[A-Z0-9._-]+$/.test(symbol)) return false;
  const url = new URL(window.location.href);
  url.searchParams.set("market", symbol);
  url.searchParams.set("symbol", symbol);
  url.searchParams.set("timeframe", frame);
  window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  return true;
}

function selectDashboardTimeframe(value) {
  if (!setActiveTimeframe(value)) return false;
  syncDashboardUrlContext();
  persistPersonalSettings();
  refresh();
  return true;
}
function prepareChartPlanView() {
  const view=document.querySelector('#chartPlanView');
  if(!view)return;
  view.addEventListener('change',()=>{
    drawSignalLevels();
    if(chartMode!=='site'||!liveRefreshTimer)return;
    pendingMarketResume=refreshGeneration;
    flushMarketResume(refreshGeneration);
  });
  view.setAttribute('aria-label',dataText('نمایش خطوط طرح روی چارت','Show plan lines on chart'));
  const label=view.closest('label')?.querySelector('span');
  if(label){label.dataset.fa='نمایش خطوط';label.dataset.en='Plan lines';label.textContent=dataText(label.dataset.fa,label.dataset.en);}
  const active=view.querySelector('option[value="auto"]');
  if(active){
    active.dataset.fa='طرح جاری (فعال یا در حال پیگیری)';
    active.dataset.en='Current plan (active or tracked)';
    active.textContent=dataText(active.dataset.fa,active.dataset.en);
  }
  if(!view.querySelector('option[value="recorded"]')){
    const archived=document.createElement('option');
    archived.value='recorded';
    archived.dataset.fa='آخرین طرح ثبت‌شده؛ حتی پایان‌یافته';
    archived.dataset.en='Latest recorded plan, including ended';
    archived.textContent=dataText(archived.dataset.fa,archived.dataset.en);
    const hidden=view.querySelector('option[value="hidden"]');
    view.insertBefore(archived,hidden||null);
  }
  if(!view.querySelector('option[value="preview"]')){
    const preview=document.createElement('option');
    preview.value='preview';
    preview.dataset.fa='پیش‌نمایش فنی';
    preview.dataset.en='Technical preview';
    preview.textContent=dataText(preview.dataset.fa,preview.dataset.en);
    view.insertBefore(preview,view.querySelector('option[value="hidden"]')||null);
  }
  const hide=view.querySelector('option[value="hidden"]');
  if(hide){hide.dataset.fa='فقط کندل‌ها؛ بدون خطوط طرح';hide.dataset.en='Candles only; hide plan lines';hide.textContent=dataText(hide.dataset.fa,hide.dataset.en);}
  const locate=document.querySelector('#showSignalOnChart');
  if(locate){locate.dataset.fa='رفتن به محل ورود';locate.dataset.en='Go to entry point';locate.textContent=dataText(locate.dataset.fa,locate.dataset.en);}
}
function positionMarketScheduleAndTimeframes() {
  const chart=document.querySelector('#marketChart');
  const timeframe=document.querySelector('.timeframeAnalysis');
  const schedule=document.querySelector('#marketClockBar');
  if(!chart||!timeframe)return;
  if(location.pathname==='/dashboard'){
    chart.querySelector('.chartHistory')?.after(timeframe);
    if(schedule){
      chart.before(schedule.closest('details.marketClockDetails')||schedule);
      schedule.classList.add('marketScheduleAboveTimeframes');
    }
  }
  const picker=timeframe.querySelector('.timeframePicker');
  if(picker&&!picker.querySelector('.timeframeTitle')){
    const title=document.createElement('span');
    title.className='timeframeTitle kicker';
    title.dataset.fa='تایم‌فریم تحلیل';title.dataset.en='Analysis timeframe';
    title.textContent=dataText(title.dataset.fa,title.dataset.en);
    picker.prepend(title);
  }
}
function applyRecommendationLink() {
  const params=new URLSearchParams(location.search);
  const selected=String(params.get('market')||'').toUpperCase(),timeframe=String(params.get('timeframe')||'');
  if(!/^(AUTO|BINANCE|BYBIT|OKX|KUCOIN|KRAKEN|COINBASE|OANDA|FOREXCOM|FXCM|FX|TVC|NASDAQ|NYSE|AMEX):[A-Z0-9._-]{3,35}$/.test(selected)
      ||!window.ArashTimeframes.signal_timeframes.includes(timeframe))return;
  if(![...market.options].some(option=>option.value===selected))market.add(new Option(selected,selected));
  market.value=selected;custom.value='';setActiveTimeframe(timeframe);
  applyDefaultContractSpecification(true);applySelectedBrokerProfile({persist:false});
}

async function startDashboard() {
  if (!initializeBrokerProfiles()) return;
  for (const name of ["OKX","KUCOIN","KRAKEN"]) if (![...source.options].some(option=>option.value===name)) source.add(new Option(name,name));
  const settingsLink=document.createElement("a");settingsLink.href="/settings";settingsLink.className="accountSettingsLink";
  settingsLink.dataset.fa="تنظیمات حساب";settingsLink.dataset.en="Account settings";settingsLink.textContent=dataText(settingsLink.dataset.fa,settingsLink.dataset.en);
  document.querySelector(".userBox")?.prepend(settingsLink);
  installDataStatusPanel();
  ensureMachineLearningPanel();
  await loadUser();
  applyRecommendationLink();
  await loadTrackedTrade();
  installEnhancedUi();
  installClearDecisionUi();
  prepareChartPlanView();
  window.ArashWorkspace?.installMarketPages();
  positionMarketScheduleAndTimeframes();
  placeModelReviewPanel();
  const decisionAnchor = document.querySelector("#finalDecisionBox") || document.querySelector("#marketChart");
  if (location.pathname === "/dashboard" && decisionAnchor && window.ArashMarketDecisionBoard) {
    const decisionBoardRoot = document.createElement("section");
    decisionBoardRoot.id = "marketDecisionBoard";
    decisionBoardRoot.className = "panel";
    decisionAnchor.after(decisionBoardRoot);
    const analysisTimeframes = document.querySelector("#marketChart .timeframeAnalysis");
    const movementHost = analysisTimeframes && document.createElement("div");
    if (movementHost) analysisTimeframes.after(movementHost);
    marketDecisionBoard = window.ArashMarketDecisionBoard.mount(decisionBoardRoot, {
      alertHost: movementHost,
      readContext: () => ({
        symbol: selectedChartSymbol(),
        frame,
        language: dataText("fa", "en")
      }),
      onSelectFrame: selectDashboardTimeframe
    });
    const chartStatus = document.querySelector('#chartSignalLocation');
    if (chartStatus) {
      const link = document.createElement('a');
      link.id = 'chartConditionalSetups';
      link.href = '#marketDecisionBoard';
      link.className = 'signalSmall';
      link.dataset.fa = 'بررسی ستاپ‌های مشروط و مانع ورود';
      link.dataset.en = 'Review conditional setups and entry blockers';
      link.textContent = dataText(link.dataset.fa, link.dataset.en);
      chartStatus.after(link);
    }
  }
  window.ArashWorkspace?.installNavigation(currentUserRole);
  document.dispatchEvent(new CustomEvent('arash-dashboard-ready'));
  prepareCentralAiForm();
  if (applySelectedBrokerProfile.lastAppliedSelection !== `${brokerProfile.value}:${brokerAccount.value}`) {
    applySelectedBrokerProfile({ persist: false, recalculate: false });
  }
  window.ArashBrokerPicker?.ready();
  if(window.ArashWorkspace?.needsMarket()!==false){
    await refresh();
    startLiveRefresh();
    setInterval(()=>{if(!document.hidden)applyFinalTradeRecommendation();},1000);
  }
}
startDashboard().catch((error) => {
  if (window.ArashBrokerPicker?.isReady?.() !== true) window.ArashBrokerPicker?.fail();
  console.error("Dashboard initialization failed", error);
});
document.addEventListener("arash-language-change",()=>{
  marketDecisionBoard?.refresh();
  updateChartModeUi();
  if(chartMode==='tradingview'&&hostedChart)renderChart();
  renderDataDiagnostics();setLiveStatus(Boolean(chartCandles.length));renderReviewCards();applyFinalTradeRecommendation();renderMachineLearning();
  updateChartReversalWatch();
  renderTradeOutcomeEvidence();
  renderHelpGuide();
  if(window.ArashWorkspace?.needsMarket()!==false)requestAIReview();
  queueModelReview();
  if(preferencesLoaded)fetch('/api/account/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({preferences:{language:(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')||'fa'}})}).catch(()=>{});
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden) lastMarketResume = null;
  else requestMarketResume();
});
document.addEventListener('resume', requestMarketResume);
window.addEventListener('focus', requestMarketResume);
window.addEventListener('online', requestMarketResume);
window.addEventListener('pageshow', event => {
  if (event.persisted) requestMarketResume();
});
window.addEventListener('pagehide', event => {
  // A page cached for back/forward navigation keeps its chart and viewport.
  if (event.persisted) {
    const socket = priceSocket;
    priceSocket = null;
    socket?.close();
    return;
  }
  refreshGeneration += 1;
  stopChartDisplay();
});

function renderTradeOutcomeEvidence(value=renderTradeOutcomeEvidence.latest){
 const model=value&&typeof value==='object'&&!Array.isArray(value)?value:null;
 renderTradeOutcomeEvidence.latest=model;
 const host=document.querySelector('#analysisDetails');if(!host)return;
 let panel=document.querySelector('#tradeOutcomeEvidence');
 if(!panel){panel=document.createElement('section');panel.id='tradeOutcomeEvidence';panel.className='panel detailedAssessment';panel.setAttribute('aria-labelledby','tradeOutcomeEvidenceTitle');host.prepend(panel);}
 panel.replaceChildren();
 const text=(fa,en)=>(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?en:fa;
 const number=n=>(typeof n==='number'||typeof n==='string'&&n.trim()!=='')&&Number.isFinite(Number(n))?Number(n):null;
 const fixed=(n,suffix='')=>number(n)===null?'—':number(n).toFixed(2)+suffix;
 const evidence=model?.evidence&&typeof model.evidence==='object'?model.evidence:{};
 const audit=evidence.audit||{},admitted=audit.admitted||{};
 const samples=number(evidence.audit_samples??admitted.samples),probability=number(model?.probability_profit),expected=number(model?.expected_net_r);
 const validated=model?.available===true&&model?.approved===true&&model?.mode==='validated'&&samples>0&&probability!==null&&probability>=0&&probability<=1&&expected!==null;
 const add=(tag,value,id)=>{const node=document.createElement(tag);if(id)node.id=id;node.textContent=value;panel.append(node);return node;};
 add('h2',text('مدل نتیجهٔ معامله','Trade outcome model'),'tradeOutcomeEvidenceTitle');
 add('p',validated?text('آزمون گذشته گذرانده شده؛ نمایش شواهد','Historical checks passed; evidence view'):text('حالت پژوهشی اولیه؛ در حال گردآوری شواهد','Initial research mode; collecting evidence'),'tradeOutcomeEvidenceStatus');
 const reasons={
  model_not_found:text('هنوز مدل دارای شواهد کافی برای این بازار نداریم.','No model with sufficient evidence is available for this market.'),
  no_artifact:text('هنوز مدل دارای شواهد کافی برای این بازار نداریم.','No model with sufficient evidence is available for this market.'),
  insufficient_samples:text('نتایج بستهٔ معتبر بیشتری برای آزمون لازم است.','More valid closed outcomes are needed for evaluation.'),
  insufficient_audit_samples:text('نتایج بستهٔ معتبر بیشتری برای آزمون لازم است.','More valid closed outcomes are needed for evaluation.'),
  insufficient_mature_outcomes:text('نتایج بستهٔ معتبر بیشتری برای آزمون لازم است.','More valid closed outcomes are needed for evaluation.'),
  insufficient_after_label_end_purge:text('هنوز نتایج مستقل کافی برای آزمون نداریم.','There are not enough independent outcomes for evaluation yet.'),
  context_mismatch:text('مدل موجود با بازار، بازه یا منبع قیمت انتخاب‌شده مطابقت ندارد.','The available model does not match this market, timeframe or price source.'),
  schema_mismatch:text('مدل موجود برای این تحلیل قابل استفاده نیست؛ شواهد تازه لازم است.','The available model cannot be used for this analysis; fresh evidence is required.'),
  artifact_schema_mismatch:text('مدل موجود برای این تحلیل قابل استفاده نیست؛ شواهد تازه لازم است.','The available model cannot be used for this analysis; fresh evidence is required.'),
  artifact_integrity_mismatch:text('اعتبار مدل ذخیره‌شده تأیید نشد؛ از برآورد آن استفاده نمی‌شود.','The stored model could not be verified; its estimate is not used.'),
  artifact_stale:text('شواهد مدل برای شرایط فعلی به‌روز نیست.','The model evidence is not current enough for this analysis.'),
  evaluation_not_known_at_decision_time:text('شواهد این مدل در زمان تصمیم این طرح موجود نبوده است.','This model evidence was unavailable at the time this plan was decided.'),
  model_evidence_unproven:text('آزمون هنوز برتری قابل اتکای این مدل را نشان نداده است.','Evaluation has not yet established a reliable advantage for this model.'),
  candidate_below_admission_threshold:text('برآورد این طرح شرایط انتخاب مدل را ندارد.','This plan’s estimate does not meet the model’s selection requirements.'),
  validation_failed:text('شواهد آزمون هنوز استفاده از این مدل را تأیید نمی‌کنند.','Evaluation evidence does not yet support using this model.'),
  nonpositive_expectancy:text('میانگین نتیجه پس از هزینه هنوز مثبت و قابل اتکا نیست.','Average outcome after costs is not yet reliably positive.'),
  drawdown_limit:text('افت ثبت‌شده از حد پذیرفته‌شده بیشتر است.','Observed drawdown exceeds the accepted limit.')
 };
 add('p',validated?text('احتمال برآوردی به نتیجهٔ همین طرح با ورود، حد ضرر، هدف‌ها و هزینه‌های ثابت مربوط است.','The estimate concerns this plan’s outcome with fixed entry, stop, targets and costs.')
  :Object.prototype.hasOwnProperty.call(reasons,model?.reason)?reasons[model.reason]:text('تا تکمیل آزمون روی نتایج بستهٔ مستقل، برتری و احتمال سود قابل اتکا گزارش نمی‌شود.','Until evaluation on independent closed outcomes is complete, no reliable profitability probability or advantage is reported.'),'tradeOutcomeEvidenceReason');
 add('p',text('احتمال برآوردی سود: ','Estimated probability of profit: ')+(validated?fixed(probability*100,'%'):'—')+' · '+text('میانگین برآوردی خالص: ','Expected net outcome: ')+(validated?fixed(expected,'R'):'—'),'tradeOutcomeEvidenceEstimate');
 const expectancy=number(evidence.net_expectancy_r??admitted.expectancy_r),drawdown=number(evidence.max_drawdown_r??admitted.max_drawdown_r),independent=number(audit.independent_samples);
 add('p',text('نتایج پذیرفته‌شده در آزمون: ','Selected evaluation outcomes: ')+(samples!==null&&samples>=0?Math.floor(samples):'—')+(independent!==null&&independent>=0?' · '+text('نتایج مستقل: ','Independent outcomes: ')+Math.floor(independent):'')+' · '+text('میانگین مشاهده‌شده پس از هزینه: ','Observed mean after costs: ')+fixed(expectancy,'R')+' · '+text('Drawdown مشاهده‌شده: ','Observed drawdown: ')+(drawdown!==null&&drawdown>=0?fixed(drawdown,'R'):'—'),'tradeOutcomeEvidenceAudit');
 const context=model?.context;if(context&&typeof context==='object'){
  const parts=[context.symbol,context.timeframe?String(context.timeframe)+(String(context.timeframe)==='D'?'':'m'):null,context.provider].filter(Boolean);
  if(parts.length)add('p',text('محدودهٔ شواهد: ','Evidence scope: ')+parts.join(' · '),'tradeOutcomeEvidenceContext');
 }
 if(typeof model?.model_version==='string')add('small',text('نسخهٔ مدل: ','Model version: ')+model.model_version,'tradeOutcomeEvidenceVersion');
 add('p',text('این بخش تأیید ورود نیست و قیمت‌های سیگنال ثبت‌شده را تغییر نمی‌دهد. احتمال مدل، درصد سودآوری اثبات‌شدهٔ سایت نیست.','This panel does not authorize entry or change the recorded signal’s prices. A model estimate is not the site’s proven profitable-signal percentage.'),'tradeOutcomeEvidenceMeaning');
}

function renderPriceForecastEvidence(value){
 if(!['/analysis','/dashboard'].includes(location.pathname))return;
 let panel=document.querySelector('#priceForecastEvidence');
 if(!panel){panel=document.createElement('section');panel.id='priceForecastEvidence';panel.className='panel detailedAssessment';document.querySelector('#analysisDetails')?.prepend(panel);}
 const en=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en';panel.replaceChildren();
 const title=document.createElement('h2');title.textContent=en?'Price forecast — measured evidence':'پیش‌بینی قیمت — نتیجهٔ آزمون';panel.append(title);
 const note=document.createElement('p');note.textContent=en?'A forecast is not an entry signal. Intervals are empirical; 90% is a nominal target, not guaranteed coverage. Price forecast error is neither directional accuracy nor trade win rate.':'پیش‌بینی به معنی سیگنال ورود نیست. محدوده‌ها از خطای گذشته برآورد شده‌اند؛ پوشش ۹۰٪ تضمین‌شده نیست. خطای قیمت نه دقت جهت است و نه Win Rate معامله.';panel.append(note);
 if(!value?.available){const p=document.createElement('p');p.textContent=en?'Waiting for enough verified historical candles.':'منتظر تاریخچهٔ کافی و معتبر هستیم.';panel.append(p);return;}
 for(const h of value.horizons||[]){const p=document.createElement('p'),modelName=h.model==='unchanged'?(en?'unchanged last-price baseline':'Baseline قیمت آخرِ بدون تغییر'):h.model;p.textContent=!h.available?(en?`${h.horizon_bars} bars: insufficient data`:`${h.horizon_bars} کندل: داده کافی نیست`):(en?`${h.horizon_bars} bars ahead · ${modelName} · forecast ${h.point_price.toFixed(4)} · range ${h.low.toFixed(4)}–${h.high.toFixed(4)} · observed coverage ${(h.observed_coverage*100).toFixed(0)}% across ${h.audit_samples} audits · ${h.validated_for_research_use?'passed research checks':'advantage not established'}`:`${h.horizon_bars} کندل آینده · مدل ${modelName} · قیمت برآوردی ${h.point_price.toFixed(4)} · محدوده ${h.low.toFixed(4)} تا ${h.high.toFixed(4)} · پوشش مشاهده‌شده ${(h.observed_coverage*100).toFixed(0)}٪ در ${h.audit_samples} نمونه · ${h.validated_for_research_use?'آزمون پژوهشی گذرانده شد':'برتری مدل اثبات نشده'}`);panel.append(p);}
 const missing=document.createElement('p');missing.textContent=en?'Not connected to this model: order book, funding/open interest, on-chain data, future macro calendar and Chronos. Kronos Base is evaluated in the separate locked six-bar Forward study. News is a separate live filter.':'به این مدل متصل نیست: دفتر سفارش، فاندینگ و موقعیت‌های باز، داده درون‌زنجیره‌ای، تقویم رویداد آینده و Chronos. Kronos Base در Forward شش‌کندلیِ جدا ارزیابی می‌شود؛ خبرها فیلتر زندهٔ جدا دارند.';panel.append(missing);
}
