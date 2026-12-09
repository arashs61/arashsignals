'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
const provider = document.querySelector("#provider");
const model = document.querySelector("#model");
const baseLabel = document.querySelector("#baseLabel");
const baseUrl = document.querySelector("#baseUrl");
const servicePreset = document.querySelector("#servicePreset");
const servicePresetLabel = document.querySelector("#servicePresetLabel");
const serviceHint = document.querySelector("#serviceHint");
const defaults = { deepseek: "deepseek-chat", openai: "gpt-4o-mini", openrouter: "openrouter/free", custom: "" };
const serviceAddresses = {
  deepseek: "https://api.deepseek.com",
  openai: "https://api.openai.com/v1",
  openrouter: "https://openrouter.ai/api/v1",
  groq: "https://api.groq.com/openai/v1",
  together: "https://api.together.ai/v1",
  cerebras: "https://api.cerebras.ai/v1",
  custom: ""
};
const serviceNames = {
  groq: "گروک", together: "توگدر", cerebras: "سربراس",
  openai: "اوپن‌ای‌آی", deepseek: "دیپ‌سیک", openrouter: "اوپن‌روتر"
};
const modelList = document.createElement("datalist"); modelList.id = "availableModels"; document.body.append(modelList); model.setAttribute("list", "availableModels");
const modelButton = Object.assign(document.createElement("button"), { type: "button", textContent: "دریافت مدل‌های قابل استفاده" });
modelButton.className = "modelButton"; document.querySelector("#centralForm").insertBefore(modelButton, document.querySelector("#centralForm .primary"));
async function loadAvailableModels() {
  modelButton.disabled = true; modelButton.textContent = "در حال دریافت مدل‌ها…";
  try {
    const response = await fetch("/api/admin/ai-models"); const data = await response.json();
    if (!response.ok) throw new Error(data.error || "model_error");
    modelList.replaceChildren(...data.models.map(id => Object.assign(document.createElement("option"), { value: id })));
    modelButton.textContent = `${data.models.length} مدل دریافت شد؛ داخل کادر مدل انتخاب کنید`;
  } catch (error) {
    const fallback = provider.value === "openai"
      ? ["gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.6-sol", "gpt-5.4-mini", "gpt-5.4-nano", "gpt-5.5", "gpt-5.4", "gpt-4.1", "gpt-4.1-mini", "gpt-4o-mini"]
      : provider.value === "deepseek" ? ["deepseek-chat", "deepseek-reasoner"] : [];
    modelList.replaceChildren(...fallback.map(id => Object.assign(document.createElement("option"), { value: id })));
    const messages = {
      invalid_api_key: "کلید نامعتبر است؛ مدل‌های پیشنهادی نمایش داده شدند",
      authentication_error: "کلید تأیید نشد؛ مدل‌های پیشنهادی نمایش داده شدند",
      permission_denied: "دسترسی سرویس یا کشور رد شد؛ انتخاب دستی فعال است",
      unsupported_country_region_territory: "سرویس این منطقه را نپذیرفت؛ انتخاب دستی فعال است",
      insufficient_quota: "اعتبار حساب کافی نیست؛ انتخاب دستی فعال است",
      provider_rate_or_quota_limit: "سقف مصرف پر شده؛ انتخاب دستی فعال است",
      provider_connection_failed: "اتصال به سرویس برقرار نشد؛ انتخاب دستی فعال است"
    };
    modelButton.textContent = messages[error.message] || "فهرست آنلاین دریافت نشد؛ انتخاب دستی فعال است";
  }
  finally { modelButton.disabled = false; }
}
modelButton.addEventListener("click", loadAvailableModels);
function inferServiceFromModel(value) {
  const name = String(value || "").trim().toLowerCase();
  if (!name) return "";
  if (name.startsWith("groq/") || ["llama-3.1-8b-instant", "llama-3.3-70b-versatile"].includes(name)) return "groq";
  if (name.startsWith("together/")) return "together";
  if (name.startsWith("cerebras/") || name.startsWith("zai-glm-")) return "cerebras";
  if (name.startsWith("deepseek-")) return "deepseek";
  if (name.startsWith("openrouter/") || name.endsWith(":free")) return "openrouter";
  if (/^(gpt-4|o1|o3|o4)-/.test(name)) return "openai";
  return "";
}
function syncCustomService() {
  if (provider.value !== "custom") return;
  const selected = servicePreset.value;
  const detected = selected === "auto" ? inferServiceFromModel(model.value) : selected;
  if (detected && detected !== "manual") {
    baseUrl.value = serviceAddresses[detected] || "";
    baseUrl.readOnly = true;
    serviceHint.textContent = selected === "auto"
      ? `از روی نام مدل، سرویس ${serviceNames[detected]} پیشنهاد شد. در صورت اشتباه، سرویس را دستی انتخاب کنید.`
      : `نشانی رسمی سازگار با ${serviceNames[detected]} انتخاب شد.`;
  } else if (detected === "manual") {
    baseUrl.readOnly = false;
    if (serviceAddresses[servicePreset.dataset.previous] === baseUrl.value) baseUrl.value = "";
    serviceHint.textContent = "نشانی پایه سازگار را وارد کنید؛ مسیر گفت‌وگو به‌صورت خودکار به آن افزوده می‌شود.";
  } else {
    baseUrl.value = "";
    baseUrl.readOnly = true;
    serviceHint.textContent = "نام مدل به‌تنهایی برای تشخیص کافی نیست؛ سرویس را از فهرست انتخاب کنید.";
  }
  servicePreset.dataset.previous = detected;
}
function syncProvider(reset = true) {
  if (reset) model.value = defaults[provider.value];
  const customProvider = provider.value === "custom";
  baseLabel.classList.remove("hidden");
  servicePresetLabel.classList.toggle("hidden", !customProvider);
  serviceHint.classList.toggle("hidden", !customProvider);
  baseUrl.required = customProvider;
  baseLabel.firstChild.textContent = customProvider ? "نشانی سرویس انتخاب‌شده" : "نشانی رسمی سرویس (خودکار)";
  if (customProvider) {
    if (reset) servicePreset.value = "auto";
    syncCustomService();
  } else {
    baseUrl.value = serviceAddresses[provider.value];
    baseUrl.readOnly = true;
  }
}
provider.addEventListener("change", () => syncProvider(true)); syncProvider(true);
servicePreset.addEventListener("change", syncCustomService);
model.addEventListener("input", () => { if (provider.value === "custom" && servicePreset.value === "auto") syncCustomService(); });
fetch("/api/me").then(response => response.json()).then(data => {
  if (!data.user || data.user.role !== "admin") { location.href = "/dashboard"; return; }
  const names = { deepseek: "دیپ‌سیک", openai: "اوپن‌ای‌آی", openrouter: "اوپن‌روتر", custom: "سرویس دلخواه" };
  if (data.central_ai?.configured) {
    provider.value = data.central_ai.provider; model.value = data.central_ai.model || defaults[provider.value]; syncProvider(false);
    document.querySelector('#centralForm input[name="api_key"]').required=false;
  }
  renderExternalAiPolicy(data.central_ai || {});
  const marketProvider = document.querySelector("#marketDataProvider");
  const marketKey = document.querySelector("#marketDataKey");
  marketProvider.value = data.market_data?.provider || "none";
  marketKey.required = marketProvider.value === "twelvedata" && data.market_data?.source !== "environment";
  document.querySelector("#marketDataStatus").textContent = data.market_data?.provider === 'twelvedata'
    ? data.market_data.source === "environment"
      ? "دادهٔ مستقیم طلا و بازار ارز از تنظیمات سرور فعال است و از این صفحه تغییر نمی‌کند."
      : "دادهٔ مستقیم طلا و بازار ارز فعال است."
    : "Twelve Data تنظیم نشده است؛ برای طلا و فارکس این سرویس یا OANDA را فعال کنید.";
  loadOandaSettings(data.market_data || {});
  document.querySelector("#webhookStatus").textContent = data.webhook_configured
    ? data.webhook_secret_source === "environment"
      ? "راز اتصال در تنظیمات سرور تعیین شده است و از این صفحه تغییر نمی‌کند."
      : "راز اتصال ذخیره شده و دریافت سیگنال آماده است."
    : "راز اتصال هنوز تنظیم نشده است؛ سیگنال تریدینگ‌ویو پذیرفته نمی‌شود.";
});
async function postForm(form, url, message, successText) {
  const payload = Object.fromEntries(new FormData(form));
  if (url === "/api/admin/membership" && payload.payment_mode === "dedicated_address" &&
      payload.wallet_address && window.ArashPaymentQR &&
      !window.ArashPaymentQR.validWallet(payload.wallet_address.trim(), payload.network)) {
    payload.wallet_address = "";
  }
  const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  const data = await response.json();
  message.className = response.ok ? "green" : "red";
  const errorMessages = {
    invalid_webhook_secret: "راز اتصال باید بین ۲۴ تا ۲۰۰ نویسه و فقط شامل حروف، عدد، خط تیره یا زیرخط باشد.",
    invalid_api_key: "کلید سرویس معتبر نیست.",
    invalid_provider: "ارائه‌دهنده انتخاب‌شده معتبر نیست.",
    model_required: "نام مدل را وارد کنید.",
    invalid_provider_url: "نشانی سرویس معتبر و امن نیست.",
    invalid_market_data_provider: "منبع داده انتخاب‌شده معتبر نیست.",
    invalid_market_data_key: "کلید منبع داده معتبر نیست.",
    invalid_tron_wallet: "آدرس کیف پول TRC20 معتبر نیست.",
    invalid_ethereum_wallet: "آدرس دریافت Ethereum/ERC20 معتبر نیست.",
    invalid_payment_network: "شبکهٔ پرداخت معتبر نیست.",
    invalid_payment_mode: "روش تشخیص پرداخت معتبر نیست.",
    shared_amount_requires_erc20: "برای آدرس مشترک، شبکهٔ اتریوم ERC20 را انتخاب کنید.",
    invalid_shared_wallet: "یک آدرس عمومی اتریوم معتبر برای دریافت تتر وارد کنید.",
    shared_wallet_waiting_for_previous_invoice: "پرداخت به آدرس مشترک پس از پایان مهلت فاکتورهای قبلی فعال می‌شود.",
    invoice_capacity_unavailable: "ظرفیت صدور فاکتور برای این آدرس تکمیل شده است.",
    invalid_invoice_wallets: "آدرس‌های دریافت با شبکهٔ انتخابی سازگار نیستند؛ در هر خط یک آدرس عمومی معتبر وارد کنید.",
    invoice_addresses_unavailable: "آدرس اختصاصی آزاد وجود ندارد؛ فهرست آدرس‌های دریافت را تکمیل کنید.",
    invalid_membership_amount: "مبلغ عضویت باید بین ۱ تا ۱۰۰٬۰۰۰ تتر باشد.",
    invalid_membership_duration: "مدت دسترسی باید بین ۱ تا ۳۶۵۰ روز باشد.",
    invalid_smtp_config: "تنظیمات SMTP کامل یا معتبر نیست.",
    invalid_complimentary_account_fields: "اطلاعات حساب رایگان کامل نیست؛ ایمیل معتبر، کد دوحرفی کشور، رمز حداقل ۸ نویسه و دلیل اعطا را وارد کنید.",
    invalid_user_account_fields: "اطلاعات حساب معتبر نیست؛ ایمیل، کشور، نام کاربری و رمز جدید را بررسی کنید.",
    account_already_exists: "این نام کاربری یا ایمیل قبلاً ثبت شده است.",
    market_data_managed_by_environment: "کلید داده در تنظیمات سرور تعیین شده و از این صفحه تغییر نمی‌کند.",
    webhook_secret_managed_by_environment: "راز اتصال در تنظیمات سرور تعیین شده و باید از همان‌جا تغییر کند.",
    forbidden: "اجازه انجام این کار را ندارید."
  };
  message.textContent = response.ok ? successText : (errorMessages[data.error] || "ذخیره انجام نشد؛ دوباره تلاش کنید.");
  if (response.ok) form.querySelectorAll('input[type="password"]').forEach(input => input.value = "");
  return response.ok;
}
document.querySelector("#centralForm").addEventListener("submit", async event => {
  event.preventDefault();
  const form=event.currentTarget;
  const ok = await postForm(form, "/api/admin/deepseek-key", document.querySelector("#centralMessage"), "تنظیمات ذخیره شد؛ روشن/خاموش بودن بازبین را در گزینه مستقل زیر مشخص کنید.");
  if (ok) {
    form.elements.api_key.value='';
    form.elements.api_key.required=false;
    const response=await fetch('/api/me');if(response.ok)renderExternalAiPolicy((await response.json()).central_ai || {});
  }
});

