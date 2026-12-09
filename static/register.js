'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
// Invoice-derived payment presentation. No public QR service or payment URI.
const paymentQR=typeof module==='object'&&module.exports?require('./payment-qr.js'):globalThis.ArashPaymentQR;
function normalisePaymentInvoice(invoice, now=Date.now()){
  if(!invoice||typeof invoice!=='object')throw new Error('invalid_payment_invoice');
  const network=invoice.network??'TRC20';
  const mode=invoice.payment_mode??'dedicated_address';
  const wallet=invoice.wallet_address;
  if(!['dedicated_address','shared_amount'].includes(mode)||(mode==='shared_amount'&&network!=='ERC20'))throw new Error('invalid_payment_invoice');
  const validWallet=network==='ERC20'?typeof wallet==='string'&&/^0x[0-9a-fA-F]{40}$/.test(wallet)&&!/^0x0{40}$/i.test(wallet):network==='TRC20'&&typeof wallet==='string'&&/^T[1-9A-HJ-NP-Za-km-z]{33}$/.test(wallet);
  const contract=network==='ERC20'?'0xdac17f958d2ee523a2206206994597c13d831ec7':'TR7NHqjeKQxGTCi8q8ZY4pL8otgjLj6t';
  if(!validWallet||invoice.enabled===false||(invoice.payment_asset!==undefined&&invoice.payment_asset!=='USDT')||
    (invoice.usdt_contract!==undefined&&(network==='ERC20'?String(invoice.usdt_contract).toLowerCase()!==contract:invoice.usdt_contract!==contract))||
    (invoice.chain_id!==undefined&&(network==='ERC20'?invoice.chain_id!==1:invoice.chain_id!==null))||
    (invoice.token_decimals!==undefined&&invoice.token_decimals!==6))throw new Error('invalid_payment_invoice');
  const amount=Number(invoice.amount_usdt),duration=Number(invoice.duration_days),minimum=Number(invoice.minimum_payment_usdt??(network==='ERC20'?15:1));
  const confirmations=invoice.required_confirmations??(network==='ERC20'?12:null),expires=Date.parse(invoice.expires_at);
  if(!Number.isFinite(amount)||amount<=0||!Number.isFinite(minimum)||minimum<=0||amount<minimum||
     (network==='ERC20'&&minimum<15)||!Number.isInteger(duration)||duration<=0||
     (confirmations!==null&&(!Number.isInteger(confirmations)||confirmations<1))||!Number.isFinite(expires))throw new Error('invalid_payment_invoice');
  const amountText=mode==='shared_amount'?invoice.amount_usdt_text:String(amount);
  if(mode==='shared_amount'&&(typeof amountText!=='string'||!/^\d+(?:\.\d{1,6})?$/.test(amountText)||Number(amountText)!==amount))throw new Error('invalid_payment_invoice');
  if(expires<=now)throw new Error('invoice_expired');
  return Object.freeze({...invoice,network,payment_mode:mode,wallet_address:wallet,amount_usdt:amount,amount_usdt_text:amountText,duration_days:duration,minimum_payment_usdt:minimum,required_confirmations:confirmations,expires_at:new Date(expires).toISOString()});
}
function validPaymentTxid(value,network){
  return typeof value==='string'&&(network==='ERC20'?/^(?:0x)?[0-9a-fA-F]{64}$/.test(value.trim()):network==='TRC20'&&/^[0-9a-fA-F]{64}$/.test(value.trim()));
}
function canonicalPaymentTxid(value,network){
  if(!validPaymentTxid(value,network))throw new Error('invalid_transaction_id');
  const text=value.trim();return network==='ERC20'?'0x'+text.replace(/^0x/,'').toLowerCase():text.toLowerCase();
}
function createPaymentQR(invoice,encoder=globalThis.qrcode){
  const checked=normalisePaymentInvoice(invoice);
  if(!paymentQR)throw new Error('qr_unavailable');
  return paymentQR.createAddress(checked.wallet_address,checked.network,encoder);
}
function drawPaymentQR(invoice,canvas,encoder=globalThis.qrcode){
  const checked=normalisePaymentInvoice(invoice);
  if(!paymentQR)throw new Error('qr_unavailable');
  return paymentQR.drawAddress(canvas,checked.wallet_address,checked.network,encoder);
}
async function copyPaymentValue(value,input,navigation,doc){
  input.value=value;
  try{if(navigation?.clipboard?.writeText){await navigation.clipboard.writeText(value);return true;}}catch(_error){}
  input.focus();input.select();input.setSelectionRange(0,value.length);
  try{if(doc.execCommand('copy'))return true;}catch(_error){}
  return false;
}
async function copyPaymentWallet(invoice,input,navigation=globalThis.navigator,doc=globalThis.document){
  return copyPaymentValue(normalisePaymentInvoice(invoice).wallet_address,input,navigation,doc);
}
async function copyPaymentAmount(invoice,input,navigation=globalThis.navigator,doc=globalThis.document){
  const checked=normalisePaymentInvoice(invoice);
  if(checked.payment_mode!=='shared_amount')throw new Error('invalid_payment_invoice');
  return copyPaymentValue(checked.amount_usdt_text,input,navigation,doc);
}
if(typeof module==='object'&&module.exports)module.exports={normalisePaymentInvoice,validPaymentTxid,canonicalPaymentTxid,createPaymentQR,drawPaymentQR,copyPaymentWallet,copyPaymentAmount};

