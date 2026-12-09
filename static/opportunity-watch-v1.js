"use strict";
const d={fa:{title:"فرصت‌های بازار",intro:"طرح زیر نظر یا آزمایشی، مجوز ورود نیست. فقط مسیر فعلی موتور سیگنال تأییدشده صادر می‌کند.",confirmed:"تأییدشده و هنوز معتبر",watch:"زیر نظر",watch_note:"فقط ستاپ‌های تازهٔ بازارهای تحت پوشش سایت. دلیل صبر و سطح پیشنهادی بررسی کنار هر مورد آمده‌اند.",filter:"فیلتر جهت:",all:"همه",long:"لانگ",short:"شورت",balanced:"مقایسهٔ متعادل، فقط آزمایشی",balanced_note:"فقط اختلاف جهتِ کم (تا ۸ واحد درصد) با داده، خبر و ریسک معتبر علامت می‌خورد. این آستانه آزمایشی است، نه نتیجهٔ بک‌تست. سفارش یا سیگنال جدیدی ثبت نمی‌شود.",refresh:"تازه‌سازی",loading:"در حال بارگذاری…",failed:"داده در دسترس نیست؛ دوباره امتحان کنید.",last:"آخرین بررسی:",entry:"سطح بررسی",stop:"حد ضرر طرح",target:"هدف اول طرح",deadline:"اعتبار تا",no_confirmed:"فعلاً فرصت تأییدشده‌ای وجود ندارد",no_watch:"در این لحظه ستاپ تازه و قابل‌نمایش وجود ندارد.",no_balanced:"فعلاً هیچ ستاپی شرایط مقایسهٔ متعادل را ندارد.",why:"دلیل صبر",rank:"امتیاز فنی",paper8:"طرح آزمایشی در ۸ روز",confirmed8:"سیگنال تأییدشدهٔ موتور در ۸ روز",detected:"ستاپ تازه",gap:"اختلاف مدل",not_confirmed:"تأیید موتور کامل نشده",early_level_not_reached:"قیمت هنوز به سطح ورود نرسیده",ai_direction_disagreement:"مدل و تحلیل فنی هم‌جهت نیستند",structural_stop_too_wide:"حد ضرر ساختاری بیش از حد دور است",insufficient_room:"فضای حرکت کافی نیست",trend_overextended:"حرکت روند بیش از حد کشیده شده",structure_not_confirmed:"ساختار هنوز تأیید نشده",ranging_market:"بازار بدون روند است",higher_timeframes_not_aligned:"تایم‌فریم‌های بالاتر هم‌جهت نیستند",ai_quality_target_unproven:"کیفیت مدل برای ورود هنوز ثابت نشده",agent_review_pending:"بازبینی ایجنت‌ها هنوز کامل نشده"},
en:{title:"Market opportunities",intro:"A watch or trial plan is not permission to enter. Only the current signal engine confirms entries.",confirmed:"Confirmed and still valid",watch:"Watchlist",watch_note:"Fresh setups from covered markets only, with the reason to wait and an indicative level.",filter:"Direction:",all:"All",long:"Long",short:"Short",balanced:"Balanced comparison · trial only",balanced_note:"Flags weak direction disagreement (up to 8 percentage points) only when data, news and risk checks pass. This is a hypothesis, not a backtest result. No new signal or order is recorded.",refresh:"Refresh",loading:"Loading…",failed:"Data unavailable; try again.",last:"Last checked:",entry:"Watch level",stop:"Plan stop",target:"Plan target 1",deadline:"Valid until",no_confirmed:"No confirmed opportunity right now",no_watch:"No fresh setup to display.",no_balanced:"No setup qualifies for the balanced comparison right now.",why:"Why wait",rank:"Technical score",paper8:"Paper plans in 8 days",confirmed8:"Native confirmations in 8 days",detected:"Fresh setups",gap:"Model disagreement",not_confirmed:"Engine confirmation incomplete",early_level_not_reached:"Price has not reached the entry level",ai_direction_disagreement:"Model and technical direction disagree",structural_stop_too_wide:"Structural stop is too wide",insufficient_room:"Insufficient room to move",trend_overextended:"Trend is overextended",structure_not_confirmed:"Structure is not confirmed",ranging_market:"Ranging market",higher_timeframes_not_aligned:"Higher timeframes are not aligned",ai_quality_target_unproven:"Model quality has not passed the entry gate",agent_review_pending:"Agent review is still pending"}};