function renderExternalAiPolicy(config) {
  const en=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en';
  document.querySelector('#externalAiEnabled').checked=Boolean(config.enabled);
  document.querySelector('#aiStatus').textContent=config.enabled
    ? (en?'AI selector enabled: ':'انتخاب‌گر AI روشن: ')+`${config.provider} · ${config.model}`
    : config.configured
    ? (en?'Settings retained; external reviewer is off. Direct feeds and local ML remain independent.':'تنظیمات حفظ شده؛ انتخاب‌گر AI خاموش است. منابع مستقیم و مدل داخلی مستقل هستند.')
    : (en?'AI selector has no saved key. Local ML does not require an API key.':'انتخاب‌گر AI کلید ذخیره‌شده ندارد. مدل داخلی به کلید API نیاز ندارد.');
  document.querySelector('#externalAiPolicyForm').dataset.enabled=String(Boolean(config.enabled));
}
document.querySelector('#externalAiPolicyForm').addEventListener('submit',async event=>{
  event.preventDefault();
  const form=event.currentTarget,button=form.querySelector('button'),output=document.querySelector('#externalAiPolicyMessage');
  const t=(fa,en)=>(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?en:fa;
  button.disabled=true;
  try {
    const response=await fetch('/api/admin/external-ai-policy',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:document.querySelector('#externalAiEnabled').checked})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error);
    renderExternalAiPolicy(data.config);
    output.textContent=data.config.enabled?t('انتخاب‌گر AI روشن شد. پس از بازکردن دوباره داشبورد، ستاپ‌های قابل بررسی ارسال می‌شوند؛ این دکمه آزمون اتصال یا تأیید سیگنال نیست.','Reviewer enabled. Reopen the dashboard to review eligible setups; this button is not a connection test or signal approval.'):
      t('انتخاب‌گر AI خاموش شد؛ سیگنال جدید صادر نمی‌شود؛ درخواست جدید AI بیرونی ارسال نمی‌شود. مدل داخلی و منابع مستقیم همچنان مستقل کار می‌کنند.','Reviewer disabled; no new external AI requests will be sent. Local ML and direct feeds remain independent.');
  } catch(error) {
    document.querySelector('#externalAiEnabled').checked=form.dataset.enabled==='true';
    output.textContent=error.message==='ai_not_configured'?t('ابتدا ارائه‌دهنده، کلید و مدل را در فرم بالا ذخیره کنید.','First save a provider, key and model in the form above.'):t('ذخیره نشد؛ ورود مدیر و اتصال سایت را بررسی کنید.','Not saved. Check admin login and site connection.');
  } finally {button.disabled=false;}
});
const marketDataProvider = document.querySelector("#marketDataProvider");
const marketDataKey = document.querySelector("#marketDataKey");
marketDataProvider.addEventListener("change", () => {
  marketDataKey.required = marketDataProvider.value === "twelvedata";
  if (marketDataProvider.value === "none") marketDataKey.value = "";
});
document.querySelector("#marketDataForm").addEventListener("submit", async event => {
  event.preventDefault();
  const ok = await postForm(event.currentTarget, "/api/admin/market-data", document.querySelector("#marketDataMessage"), "منبع مستقیم داده ذخیره شد.");
  if (ok) document.querySelector("#marketDataStatus").textContent = marketDataProvider.value === "twelvedata"
    ? "دادهٔ مستقیم طلا و بازار ارز فعال است."
    : "Twelve Data غیرفعال است؛ در صورت تنظیم OANDA، دریافت از آن ادامه دارد.";
});
function loadOandaSettings(config) {
  const form=document.querySelector('#oandaForm');
  form.elements.enabled.checked=Boolean(config.oanda_enabled);
  form.elements.environment.value=config.oanda_environment || 'practice';
  form.elements.token.required=false;
  document.querySelector('#oandaStatus').textContent=config.oanda_enabled ? `OANDA: ${config.oanda_environment}` : 'OANDA: —';
}
document.querySelector('#oandaForm').addEventListener('submit', async event => {
  event.preventDefault();const form=event.currentTarget,button=form.querySelector('button'),message=document.querySelector('#oandaMessage');
  button.disabled=true;
  const en=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en';
  try {
    const response=await fetch('/api/admin/oanda',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:form.elements.enabled.checked,environment:form.elements.environment.value,token:form.elements.token.value.trim()})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error);
    form.elements.token.value='';loadOandaSettings(data.market_data);
    message.className='green';message.textContent=en?'Saved. Connection results appear in the dashboard data panel.':'ذخیره شد؛ نتیجه اتصال در بخش منابع داده داشبورد مشخص می‌شود.';
  }catch(error){message.className='red';message.textContent=error.message==='managed_by_environment'?(en?'Configured on the server; edit it there.':'این اتصال در تنظیمات سرور تعیین شده و باید همان‌جا تغییر کند.'):(en?'Could not save. Check the token and connection.':'ذخیره انجام نشد؛ توکن و اتصال را بررسی کنید.');}
  finally{button.disabled=false;}
});
document.querySelector("#webhookForm").addEventListener("submit", async event => {
  event.preventDefault();
  const ok = await postForm(event.currentTarget, "/api/admin/webhook-secret", document.querySelector("#webhookMessage"), "راز اتصال ذخیره شد؛ همین مقدار را در اندیکاتور تریدینگ‌ویو وارد کنید.");
  if (ok) document.querySelector("#webhookStatus").textContent = "راز اتصال ذخیره شده و دریافت سیگنال آماده است.";
});
document.querySelector("#telegramForm").addEventListener("submit", event => { event.preventDefault(); postForm(event.currentTarget, "/api/admin/telegram", document.querySelector("#telegramMessage"), "ارسال خودکار تلگرام فعال شد."); });
document.querySelector("#userForm").addEventListener("submit", async event => { event.preventDefault(); const ok = await postForm(event.currentTarget, "/api/admin/users", document.querySelector("#userMessage"), "حساب رایگان بدون پرداخت ساخته و فوراً فعال شد."); if (ok) { event.currentTarget.reset(); loadMembershipReport(); } });

