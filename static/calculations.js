(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.ArashRisk = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const DEFAULT_SPECS = Object.freeze({
    XAUUSD: { contractSize: 100, unit: "اونس", minLot: 0.01, step: 0.01, maxLot: 100 },
    XAGUSD: { contractSize: 5000, unit: "اونس", minLot: 0.01, step: 0.01, maxLot: 100 },
    EURUSD: { contractSize: 100000, unit: "واحد", minLot: 0.01, step: 0.01, maxLot: 100 },
    GBPUSD: { contractSize: 100000, unit: "واحد", minLot: 0.01, step: 0.01, maxLot: 100 },
    USDJPY: { contractSize: 100000, unit: "واحد", minLot: 0.01, step: 0.01, maxLot: 100 },
    USDCHF: { contractSize: 100000, unit: "واحد", minLot: 0.01, step: 0.01, maxLot: 100 },
    USOIL: { contractSize: 1000, unit: "بشکه", minLot: 0.01, step: 0.01, maxLot: 100 },
    UKOIL: { contractSize: 1000, unit: "بشکه", minLot: 0.01, step: 0.01, maxLot: 100 },
    NDX: { contractSize: 1, unit: "قرارداد", minLot: 0.01, step: 0.01, maxLot: 100 },
    SPX: { contractSize: 1, unit: "قرارداد", minLot: 0.01, step: 0.01, maxLot: 100 }
  });

  function number(value, fallback = 0) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : fallback;
  }

  function tickerOf(chartSymbol) {
    return String(chartSymbol || "").toUpperCase().split(":").pop();
  }

  function defaultSpecification(chartSymbol) {
    const ticker = tickerOf(chartSymbol);
    if (DEFAULT_SPECS[ticker]) return { ...DEFAULT_SPECS[ticker] };
    if (/^(BTC|ETH|SOL|XRP|DOGE|ADA|BNB)USD(T)?$/.test(ticker)) {
      return { contractSize: 1, unit: "واحد", minLot: 0.001, step: 0.001, maxLot: 1000 };
    }
    return { contractSize: 1, unit: "واحد", minLot: 0.01, step: 0.01, maxLot: 100 };
  }

  function quoteCurrency(chartSymbol) {
    const ticker = tickerOf(chartSymbol);
    for (const quote of ["USDT", "USD", "JPY", "CHF", "EUR", "GBP"]) {
      if (ticker.endsWith(quote)) return quote;
    }
    return "USD";
  }

  function quoteToUsdRate(chartSymbol, price, overrideRate = 0) {
    const override = number(overrideRate);
    if (override > 0) return override;
    const quote = quoteCurrency(chartSymbol);
    if (quote === "USD" || quote === "USDT") return 1;
    const ticker = tickerOf(chartSymbol);
    const safePrice = Math.abs(number(price));
    if (ticker.startsWith("USD") && safePrice > 0 && ["JPY", "CHF"].includes(quote)) return 1 / safePrice;
    return NaN;
  }

  function validGeometry(signal) {
    if (!signal || !["LONG", "SHORT"].includes(String(signal.side).toUpperCase())) return false;
    const entry = number(signal.entry), stop = number(signal.stop);
    const targets = [number(signal.tp1), number(signal.tp2), number(signal.tp3)];
    if (![entry, stop, ...targets].every((value) => value > 0)) return false;
    return String(signal.side).toUpperCase() === "LONG"
      ? stop < entry && entry < targets[0] && targets[0] <= targets[1] && targets[1] <= targets[2]
      : stop > entry && entry > targets[0] && targets[0] >= targets[1] && targets[1] >= targets[2];
  }

  function entryTimingStatus(input = {}) {
    const signal = input.signal || {};
    const timeframeSeconds = Math.max(number(input.timeframeSeconds), 1);
    let issuedAt = number(signal.signal_time || signal.anchored_at);
    if (issuedAt > 10_000_000_000) issuedAt /= 1000;
    const nowSeconds = number(input.nowSeconds, Date.now() / 1000);
    if (!(issuedAt > 0) || !(nowSeconds > 0)) {
      return { state: "unavailable", reason: "missing_time", elapsedBars: 0, ageSeconds: 0 };
    }

    const ageSeconds = Math.max(0, nowSeconds - issuedAt);
    const elapsedBars = ageSeconds / timeframeSeconds;
    const warningAt = timeframeSeconds;
    const lateAt = timeframeSeconds * 2;
    const entry = number(signal.entry);
    const stop = number(signal.stop);
    const currentPrice = number(input.currentPrice, NaN);
    const riskDistance = Math.abs(entry - stop);
    const directionMove = String(signal.side).toUpperCase() === "LONG"
      ? currentPrice - entry
      : String(signal.side).toUpperCase() === "SHORT" ? entry - currentPrice : 0;
    const priceMoveRatio = riskDistance > 0 && Number.isFinite(currentPrice)
      ? directionMove / riskDistance : 0;
    const timeLate = ageSeconds >= lateAt;
    const priceLate = priceMoveRatio > 0.35;

    if (timeLate || priceLate) {
      return {
        state: "late",
        reason: timeLate && priceLate ? "time_and_price" : timeLate ? "time" : "price",
        ageSeconds,
        elapsedBars,
        priceMoveRatio,
        remainingSeconds: 0
      };
    }
    if (ageSeconds >= warningAt) {
      return {
        state: "warning",
        reason: "time",
        ageSeconds,
        elapsedBars,
        priceMoveRatio,
        remainingSeconds: Math.max(0, lateAt - ageSeconds)
      };
    }
    return {
      state: "ok",
      reason: "within_window",
      ageSeconds,
      elapsedBars,
      priceMoveRatio,
      remainingSeconds: Math.max(0, warningAt - ageSeconds)
    };
  }

  function resolveTradeAction(input = {}) {
    const side = String(input.side || "").toUpperCase();
    const validSide = ["LONG", "SHORT"].includes(side);
    const reviewDecision = String(input.reviewDecision || "").toUpperCase();
    const timingState = String(input.timingState || "ok").toLowerCase();
    const score = Math.max(0, Math.min(100, number(input.score)));
    const contractConfirmed = input.contractConfirmed === true;
    if (!input.signalReady) {
      if (!input.previewReady || !validSide || score < 55) {
        return { action: "WAIT", reason: "preview_only", side: validSide ? side : "", oppositeSignal: false };
      }
      if (input.dataExact === false) {
        return { action: "WAIT", reason: "preview_inexact", side, oppositeSignal: false };
      }
      if (timingState === "late") {
        return { action: "WAIT", reason: "entry_late", side, oppositeSignal: false };
      }
      if (reviewDecision === "REJECT") {
        return { action: "REVIEW", reason: "preview_rejected_caution", side, oppositeSignal: false };
      }
      return {
        action: "REVIEW",
        reason: !contractConfirmed ? "preview_contract_unconfirmed"
          : timingState === "warning" ? "preview_entry_warning"
            : reviewDecision === "APPROVE" ? "preview_approved"
              : reviewDecision === "CAUTION" ? "preview_caution" : "preview_pending",
        side,
        oppositeSignal: false
      };
    }
    if (timingState === "late") {
      return { action: "WAIT", reason: "entry_late", side, oppositeSignal: false };
    }
    if (reviewDecision === "REJECT") {
      return { action: "REVIEW", reason: "review_rejected_caution", side, oppositeSignal: false };
    }
    if (!contractConfirmed) {
      return { action: "REVIEW", reason: "contract_unconfirmed", side, oppositeSignal: false };
    }
    if (timingState === "warning" || reviewDecision === "CAUTION") {
      return { action: "REVIEW", reason: timingState === "warning" ? "entry_warning" : "review_caution", side, oppositeSignal: false };
    }
    return { action: validSide ? side : "WAIT", reason: reviewDecision === "APPROVE" ? "review_approved" : "verified_signal", side, oppositeSignal: false };
  }

  function conditionalSetupState(input = {}) {
    const score = Math.max(0, Math.min(100, number(input.score)));
    const side = String(input.side || "").toUpperCase();
    const reviewDecision = String(input.reviewDecision || "").toUpperCase();
    const timingState = String(input.timingState || "ok").toLowerCase();
    const visible = Boolean(input.previewReady) && score >= 45 && ["LONG", "SHORT"].includes(side);
    if (!visible) return { visible: false, state: "hidden", score, side };
    if (input.dataExact === false) return { visible: true, state: "blocked", reason: "inexact_data", score, side };
    if (timingState === "late") return { visible: true, state: "blocked", reason: "entry_late", score, side };
    if (reviewDecision === "REJECT") return { visible: true, state: "caution", reason: "review_rejected_caution", score, side };
    if (input.contractConfirmed !== true) return { visible: true, state: "caution", reason: "contract_unconfirmed", score, side };
    if (reviewDecision === "CAUTION") return { visible: true, state: "caution", reason: "review_caution", score, side };
    if (reviewDecision === "APPROVE") return { visible: true, state: "conditional", reason: "review_approved", score, side };
    return { visible: true, state: "caution", reason: "review_pending", score, side };
  }

  function floorToStep(value, step) {
    const safeStep = Math.max(number(step), 1e-12);
    return Math.floor((Math.max(number(value), 0) + safeStep * 1e-9) / safeStep) * safeStep;
  }

  function calculatePosition(input) {
    const signal = input?.signal || {};
    if (!validGeometry(signal)) return { ok: false, error: "invalid_signal_geometry" };
    const account = Math.max(number(input.account), 0);
    const marginPercent = Math.min(Math.max(number(input.marginPercent), 0), 100);
    // Software safety guard: one position may never risk more than 10% of the account.
    const maxLossPercent = Math.min(Math.max(number(input.maxLossPercent), 0), 10);
    const leverage = Math.max(number(input.leverage, 100), 1);
    const defaults = defaultSpecification(input.symbol || signal.symbol);
    const supplied = input.specification || {};
    const specification = {
      contractSize: Math.max(number(supplied.contractSize, defaults.contractSize), 1e-12),
      unit: supplied.unit || defaults.unit,
      minLot: Math.max(number(supplied.minLot, defaults.minLot), 1e-12),
      step: Math.max(number(supplied.step, defaults.step), 1e-12),
      maxLot: Math.max(number(supplied.maxLot, defaults.maxLot), 1e-12)
    };
    if (specification.minLot > specification.maxLot || specification.step > specification.maxLot) {
      return { ok: false, error: "invalid_contract_specification", specification };
    }

    const symbol = input.symbol || signal.symbol;
    const entry = number(signal.entry), stop = number(signal.stop);
    const entryConversion = quoteToUsdRate(symbol, entry, input.quoteToUsdRate);
    const stopConversion = quoteToUsdRate(symbol, stop, input.quoteToUsdRate);
    if (!(entryConversion > 0) || !(stopConversion > 0)) {
      return { ok: false, error: "quote_conversion_required", specification };
    }

    const allocatedCash = account * marginPercent / 100;
    const lossBudget = account * maxLossPercent / 100;
    const marginPerLot = entry * specification.contractSize * entryConversion / leverage;
    const grossLossPerLot = Math.abs(entry - stop) * specification.contractSize * stopConversion;
    const spread = Math.max(number(input.spread), 0);
    const slippagePerSide = Math.max(number(input.slippagePerSide), 0);
    const commissionPerLot = Math.max(number(input.commissionPerLot), 0);
    const commissionPercent = Math.max(number(input.commissionPercent), 0);
    const priceCostPerLot = (spread + slippagePerSide * 2) * specification.contractSize * entryConversion;
    const entryNotionalPerLot = entry * specification.contractSize * entryConversion;
    const stopNotionalPerLot = stop * specification.contractSize * stopConversion;
    const stopPercentCommissionPerLot = (entryNotionalPerLot + stopNotionalPerLot) / 2 * commissionPercent / 100;
    const totalCostPerLot = priceCostPerLot + commissionPerLot + stopPercentCommissionPerLot;
    const lossPerLot = grossLossPerLot + totalCostPerLot;
    const marginLots = allocatedCash / Math.max(marginPerLot, 1e-12);
    const riskLots = lossBudget / Math.max(lossPerLot, 1e-12);
    const safeMaximumLots = Math.min(marginLots, riskLots, specification.maxLot);
    const manualLots = Math.max(number(input.manualLots), 0);
    const requestedLots = manualLots > 0 ? manualLots : safeMaximumLots;
    const rawLots = Math.min(requestedLots, safeMaximumLots);
    const lots = floorToStep(rawLots, specification.step);
    const decimals = Math.min(8, Math.max(0, String(specification.step).split(".")[1]?.length || 0));
    const manualWasCapped = manualLots > 0 && lots + specification.step / 2 < manualLots;
    const tradable = account > 0 && lossBudget > 0 && lots >= specification.minLot;

    if (!tradable) {
      return {
        ok: true, tradable: false, lots, decimals, specification, allocatedCash, lossBudget,
        marginPerLot, lossPerLot, marginLots, riskLots, safeMaximumLots, totalCostPerLot,
        minimumLotMargin: marginPerLot * specification.minLot,
        minimumLotLoss: lossPerLot * specification.minLot,
        manualWasCapped
      };
    }

    const quantity = lots * specification.contractSize;
    const exposureUsd = entry * quantity * entryConversion;
    const marginUsed = marginPerLot * lots;
    const stopLoss = lossPerLot * lots;
    const weights = Array.isArray(input.targetWeights) && input.targetWeights.length === 3
      ? input.targetWeights.map((value) => Math.max(number(value), 0)) : [0.40, 0.35, 0.25];
    const weightTotal = weights.reduce((sum, value) => sum + value, 0) || 1;
    const normalizedWeights = weights.map((value) => value / weightTotal);
    let cumulativeProfit = 0;
    const targetProfits = [signal.tp1, signal.tp2, signal.tp3].map((target, index) => {
      const targetPrice = number(target);
      const conversion = quoteToUsdRate(symbol, targetPrice, input.quoteToUsdRate);
      if (!(conversion > 0)) return NaN;
      const grossFullPosition = Math.abs(targetPrice - entry) * quantity * conversion;
      const targetNotionalPerLot = targetPrice * specification.contractSize * conversion;
      const targetPercentCommissionPerLot = (entryNotionalPerLot + targetNotionalPerLot) / 2 * commissionPercent / 100;
      const targetCostPerLot = priceCostPerLot + commissionPerLot + targetPercentCommissionPerLot;
      const netFullPosition = grossFullPosition - targetCostPerLot * lots;
      const trancheProfit = netFullPosition * normalizedWeights[index];
      cumulativeProfit += trancheProfit;
      return cumulativeProfit;
    });
    if (!targetProfits.every(Number.isFinite)) return { ok: false, error: "quote_conversion_required", specification };

    return {
      ok: true, tradable: true, lots, decimals, specification, allocatedCash, lossBudget,
      quantity, exposureUsd, marginUsed, marginPerLot, marginLots, riskLots, safeMaximumLots,
      stopLoss, targetProfits, targetWeights: normalizedWeights, totalCost: totalCostPerLot * lots,
      totalCostPerLot, commissionPercent, manualWasCapped,
      riskPercentOfAccount: account > 0 ? stopLoss / account * 100 : 0
    };
  }

  return { calculatePosition, defaultSpecification, quoteToUsdRate, tickerOf, validGeometry, entryTimingStatus, resolveTradeAction, conditionalSetupState };
});