const cardText = {
  fa: {
    confirmedLong: "ورود تأیید شده · لانگ",
    confirmedShort: "ورود تأیید شده · شورت",
    waitLong: "فعلاً وارد نشو · در انتظار تأیید لانگ",
    waitShort: "فعلاً وارد نشو · در انتظار تأیید شورت",
    noSignal: "فعلاً فرصت تأییدشده‌ای وجود ندارد",
    potential: "سطوح احتمالی",
    entry: "ورود",
    stop: "حد ضرر",
    review: "بررسی با TraderSpy",
    copyMode: "در ChatGPT",
    openChatGPT: "باز کردن ChatGPT",
    activateTraderSpy: "در ChatGPT یک گفتگو باز کنید و TraderSpy را در آن فعال کنید.",
    pasteRequest: "«کپی درخواست بررسی» را بزنید. متن را در همان گفتگو بچسبانید و بفرستید.",
    readResult: "درخواست برای همین نماد و تایم‌فریم است. پاسخ را در ChatGPT بخوانید.",
    copy: "کپی درخواست بررسی",
    copied: "کپی شد. درخواست را در ChatGPT با TraderSpy اجرا کنید.",
    copyFailed: "کپی خودکار انجام نشد. متن زیر را دستی کپی کنید.",
    request: "درخواست بررسی TraderSpy",
    back: "بازگشت به داشبورد",
  },
  en: {
    confirmedLong: "Entry confirmed · Long",
    confirmedShort: "Entry confirmed · Short",
    waitLong: "Wait · Awaiting long confirmation",
    waitShort: "Wait · Awaiting short confirmation",
    noSignal: "No confirmed opportunity right now",
    potential: "Indicative levels",
    entry: "Entry",
    stop: "Stop loss",
    review: "Review with TraderSpy",
    copyMode: "In ChatGPT",
    openChatGPT: "Open ChatGPT",
    activateTraderSpy: "Open a ChatGPT conversation and enable TraderSpy in it.",
    pasteRequest: "Select Copy review request, then paste and send it in that conversation.",
    readResult: "The request uses this card’s symbol and timeframe. Read the result in ChatGPT.",
    copy: "Copy review request",
    copied: "Copied. Run the request in ChatGPT with TraderSpy.",
    copyFailed: "Automatic copy failed. Copy the text below manually.",
    request: "TraderSpy review request",
    back: "Back to dashboard",
  },
};

const conditionText = {
  fa: {
    title: "شرایط بازار",
    source: "داده‌های موتور سایت",
    loading: "در حال دریافت شرایط بازار…",
    no_data: "برای این بازار و تایم‌فریم دادهٔ قابل‌اتکا در دسترس نیست.",
    stale: "این تحلیل بر اساس کندل‌های قدیمی‌تر است.",
    error: "دریافت شرایط بازار انجام نشد.",
    retry: "تازه‌سازی شرایط",
    trend: "روند",
    bullish: "صعودی",
    bearish: "نزولی",
    neutral: "خنثی",
    closedAt: "آخرین کندل بسته",
    checkedAt: "آخرین بررسی",
    zone: "تهران",
  },
  en: {
    title: "Market conditions",
    source: "Site engine data",
    loading: "Loading market conditions…",
    no_data: "No reliable data for this market and timeframe.",
    stale: "This analysis uses older candles.",
    error: "Market conditions could not be loaded.",
    retry: "Refresh conditions",
    trend: "Trend",
    bullish: "Bullish",
    bearish: "Bearish",
    neutral: "Neutral",
    closedAt: "Last closed candle",
    checkedAt: "Last checked",
    zone: "Tehran",
  },
};

const el = id => document.getElementById(id);
const languageStore = window.ArashStorage?.local;
let lang = languageStore?.getItem("arash-language") === "en" ? "en" : "fa";
let data = null;
let inFlight = false;
let boardFailed = false;
const cardsBySection = new Map();
const t = key => d[lang][key] || d[lang].not_confirmed;
const label = key => cardText[lang][key];
const conditionLabel = key => conditionText[lang][key];
const boardNow = () => data
  ? data.server_time + Math.max(0, (Date.now() - data.received) / 1000)
  : Date.now() / 1000;
