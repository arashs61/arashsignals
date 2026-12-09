'use strict';
/* Keep controls usable if the shared preference-storage asset is unavailable. */
(function(root){if(root.ArashStorage)return;
 const store=name=>{const values=new Map();return {
  getItem(key){key=String(key);if(name==='localStorage'&&key==='arash-language'){const language=root.document?.documentElement?.dataset?.arashLanguage;if(language==='fa'||language==='en')return language;}if(values.has(key))return values.get(key);try{const value=root[name]?.getItem(key)??null;values.set(key,value);return value;}catch(_){return null;}},
  setItem(key,value){key=String(key);value=String(value);values.set(key,value);if(name==='localStorage'&&key==='arash-language'&&(value==='fa'||value==='en')&&root.document?.documentElement)root.document.documentElement.dataset.arashLanguage=value;try{root[name]?.setItem(key,value);}catch(_){}},
  removeItem(key){key=String(key);values.set(key,null);try{root[name]?.removeItem(key);}catch(_){}}
 };};root.ArashStorage={local:store('localStorage'),session:store('sessionStorage')};
})(typeof window==='undefined'?globalThis:window);
(() => {
  const exact = new Map(Object.entries({
    'ورود به مرکز سیگنال':'Sign in to Signal Center','نام کاربری و رمز اختصاصی خود را وارد کنید.':'Enter your personal username and password.','نام کاربری':'Username','رمز عبور':'Password','ورود امن':'Secure sign in','اطلاعات ورود هر کاربر جداگانه مدیریت می‌شود.':'Each user account is managed separately.','نام کاربری یا رمز عبور صحیح نیست.':'Incorrect username or password.','ساخت حساب جدید':'Create a new account','تنظیمات مدیر':'Admin settings','سرویس‌ها، اعلان‌ها و کاربران':'Services, notifications and users','بازگشت به داشبورد':'Back to dashboard','خروج':'Sign out','ذخیره و فعال‌سازی':'Save and activate','مدیریت دسترسی':'Access management','ساخت کاربر جدید':'Create user','نام نمایشی':'Display name','ساخت حساب':'Create account','دادهٔ مستقیم بازار':'Direct market data','اعلان تلگرام':'Telegram notifications','ارسال خودکار سیگنال':'Automatic signal delivery','ذخیره تنظیمات تلگرام':'Save Telegram settings','ذخیره منبع داده':'Save data source','انتخاب ارائه‌دهنده':'Select provider','ارائه‌دهنده':'Provider','کلید مرکزی':'Central API key','نام مدل':'Model name','راهنمای استفاده':'User guide','بازار':'Market','نماد':'Symbol','بازه زمانی':'Timeframe','سرمایه':'Capital','درصد ریسک':'Risk percentage','خرید':'Long','فروش':'Short','عدم معامله':'No trade','در انتظار':'Waiting','زنده':'Live','قطع ارتباط':'Disconnected','این معامله را باز کردم':'I opened this trade','ثبت سود و آموزش حافظه':'Record profit and learn','ثبت زیان و آموزش حافظه':'Record loss and learn','حافظه شخصی معاملات شما':'Your personal trade memory','نظر هوش مصنوعی درباره وضعیت فعلی':'AI review of the current setup','در انتظار وضعیت جدید بازار':'Waiting for a new market setup','مشاهده توضیحات فنی کامل':'View full technical details','مشاهده دلیل و آمار کامل':'View full reason and statistics','ثبت واقعیت معامله':'Record an actual trade','آیا این معامله را واقعاً انجام دادید؟':'Did you actually take this trade?','بستن':'Close','ذخیره':'Save','در حال بررسی…':'Checking…','مبلغ':'Amount','شبکه':'Network','ایمیل':'Email','کشور':'Country'
  }));
  Object.entries({
    'ورود | Arash AI':'Sign in | Arash AI','داشبورد | Arash AI':'Dashboard | Arash AI','تنظیمات مدیر | Arash AI':'Admin settings | Arash AI','بازبین مرکزی':'Central reviewer','کلید فقط روی سرور نگهداری می‌شود و کاربران به آن دسترسی ندارند.':'The key is stored on the server and is never exposed to users.','منبع مستقل موتور سرور':'Independent server engine source','منبع طلا و بازار ارز':'Gold and FX source','غیرفعال؛ فقط نمودار جایگزین':'Disabled; fallback chart only','دوازده‌دیتا؛ دادهٔ مستقیم':'Twelve Data; direct data','کلید مرکزی داده':'Central data key','اتصال کمکی و اختیاری':'Optional auxiliary connection','هشدار تریدینگ‌ویو':'TradingView alert','راز اتصال':'Webhook secret','ذخیره راز اتصال':'Save webhook secret','کلید ربات':'Bot token','شناسه گفت‌وگو':'Chat ID','برای هر شخص حساب جداگانه بسازید.':'Create a separate account for each person.','عضویت پولی':'Paid membership','پرداخت USDT-TRC20':'USDT-TRC20 payment','فقط آدرس عمومی دریافت را وارد کنید؛ کلید خصوصی یا عبارت بازیابی هرگز نباید در سایت ذخیره شود.':'Enter only the public receiving address. Never store a private key or seed phrase on this site.','مبلغ عضویت (USDT)':'Membership price (USDT)','آدرس عمومی کیف پول TRC20':'Public TRC20 wallet address','کلید TronGrid (اختیاری)':'TronGrid API key (optional)','فعال‌کردن ثبت‌نام پولی':'Enable paid registration','ذخیره تنظیمات عضویت':'Save membership settings','فعال‌سازی حساب':'Account activation','ارسال کد با ایمیل SMTP':'Send code by SMTP email','برای Gmail باید App Password بسازید؛ رمز اصلی ایمیل را وارد نکنید.':'For Gmail, create an App Password; never enter your main email password.','ایمیل فرستنده':'Sender email','ذخیره تنظیمات ایمیل':'Save email settings','گزارش عضویت':'Membership report','ثبت‌نام‌ها و پرداخت‌ها':'Registrations and payments','تازه‌سازی گزارش':'Refresh report','هنوز گزارشی دریافت نشده است.':'No report loaded yet.','نسخه ۱۲٫۰، موتور XGBoost و تشخیص Market Regime':'Version 12.0 · XGBoost engine and regime detection','؟ راهنمای کامل':'? Full guide','کاربر':'User','راهنمای استفاده از سایت':'Website guide','آراش ای‌آی چگونه کار می‌کند؟':'How does Arash AI work?','متوجه شدم':'Got it','مرکز تصمیم‌گیری هوشمند':'Intelligent decision center','داشبورد سیگنال':'Signal dashboard','در حال اتصال به داده زنده…':'Connecting to live data…','کارگزار اجرای پیش‌فرض':'Default execution broker','اوپو فایننس':'Opo Finance','منبع قیمت نمودار':'Chart price source','خودکار — منبع رسمی مناسب بازار':'Automatic — official source for the market','بایننس':'Binance','کوین‌بیس':'Coinbase','بای‌بیت':'Bybit','انتخاب ارز یا بازار':'Select asset or market','طلا / دلار':'Gold / US Dollar','نقره / دلار':'Silver / US Dollar','بیت‌کوین / تتر':'Bitcoin / Tether','اتریوم / تتر':'Ethereum / Tether','سولانا / تتر':'Solana / Tether','ریپل / تتر':'XRP / Tether','دوج‌کوین / تتر':'Dogecoin / Tether','کاردانو / تتر':'Cardano / Tether','بی‌ان‌بی / تتر':'BNB / Tether','یورو / دلار':'Euro / US Dollar','پوند / دلار':'Pound / US Dollar','دلار / ین':'US Dollar / Yen','دلار / فرانک':'US Dollar / Franc','نفت آمریکا':'US Oil','نفت برنت':'Brent Oil','نزدک':'Nasdaq','نماد دلخواه':'Custom symbol','اعمال':'Apply','میزان سرمایه':'Account capital','درصد Margin قابل استفاده':'Usable margin percentage','حداکثر زیان مجاز معامله':'Maximum trade loss','Leverage مؤثر اعلام‌شده در حساب':'Effective account leverage','بازبین هوشمند مرکزی':'Central AI reviewer','کارگزار اجرای معامله':'Execution broker','انتخاب کارگزار و نوع حساب':'Select broker and account type','کارگزار':'Broker','نوع حساب یا سکو':'Account type or platform','اعمال مشخصات':'Apply specifications','تطبیق مشخصات قرارداد و هزینه‌های حساب':'Contract specifications and account costs','اندازه هر لات':'Contract size per lot','حداقل لات':'Minimum lot','گام حجم':'Lot step','حداکثر لات':'Maximum lot','Spread به واحد قیمت':'Spread in price units','Slippage هر سمت به واحد قیمت':'Slippage per side','کارمزد رفت‌وبرگشت هر لات به دلار':'Round-trip commission per lot (USD)','نرخ تبدیل ارز مظنه به دلار':'Quote-to-USD conversion rate','قدرت شرایط':'Setup strength','شرایط':'Conditions','در حال بررسی':'Checking','گرایش':'Bias','منبع قیمت در حال بررسی':'Checking price source','محاسبه زمان کندل…':'Calculating candle time…','در حال سنجش کیفیت داده…':'Checking data quality…','بازکردن چارت کامل ↗':'Open full chart ↗','در حال دریافت کندل‌ها…':'Loading candles…','کل سرمایه':'Total capital','Margin مجاز':'Allowed margin','حجم پیشنهادی':'Suggested volume','ارزش موقعیت':'Position value','مقدار دارایی':'Asset quantity','زیان در حد ضرر':'Loss at stop','سود هدف یک':'Target 1 profit','سود هدف دو':'Target 2 profit','سود هدف سه':'Target 3 profit','معامله پیشنهادی':'Suggested trade','در انتظار تحلیل':'Waiting for analysis','قیمت ورود':'Entry price','حد ضرر':'Stop loss','مقایسه با نتیجه‌هایی که قبلاً خودتان ثبت کرده‌اید':'Compared with outcomes you previously recorded','هنوز سابقه‌ای برای مقایسه وجود ندارد':'No history is available yet','بازبین کمکی؛ اقدام نهایی بر پایه اعتبار سیگنال':'Advisory reviewer; final action depends on signal validity','هنوز موردی برای بررسی وجود ندارد.':'Nothing to review yet.','مبلغ خالص نهایی، به دلار':'Final net amount in USD','عدد مثبت برای سود و عدد منفی برای زیان وارد کنید.':'Enter a positive number for profit and a negative number for loss.','امنیت حساب':'Account security','تغییر رمز عبور':'Change password','رمز جدید باید حداقل هشت نویسه داشته باشد.':'The new password must contain at least eight characters.','تغییر رمز':'Change password','این ابزار تضمین سود نمی‌دهد؛ موتور داخلی و سرویس هوشمند مرکزی فقط بازبین کمکی هستند و نتیجه‌های گذشته تضمین‌کننده آینده نیستند.':'This tool does not guarantee profit. Internal and AI reviewers are advisory, and past results do not guarantee future performance.'
  }).forEach(([fa,en]) => exact.set(fa,en));
  Object.entries({
    'مجوز رایگان مدیر':'Admin complimentary access','ساخت حساب رایگان توسط مدیر':'Create a complimentary account','این مسیر پرداخت ۵۰ تتر، TxID و مرحله پرداخت را دور می‌زند و حساب را بلافاصله فعال می‌کند. دلیل اعطا برای گزارش مدیریتی ثبت می‌شود.':'This bypasses the 50 USDT payment, TxID, and payment step, and activates the account immediately. The reason is saved in the admin report.','شماره تلفن (اختیاری)':'Phone number (optional)','کد دوحرفی کشور':'Two-letter country code','رمز اولیه':'Initial password','دلیل اعطای حساب رایگان':'Reason for complimentary access','ایمیل را مدیر تأیید کرده است':'Email verified by admin','ساخت و فعال‌سازی بدون پرداخت':'Create and activate without payment'
  }).forEach(([fa,en]) => exact.set(fa,en));
  Object.entries({
    'مدت دسترسی رایگان (روز)':'Complimentary access (days)','مدت دسترسی هر پرداخت (روز)':'Access per payment (days)','مدیریت حساب‌ها':'Account management','کاربران و تاریخ دسترسی':'Users and access expiry','مشخصات، رمز، وضعیت و تاریخ انقضا را ویرایش کنید یا حساب غیرمدیر را برای همیشه پاک کنید.':'Edit profile, password, status, and expiry, or permanently delete a non-admin account.','تازه‌سازی کاربران':'Refresh users','ویرایش حساب کاربر':'Edit user account','تاریخ پایان دسترسی':'Access expiry','رمز جدید (اختیاری)':'New password (optional)','حساب فعال باشد':'Account is active','ایمیل تأییدشده':'Email verified','انصراف':'Cancel','ذخیره تغییرات':'Save changes','مدت دسترسی':'Access period','ساعت محلی':'Local time','ساعت جهانی':'UTC time','سشن‌های فعال':'Active sessions','پایان نزدیک‌ترین سشن':'Nearest session close','سشن بعدی':'Next session','وضعیت بازار':'Market status','بسته‌شدن کندل':'Candle close','سن آخرین قیمت':'Latest quote age'
  }).forEach(([fa,en]) => exact.set(fa,en));
  Object.entries({
    'زمان و وضعیت بازار':'Market time and status','قبل از بررسی سیگنال، بازبودن بازار و تازه‌بودن قیمت را کنترل کنید.':'Before reviewing a signal, confirm that the market is open and the quote is fresh.','معنی این اطلاعات چیست؟':'What does this mean?','زمان دستگاه شما':'Your device time','مرجع هماهنگ بازارها':'Common market reference','مراکز مالی فعال در همین لحظه':'Financial centers active now','شمارش‌معکوس پایان سشن فعال':'Countdown to the active session close','نزدیک‌ترین سشن تازه':'Nearest session opening','وضعیت بازار انتخابی':'Selected market status','باز، بسته یا شبانه‌روزی':'Open, closed, or 24/7','تحلیل نهایی پس از صفرشدن زمان':'Final analysis after the timer reaches zero','سبز تازه؛ زرد جایگزین؛ قرمز کهنه':'Green fresh; yellow fallback; red stale','۲-الف. نوار زمان و وضعیت بازار':'2A. Market time and status bar','قاعده ساده:':'Simple rule:'
  }).forEach(([fa,en]) => exact.set(fa,en));
  Object.entries({
    'نتیجه نهایی معامله':'Engine decision summary','جهت بررسی‌شده':'Direction reviewed','وضعیت نهایی':'Current status',
    'هسته پیش‌بینی واقعی نسخه ۱۲':'Internal predictive model','XGBoost و تشخیص Market Regime':'XGBoost and market regime',
    'Model Confidence، احتمال قطعی برد نیست':'Model confidence is not the probability of a winning trade',
    'جهت مدل':'Model direction','Model Confidence':'Model confidence','Market Regime':'Market regime',
    'Balanced Accuracy (Out-of-Sample)':'Held-out balanced accuracy','Net Expectancy پس از هزینه':'Net expectancy after assumed costs',
    'اندازه داده':'Sample size','مهم‌ترین عوامل':'Model inputs','Validation Gates':'Quality checks',
    'Strategy Tester داخلی':'Internal Strategy Tester','Backtest تاریخی بدون Lookahead':'Historical backtest',
    'اجرای Backtest بدون Lookahead':'Run historical backtest','کارمزد رفت‌وبرگشت، bps':'Round-trip fees, bps',
    'Slippage رفت‌وبرگشت، bps':'Round-trip slippage, bps','حداکثر معامله روزانه':'Daily trade limit',
    'صفر یعنی بدون محدودیت روزانه':'Zero means no daily limit',
    'اعمال همان فیلتر مدل داخلی موتور زنده':'Use the live engine ML policy',
    'فعال‌شدن حافظه تطبیقی فقط پس از حداقل نمونه':'Enable adaptive memory only after enough outcomes',
    'همان موتور فنی و دروازه ML روی گذشته بازپخش می‌شوند؛ تصمیم فقط با داده‌ای گرفته می‌شود که در همان لحظه بسته شده بود.':'The technical engine and ML policy are replayed using only bars closed at each decision time.',
    'نماد و بازه از بالای نمودار گرفته می‌شود. کندل‌های آماده‌سازی مدل جدا دریافت می‌شوند. هر ۱۰ bps یعنی ۰٫۱٪؛ کارمزد، Slippage و Spread را بدون دوباره‌شماری از حساب خود وارد کنید. صفر برای سقف روزانه یعنی بدون محدودیت روزانه.':'The symbol and timeframe follow the chart. Warmup history is fetched separately. 10 bps = 0.1%; enter fees, slippage and spread without double-counting. Set daily limit to zero for no daily cap.',
    'نتیجه آخرین Backtest':'Latest backtest result','معاملات بسته':'Closed trades','Win Rate پس از هزینه':'Win rate after costs',
    'Profit Factor':'Profit factor','Expectancy':'Expectancy','بازده خالص':'Net return','Max Drawdown':'Maximum drawdown',
    'رسیدن به TP1':'Reached TP1','رسیدن به TP3':'Reached TP3','زمان سیگنال':'Signal time','جهت':'Direction',
    'شاخه':'Branch','امتیاز':'Score','ورود واقعی آزمون':'Simulated entry fill','نتیجه':'Outcome','بازده خالص':'Net return',
    'کندل مبهم':'Ambiguous candle','گزارش‌های ذخیره‌شده قبلی':'Saved backtests','بسته':'Closed','Win Rate':'Win rate',
    'بازده':'Return','زمان اجرا':'Run time','نمایش':'View','هنوز Backtestی ذخیره نشده است.':'No backtests saved yet.',
    'بدون باخت':'No losses','هدف سوم':'Third target','خروج زمانی':'Time exit','منقضی':'Expired','ورود نامعتبر':'Invalid entry',
    'باز در پایان داده':'Open at end','تاریخچه و عملکرد خودکار':'Automatic history and performance',
    'ثبت واقعی معامله و نتیجه':'Record an actual trade and outcome'
  }).forEach(([fa,en]) => exact.set(fa,en));
  const technicalTermPairs = [
  [
    "مرجع فراوانی خرید، فروش و انتظار در دادهٔ آموزشی گذشته",
    "Causal Reference (Baseline ساخته‌شده فقط از داده‌های گذشته)"
  ],
  [
    "مرجع سادهٔ گذشته",
    "Causal Reference (Baseline)"
  ],
  [
    "مرجع ساده گذشته",
    "Causal Reference (Baseline)"
  ],
  [
    "مرجع علّی",
    "Causal Reference"
  ],
  [
    "مرجع علی",
    "Causal Reference"
  ],
  [
    "دقت متوازن خارج از نمونه",
    "Balanced Accuracy (Out-of-Sample)"
  ],
  [
    "دقت متوازن",
    "Balanced Accuracy"
  ],
  [
    "امید خالص پس از هزینه",
    "Net Expectancy پس از هزینه"
  ],
  [
    "امید ریاضی",
    "Expectancy"
  ],
  [
    "رژیم بازار",
    "Market Regime"
  ],
  [
    "تشخیص رژیم",
    "تشخیص Market Regime"
  ],
  [
    "دروازه‌های تأیید",
    "Validation Gates"
  ],
  [
    "دروازهٔ عملکرد",
    "Performance Gate"
  ],
  [
    "اطمینان مدل",
    "Model Confidence"
  ],
  [
    "آزمون روی گذشته جداگانه",
    "Out-of-Sample Validation"
  ],
  [
    "دقت جهت در آزمون جداگانه",
    "Directional Accuracy در Out-of-Sample Test"
  ],
  [
    "خطای احتمال در آزمون جداگانه",
    "Log Loss در Out-of-Sample Test"
  ],
  [
    "خارج از نمونه",
    "Out-of-Sample"
  ],
  [
    "رگرسیون لجستیک",
    "Logistic Regression"
  ],
  [
    "مدل تقویتی",
    "Boosting"
  ],
  [
    "ترکیب مدل‌ها",
    "Ensemble"
  ],
  [
    "نرخ برد",
    "Win Rate"
  ],
  [
    "درصد برد",
    "Win Rate"
  ],
  [
    "ضریب سود",
    "Profit Factor"
  ],
  [
    "بیشترین افت سرمایه",
    "Max Drawdown"
  ],
  [
    "حداکثر افت سرمایه",
    "Max Drawdown"
  ],
  [
    "افت بیشینه",
    "Max Drawdown"
  ],
  [
    "افت سرمایه",
    "Drawdown"
  ],
  [
    "افت مشاهده‌شده",
    "Drawdown مشاهده‌شده"
  ],
  [
    "شکار نقدینگی",
    "Liquidity Sweep"
  ],
  [
    "اختلاف خرید و فروش",
    "Spread"
  ],
  [
    "اختلاف خریدوفروش",
    "Spread"
  ],
  [
    "اسپرد",
    "Spread"
  ],
  [
    "لغزش",
    "Slippage"
  ],
  [
    "بک‌تست",
    "Backtest"
  ],
  [
    "بک تست",
    "Backtest"
  ],
  [
    "وجه تضمین",
    "Margin"
  ],
  [
    "اهرم",
    "Leverage"
  ],
  [
    "بازار رفت‌وبرگشتی",
    "بازار Range"
  ],
  [
    "بازار رفت و برگشتی",
    "بازار Range"
  ],
  [
    "قیمت در محدوده رفت‌وبرگشتی",
    "قیمت در محدوده Range"
  ],
  [
    "قیمت در محدودهٔ رفت‌وبرگشتی",
    "قیمت در محدودهٔ Range"
  ],
  [
    "بازار در محدوده رفت‌وبرگشتی",
    "بازار در محدوده Range"
  ],
  [
    "بازار در محدودهٔ رفت‌وبرگشتی",
    "بازار در محدودهٔ Range"
  ],
  [
    "رونددار",
    "Trend"
  ],
  [
    "پرنوسان",
    "Volatile"
  ]
];
  function technicalTerms(text, lang = language()) {
    if (typeof text !== 'string' || lang === 'en') return text;
    return technicalTermPairs.reduce((value, [from, to]) => value.split(from).join(to), text);
  }
  const original = new WeakMap();
  const language = () => {
    try { return (globalThis.ArashStorage?.local || localStorage).getItem('arash-language') === 'en' ? 'en' : 'fa'; }
    catch (_) { return document.documentElement.lang === 'en' ? 'en' : 'fa'; }
  };
  function translateNode(node, lang) {
    if (node.nodeType === Node.TEXT_NODE) {
      const value = node.nodeValue, trimmed = value.trim();
      if (!trimmed) return;
      if (!original.has(node)) original.set(node, value);
      const source = original.get(node), sourceTrimmed = source.trim();
      if (lang === 'fa') node.nodeValue = source;
      else if (exact.has(sourceTrimmed)) node.nodeValue = source.replace(sourceTrimmed, exact.get(sourceTrimmed));
      return;
    }
    if (!(node instanceof Element)) return;
    if (node.dataset?.fa && node.dataset?.en) {
      const label = lang === 'en' ? node.dataset.en : node.dataset.fa;
      const directText = Array.from(node.childNodes).find(child => child.nodeType === Node.TEXT_NODE && child.nodeValue.trim());
      if (directText) { original.set(directText, node.dataset.fa); directText.nodeValue = label; }
      else if (!node.children.length) node.textContent = label;
    }
    if (node.placeholder) {
      if (!node.dataset.faPlaceholder) node.dataset.faPlaceholder = node.placeholder;
      const translated = exact.get(node.dataset.faPlaceholder);
      node.placeholder = lang === 'en' && translated ? translated : node.dataset.faPlaceholder;
    }
    Array.from(node.childNodes).forEach(child => translateNode(child, lang));
  }
  function apply(lang = language()) {
    try { (globalThis.ArashStorage?.local || localStorage).setItem('arash-language', lang); } catch (_) { /* Translation also works when storage is blocked. */ }
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'fa' ? 'rtl' : 'ltr';
    document.body?.classList.toggle('languageEn', lang === 'en');
    if (!document.documentElement.dataset.faTitle) document.documentElement.dataset.faTitle = document.title;
    document.title = lang === 'en' ? (exact.get(document.documentElement.dataset.faTitle) || document.querySelector('title')?.dataset.en || document.title) : document.documentElement.dataset.faTitle;
    translateNode(document.body, lang);
    const button = document.querySelector('#languageToggle');
    if (button) button.textContent = lang === 'fa' ? 'English' : 'فارسی';
    document.dispatchEvent(new CustomEvent('arash-language-change', { detail: { language: lang } }));
  }
  function boot() {
    if (!document.querySelector('#languageToggle')) {
      const button = Object.assign(document.createElement('button'), { id:'languageToggle', type:'button' });
      button.className = 'languageToggle'; button.addEventListener('click', () => apply(language() === 'fa' ? 'en' : 'fa'));
      const headerActions = document.querySelector('.topbar .userBox');
      if (headerActions) {
        button.classList.add('languageToggleHeader');
        const logoutForm = headerActions.querySelector('form[action="/logout"]');
        headerActions.insertBefore(button, logoutForm || null);
      } else {
        document.body.append(button);
      }
    }
    const style = document.createElement('style');
    style.textContent='.languageToggle{position:fixed;z-index:9999;top:14px;left:14px;width:auto!important;padding:8px 13px;border:1px solid #2a3b54;border-radius:10px;background:#0d1726;color:#25d6b0;cursor:pointer;white-space:nowrap}.languageToggleHeader{position:static!important;z-index:auto;height:34px;padding:6px 11px!important;color:#25d6b0!important;border-color:#286b5d!important}.topbar .userBox{flex-wrap:wrap}.topbar .userBox form{flex:0 0 auto}@media(max-width:620px){.languageToggleHeader{height:32px;padding:5px 8px!important;font-size:11px}.topbar{padding-inline:12px}.topbar .userBox{gap:6px}}.languageEn{font-family:Inter,Segoe UI,Arial,sans-serif}.languageEn input,.languageEn select{direction:ltr;text-align:left}';
    document.head.append(style); apply();
    new MutationObserver(records => { if (language() !== 'en') return; records.forEach(record => record.addedNodes.forEach(node => translateNode(node, 'en'))); }).observe(document.body,{childList:true,subtree:true});
  }
  window.ArashI18n = { apply, language, technicalTerms };
  document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', boot) : boot();
})();