async function loadMembershipSettings() {
  const [membershipResponse, smtpResponse] = await Promise.all([fetch('/api/admin/membership'), fetch('/api/admin/smtp')]);
  const membershipData = await membershipResponse.json(), smtpData = await smtpResponse.json();
  if (membershipResponse.ok) {
    const item = membershipData.membership;
    document.querySelector('#membershipNetwork').value = item.network || 'TRC20';
    document.querySelector('#membershipPaymentMode').value = item.payment_mode || 'dedicated_address';
    document.querySelector('#membershipAmount').value = item.amount_usdt;
    document.querySelector('#membershipDuration').value = item.duration_days || 30;
    document.querySelector('#membershipWallet').value = item.wallet_address || '';
    document.querySelector('#invoiceWallets').value = (item.invoice_wallets || []).join('\n');
    document.querySelector('#membershipEnabled').checked = Boolean(item.enabled);
    syncMembershipNetwork();
    renderPaymentPreview(item);
    document.querySelector('#membershipStatus').textContent = item.enabled
      ? `فعال · ${item.amount_usdt} USDT برای ${item.duration_days || 30} روز · شبکه ${item.network || 'TRC20'}` : 'غیرفعال؛ آدرس کیف پول و گزینه فعال‌سازی را تکمیل کنید.';
  }
  if (smtpResponse.ok) {
    const item = smtpData.smtp;
    document.querySelector('#smtpHost').value = item.host || '';
    document.querySelector('#smtpPort').value = item.port || 587;
    document.querySelector('#smtpSecurity').value = item.security || 'starttls';
    document.querySelector('#smtpUsername').value = item.username || '';
    document.querySelector('#smtpSender').value = item.sender || '';
    document.querySelector('#smtpStatus').textContent = item.enabled ? 'ارسال کد فعال‌سازی آماده است.' : 'هنوز تنظیم نشده است.';
  }
}
document.querySelector('#membershipForm').addEventListener('submit', async event => {
  event.preventDefault();
  const ok = await postForm(event.currentTarget, '/api/admin/membership', document.querySelector('#membershipMessage'), 'تنظیمات پرداخت عضویت ذخیره شد.');
  if (ok) loadMembershipSettings();
});
document.querySelector('#smtpForm').addEventListener('submit', async event => {
  event.preventDefault();
  const ok = await postForm(event.currentTarget, '/api/admin/smtp', document.querySelector('#smtpMessage'), 'تنظیمات SMTP ذخیره شد.');
  if (ok) loadMembershipSettings();
});
async function loadMembershipReport() {
  const node = document.querySelector('#membershipReport');
  const response = await fetch('/api/admin/membership-report'), data = await response.json();
  if (!response.ok) { node.textContent = 'گزارش دریافت نشد.'; return; }
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const pending = data.pending.length ? data.pending.map(item => `<tr><td>${esc(item.username)}</td><td dir="ltr">${esc(item.email)}</td><td>${esc(item.country)}</td><td>${item.email_verified ? 'ایمیل تأیید' : 'در انتظار ایمیل'}</td><td>${esc(item.payment_amount)}</td><td>${esc(item.created_at)}</td></tr>`).join('') : '<tr><td colspan="6">موردی وجود ندارد.</td></tr>';
  const paid = data.payments.length ? data.payments.map(item => `<tr><td>${esc(item.username)}</td><td dir="ltr">${esc(item.email)}</td><td>${esc(item.amount_usdt)}</td><td>${esc(item.duration_days)} روز</td><td>${item.access_expires_at ? new Date(item.access_expires_at).toLocaleString('fa-IR') : '—'}</td><td dir="ltr" title="${esc(item.txid)}">${esc(item.txid.slice(0,12))}…${esc(item.txid.slice(-8))}</td><td>${esc(item.created_at)}</td></tr>`).join('') : '<tr><td colspan="7">پرداختی وجود ندارد.</td></tr>';
  const grants = (data.grants || []).length ? data.grants.map(item => `<tr><td>${esc(item.username)}</td><td dir="ltr">${esc(item.email)}</td><td>${esc(item.country)}</td><td>${esc(item.reason)}</td><td>${esc(item.granted_by)}</td><td>${esc(item.created_at)}</td></tr>`).join('') : '<tr><td colspan="6">حساب رایگانی ساخته نشده است.</td></tr>';
  node.innerHTML = `<h3>حساب‌های رایگان مدیر</h3><div class="tableWrap"><table><thead><tr><th>کاربر</th><th>ایمیل</th><th>کشور</th><th>دلیل</th><th>مدیر</th><th>زمان</th></tr></thead><tbody>${grants}</tbody></table></div><h3>در انتظار تکمیل</h3><div class="tableWrap"><table><thead><tr><th>کاربر</th><th>ایمیل</th><th>کشور</th><th>وضعیت</th><th>USDT</th><th>زمان</th></tr></thead><tbody>${pending}</tbody></table></div><h3>پرداخت‌های تأییدشده</h3><div class="tableWrap"><table><thead><tr><th>کاربر</th><th>ایمیل</th><th>مبلغ</th><th>مدت</th><th>انقضا</th><th>TxID</th><th>زمان</th></tr></thead><tbody>${paid}</tbody></table></div>`;
}
document.querySelector('#refreshMembershipReport').addEventListener('click', loadMembershipReport);