const locale = () => lang === "fa" ? "fa-IR" : "en-US";
const f = number => new Intl.NumberFormat(locale(), {maximumSignificantDigits: 9}).format(number);
const time = seconds => new Date(seconds * 1000).toLocaleTimeString(locale(), {
  hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: "Asia/Tehran",
});
const positivePrice = value => Number.isFinite(value) && value > 0;
const market = row => /^[A-Z0-9_]{1,24}:[A-Z0-9._-]{3,35}$/.test(row.symbol || "");
const frameCode = value => {
  const frame = String(value).toUpperCase();
  if (frame === "D" || frame === "1D") return "1d";
  if (!/^[1-9][0-9]{0,3}$/.test(frame)) return "";
  const minutes = Number(frame);
  return minutes % 60 === 0 ? minutes / 60 + "h" : minutes + "m";
};

function node(tag, content = "", className) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = content;
  return element;
}

function signalState(row, mode) {
  if (row.side !== "LONG" && row.side !== "SHORT") return "noSignal";
  const direction = row.side === "LONG" ? "Long" : "Short";
  if (row.entry_allowed === true && mode === "confirmed") return "confirmed" + direction;
  if (row.entry_allowed === false && mode !== "confirmed") return "wait" + direction;
  return "noSignal";
}

function marketConditionsState(card) {
  const result = card.conditionsResult;
  if (card.conditionsStatus === "loading" || card.conditionsStatus === "error") return card.conditionsStatus;
  if (!result) return "loading";
  const seconds = Number(card.row.timeframe) * 60 || 86400;
  if (result.state === "ready" && result.closed_at !== null && result.closed_at + seconds <= boardNow()) return "stale";
  return result.state;
}

function conditionMoment(seconds) {
  const date = new Date(seconds * 1000);
  const local = date.toLocaleString(locale(), {dateStyle: "short", timeStyle: "medium", timeZone: "Asia/Tehran"});
  const stamp = node("time", local + " · " + conditionLabel("zone"));
  stamp.dateTime = date.toISOString();
  return stamp;
}

function renderConditions(card) {
  if (card.conditionsTitle.textContent !== conditionLabel("title")) {
    card.conditionsTitle.textContent = conditionLabel("title");
  }
  if (!card.conditions.open) return;
  if (!card.conditionsBody) {
    const body = node("div", "", "marketConditionsBody");
    const status = node("p", "", "marketConditionStatus");
    status.setAttribute("role", "status");
    const metrics = node("dl", "", "opportunityLevels marketConditionMetrics");
    const reason = node("p", "", "why");
    const source = node("p", "", "opportunityMeta");
    const retry = node("button");
    retry.type = "button";
    retry.addEventListener("click", () => loadConditions(card));
    body.append(status, source, metrics, reason, retry);
    card.conditions.append(body);
    card.conditionsBody = {body, status, metrics, reason, source, retry};
  }
  const {body, status, metrics, reason, source, retry} = card.conditionsBody;
  const state = marketConditionsState(card);
  const result = card.conditionsResult;
  const engineReason = result?.reason || card.row.reason;
  const signature = JSON.stringify([lang, state, result, engineReason, signalState(card.row, card.mode)]);
  if (signature === card.conditionsSignature) return;
  card.conditionsSignature = signature;
  const loading = state === "loading";
  body.setAttribute("aria-busy", String(loading));
  status.dataset.state = state;
  status.hidden = state === "ready";
  status.textContent = state === "ready" ? "" : conditionLabel(state);
  retry.textContent = conditionLabel("retry");
  retry.hidden = loading;
  source.textContent = conditionLabel("source") + (result?.provider_key ? " · " + result.provider_key : "");

  const indicators = [];
  if (result?.state === "ready" || result?.state === "stale") {
    if (result.trend !== null) indicators.push([conditionLabel("trend"), node("span", conditionLabel(result.trend))]);
    for (const [label, value] of [["RSI (14)", result.rsi14], ["ADX (14)", result.adx14]]) {
      if (value === null) continue;
      const number = node("bdi", new Intl.NumberFormat(locale(), {maximumFractionDigits: 2}).format(value));
      number.dir = "ltr";
      indicators.push([label, number]);
    }
  }
  if (result?.closed_at != null) indicators.push([conditionLabel("closedAt"), conditionMoment(result.closed_at)]);
  if (result?.checked_at != null) indicators.push([conditionLabel("checkedAt"), conditionMoment(result.checked_at)]);
  metrics.hidden = !indicators.length;
  metrics.replaceChildren(...indicators.map(([label, value]) => {
    const metric = node("div");
    const description = node("dd");
    description.append(value);
    metric.append(node("dt", label), description);
    return metric;
  }));
  const waiting = signalState(card.row, card.mode).startsWith("wait");
  reason.hidden = !waiting || !engineReason;
  reason.textContent = reason.hidden ? "" : t("why") + " · " + (
    window.ArashGuidance?.reason(engineReason, lang) || t(engineReason)
  );
}