if(typeof document!=='undefined'){
const detailsForm=document.querySelector('#detailsForm'),verifyForm=document.querySelector('#verifyForm'),paymentForm=document.querySelector('#paymentForm'),message=document.querySelector('#registrationMessage');
let registrationEmail='',membership=null,registrationAvailability='',paymentPending=false;
const countries={IR:'ایران / Iran',NL:'هلند / Netherlands',AZ:'آذربایجان / Azerbaijan',AE:'امارات / UAE',TR:'ترکیه / Türkiye',DE:'آلمان / Germany',FR:'فرانسه / France',GB:'بریتانیا / United Kingdom',US:'آمریکا / United States',CA:'کانادا / Canada',AU:'استرالیا / Australia',AT:'اتریش / Austria',BE:'بلژیک / Belgium',CH:'سوئیس / Switzerland',SE:'سوئد / Sweden',NO:'نروژ / Norway',DK:'دانمارک / Denmark',FI:'فنلاند / Finland',ES:'اسپانیا / Spain',IT:'ایتالیا / Italy',PT:'پرتغال / Portugal',PL:'لهستان / Poland',CZ:'جمهوری چک / Czechia',GR:'یونان / Greece',CY:'قبرس / Cyprus',GE:'گرجستان / Georgia',AM:'ارمنستان / Armenia',IQ:'عراق / Iraq',QA:'قطر / Qatar',KW:'کویت / Kuwait',SA:'عربستان / Saudi Arabia',IN:'هند / India',PK:'پاکستان / Pakistan',CN:'چین / China',JP:'ژاپن / Japan',KR:'کره جنوبی / South Korea',SG:'سنگاپور / Singapore',MY:'مالزی / Malaysia',TH:'تایلند / Thailand',ID:'اندونزی / Indonesia',BR:'برزیل / Brazil',MX:'مکزیک / Mexico',AR:'آرژانتین / Argentina',ZA:'آفریقای جنوبی / South Africa',ZZ:'سایر / Other'};
const country=document.querySelector('#country');Object.entries(countries).forEach(([value,text])=>country.add(new Option(text,value)));country.value='IR';
const faErrors={registration_rate_limit:'تعداد درخواست زیاد است؛ کمی بعد دوباره تلاش کنید.',registration_email_unavailable:'ارسال ایمیل هنوز توسط مدیر تنظیم نشده است.',membership_payment_not_configured:'آدرس کیف پول یا پرداخت عضویت هنوز توسط مدیر فعال نشده است.',invalid_registration_fields:'اطلاعات فرم کامل یا معتبر نیست؛ رمزها و پذیرش شرایط را بررسی کنید.',account_already_exists:'این نام کاربری یا ایمیل قبلاً استفاده شده است.',activation_code_wait:'برای ارسال کد جدید حداقل یک دقیقه صبر کنید.',activation_email_failed:'ارسال ایمیل انجام نشد؛ تنظیمات SMTP باید بررسی شود.',registration_not_found:'درخواست ثبت‌نام پیدا نشد؛ دوباره از مرحله اول شروع کنید.',activation_attempts_exceeded:'تعداد تلاش کد بیش از حد مجاز است؛ ثبت‌نام را دوباره شروع کنید.',activation_code_expired:'کد منقضی شده است؛ ثبت‌نام را دوباره شروع کنید.',activation_code_invalid:'کد فعال‌سازی صحیح نیست.',invalid_transaction_id:'TxID با فرمت شبکهٔ همین سفارش مطابقت ندارد.',email_not_verified:'ابتدا ایمیل را تأیید کنید.',transaction_already_used:'این تراکنش قبلاً برای ساخت حساب استفاده شده است.',payment_not_confirmed:'پرداخت تأییدشده با مقصد و مبلغ موردنیاز پیدا نشد؛ پس از تأیید شبکه دوباره امتحان کنید.',tron_service_error:'سرویس Tron پاسخ معتبر نداد؛ کمی بعد دوباره تلاش کنید.',tron_service_unavailable:'ارتباط با شبکه Tron برقرار نشد؛ کمی بعد تلاش کنید.'};
Object.assign(faErrors,{registration_session_required:'ثبت‌نام را در همین مرورگر از ابتدا باز کنید تا کد تازه بگیرید.',registration_identity_conflict:'درخواست قبلی با این مشخصات وجود دارد؛ اطلاعات و رمز قبلی را وارد کنید یا با مدیر تماس بگیرید.',invoice_addresses_unavailable:'آدرس اختصاصی آزاد نیست؛ مدیر باید آدرس‌های دریافت بیشتری اضافه کند.',invoice_expired:'مهلت پرداخت تمام شده؛ به این آدرس وجه جدید نفرستید. اگر قبلاً پرداخت کرده‌اید با مدیر تماس بگیرید.',payment_outside_invoice_window:'زمان پرداخت خارج از مهلت این سفارش است؛ با مدیر تماس بگیرید.'});
const enErrors={registration_rate_limit:'Too many requests. Please try again later.',registration_email_unavailable:'Email delivery is not configured by the administrator.',membership_payment_not_configured:'Membership wallet/payment is not enabled yet.',invalid_registration_fields:'Please check all fields, matching passwords, and terms acceptance.',account_already_exists:'This username or email is already in use.',activation_code_wait:'Wait at least one minute before requesting another code.',activation_email_failed:'The activation email could not be sent. SMTP settings need attention.',registration_not_found:'Registration request not found. Start again.',activation_attempts_exceeded:'Too many code attempts. Start registration again.',activation_code_expired:'The code expired. Start registration again.',activation_code_invalid:'The activation code is incorrect.',invalid_transaction_id:'TxID does not match this invoice network.',email_not_verified:'Verify your email first.',transaction_already_used:'This transaction has already been used.',payment_not_confirmed:'No confirmed payment matching the required wallet and amount was found.',tron_service_error:'The Tron service returned an error. Try again later.',tron_service_unavailable:'Could not connect to Tron. Try again later.'};
Object.assign(enErrors,{registration_session_required:'Restart registration in this browser to receive a new code.',registration_identity_conflict:'An existing request uses these details. Use the original details and password or contact the admin.',invoice_addresses_unavailable:'No dedicated receiving address is available. Contact the admin.',invoice_expired:'The payment window expired. Do not send a new payment. Contact the admin if already paid.',payment_outside_invoice_window:'The payment falls outside this invoice window. Contact the admin.'});
const lang=()=>(globalThis.ArashStorage?.local || localStorage).getItem('arash-language')==='en'?'en':'fa';
Object.assign(faErrors,{invalid_payment_invoice:'مشخصات سفارش پرداخت معتبر نیست؛ وجهی ارسال نکنید و با پشتیبانی تماس بگیرید.',payment_pending_confirmations:'پرداخت هنوز تأیید نهایی نشده است؛ منتظر تأییدهای شبکه بمانید و دوباره بررسی کنید.',payment_service_unavailable:'بررسی شبکه موقتاً در دسترس نیست؛ دوباره پرداخت نکنید و کمی بعد همین TxID را بررسی کنید.'});
Object.assign(enErrors,{invalid_payment_invoice:'Payment invoice details are invalid. Do not send funds; contact support.',payment_pending_confirmations:'Payment is still pending. Wait for network confirmations and check again.',payment_service_unavailable:'Network verification is temporarily unavailable. Do not pay again; check the same TxID later.'});
Object.assign(faErrors,{invalid_invoice_payment_context:'مشخصات پرداخت این سفارش قابل تأیید نیست؛ وجه جدید نفرستید و با پشتیبانی تماس بگیرید.',invoice_payment_context_changed:'مشخصات پرداخت سفارش تغییر کرده است؛ وجه جدید نفرستید و با پشتیبانی تماس بگیرید.'});
Object.assign(enErrors,{invalid_invoice_payment_context:'This invoice payment context cannot be verified. Do not send a new payment; contact support.',invoice_payment_context_changed:'The invoice payment context changed. Do not send a new payment; contact support.'});
Object.assign(faErrors,{invoice_expired:'مهلت سفارش قبلی تمام شده و ارسال کد تازه آن را تمدید نمی‌کند. برای ادامهٔ ثبت‌نام با پشتیبانی تماس بگیرید؛ چه پرداخت کرده باشید و چه نکرده باشید. وجه جدید نفرستید؛ اگر پرداخت کرده‌اید همان TxID را برای بررسی نگه دارید.',registration_payment_review_required:'سفارش قبلی به بررسی پشتیبانی نیاز دارد؛ دوباره پرداخت نکنید. اگر پرداخت کرده‌اید همان TxID را نگه دارید.'});
Object.assign(enErrors,{invoice_expired:'The previous invoice expired; another email code cannot extend it. Contact support to continue registration, whether you have paid or not. Do not send another payment; keep the same TxID if you already paid.',registration_payment_review_required:'The previous invoice requires support review. Do not pay again; keep the same TxID if already paid.'});
Object.assign(faErrors,{
  shared_wallet_waiting_for_previous_invoice:'ثبت‌نام جدید پس از پایان مهلت سفارش قبلی باز می‌شود. اگر فاکتور داری، با همان مشخصات می‌توانی ادامه بدهی.',
  invoice_capacity_unavailable:'ظرفیت صدور فاکتور تکمیل است. اگر فاکتور داری، با همان مشخصات می‌توانی ادامه بدهی.',
  payment_exact_amount_required:'مبلغ رسیده با مبلغ دقیق فاکتور برابر نیست. همان TxID را نگه دارید و پیش از پرداخت دوباره با پشتیبانی تماس بگیرید.'
});
Object.assign(enErrors,{
  shared_wallet_waiting_for_previous_invoice:'New registrations reopen after the previous invoice expires. You can resume an existing invoice with the same details.',
  invoice_capacity_unavailable:'Invoice capacity is currently full. You can resume an existing invoice with the same details.',
  payment_exact_amount_required:'The amount received differs from the exact invoice amount. Keep the TxID and contact support before sending another payment.'
});
function renderPaymentInvoice(){
  const english=lang()==='en',walletInput=document.querySelector('#walletAddress'),submit=document.querySelector('#confirmPayment'),copy=document.querySelector('#copyWallet'),download=document.querySelector('#downloadWalletQR'),canvas=document.querySelector('#walletQR');
  const amountLabel=document.querySelector('#paymentAmount'),amountField=document.querySelector('#exactPaymentAmount');
  const amountBox=document.querySelector('#paymentAmountCopy'),amountButton=document.querySelector('#copyAmount');
  try{
    const invoice=normalisePaymentInvoice(membership),ethereum=invoice.network==='ERC20',shared=invoice.payment_mode==='shared_amount';
    amountLabel.textContent=`${invoice.amount_usdt_text} USDT`;
    amountLabel.classList.toggle('hidden',shared);
    amountBox.classList.toggle('hidden',!shared);
    amountField.value=shared?invoice.amount_usdt_text:'';
    amountField.setAttribute('aria-label',english?'Exact invoice amount in USDT':'مبلغ دقیق سفارش به تتر');
    amountButton.disabled=!shared;
    document.querySelector('#paymentDuration').textContent=english?`${invoice.duration_days} days`:`${invoice.duration_days} روز`;
    document.querySelector('#paymentNetwork').textContent=ethereum?'USDT · Ethereum (ERC20)':'USDT · Tron (TRC20)';
    document.querySelector('#paymentNetworkWarning').textContent=ethereum?(english?'Send USDT on Ethereum (ERC20) to this invoice address only. Other networks or assets are not accepted. A self-custody sending wallet needs ETH for the network fee; exchanges apply their own withdrawal fee.':'فقط USDT روی Ethereum (ERC20) به آدرس همین سفارش ارسال کنید. ارز یا شبکهٔ دیگر پذیرفته نیست. انتقال از کیف پول شخصی به ETH برای کارمزد نیاز دارد؛ در صرافی، کارمزد برداشت را بررسی کنید.'):(english?'Send USDT on Tron (TRC20) to this invoice address only. Other networks or assets are not accepted.':'فقط USDT روی Tron (TRC20) به آدرس همین سفارش ارسال کنید. ارز یا شبکهٔ دیگر پذیرفته نیست.');
    document.querySelector('#paymentMinimum').textContent=shared
      ? (english?`Exactly ${invoice.amount_usdt_text} USDT must reach the wallet. If the exchange deducts a fee, set the withdrawal amount so the recipient receives this exact amount. Check every decimal digit before sending.`:`باید دقیقاً ${invoice.amount_usdt_text} USDT به کیف پول برسد. اگر صرافی کارمزد را کسر می‌کند، مبلغ برداشت را طوری تنظیم کنید که دریافتی دقیقاً همین عدد باشد. پیش از ارسال همهٔ رقم‌های اعشار را بررسی کنید.`)
      : (english?`The full invoice amount (${invoice.amount_usdt} USDT) must arrive. The destination deposit minimum is ${invoice.minimum_payment_usdt} USDT. Network/withdrawal fees are separate.`:`مبلغ کامل صورتحساب (${invoice.amount_usdt} USDT) باید به مقصد برسد. حداقل واریز این مقصد ${invoice.minimum_payment_usdt} USDT است. کارمزد شبکه یا برداشت جداست.`);
    document.querySelector('#paymentConfirmations').textContent=invoice.required_confirmations?(english?`Activation requires at least ${invoice.required_confirmations} network confirmations.`:`فعال‌سازی به حداقل ${invoice.required_confirmations} تأیید شبکه نیاز دارد.`):(english?'Activation follows confirmed network verification.':'فعال‌سازی پس از بررسی پرداخت تأییدشدهٔ شبکه انجام می‌شود.');
    document.querySelector('#invoiceExpires').textContent=(english?'Invoice payment deadline: ':'مهلت پرداخت این سفارش: ')+new Date(invoice.expires_at).toLocaleString(english?'en-GB':'fa-IR');
    document.querySelector('#walletQRHint').textContent=english?'QR contains this wallet address only. Select the USDT network above and enter the invoice amount in your wallet.':'QR فقط آدرس همین کیف پول را دارد. شبکهٔ USDT بالا را انتخاب و مبلغ سفارش را در کیف پول وارد کنید.';
    walletInput.value=invoice.wallet_address;walletInput.setAttribute('aria-label',english?'This invoice destination wallet':'آدرس کیف پول مقصد همین سفارش');canvas.setAttribute('aria-label',english?'This invoice wallet QR code':'کد QR کیف پول همین سفارش');copy.disabled=false;submit.disabled=paymentPending;
    const txid=paymentForm.querySelector('[name="txid"]');txid.minLength=64;txid.maxLength=ethereum?66:64;txid.pattern=ethereum?'(?:0x)?[0-9a-fA-F]{64}':'[0-9a-fA-F]{64}';txid.placeholder=ethereum?'0x… (64 hex digits)':'64 hex digits';
    document.querySelector('#txidHint').textContent=ethereum?(english?'Ethereum transaction hash: 0x followed by 64 hexadecimal characters (bare 64 characters are also accepted).':'هش تراکنش Ethereum: پیشوند 0x و ۶۴ نویسهٔ هگزادسیمال؛ فرمت ۶۴ نویسه بدون پیشوند نیز پذیرفته است.'):(english?'Tron TxID: exactly 64 hexadecimal characters.':'TxID شبکهٔ Tron: دقیقاً ۶۴ نویسهٔ هگزادسیمال.');
    try{drawPaymentQR(invoice,canvas);canvas.hidden=false;download.disabled=false;document.querySelector('#qrUnavailable').textContent='';}
    catch(_error){canvas.hidden=true;download.disabled=true;document.querySelector('#qrUnavailable').textContent=english?'QR could not be generated. Copy the address above instead.':'ساخت QR ممکن نشد؛ آدرس بالا را کپی کنید.';}
    return true;
  }catch(error){
    walletInput.value='';copy.disabled=true;download.disabled=true;submit.disabled=true;canvas.hidden=true;
    amountField.value='';amountButton.disabled=true;amountBox.classList.add('hidden');
    amountLabel.textContent='—';amountLabel.classList.remove('hidden');
    document.querySelector('#invoiceExpires').textContent='';document.querySelector('#qrUnavailable').textContent=errorText(error.message);requestError(error);return false;
  }
}
function say(text,type='error',code=''){
  message.textContent=text;message.className=`formMessage ${type}`;
  if(['invoice_expired','registration_payment_review_required','payment_outside_invoice_window','payment_exact_amount_required'].includes(code)){
    const link=document.createElement('a');link.id='registrationRecoverySupport';link.href='/terms';
    link.textContent=lang()==='en'?'Support contact details':'راه ارتباط با پشتیبانی';
    message.append(document.createTextNode(' '),link);
  }
}
function requestError(error){const code=error?.message||'unknown';say(errorText(code),code==='payment_pending_confirmations'?'pending':'error',code);}
function errorText(code){return (lang()==='en'?enErrors:faErrors)[code]||(lang()==='en'?'Request failed. Please try again.':'درخواست انجام نشد؛ دوباره تلاش کنید.')}
function step(number){[detailsForm,verifyForm,paymentForm].forEach((node,index)=>node.classList.toggle('hidden',index!==number-1));document.querySelectorAll('[data-step-indicator]').forEach(node=>node.classList.toggle('active',Number(node.dataset.stepIndicator)<=number));}
async function request(url,payload){const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const data=await response.json().catch(()=>({error:'unknown'}));if(response.status===202||data.pending){const pending=new Error('payment_pending_confirmations');pending.details=data;throw pending;}if(!response.ok)throw new Error(data.error||'unknown');return data}
function renderRegistrationAvailability() {
  const box = document.querySelector('#registrationUnavailable'), english = lang() === 'en';
  box.classList.toggle('hidden', !registrationAvailability);
  if (registrationAvailability === 'unconfigured') {
    box.textContent = english ? 'Registration is unavailable until payment and email settings are completed.'
      : 'ثبت‌نام تا زمان تکمیل تنظیمات پرداخت و ایمیل موقتاً غیرفعال است.';
  } else if (registrationAvailability === 'full') {
    box.textContent = english ? 'New registrations are paused. If you already have an invoice, you can resume with the same details.'
      : 'ظرفیت ثبت‌نام جدید موقتاً تکمیل است. اگر فاکتور داری، با همان مشخصات می‌توانی ادامه بدهی.';
  } else if (registrationAvailability === 'shared_wallet_waiting_for_previous_invoice') {
    box.textContent = english ? enErrors[registrationAvailability] : faErrors[registrationAvailability];
  } else if (registrationAvailability === 'unknown') {
    box.textContent = english ? 'Registration availability could not be checked. Try again shortly.'
      : 'وضعیت ظرفیت ثبت‌نام دریافت نشد. کمی بعد دوباره تلاش کنید.';
  }
  detailsForm.querySelector('button').disabled = registrationAvailability === 'unconfigured';
}
fetch('/api/public/membership').then(response=>{
  if(!response.ok)throw new Error('membership_unavailable');
  return response.json();
}).then(data=>{
  registrationAvailability = !data.membership?.enabled || !data.email_activation
    ? 'unconfigured' : data.new_registration_available === false
      ? (data.availability_reason === 'shared_wallet_waiting_for_previous_invoice' ? data.availability_reason : 'full') : '';
  renderRegistrationAvailability();
}).catch(()=>{
  registrationAvailability = 'unknown';
  renderRegistrationAvailability();
});
detailsForm.addEventListener('submit',async event=>{event.preventDefault();const payload=Object.fromEntries(new FormData(detailsForm));if(payload.password!==payload.confirm_password){say(lang()==='en'?'Passwords do not match.':'رمز عبور و تکرار آن یکسان نیست.');return}payload.accept_terms=true;delete payload.confirm_password;try{say(lang()==='en'?'Sending activation code…':'در حال ارسال کد فعال‌سازی…','success');const data=await request('/api/register/start',payload);registrationEmail=data.email;document.querySelector('#verifyHint').textContent=(lang()==='en'?`A six-digit code was sent to ${registrationEmail}.`:`کد شش‌رقمی به ${registrationEmail} ارسال شد.`);say('');step(2)}catch(error){requestError(error)}});
verifyForm.addEventListener('submit',async event=>{event.preventDefault();try{const data=await request('/api/register/verify-email',{email:registrationEmail,code:new FormData(verifyForm).get('code')});membership=normalisePaymentInvoice(data.membership);say('');step(3);renderPaymentInvoice()}catch(error){requestError(error)}});
paymentForm.addEventListener('submit',async event=>{
  event.preventDefault();if(paymentPending||!renderPaymentInvoice())return;
  const submit=document.querySelector('#confirmPayment');
  try{
    const invoice=normalisePaymentInvoice(membership),txid=canonicalPaymentTxid(new FormData(paymentForm).get('txid'),invoice.network);paymentPending=true;submit.disabled=true;
    say(lang()==='en'?`Checking the ${invoice.network==='ERC20'?'Ethereum (ERC20)':'Tron (TRC20)'} transaction…`:`در حال بررسی تراکنش ${invoice.network==='ERC20'?'Ethereum (ERC20)':'Tron (TRC20)'}…`,'success');
    const result=await request('/api/register/confirm-payment',{email:registrationEmail,txid});
    if(result.error||result.pending||result.ok!==true)throw new Error(result.error||'payment_pending_confirmations');
    say(lang()==='en'?'Account activated. Redirecting to sign in…':'حساب فعال شد؛ در حال انتقال به صفحه ورود…','success');setTimeout(()=>location.href='/login?registered=1',1500);
  }catch(error){requestError(error);}
  finally{paymentPending=false;if(membership&&Date.parse(membership.expires_at)>Date.now())submit.disabled=false;}
});
document.querySelector('#copyWallet').addEventListener('click',async()=>{
  try{const copied=await copyPaymentWallet(membership,document.querySelector('#walletAddress'));say(copied?(lang()==='en'?'Invoice wallet address copied.':'آدرس کیف پول همین سفارش کپی شد.'):(lang()==='en'?'Automatic copy is unavailable. The address is selected; copy it manually.':'کپی خودکار در دسترس نیست؛ آدرس انتخاب شده است، آن را دستی کپی کنید.'),copied?'success':'error');}
  catch(error){requestError(error);renderPaymentInvoice();}
});
document.querySelector('#copyAmount').addEventListener('click',async()=>{
  try{
    const copied=await copyPaymentAmount(membership,document.querySelector('#exactPaymentAmount'));
    const english=lang()==='en';
    say(copied?(english?'Exact invoice amount copied.':'مبلغ دقیق فاکتور کپی شد.')
      :(english?'The amount is selected. Copy it manually.':'مبلغ انتخاب شده است، آن را دستی کپی کنید.'),copied?'success':'error');
  }catch(error){requestError(error);renderPaymentInvoice();}
});
document.querySelector('#downloadWalletQR').addEventListener('click',()=>{
  if(!renderPaymentInvoice())return;
  const canvas=document.querySelector('#walletQR');if(canvas.hidden)return;
  try{const link=document.createElement('a');link.href=canvas.toDataURL('image/png');link.download=`USDT-${membership.network}-wallet.png`;link.click();}
  catch(_error){say(lang()==='en'?'QR download is unavailable. Scan the code or copy the address.':'دانلود QR در دسترس نیست؛ کد را اسکن یا آدرس را کپی کنید.');}
});
document.addEventListener('arash-language-change',()=>{if(membership)renderPaymentInvoice();renderRegistrationAvailability();});
setInterval(()=>{if(membership&&Date.parse(membership.expires_at)<=Date.now())renderPaymentInvoice();},15000);
}
