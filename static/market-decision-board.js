(function (root) {
  "use strict";

  const FRAMES = ["1", "5", "15", "30", "45", "60", "120", "240", "480", "960", "D"];
  const POLL_MS = 15000;
  const UNAVAILABLE_STATES = new Set([
    "market_data_unavailable", "untrusted_source", "stale_market_data",
    "analysis_failed", "invalid_engine_configuration", "not_enough_candles"
  ]);
  const COPY = {
    title: ["نمای تصمیم بازار", "Market decision"],
    description: ["پیش‌بینی و وضعیت ورود پس از بسته‌شدن کندل در همهٔ بازه‌ها", "Closed-candle forecasts and entry status across all timeframes"],
    timeframe: ["تایم‌فریم", "Timeframe"],
    lastClosed: ["بسته‌شدن کندل", "Candle closed"],
    direction: ["جهت مدل", "Model direction"],
    directionColumn: ["جهت تحلیل", "Direction"],
    technicalBias: ["گرایش فنی", "Technical bias"],
    technicalSetup: ["ستاپ فنی", "Technical setup"],
    estimate: ["برآورد قیمت برای ۳ کندل بعد", "Price estimate in 3 candles"],
    decision: ["وضعیت ورود", "Entry status"],
    price: ["آخرین قیمت چارت", "Last chart price"],
    news: ["ریسک خبر", "News risk"],
    updated: ["آخرین بررسی", "Last check"],
    clear: ["بدون هشدار در منابع پایش‌شده", "No alert in monitored sources"],
    risk: ["ریسک فعال", "Active alert"],
    event_pause: ["وقفه به‌دلیل رویداد", "Event pause"],
    blocked: ["ورود متوقف", "Entry blocked"],
    unknownNews: ["دادهٔ کافی نیست", "Insufficient coverage"],
    loading: ["در حال دریافت وضعیت بازار…", "Loading market status…"],
    retry: ["دریافت وضعیت بازار انجام نشد. دوباره بررسی می‌شود.", "Market status unavailable. Retrying automatically."],
    unauthorized: ["برای دیدن وضعیت بازار دوباره وارد شوید.", "Sign in again to view market status."],
    missing: ["در انتظار تحلیل", "Awaiting analysis"],
    notMonitored: ["پایش نشده", "Not monitored"],
    preflightNoSetup: ["پایش فنی انجام شد؛ ستاپ معتبر پیدا نشد", "Technical scan found no qualifying setup"],
    stale: ["تحلیل قدیمی", "Analysis out of date"],
    unavailable: ["دادهٔ معتبر در دسترس نیست", "Reliable data unavailable"],
    analysisUnavailable: ["تحلیل در دسترس نیست", "Analysis unavailable"],
    invalidEngineCosts: ["تنظیمات هزینهٔ معامله باید بررسی شود.", "Check the engine trading-cost settings."],
    wait: ["منتظر تأیید", "Waiting for approval"],
    scouting: ["در حال رصد", "Monitoring"],
    expired: ["مهلت ورود طرح قبلی تمام شد", "Previous entry window expired"],
    tracking: ["طرح در حال پیگیری", "Plan being tracked"],
    approved: ["تأیید موتور", "Engine approved"],
    forecastTitle: ["پیش‌بینی قیمت", "Price forecast"],
    range: ["بازهٔ برآورد", "Estimated range"],
    benchmark: ["مبنای ساده: تداوم آخرین قیمت", "Baseline: last price unchanged"],
    noForecast: ["برآورد معتبر برای کندل فعلی در دسترس نیست.", "An estimate for the current candle is unavailable."],
    research: ["معیار پژوهشی پاس شد", "Research criterion passed"],
    unvalidated: ["Validation تأیید نشده", "Validation not passed"],
    auditCoverage: ["پوشش بازه در Audit", "Interval coverage in Audit"],
    auditN: ["نمونهٔ Audit", "Audit samples"],
    modelTitle: ["شواهد مدل", "Model evidence"],
    directionalEstimates: ["برآوردهای جهت مدل", "Model direction estimates"],
    confidence: ["Confidence جهت", "Directional confidence"],
    confidenceFloor: ["حد لازم", "Required threshold"],
    notTradeWin: ["Confidence جهت و پوشش بازه، احتمال سود معامله را نشان نمی‌دهند.", "Directional confidence and interval coverage are different from the probability of a profitable trade."],
    audited: ["نمونهٔ مستقل در Validation", "Independent Validation samples"],
    outcome: ["مدل نتیجهٔ معامله", "Trade outcome model"],
    outcomeApproved: ["تأیید شده", "Approved"],
    outcomePending: ["شواهد کافی برای تأیید ندارد", "Insufficient evidence for approval"],
    probabilityProfit: ["احتمال برآوردی سود پس از هزینه", "Estimated probability of profit after costs"],
    probabilityTarget: ["احتمال برآوردی TP1 پیش از SL", "Estimated probability of TP1 before SL"],
    forward: ["مشاهدات Forward", "Forward observations"],
    accepted: ["ورودهای پذیرفته‌شده", "Approved entries"],
    settled: ["نتایج ثبت‌شده", "Settled results"],
    planTitle: ["سطوح طرح", "Plan levels"],
    provisional: ["ستاپ در حال شکل‌گیری", "Developing setup"],
    recorded: ["طرح ثبت‌شده", "Recorded plan"],
    archived: ["طرح پایان‌یافته", "Archived plan"],
    paper: ["طرح آزمایشی", "Paper plan"],
    noPlan: ["فعلاً طرح جاری با سطوح قابل نمایش وجود ندارد.", "There is no current plan with displayable levels."],
    provisionalNote: ["این سطوح احتمالی‌اند. منتظر تأیید ورود بمانید.", "These levels are provisional. Entry is awaiting approval."],
    archivedNote: ["سطوح مربوط به زمان ثبت همین طرح‌اند.", "These are the levels from the original plan."],
    approvedNote: ["پیش از اقدام، قیمت و مهلت ورود را در چارت همین بازه بررسی کنید.", "Check the current price and entry window on this chart before acting."],
    reversalTitle: ["برگشت سریع در حال بررسی", "Fast reversal under review"],
    reversalDirection: ["جهت برگشت", "Reversal direction"],
    reversalLevel: ["سطح شکست", "Breakout level"],
    reversalHigher: ["جهت بازه‌های بالاتر", "Higher timeframe directions"],
    reversalExtended: ["کندل از سطح شکست بیش از حد فاصله گرفته و بررسی ورود فوری متوقف است.", "The candle moved too far beyond the breakout level for immediate entry consideration."],
    reversalNote: ["وضعیت پژوهشی است. ورود بر مبنای این برگشت هنوز تأیید نشده است.", "Research observation. Entry based on this reversal is still awaiting approval."],
    movementUp: ["جهش قیمت", "Sharp price rise"],
    movementDown: ["افت سریع قیمت", "Sharp price drop"],
    movementNote: ["هشدار حرکت قیمت است و به معنی تأیید ورود نیست.", "Price movement alert. Entry is unconfirmed."],
    feedNotExact: ["منبع قیمت تأیید نشده", "Price source unverified"],
    entry: ["ورود", "Entry"],
    stop: ["حد ضرر", "Stop loss"],
    long: ["خرید", "Long"],
    short: ["فروش", "Short"],
    neutral: ["انتظار", "Wait"]
  };

  function node(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  const number = value => typeof value === "number" && Number.isFinite(value);
  const positive = value => number(value) && value > 0;

  function mount(host, {readContext, onSelectFrame, alertHost}) {
    host.classList.add("mdb");
    host.setAttribute("aria-labelledby", "marketDecisionBoardTitle");

    const title = node("h2");
    title.id = "marketDecisionBoardTitle";
    const description = node("p", "mdb-muted");
    const status = node("p", "mdb-status mdb-muted");
    status.setAttribute("role", "status");
    const heading = node("header", "mdb-heading");
    heading.append(title, description, status);

    const strip = node("div", "mdb-strip");
    const marketPrice = node("div", "mdb-chip");
    const marketNews = node("div", "mdb-chip");
    strip.append(marketPrice, marketNews);

    const movementCard = node("section", "mdb-movement");
    movementCard.hidden = true;
    const movementTitle = node("strong");
    const movementPrices = node("bdi", "mdb-movement-prices");
    movementPrices.dir = "ltr";
    const movementContext = node("span", "mdb-movement-context");
    const movementNote = node("small");
    const movementText = node("div", "mdb-movement-text");
    movementText.append(movementTitle, movementPrices, movementContext, movementNote);
    const movementButton = node("button", "mdb-movement-action");
    movementButton.type = "button";
    movementButton.addEventListener("click", () => {
      const context = readContext() || {};
      const observation = movementFor(marketTime());
      if (!observation || observation.timeframe === String(context.frame) ||
          String(context.symbol || "").trim().toUpperCase() !== requestedSymbol) return;
      onSelectFrame(observation.timeframe);
      refresh();
    });
    const movementAnnouncement = node("span", "mdb-movement-announcement");
    movementAnnouncement.setAttribute("role", "status");
    movementAnnouncement.setAttribute("aria-atomic", "true");
    movementCard.append(movementText, movementButton);

    const table = node("table", "mdb-table");
    const header = node("thead");
    const headings = node("tr");
    const columnNames = ["timeframe", "lastClosed", "directionColumn", "estimate", "decision"];
    const columns = columnNames.map(key => {
      const cell = node("th");
      cell.scope = "col";
      headings.append(cell);
      return {key, cell};
    });
    header.append(headings);
    const body = node("tbody");
    const rows = new Map();
    for (const timeframe of FRAMES) {
      const row = node("tr");
      const label = node("th");
      label.scope = "row";
      const button = node("button", "mdb-frame");
      button.type = "button";
      button.dataset.timeframe = timeframe;
      button.addEventListener("click", () => {
        onSelectFrame(timeframe);
        refresh();
      });
      label.append(button);
      const cells = columnNames.slice(1).map(() => node("td"));
      row.append(label, ...cells);
      body.append(row);
      rows.set(timeframe, {row, button, cells});
    }
    table.append(header, body);
    const selected = node("section", "mdb-selected");
    const selectedTitle = node("h3");
    const selectedStatus = node("p", "mdb-selected-status");
    const selectedTechnical = node("p", "mdb-muted");
    const reversalCard = node("section", "mdb-detail mdb-reversal");
    reversalCard.hidden = true;
    const details = node("div", "mdb-details");
    const forecastCard = node("section", "mdb-detail");
    const modelCard = node("section", "mdb-detail");
    const planCard = node("section", "mdb-detail");
    details.append(planCard, forecastCard, modelCard);
    selected.append(selectedTitle, selectedStatus, selectedTechnical, reversalCard, details);
    host.replaceChildren(heading, strip, table, selected);
    (alertHost || host).prepend(movementCard, movementAnnouncement);

    let lang = "fa";
    let count = new Intl.NumberFormat("fa-IR");
    let percent = new Intl.NumberFormat("fa-IR", {style: "percent", maximumFractionDigits: 1});
    let date = dateFormat("fa");
    let data = null;
    let requestedSymbol = "";
    let attemptAt = 0;
    let failure = "";
    let request = null;
    let timer = null;
    let expiryTimer = null;
    let clockAnchor = null;
    let inactive = false;
    let movementKey = "";

    function dateFormat(language) {
      return new Intl.DateTimeFormat(language === "fa" ? "fa-IR" : "en-GB", {
        timeZone: "Asia/Tehran", day: "numeric", month: "short",
        hour: "2-digit", minute: "2-digit", hourCycle: "h23"
      });
    }

    const tr = key => (COPY[key] || COPY.missing)[lang === "en" ? 1 : 0];
    const t = (fa, en) => lang === "en" ? en : fa;
    const fmtTime = value => positive(value) && value < 4e9 ? date.format(value * 1000) : "—";
    const fmtPrice = value => positive(value) ? new Intl.NumberFormat(lang === "fa" ? "fa-IR" : "en-GB", {
      maximumFractionDigits: value < 1 ? 8 : value < 20 ? 4 : 2
    }).format(value) : "—";
    const fmtPct = value => number(value) && value >= 0 && value <= 1 ? percent.format(value) : "—";
    const fmtCount = value => Number.isSafeInteger(value) && value >= 0 ? count.format(value) : "—";

    function fmtFrame(frame) {
      if (frame === "D") return t("روزانه", "1 day");
      const minutes = Number(frame);
      return minutes >= 60
        ? t(`${count.format(minutes / 60)} ساعت`, `${minutes / 60}h`)
        : t(`${count.format(minutes)} دقیقه`, `${minutes}m`);
    }

    function direction(value) {
      if (typeof value !== "string") return "—";
      const code = value.toUpperCase();
      if (code === "LONG" || code === "BUY" || code === "UP") return tr("long");
      if (code === "SHORT" || code === "SELL" || code === "DOWN") return tr("short");
      if (code === "WAIT" || code === "FLAT" || code === "NEUTRAL") return tr("neutral");
      return "—";
    }

    function marketTime() {
      if (!clockAnchor) return null;
      const elapsed = Math.max(performance.now() - clockAnchor.monotonic, Date.now() - clockAnchor.wall, 0);
      // Include the full request time so a slow response never extends approval.
      return clockAnchor.server + elapsed / 1000 + 1;
    }

    function candleDeadline(frame) {
      return positive(frame?.closed_at) && positive(frame?.seconds) ? frame.closed_at + frame.seconds : null;
    }

    function fresh(frame) {
      const deadline = candleDeadline(frame);
      const now = marketTime();
      return frame?.fresh === true && !(deadline && now !== null && now >= deadline);
    }

    function current(frame) {
      return fresh(frame) && !UNAVAILABLE_STATES.has(frame.state) &&
        frame.exact === true && frame.confirmation_complete === true;
    }

    function technicalDirection(frame) {
      const setup = frame?.technical_setup;
      if (!current(frame) || marketTime() === null || !["LONG", "SHORT"].includes(setup?.side) ||
          typeof setup.ready !== "boolean" || !Number.isInteger(setup.score) || setup.score < 0 || setup.score > 100) return null;
      const label = tr(setup.ready ? "technicalSetup" : "technicalBias");
      return {text: `${label} · ${direction(setup.side)}`, score: setup.score};
    }

    function approved(frame) {
      const now = marketTime();
      return current(frame) && frame.engine_entry_approved === true && now !== null &&
        frame.plan?.kind === "tracking" && frame.plan.paper !== true && frame.plan.experimental !== true &&
        positive(frame.entry_deadline) && now < frame.entry_deadline;
    }

    function decision(frame) {
      if (UNAVAILABLE_STATES.has(frame?.state)) {
        const key = ["analysis_failed", "invalid_engine_configuration"].includes(frame.state) ? "analysisUnavailable" : "unavailable";
        return {label: tr(key), tone: "wait"};
      }
      if (!frame || !positive(frame.checked_at)) return {label: tr(frame?.monitored === false ? "notMonitored" : "missing"), tone: "neutral"};
      if (!fresh(frame)) return {label: tr("stale"), tone: "neutral"};
      if (!current(frame)) return {label: tr("unavailable"), tone: "wait"};
      if (approved(frame)) return {label: tr("approved"), tone: "clear"};
      if (frame.plan?.kind === "tracking") return {label: tr("tracking"), tone: "neutral"};
      if (frame.plan?.kind === "developing") return {label: tr("wait"), tone: "wait"};
      if (frame.previous_entry_expired) return {label: tr("expired"), tone: "neutral"};
      if (frame.analysis_scope === "technical_preflight") return {label: tr("preflightNoSetup"), tone: "wait"};
      if (frame.monitored && !frame.technical_setup?.ready) return {label: tr("scouting"), tone: "neutral"};
      return {label: tr("wait"), tone: "wait"};
    }

    function reasonLabel(code) {
      if (typeof code !== "string" || !code) return "";
      return root.ArashGuidance?.reason?.(code, lang) || "";
    }

    function frameExplanation(frame) {
      if (!UNAVAILABLE_STATES.has(frame?.state)) return current(frame) ? reasonLabel(frame.reason) : "";
      const reason = reasonLabel(frame.reason);
      if (reason && reason !== reasonLabel("market_decision_unmapped_reason")) return reason;
      if (frame.state === "invalid_engine_configuration") return tr("invalidEngineCosts");
      return reasonLabel(frame.state === "untrusted_source" ? "untrusted_market_data" : frame.state);
    }

    function forecastFor(frame) {
      return current(frame) && Array.isArray(frame.forecast)
        ? frame.forecast.filter(value => positive(value?.point_price) && [3, 6].includes(value.horizon_bars))
        : [];
    }

    function lines(items) {
      const list = node("dl", "mdb-facts");
      for (const [label, value] of items) {
        const item = node("div");
        item.append(node("dt", "mdb-muted", label), node("dd", "", value));
        list.append(item);
      }
      return list;
    }

    function renderQuote() {
      const quote = data?.quote;
      const subtitle = [
        positive(quote?.observed_at) ? fmtTime(quote.observed_at) : "",
        typeof quote?.provider === "string" ? quote.provider : "",
        quote && quote.exact !== true ? tr("feedNotExact") : ""
      ].filter(Boolean);
      marketPrice.replaceChildren(node("span", "mdb-muted", tr("price")),
        node("strong", "", fmtPrice(quote?.price)),
        node("small", "mdb-muted", subtitle.join(" · ") || "—"));
    }

    function renderNews() {
      const news = data?.news;
      const kind = news?.state === "risk" || news?.state === "event_pause"
        ? news.state : news?.allow_entry === true ? "clear"
          : news?.allow_entry === false && news.state && news.state !== "unavailable" ? "blocked" : "unknownNews";
      const note = node("strong", "", tr(kind));
      note.dataset.tone = kind === "clear" ? "clear" : kind === "unknownNews" ? "neutral" : "wait";
      const info = [];
      if (positive(news?.checked_at)) info.push(fmtTime(news.checked_at));
      if (number(news?.article_count)) info.push(t(`${fmtCount(news.article_count)} خبر`, `${fmtCount(news.article_count)} news items`));
      marketNews.replaceChildren(node("span", "mdb-muted", tr("news")), note, node("small", "mdb-muted", info.join(" · ") || "—"));
      const risks = Array.isArray(news?.risks) ? news.risks.filter(risk => typeof risk === "string" && risk.length) : [];
      if (risks.length) marketNews.append(node("small", "mdb-muted", risks.slice(0, 3).map(risk => risk.slice(0, 140)).join(" · ")));
    }

    function renderForecast(frame) {
      const forecasts = forecastFor(frame);
      const parts = [node("h4", "", tr("forecastTitle"))];
      for (const forecast of forecasts) {
        const horizon = t(`${fmtCount(forecast.horizon_bars)} کندل بعد`, `In ${fmtCount(forecast.horizon_bars)} candles`);
        const panel = node("div", "mdb-horizon");
        const bound = positive(forecast.low) && positive(forecast.high) && forecast.high >= forecast.low
          ? `${fmtPrice(forecast.low)} – ${fmtPrice(forecast.high)}` : "—";
        panel.append(node("strong", "", horizon), node("span", "mdb-estimate-price", fmtPrice(forecast.point_price)),
          lines([
            [tr("range"), bound],
            [tr("auditCoverage"), fmtPct(forecast.observed_coverage)],
            [tr("auditN"), fmtCount(forecast.audit_samples)]
          ]),
          node("small", "mdb-muted", tr(forecast.validated_for_research_use === true ? "research" : "unvalidated"))
        );
        if (forecast.model === "unchanged") panel.append(node("small", "mdb-muted", tr("benchmark")));
        parts.push(panel);
      }
      if (!forecasts.length) parts.push(node("p", "mdb-muted", tr("noForecast")));
      forecastCard.replaceChildren(...parts);
    }

    function renderModel(frame) {
      const model = current(frame) ? frame.model : null;
      const forward = frame?.forward;
      const parts = [node("h4", "", tr("modelTitle"))];
      if (model) {
        const validation = `${fmtCount(model.validation_samples)} / ${fmtCount(model.validation_required)}`;
        const confidence = `${fmtPct(model.confidence)} · ${tr("confidenceFloor")} ${fmtPct(model.confidence_required)}`;
        parts.push(lines([
          [tr("direction"), direction(model.direction)],
          [tr("confidence"), confidence],
          [tr("audited"), validation],
          ["Validation", tr(model.validation_passed === true ? "outcomeApproved" : "unvalidated")],
          [tr("outcome"), tr(model.outcome_approved === true ? "outcomeApproved" : "outcomePending")]
        ]));
        const classEstimates = model.probabilities;
        const values = [classEstimates?.long, classEstimates?.short, classEstimates?.wait];
        if (values.every(value => number(value) && value >= 0 && value <= 1) &&
            Math.abs(values.reduce((sum, value) => sum + value, 0) - 1) < .02) {
          parts.push(node("strong", "", tr("directionalEstimates")), lines([
            [tr("long"), fmtPct(values[0])],
            [tr("short"), fmtPct(values[1])],
            [tr("neutral"), fmtPct(values[2])]
          ]));
        }
        if (model.outcome_approved === true) {
          const probabilities = [];
          if (number(model.probability_profit)) probabilities.push([tr("probabilityProfit"), fmtPct(model.probability_profit)]);
          if (number(model.p_tp1_before_stop)) probabilities.push([tr("probabilityTarget"), fmtPct(model.p_tp1_before_stop)]);
          if (probabilities.length) parts.push(lines(probabilities));
        }
        parts.push(node("p", "mdb-muted", tr("notTradeWin")));
      } else {
        parts.push(node("p", "mdb-muted", tr("unavailable")));
      }
      if (forward && Number.isSafeInteger(forward.observed)) {
        parts.push(lines([
          [tr("forward"), fmtCount(forward.observed)],
          [tr("accepted"), fmtCount(forward.accepted)],
          [tr("settled"), fmtCount(forward.settled)]
        ]));
      }
      modelCard.replaceChildren(...parts);
    }

    function renderPlan(frame) {
      const saved = frame?.plan;
      const mayShow = saved?.kind === "tracking" || saved?.kind === "archived" || (saved?.kind === "developing" && current(frame));
      const parts = [node("h4", "", tr("planTitle"))];
      if (mayShow && positive(saved.entry) && positive(saved.stop)) {
        const paper = saved.paper === true || saved.experimental === true ||
          saved.signal_source === "server_shadow" || saved.source === "server_shadow";
        const label = tr(saved.kind === "developing" ? "provisional" : saved.kind === "archived" ? "archived" : paper ? "paper" : "recorded");
        const id = Number.isSafeInteger(saved.id) && saved.id > 0 ? ` #${saved.id}` : "";
        parts.push(node("strong", "", `${label}${id} · ${direction(saved.side)}`));
        parts.push(lines([
          [tr("entry"), fmtPrice(saved.entry)],
          [tr("stop"), fmtPrice(saved.stop)],
          ["TP1", fmtPrice(saved.tp1)],
          ["TP2", fmtPrice(saved.tp2)],
          ["TP3", fmtPrice(saved.tp3)]
        ]));
        const note = saved.kind === "developing" ? "provisionalNote"
          : saved.kind === "archived" ? "archivedNote" : approved(frame) ? "approvedNote" : "";
        if (note) parts.push(node("p", "mdb-muted", tr(note)));
      } else {
        parts.push(node("p", "mdb-muted", tr("noPlan")));
      }
      planCard.replaceChildren(...parts);
    }

    function reversalFor(frame, now) {
      const observation = frame?.reversal;
      if (!current(frame) || now === null || observation?.entry_authority !== false ||
          !["LONG", "SHORT"].includes(observation.side) || !["watch", "extended"].includes(observation.state) ||
          observation.bar_closed_at !== frame.closed_at || !positive(observation.resistance) ||
          !positive(observation.expires_at) || observation.expires_at <= now) return null;
      return observation;
    }

    function renderReversal(frames, active) {
      const now = marketTime();
      let timeframe = active;
      let observation = reversalFor(frames.get(active), now);
      if (!observation) {
        for (const candidate of FRAMES) {
          const frame = frames.get(candidate);
          if (frame?.monitored !== true) continue;
          const other = reversalFor(frame, now);
          if (other && (!observation || other.bar_closed_at > observation.bar_closed_at)) {
            timeframe = candidate;
            observation = other;
          }
        }
      }
      reversalCard.hidden = !observation;
      if (!observation) {
        reversalCard.replaceChildren();
        return;
      }

      const facts = [
        [tr("timeframe"), fmtFrame(timeframe)],
        [tr("reversalDirection"), direction(observation.side)],
        [tr("reversalLevel"), fmtPrice(observation.resistance)]
      ];
      const higher = Array.isArray(observation.higher_timeframes) ? observation.higher_timeframes : [];
      const trends = root.ArashGuidance?.higherTrends?.(higher, lang);
      if (trends) facts.push([tr("reversalHigher"), trends]);
      const heading = node("h4", "", tr("reversalTitle"));
      heading.dataset.tone = "wait";
      const parts = [heading, lines(facts)];
      if (observation.state === "extended") parts.push(node("p", "mdb-muted", tr("reversalExtended")));
      parts.push(node("p", "mdb-muted", tr("reversalNote")));
      reversalCard.replaceChildren(...parts);
    }

    function movementFor(now) {
      const observation = data?.movement;
      if (!observation || now === null || !["1", "5"].includes(observation.timeframe) ||
          !["UP", "DOWN"].includes(observation.direction) ||
          !positive(observation.open) || !positive(observation.close) ||
          !number(observation.change_ratio) ||
          !positive(observation.closed_at) || !positive(observation.expires_at) ||
          observation.closed_at > now || observation.expires_at <= now) return null;
      const rising = observation.direction === "UP";
      if (rising ? observation.change_ratio <= 0 || observation.close <= observation.open
                 : observation.change_ratio >= 0 || observation.close >= observation.open) return null;
      return observation;
    }

    function renderMovement(active) {
      const observation = movementFor(marketTime());
      movementCard.hidden = !observation;
      if (!observation) {
        if (movementAnnouncement.textContent) movementAnnouncement.textContent = "";
        return;
      }
      movementCard.lang = movementAnnouncement.lang = lang;
      movementCard.dir = host.dir;
      movementCard.dataset.direction = observation.direction;
      const timeframe = fmtFrame(observation.timeframe);
      const change = new Intl.NumberFormat(lang === "fa" ? "fa-IR" : "en-GB", {
        style: "percent", maximumFractionDigits: 2, signDisplay: "always"
      }).format(observation.change_ratio);
      const titleText = `${tr(observation.direction === "UP" ? "movementUp" : "movementDown")} · ${change}`;
      const prices = `${fmtPrice(observation.open)} → ${fmtPrice(observation.close)}`;
      const provider = typeof observation.provider === "string" ? observation.provider : "";
      const details = [timeframe, fmtTime(observation.closed_at), provider].filter(Boolean).join(" · ");
      const sameFrame = active === observation.timeframe;
      const action = sameFrame ? t(`در نمودارِ ${timeframe}`, `Showing ${timeframe} chart`)
        : t(`نمایش نمودار ${timeframe}`, `Open ${timeframe} chart`);
      for (const [element, content] of [[movementTitle, titleText], [movementPrices, prices],
        [movementContext, details], [movementNote, tr("movementNote")], [movementButton, action]]) {
        if (element.textContent !== content) element.textContent = content;
      }
      movementButton.setAttribute("aria-disabled", String(sameFrame));
      movementButton.tabIndex = sameFrame ? -1 : 0;
      const key = `${requestedSymbol}|${observation.timeframe}|${observation.closed_at}|${lang}`;
      if (key !== movementKey) {
        movementKey = key;
        movementAnnouncement.textContent = [titleText, details, tr("movementNote")].join(". ");
      }
    }

    function render(context) {
      const language = context.language === "en" ? "en" : "fa";
      if (language !== lang) {
        lang = language;
        count = new Intl.NumberFormat(lang === "fa" ? "fa-IR" : "en-GB");
        percent = new Intl.NumberFormat(lang === "fa" ? "fa-IR" : "en-GB", {style: "percent", maximumFractionDigits: 1});
        date = dateFormat(lang);
      }
      host.lang = lang;
      host.dir = lang === "fa" ? "rtl" : "ltr";
      title.textContent = tr("title");
      description.textContent = context.symbol ? `${context.symbol} · ${tr("description")}` : tr("description");
      const message = failure ? tr(failure) : data ? "" : tr("loading");
      if (status.textContent !== message) status.textContent = message;
      status.hidden = !message;
      renderQuote();
      renderNews();
      for (const {key, cell} of columns) cell.textContent = tr(key);

      const frames = new Map((Array.isArray(data?.frames) ? data.frames : []).filter(Boolean).map(frame => [String(frame.timeframe), frame]));
      const active = String(context.frame);
      renderMovement(active);
      for (const [timeframe, {row, button, cells}] of rows) {
        const frame = frames.get(timeframe);
        const view = decision(frame);
        const forecast = forecastFor(frame).find(value => value.horizon_bars === 3);
        row.classList.toggle("is-selected", timeframe === active);
        button.setAttribute("aria-pressed", String(timeframe === active));
        button.textContent = fmtFrame(timeframe);
        const setup = technicalDirection(frame);
        const model = current(frame) ? direction(frame.model?.direction) : "—";
        const values = [fmtTime(frame?.closed_at), setup?.text || model,
          forecast ? fmtPrice(forecast.point_price) : "—", view.label];
        cells.forEach((cell, index) => {
          cell.dataset.label = tr(columnNames[index + 1]);
          cell.textContent = values[index];
        });
        if (setup && model !== "—") {
          cells[1].append(node("br"), node("small", "mdb-muted", `${tr("direction")} · ${model}`));
        }
        cells[3].dataset.tone = view.tone;
      }

      const frame = frames.get(active);
      const view = decision(frame);
      selectedTitle.textContent = rows.has(active) ? fmtFrame(active) : tr("decision");
      const explanation = frameExplanation(frame);
      const checked = positive(frame?.checked_at) ? `${tr("updated")} ${fmtTime(frame.checked_at)}` : "";
      selectedStatus.textContent = [view.label, explanation, checked].filter(Boolean).join(" · ");
      selectedStatus.dataset.tone = view.tone;
      const setup = technicalDirection(frame);
      selectedTechnical.hidden = !setup;
      selectedTechnical.textContent = setup ? `${setup.text} · ${fmtCount(setup.score)}/${fmtCount(100)}` : "";
      renderReversal(frames, active);
      renderPlan(frame);
      renderForecast(frame);
      renderModel(frame);
      scheduleExpiry(frames);
    }

    function scheduleExpiry(frames) {
      clearTimeout(expiryTimer);
      expiryTimer = null;
      const now = marketTime();
      if (now === null) return;
      let next = movementFor(now)?.expires_at ?? Infinity;
      for (const frame of frames.values()) {
        if (!fresh(frame)) continue;
        const candle = candleDeadline(frame);
        if (candle && candle > now) next = Math.min(next, candle);
        if (approved(frame)) next = Math.min(next, frame.entry_deadline);
        const reversal = reversalFor(frame, now);
        if (reversal) next = Math.min(next, reversal.expires_at);
      }
      if (Number.isFinite(next)) {
        expiryTimer = setTimeout(() => {
          if (inactive || document.hidden || !host.isConnected) return;
          const context = readContext() || {};
          if (String(context.symbol || "").trim().toUpperCase() === requestedSymbol) render(context);
        }, Math.max(20, Math.min(2147483647, Math.ceil((next - now) * 1000))));
      }
    }

    async function refresh() {
      if (inactive || document.hidden || !host.isConnected) return;
      const context = readContext() || {};
      const symbol = String(context.symbol || "").trim().toUpperCase();
      if (symbol !== requestedSymbol) {
        request?.abort();
        request = null;
        requestedSymbol = symbol;
        data = null;
        clockAnchor = null;
        movementKey = "";
        failure = "";
        attemptAt = 0;
      }
      render(context);
      if (!/^[A-Z0-9_]{1,24}:[A-Z0-9._-]{3,35}$/.test(symbol) || request || Date.now() - attemptAt < POLL_MS) return;

      attemptAt = Date.now();
      const controller = new AbortController();
      request = controller;
      const monotonic = performance.now();
      let timedOut = false;
      const limit = setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, 10000);
      try {
        const response = await fetch(`/api/market-decision?symbol=${encodeURIComponent(symbol)}`, {
          cache: "no-store", credentials: "same-origin", signal: controller.signal
        });
        if (request !== controller || controller.signal.aborted) return;
        if (!response.ok) {
          failure = response.status === 401 ? "unauthorized" : "retry";
          data = null;
          clockAnchor = null;
          return;
        }
        const reply = await response.json();
        if (request !== controller || controller.signal.aborted) return;
        if (reply?.symbol !== symbol || !Array.isArray(reply.frames)) throw new Error("Invalid market snapshot");
        data = reply;
        clockAnchor = positive(reply.server_time) ? {server: reply.server_time, monotonic, wall: attemptAt} : null;
        failure = "";
      } catch (_) {
        if (request !== controller || (controller.signal.aborted && !timedOut)) return;
        data = null;
        clockAnchor = null;
        failure = "retry";
      } finally {
        clearTimeout(limit);
        if (request === controller) {
          request = null;
          const latest = readContext() || {};
          if (String(latest.symbol || "").trim().toUpperCase() === symbol && !inactive && !document.hidden) render(latest);
          else if (!inactive && !document.hidden) refresh();
        }
      }
    }

    function pause() {
      clearInterval(timer);
      timer = null;
      clearTimeout(expiryTimer);
      expiryTimer = null;
      request?.abort();
      request = null;
    }

    function resume() {
      if (inactive || document.hidden || timer !== null || !host.isConnected) return;
      attemptAt = 0;
      refresh();
      timer = setInterval(refresh, POLL_MS);
    }

    function visibility() {
      if (document.hidden) pause();
      else resume();
    }

    document.addEventListener("visibilitychange", visibility);
    root.addEventListener("pagehide", pause);
    root.addEventListener("pageshow", resume);
    resume();
    return {
      refresh,
      destroy() {
        inactive = true;
        pause();
        movementCard.remove();
        movementAnnouncement.remove();
        document.removeEventListener("visibilitychange", visibility);
        root.removeEventListener("pagehide", pause);
        root.removeEventListener("pageshow", resume);
      }
    };
  }

  root.ArashMarketDecisionBoard = {mount};
})(window);