let managedUsers = new Map();
const accountDialog = document.querySelector('#accountDialog');
const accountEditForm = document.querySelector('#accountEditForm');
const accountEditMessage = document.querySelector('#accountEditMessage');
const localDateTimeValue = value => {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const pad = number => String(number).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth()+1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
};
async function loadUsers() {
  const node = document.querySelector('#usersReport');
  const response = await fetch('/api/admin/users'), data = await response.json();
  if (!response.ok) { node.textContent = 'فهرست کاربران دریافت نشد.'; return; }
  managedUsers = new Map(data.users.map(item => [String(item.id), item]));
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
  const now = new Date(data.now).getTime();
  const rows = data.users.map(item => {
    const expiry = item.membership_expires_at ? new Date(item.membership_expires_at) : null;
    const expired = item.role !== 'admin' && expiry && expiry.getTime() <= now;
    const access = item.role === 'admin' ? 'بدون محدودیت (مدیر)' : !expiry ? 'بدون تاریخ' : expired
      ? `منقضی · ${expiry.toLocaleString('fa-IR')}` : `معتبر تا ${expiry.toLocaleString('fa-IR')}`;
    const status = !item.active ? 'غیرفعال' : expired ? 'منقضی' : 'فعال';
    const actions = item.role === 'admin' ? 'محافظت‌شده' : `<div class="accountActions"><button type="button" data-edit-user="${item.id}">ویرایش</button><button type="button" class="dangerButton" data-delete-user="${item.id}">حذف</button></div>`;
    return `<tr><td>${esc(item.username)}</td><td>${esc(item.display_name)}</td><td dir="ltr">${esc(item.email)}</td><td>${status}</td><td>${access}</td><td>${esc(item.paid_usdt)} USDT</td><td>${actions}</td></tr>`;
  }).join('');
  node.innerHTML = `<div class="tableWrap"><table><thead><tr><th>نام کاربری</th><th>نام</th><th>ایمیل</th><th>وضعیت</th><th>دسترسی</th><th>پرداخت کل</th><th>عملیات</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
document.querySelector('#usersReport').addEventListener('click', async event => {
  const editButton = event.target.closest('[data-edit-user]');
  const deleteButton = event.target.closest('[data-delete-user]');
  if (editButton) {
    const item = managedUsers.get(editButton.dataset.editUser);
    if (!item) return;
    for (const name of ['id','display_name','username','email','phone','country']) accountEditForm.elements[name].value = item[name] ?? '';
    accountEditForm.elements.membership_expires_at.value = localDateTimeValue(item.membership_expires_at);
    accountEditForm.elements.membership_expires_at.dataset.originalValue = accountEditForm.elements.membership_expires_at.value;
    accountEditForm.elements.active.checked = Boolean(item.active);
    accountEditForm.elements.email_verified.checked = Boolean(item.email_verified);
    accountEditForm.elements.new_password.value = '';
    accountEditMessage.textContent = '';
    accountDialog.showModal();
  }
  if (deleteButton) {
    const item = managedUsers.get(deleteButton.dataset.deleteUser);
    if (!item || !confirm(`حساب ${item.username} و سوابق شخصی آن برای همیشه حذف شود؟`)) return;
    const response = await fetch(`/api/admin/users?id=${encodeURIComponent(item.id)}`, {method:'DELETE'});
    const data = await response.json();
    if (!response.ok) { alert(data.error === 'protected_admin_account' ? 'حساب مدیر قابل حذف نیست.' : 'حذف حساب انجام نشد.'); return; }
    await loadUsers();
  }
});
document.querySelector('#cancelAccountEdit').addEventListener('click', () => accountDialog.close());
function accountEditPayload(form){
  const payload=Object.fromEntries(new FormData(form)),expiry=form.elements.membership_expires_at;
  payload.active=form.elements.active.checked;
  payload.email_verified=form.elements.email_verified.checked;
  // datetime-local omits seconds. An unrelated edit must preserve the server's canonical expiry.
  if(expiry.value===expiry.dataset.originalValue)delete payload.membership_expires_at;
  else payload.membership_expires_at=expiry.value?new Date(expiry.value).toISOString():'';
  return payload;
}
accountEditForm.addEventListener('submit', async event => {
  event.preventDefault();
  const payload = accountEditPayload(accountEditForm);
  const response = await fetch(`/api/admin/users?id=${encodeURIComponent(payload.id)}`, {
    method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)
  });
  const data = await response.json();
  accountEditMessage.className = response.ok ? 'wideField green' : 'wideField red';
  accountEditMessage.textContent = response.ok ? 'تغییرات حساب ذخیره شد.' : ({account_already_exists:'نام کاربری یا ایمیل تکراری است.',invalid_user_account_fields:'اطلاعات حساب معتبر نیست.',protected_admin_account:'حساب مدیر محافظت‌شده است.'}[data.error] || 'ویرایش انجام نشد.');
  if (response.ok) { await loadUsers(); setTimeout(() => accountDialog.close(), 500); }
});
document.querySelector('#refreshUsers').addEventListener('click', loadUsers);
loadMembershipSettings(); loadMembershipReport(); loadUsers();

fetch('/api/admin/workers').then(r=>r.ok?r.json():null).then(data=>{if(!data)return;const section=document.createElement('section');section.className='panel';const title=document.createElement('h2');title.textContent=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'Server workers':'پردازش پس‌زمینه سرور';const text=document.createElement('p');const en=(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en';text.textContent=en?`Analysis: ${data.analysis_running?'running':'stopped'} · Backtest: ${data.backtest_running?'running':'stopped'} · Tracking: ${data.tracker_running?'running':'stopped'} · Markets: ${data.watched_markets}`:`تحلیل: ${data.analysis_running?'فعال':'متوقف'} · Backtest: ${data.backtest_running?'فعال':'متوقف'} · پیگیری: ${data.tracker_running?'فعال':'متوقف'} · تعداد بازار: ${data.watched_markets}`;section.append(title,text);document.querySelector('main').append(section);}).catch(()=>{});

// Server-owned AI decisions; use textContent for model output.
{const host=document.querySelector('#externalAiPolicyForm')?.parentElement;
if(host){const button=document.createElement('button'),output=document.createElement('div');button.type='button';button.textContent='تصمیم‌های AI / AI decisions';output.style.cssText='max-height:400px;overflow:auto;overflow-wrap:anywhere';host.append(button,output);
button.addEventListener('click',async()=>{button.disabled=true;try{const response=await fetch('/api/admin/ai-decisions');if(!response.ok)throw Error('Unable to load');const data=await response.json();output.replaceChildren();const note=document.createElement('p');note.textContent='گزارش تصمیم‌ها؛ این گزارش درصد دقت نیست. / Decision audit, not accuracy.';output.append(note);for(const item of data.items){const p=document.createElement('p');p.textContent=`${new Date(item.time*1000).toLocaleString()} · ${item.symbol} / ${item.timeframe} · ${item.decision||item.state} · ${item.plan||'—'}: ${item.reason}`;output.append(p);}}catch(e){output.textContent='دریافت گزارش ناموفق / Could not load report';}finally{button.disabled=false;}});}}

function syncMembershipNetwork(){
  const network=document.querySelector('#membershipNetwork');
  const shared=document.querySelector('#membershipPaymentMode').value==='shared_amount';
  const wallet=document.querySelector('#membershipWallet');
  if(shared)network.value='ERC20';
  network.querySelector('option[value="TRC20"]').disabled=shared;
  const erc=network.value==='ERC20';
  document.querySelector('#membershipAmount').min=erc?'15':'1';
  document.querySelector('#invoiceWallets').placeholder=erc?'0x…':'T…';
  document.querySelector('#dedicatedWalletFields').classList.toggle('hidden',shared);
  document.querySelector('#sharedWalletFields').classList.toggle('hidden',!shared);
  wallet.required=shared&&document.querySelector('#membershipEnabled').checked;
  if(shared)wallet.pattern='0[xX][0-9a-fA-F]{40}';
  else wallet.removeAttribute('pattern');
}
function renderPaymentPreview(item){
  const box=document.querySelector('#adminPaymentPreview'),network=item.network;
  const wallet=item.payment_mode==='shared_amount'?item.wallet_address:item.invoice_wallets?.[0];
  box.hidden=true;
  if(!window.ArashPaymentQR?.validWallet(wallet,network))return;
  try{
    window.ArashPaymentQR.drawAddress(document.querySelector('#adminPaymentQR'),wallet,network);
    document.querySelector('#adminPaymentWallet').textContent=wallet;
    document.querySelector('#adminPaymentNetwork').textContent=`USDT · ${network==='ERC20'?'Ethereum / ERC20':'Tron / TRC20'}`;
    box.hidden=false;
  }catch(error){box.hidden=true;}
}
for(const id of ['membershipNetwork','membershipPaymentMode','membershipEnabled']){
  document.querySelector('#'+id).addEventListener('change',()=>{
    syncMembershipNetwork();
    document.querySelector('#adminPaymentPreview').hidden=true;
  });
}