function conditionResponse(payload, symbol, timeframe) {
  if (payload?.symbol !== symbol || payload.timeframe !== timeframe ||
      !["ready", "stale", "no_data"].includes(payload.state)) throw Error("condition_scope_mismatch");
  const bounded = (value, min, max) => Number.isFinite(value) && value >= min && value <= max ? value : null;
  return {
    state: payload.state,
    trend: ["bullish", "bearish", "neutral"].includes(payload.trend) ? payload.trend : null,
    rsi14: bounded(payload.rsi14, 0, 100),
    adx14: bounded(payload.adx14, 0, 100),
    closed_at: bounded(payload.closed_at, 1, 8640000000000),
    checked_at: bounded(payload.checked_at, 1, 8640000000000),
    provider_key: /^[A-Z0-9_]{1,24}$/.test(payload.provider_key || "") ? payload.provider_key : "",
    reason: /^[a-z0-9_]{1,80}$/.test(payload.reason || "") ? payload.reason : "",
  };
}

async function loadConditions(card) {
  if (card.conditionsStatus === "loading") return;
  card.conditionsStatus = "loading";
  card.conditionsRequestedAt = Date.now();
  renderConditions(card);
  const {symbol, timeframe} = card.row;
  const query = new URLSearchParams({symbol, timeframe: String(timeframe)});
  try {
    const response = await fetch("/api/opportunities/conditions?" + query, {
      cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(10000),
    });
    if (!response.ok) throw Error("conditions_unavailable");
    card.conditionsResult = conditionResponse(await response.json(), symbol, String(timeframe));
    card.conditionsStatus = card.conditionsResult.state;
  } catch {
    card.conditionsStatus = "error";
  }
  renderConditions(card);
}

function reviewPrompt(row, mode) {
  const interval = frameCode(row.timeframe);
  const state = signalState(row, mode);
  const side = state === "noSignal" ? "—" : row.side;
  const approval = state.startsWith("confirmed") ? "APPROVED" : state.startsWith("wait") ? "WAIT" : "UNAVAILABLE";
  if (lang === "fa") return [
    "با TraderSpy در ChatGPT بازار " + row.symbol + " را در تایم‌فریم دقیق " + interval + " بررسی کن. اگر بازار یا همین تایم‌فریم پشتیبانی نمی‌شود، صریح اعلام کن و بازهٔ دیگری را جایگزین نکن. اگر دادهٔ TraderSpy از بازار Futures است، نام بازار و نوع قرارداد را مشخص کن.",
    "روند، RSI، ADX و زمان آخرین داده را گزارش کن. آخرین سیگنال AI و جزئیات حداکثر ۱۰ سیگنال اخیر همین نماد را با جهت، زمان، تایم‌فریم واقعی و وضعیت ثبت‌شدهٔ هر مورد بنویس. تعداد واقعی را ذکر کن. وضعیت انتظار، انقضا، حد ضرر یا اهداف را فقط طبق دادهٔ منبع گزارش کن.",
    "وضعیت موتور داخلی " + approval + " و جهت آن " + side + " است. فقط اگر سیگنال TraderSpy برای همین نماد و همین تایم‌فریم جهت قابل‌مقایسه دارد، «هم‌جهت» یا «جهت متفاوت» بنویس. در غیر این صورت «مقایسه در دسترس نیست» بنویس. دادهٔ قدیمی، خطا یا نبود داده را مشخص کن و مقادیر گمشده را تخمین نزن.",
  ].join("\n\n");
  return [
    "Use TraderSpy in ChatGPT to review " + row.symbol + " on the exact " + interval + " timeframe. If the market or timeframe is unsupported, report that and keep the requested timeframe. Identify the market and contract type if the TraderSpy feed is futures.",
    "Report trend, RSI, ADX and the last data timestamp. Show the latest AI signal and up to 10 recent signals for this symbol, with each signal’s direction, timestamp, original timeframe and source-reported status. Give the actual count. Report pending, expired, stop or target outcomes only as recorded by TraderSpy.",
    "The site's internal state is " + approval + " and its direction is " + side + ". Say “Aligned” or “Different direction” only when the TraderSpy signal has a comparable direction for the same symbol and timeframe. Otherwise say “Comparison unavailable”. Flag stale data, errors, and missing data without estimating missing values.",
  ].join("\n\n");
}

