(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.ArashBrokers = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const BROKERS = Object.freeze([
    {
      id: "opo", name: "اوپو فایننس", source: "راهنمای رسمی حساب‌های اوپو فایننس",
      sourceUrl: "https://opofinance.com/fa/aboutopo/faq",
      accounts: [
        { id: "standard", name: "استاندارد", commission: 0, forexSpreadPips: 1.8 },
        { id: "ecn", name: "ای‌سی‌ان", commission: 6, forexSpreadPips: 0.8 },
        { id: "ecn-pro", name: "ای‌سی‌ان پرو", commission: 4, forexSpreadPips: 0 }
      ]
    },
    {
      id: "oanda", name: "اوآندا", source: "راهنمای رسمی اندازه معامله اوآندا",
      sourceUrl: "https://help.oanda.com/uk/en/faqs/minimum-trade-size.htm",
      accounts: [{ id: "mt5", name: "متاتریدر ۵" }, { id: "mt4", name: "متاتریدر ۴" }]
    },
    {
      id: "forexcom", name: "فارکس‌دات‌کام", source: "صفحه رسمی هزینه‌ها و انواع حساب فارکس‌دات‌کام",
      sourceUrl: "https://www.forex.com/en/trading-accounts/",
      accounts: [
        { id: "standard", name: "استاندارد", commission: 0, forexSpreadPips: 1.2 },
        { id: "raw", name: "قیمت‌گذاری خام", commission: 14, forexSpreadPips: 0 }
      ]
    },
    {
      id: "fxcm", name: "اف‌ایکس‌سی‌ام", source: "راهنمای رسمی کمترین اندازه معامله اف‌ایکس‌سی‌ام",
      sourceUrl: "https://www.fxcm.com/markets/help/trading-station-desktop-what-is-the-smallest-trade-i-can-place/",
      accounts: [{ id: "standard", name: "استاندارد", commission: 0, forexSpreadPips: 1.3 }]
    },
    {
      id: "binance", name: "بایننس", source: "راهنمای رسمی مشخصات نمادهای بایننس",
      sourceUrl: "https://developers.binance.com/docs/binance-spot-api-docs/rest-api/general-endpoints#exchange-information",
      accounts: [{ id: "spot", name: "بازار نقدی" }]
    },
    {
      id: "coinbase", name: "کوین‌بیس", source: "راهنمای رسمی محصولات کوین‌بیس",
      sourceUrl: "https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-all-known-trading-pairs",
      accounts: [{ id: "spot", name: "بازار نقدی" }]
    },
    {
      id: "bybit", name: "بای‌بیت", source: "راهنمای رسمی مشخصات نمادهای بای‌بیت",
      sourceUrl: "https://bybit-exchange.github.io/docs/v5/market/instrument",
      accounts: [{ id: "spot", name: "بازار نقدی" }, { id: "derivatives", name: "قرارداد مشتقه" }]
    },
    { id: "custom", name: "کارگزار یا حساب دیگر", accounts: [{ id: "manual", name: "ورود دستی مشخصات" }] }
  ]);

  function broker(id) {
    return BROKERS.find((item) => item.id === id) || BROKERS.at(-1);
  }

  function account(brokerId, accountId) {
    const selectedBroker = broker(brokerId);
    return selectedBroker.accounts.find((item) => item.id === accountId) || selectedBroker.accounts[0];
  }

  function tickerOf(symbol) {
    return String(symbol || "").toUpperCase().split(":").pop();
  }

  function assetClass(symbol) {
    const ticker = tickerOf(symbol);
    if (["XAUUSD", "XAGUSD"].includes(ticker)) return ticker === "XAUUSD" ? "gold" : "silver";
    if (/^(BTC|ETH|SOL|XRP|DOGE|ADA|BNB)USD(T)?$/.test(ticker)) return "crypto";
    if (/^[A-Z]{6}$/.test(ticker)) return "forex";
    if (/OIL/.test(ticker)) return "commodity";
    if (["NDX", "SPX"].includes(ticker)) return "index";
    return "other";
  }

  function pipSize(symbol) {
    const ticker = tickerOf(symbol);
    if (!/^[A-Z]{6}$/.test(ticker)) return NaN;
    return ticker.endsWith("JPY") ? 0.01 : 0.0001;
  }

  function normaliseDefaults(defaults = {}) {
    return {
      contractSize: Math.max(Number(defaults.contractSize) || 1, 0.000001),
      minLot: Math.max(Number(defaults.minLot) || 0.01, 0.000001),
      step: Math.max(Number(defaults.step) || Number(defaults.minLot) || 0.01, 0.000001),
      maxLot: Math.max(Number(defaults.maxLot) || 100, 0.000001)
    };
  }

  function estimatedSpread(kind, symbol, forexPips = 1.5) {
    if (kind === "forex") return forexPips * pipSize(symbol);
    return { gold: 0.3, silver: 0.03, commodity: 0.05, index: 1, crypto: 0 }[kind] ?? 0;
  }

  function automaticQuoteRate(symbol) {
    const ticker = tickerOf(symbol);
    return ticker.endsWith("USD") || ticker.endsWith("USDT") ? 1 : 0;
  }

  function cryptoMinimum(symbol) {
    const ticker = tickerOf(symbol).replace(/USDT?$/, "");
    return { BTC: 0.00001, ETH: 0.0001, SOL: 0.001, XRP: 1, DOGE: 1, ADA: 1, BNB: 0.001 }[ticker] || 0.001;
  }

  function recommendation(brokerId, accountId, symbol, defaults) {
    const selectedBroker = broker(brokerId);
    const selectedAccount = account(brokerId, accountId);
    const kind = assetClass(symbol);
    const values = normaliseDefaults(defaults);
    const accountSpreadPips = Number(selectedAccount.forexSpreadPips);
    const result = {
      broker: selectedBroker, account: selectedAccount, ...values,
      spread: estimatedSpread(kind, symbol, Number.isFinite(accountSpreadPips) ? accountSpreadPips : 1.5),
      slippage: 0, commission: Number(selectedAccount.commission) || 0,
      commissionPercent: 0,
      quoteRate: automaticQuoteRate(symbol), leverage: null,
      status: "همه مقادیر پایه بر اساس کارگزار، نوع حساب و نماد انتخابی خودکار وارد شد. اختلاف قیمت، Slippage و محدودیت حجم شناورند و باید پیش از معامله با پنل حساب تطبیق داده شوند.",
      completeness: brokerId === "custom" ? "manual" : "estimated"
    };

    if (brokerId === "opo") {
      result.leverage = 100;
      result.status = "اندازه قرارداد، محدودیت حجم، Leverage پایه، کمیسیون و اختلاف پایه حساب اوپو خودکار وارد شد. اختلاف و Leverage لحظه‌ای را پیش از معامله با پنل اوپو تطبیق دهید.";
    } else if (brokerId === "oanda") {
      if (accountId === "mt5") {
        if (["gold", "silver"].includes(kind)) result.minLot = result.step = 0.001;
        else if (["forex", "commodity", "index"].includes(kind)) result.minLot = result.step = 0.01;
      } else if (["forex", "gold", "silver", "commodity"].includes(kind)) {
        result.minLot = result.step = 0.01;
      }
      result.status = "اندازه قرارداد و حداقل حجم بر اساس نماد و سکوی اوآندا خودکار وارد شد؛ هزینه‌های شناور برآورد اولیه‌اند و باید با پنل حساب بررسی شوند.";
    } else if (brokerId === "forexcom") {
      result.status = accountId === "raw"
        ? "اختلاف پایه حساب خام و کارمزد رفت‌وبرگشت پایه برای یک لات استاندارد خودکار وارد شد؛ مبلغ واقعی با ارزش دلاری معامله تغییر می‌کند."
        : "اندازه قرارداد، محدودیت حجم و اختلاف پایه حساب استاندارد خودکار وارد شد؛ اختلاف لحظه‌ای را در پنل حساب بررسی کنید.";
    } else if (brokerId === "fxcm") {
      result.minLot = result.step = kind === "forex" ? 0.01 : result.minLot;
      result.status = "اندازه قرارداد و کمترین حجم بر اساس راهنمای اف‌ایکس‌سی‌ام خودکار وارد شد؛ اختلاف و Slippage، برآورد اولیه هستند.";
    } else if (["binance", "coinbase", "bybit"].includes(brokerId) && kind === "crypto") {
      result.contractSize = 1;
      result.minLot = result.step = cryptoMinimum(symbol);
      result.maxLot = Math.max(result.maxLot, result.minLot);
      if (brokerId === "binance") result.commissionPercent = 0.20;
      else if (brokerId === "bybit") result.commissionPercent = accountId === "derivatives" ? 0.11 : 0.20;
      else result.commissionPercent = null;
      result.status = result.commissionPercent == null
        ? "اندازه واحد و کمترین مقدار نماد خودکار وارد شد. نرخ کارمزد کوین‌بیس به سطح حساب و نوع سفارش وابسته است؛ درصد رفت‌وبرگشت را از پیش‌نمایش سفارش حساب خود وارد کنید."
        : "اندازه واحد، کمترین مقدار و نرخ پایه رفت‌وبرگشت خودکار وارد شد. نرخ واقعی به سطح کاربری، منطقه و نوع سفارش وابسته است و باید با صفحه کارمزد همان حساب تطبیق داده شود.";
    } else if (brokerId === "custom") {
      result.spread = result.commission = null;
      result.quoteRate = null;
      result.status = "برای کارگزار دلخواه، مشخصات نماد را از پنل حساب خود وارد کنید.";
    }
    return result;
  }

  function brokerForSource(source) {
    const map = { OANDA: "oanda", FOREXCOM: "forexcom", FXCM: "fxcm", BINANCE: "binance", COINBASE: "coinbase", BYBIT: "bybit" };
    return map[String(source || "").toUpperCase()] || "";
  }

  return { BROKERS, broker, account, assetClass, pipSize, recommendation, brokerForSource };
});
