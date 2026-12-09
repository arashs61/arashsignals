/* Keep broker/account selection usable while the calculation app starts. */
(function (root, factory) {
  var api = factory(root);
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.ArashBrokerPicker = api;
})(typeof window !== "undefined" ? window : typeof globalThis !== "undefined" ? globalThis : this, function (root) {
  "use strict";

  var document = root.document;
  var controls = null;
  var initialized = false;
  var earlyHandler = null;
  var calculatorReady = false;
  var validAccounts = false;
  var startupTimer = null;

  function clearStartupTimer() {
    if (startupTimer !== null && typeof root.clearTimeout === "function") root.clearTimeout(startupTimer);
    startupTimer = null;
  }

  function failureMessage(missingCatalogue) {
    var english = document && document.documentElement && document.documentElement.lang === "en";
    if (missingCatalogue) return english
      ? "The broker catalogue did not load. Reload the page."
      : "فهرست کامل کارگزاران بارگیری نشد؛ صفحه را دوباره بارگذاری کنید.";
    return english
      ? "The calculation tools did not finish loading. Reload the page."
      : "بارگذاری ابزار محاسبه کامل نشد؛ صفحه را دوباره بارگذاری کنید.";
  }

  function itemsValid(items) {
    if (!Array.isArray(items) || !items.length) return false;
    var seen = Object.create(null);
    return items.every(function (item) {
      if (!item || typeof item.id !== "string" || !item.id.trim() ||
          typeof item.name !== "string" || !item.name.trim() || seen[item.id]) return false;
      seen[item.id] = true;
      return true;
    });
  }

  function optionsOf(select) {
    return Array.prototype.slice.call(select.options || []);
  }

  function fillSelect(select, items, preferred) {
    if (!select) return false;
    var previous = optionsOf(select);
    var selected = preferred || select.value;
    while (select.firstChild) select.removeChild(select.firstChild);
    if (!itemsValid(items)) {
      select.disabled = true;
      return false;
    }
    var owner = select.ownerDocument || document;
    items.forEach(function (item) {
      var option = owner.createElement("option");
      var old = previous.find(function (entry) { return entry.value === item.id; });
      option.value = item.id;
      option.textContent = item.name;
      if (item.accounts) option.setAttribute("data-accounts", JSON.stringify(item.accounts));
      ["fa", "en"].forEach(function (language) {
        var label = item[language] || (old && old.getAttribute("data-" + language));
        if (label) option.setAttribute("data-" + language, label);
      });
      select.appendChild(option);
    });
    select.value = items.some(function (item) { return item.id === selected; }) ? selected : items[0].id;
    select.disabled = false;
    return true;
  }

  function locateControls() {
    if (!document) return null;
    var nodes = {
      broker: document.getElementById("brokerProfile"),
      account: document.getElementById("brokerAccount"),
      apply: document.getElementById("applyBrokerProfile"),
      status: document.getElementById("brokerProfileStatus")
    };
    return nodes.broker && nodes.account && nodes.apply && nodes.status ? nodes : null;
  }

  function catalogue() {
    var entries = root.ArashBrokers && root.ArashBrokers.BROKERS;
    return itemsValid(entries) ? entries : null;
  }

  function selectedAccounts() {
    var entries = catalogue();
    var broker = entries && entries.find(function (item) { return item.id === controls.broker.value; });
    if (broker && itemsValid(broker.accounts)) return broker.accounts;
    var option = optionsOf(controls.broker).find(function (item) { return item.value === controls.broker.value; });
    if (!option) return null;
    try {
      var accounts = JSON.parse(option.getAttribute("data-accounts") || "null");
      return itemsValid(accounts) ? accounts : null;
    } catch (_) {
      return null;
    }
  }

  function linkEarly() {
    if (earlyHandler || !controls) return;
    earlyHandler = function () { populateAccounts(controls.account.value); };
    controls.broker.addEventListener("change", earlyHandler);
  }

  function showFailure(missingCatalogue) {
    clearStartupTimer();
    calculatorReady = false;
    controls = controls || locateControls();
    if (!controls) return false;
    controls.apply.disabled = true;
    controls.status.textContent = failureMessage(missingCatalogue);
    controls.status.className = "brokerProfileStatus warning";
    linkEarly();
    return false;
  }

  function fail() { return showFailure(false); }

  function populateAccounts(preferred) {
    if (!controls && !initialize()) return false;
    validAccounts = fillSelect(controls.account, selectedAccounts(), preferred);
    if (!validAccounts) return fail();
    return true;
  }

  function initialize() {
    if (initialized) return validAccounts;
    controls = locateControls();
    if (!controls) return false;
    initialized = true;
    controls.apply.disabled = true;
    var entries = catalogue();
    if (entries) fillSelect(controls.broker, entries, controls.broker.value);
    linkEarly();
    if (typeof root.setTimeout === "function") startupTimer = root.setTimeout(fail, 30000);
    return populateAccounts(controls.account.value);
  }

  function ready() {
    if (!initialized && !initialize()) return false;
    if (!catalogue()) return showFailure(true);
    var accounts = controls && selectedAccounts();
    if (!controls || !itemsValid(accounts) || !validAccounts ||
        !accounts.some(function (item) { return item.id === controls.account.value; })) return fail();
    clearStartupTimer();
    calculatorReady = true;
    if (earlyHandler) controls.broker.removeEventListener("change", earlyHandler);
    earlyHandler = null;
    controls.apply.disabled = false;
    return true;
  }

  var api = {
    initialize: initialize, populateAccounts: populateAccounts, fillSelect: fillSelect,
    ready: ready, fail: fail, isReady: function () { return calculatorReady; }
  };
  if (document && !initialize() && !initialized && document.readyState === "loading") {
    var onReady = function () {
      document.removeEventListener("DOMContentLoaded", onReady);
      initialize();
    };
    document.addEventListener("DOMContentLoaded", onReady);
  }
  return api;
});