function updateReview(card) {
  card.reviewTitle.textContent = label("review");
  card.reviewAvailability.textContent = label("copyMode");
  if (!card.review.open) return;
  if (!card.reviewBody) {
    const body = node("div", "", "traderSpyBody");
    const guide = node("ol", "", "traderSpyGuide");
    const activate = node("li");
    const paste = node("li");
    const result = node("p", "", "opportunityMeta");
    const link = node("a");
    link.href = "https://chatgpt.com/";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    guide.append(activate, paste);
    const actions = node("div", "", "traderSpyActions");
    const button = node("button");
    button.type = "button";
    const feedback = node("p", "", "traderSpyFeedback");
    feedback.setAttribute("role", "status");
    const manual = node("textarea");
    manual.readOnly = true;
    manual.rows = 7;
    manual.hidden = true;
    actions.append(button, link);
    body.append(guide, actions, result, feedback, manual);
    card.review.append(body);
    card.reviewBody = {activate, paste, result, link, button, feedback, manual};
    button.addEventListener("click", async () => {
      const request = reviewPrompt(card.row, card.mode);
      try {
        await navigator.clipboard.writeText(request);
        manual.hidden = true;
        feedback.textContent = label("copied");
      } catch {
        manual.value = request;
        manual.hidden = false;
        feedback.textContent = label("copyFailed");
        manual.focus();
        manual.select();
      }
    });
  }
  const {activate, paste, result, link, button, feedback, manual} = card.reviewBody;
  activate.textContent = label("activateTraderSpy");
  paste.textContent = label("pasteRequest");
  result.textContent = label("readResult");
  link.textContent = label("openChatGPT");
  button.textContent = label("copy");
  manual.setAttribute("aria-label", label("request"));
  if (card.feedbackLanguage !== lang) {
    if (!manual.hidden) {
      manual.value = reviewPrompt(card.row, card.mode);
      feedback.textContent = label("copyFailed");
    } else {
      feedback.textContent = "";
    }
    card.feedbackLanguage = lang;
  }
}

function createCard(row, mode) {
  const article = node("article", "", "opportunityCard");
  const internal = node("div", "", "opportunityInternal");
  const conditions = node("details", "", "marketConditions");
  const conditionsTitle = node("summary", conditionLabel("title"));
  conditions.append(conditionsTitle);
  const review = node("details", "", "traderSpyReview");
  const summary = node("summary");
  const reviewTitle = node("span", label("review"));
  const reviewAvailability = node("small", label("copyMode"), "traderSpyStatus");
  summary.append(reviewTitle, reviewAvailability);
  review.append(summary);
  article.append(internal, conditions, review);
  const card = {article, internal, conditions, conditionsTitle, review, reviewTitle, reviewAvailability, row, mode};
  conditions.addEventListener("toggle", () => {
    if (!conditions.open) return;
    if (!card.conditionsRequestedAt || Date.now() - card.conditionsRequestedAt >= 30000) loadConditions(card);
    else renderConditions(card);
  });
  review.addEventListener("toggle", () => updateReview(card));
  return card;
}

function renderInternal(card) {
  const {internal, row, mode} = card;
  const state = signalState(row, mode);
  const status = node("h3", label(state), "opportunitySignal");
  status.dataset.state = state.startsWith("confirmed") ? "confirmed" : state.startsWith("wait") ? "wait" : "empty";
  const symbol = node("bdi", row.symbol + " · " + frameCode(row.timeframe), "opportunitySymbol");
  symbol.dir = "ltr";
  const contents = [status, symbol];
  if (mode === "confirmed" && Number.isFinite(row.deadline)) {
    contents.push(node("p", t("deadline") + " · " + time(row.deadline), "opportunityMeta"));
  }
  if (status.dataset.state === "wait" && row.reason) {
    const explanation = d[lang][row.reason] || window.ArashGuidance?.reason(row.reason, lang) || t("not_confirmed");
    contents.push(node("p", explanation, "why"));
  }
  const prices = [
    ["entry", label("entry")], ["stop", label("stop")], ["tp1", "TP1"], ["tp2", "TP2"], ["tp3", "TP3"],
  ].filter(([key]) => positivePrice(row[key]));
  if (prices.length && state !== "noSignal") {
    if (status.dataset.state === "wait") contents.push(node("p", label("potential"), "opportunityIndicative"));
    const levels = node("dl", "", "opportunityLevels");
    for (const [key, name] of prices) {
      const level = node("div");
      const value = node("bdi", f(row[key]));
      value.dir = "ltr";
      const dd = node("dd");
      dd.append(value);
      level.append(node("dt", name), dd);
      levels.append(level);
    }
    contents.push(levels);
  }
  if (mode !== "confirmed" && Number.isFinite(row.score)) {
    contents.push(node("p", t("rank") + " · " + f(row.score) + "/100", "opportunityMeta"));
  }
  if (mode === "balanced" && Number.isFinite(row.balanced?.margin_pct)) {
    contents.push(node("p", t("gap") + " · " + f(row.balanced.margin_pct) + " pp", "opportunityMeta"));
  }
  internal.replaceChildren(...contents);
}

function renderRows(id, rows, empty, mode) {
  const out = el(id);
  if (!cardsBySection.has(id)) cardsBySection.set(id, new Map());
  const cards = cardsBySection.get(id);
  const current = new Map();
  for (const row of rows) {
    if (market(row) && frameCode(row.timeframe)) current.set(row.symbol + "|" + row.timeframe, row);
  }
  for (const [key, card] of cards) {
    if (!current.has(key)) {
      card.article.remove();
      cards.delete(key);
    }
  }
  if (!current.size) {
    const message = t(empty);
    if (out.firstElementChild?.textContent !== message) out.replaceChildren(node("p", message));
    return;
  }
  if (!cards.size) out.replaceChildren();
  let next = out.firstElementChild;
  for (const [key, row] of current) {
    const card = cards.get(key) || createCard(row, mode);
    const signature = JSON.stringify([
      lang, row.side, row.entry_allowed, row.reason, row.entry, row.stop,
      row.tp1, row.tp2, row.tp3, row.deadline, row.score, row.balanced?.margin_pct,
    ]);
    card.row = row;
    if (signature !== card.signature) {
      card.signature = signature;
      renderInternal(card);
      updateReview(card);
    }
    renderConditions(card);
    if (card.article !== next) out.insertBefore(card.article, next);
    next = card.article.nextElementSibling;
    cards.set(key, card);
  }
}

function draw() {
  if (!data) return;
  const now = boardNow();
  const selected = el("side").value;
  const watch = data.watch.filter(r => r.expires_at > now && (!selected || r.side === selected));
  const confirmed = data.confirmed.filter(r => r.deadline > now);
  renderRows("confirmed", confirmed, "no_confirmed", "confirmed");
  renderRows("watch", watch, "no_watch", "watch");
  renderRows("balanced", watch.filter(r => r.balanced), "no_balanced", "balanced");
  el("summary").textContent = [
    t("detected") + " · " + f(data.watch_count),
    t("paper8") + " · " + f(data.paper_8d),
    t("confirmed8") + " · " + f(data.confirmed_8d),
  ].join(" | ");
}

async function refresh() {
  if (inFlight) return;
  inFlight = true;
  el("status").textContent = t("loading");
  try {
    const response = await fetch("/api/opportunities", {
      cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(10000),
    });
    if (response.status === 401) {
      location.assign("/login");
      return;
    }
    if (!response.ok) throw new Error("opportunities_unavailable");
    const payload = await response.json();
    if (!Number.isFinite(payload.server_time) || !Array.isArray(payload.watch) || !Array.isArray(payload.confirmed)) {
      throw new Error("invalid_opportunities_payload");
    }
    data = {...payload, received: Date.now()};
    boardFailed = false;
  } catch {
    boardFailed = true;
  } finally {
    inFlight = false;
    draw();
    updateBoardStatus();
  }
}

function updateBoardStatus() {
  el("status").textContent = boardFailed ? t("failed") :
    inFlight || !data ? t("loading") : t("last") + " " + time(data.server_time);
}

function applyLanguage() {
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === "fa" ? "rtl" : "ltr";
  document.title = t("title") + " | Arash AI";
  el("lang").textContent = lang === "fa" ? "English" : "فارسی";
  document.querySelectorAll("[data-i]").forEach(n => { n.textContent = t(n.dataset.i); });
  el("dashboardLink").textContent = label("back");
  draw();
  updateBoardStatus();
}

el("side").addEventListener("change", draw);
el("refresh").addEventListener("click", refresh);
el("lang").addEventListener("click", () => {
  lang = lang === "fa" ? "en" : "fa";
  languageStore?.setItem("arash-language", lang);
  applyLanguage();
});

setInterval(() => { if (!document.hidden) refresh(); }, 20000);
setInterval(() => { if (!document.hidden && data) draw(); }, 5000);
applyLanguage();
refresh();

