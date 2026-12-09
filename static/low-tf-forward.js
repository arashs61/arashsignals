'use strict';

(() => {
  const research = document.querySelector('#lowTfForward');
  const upload = document.querySelector('#lowTfQuoteForm');
  if (!research && !upload) return;
  const encoder = new TextEncoder();
  const english = () => document.documentElement.lang === 'en';
  const tr = (fa, en) => english() ? en : fa;
  const number = value => typeof value === 'number' && Number.isFinite(value);
  const format = (value, digits = 0) => number(value)
    ? value.toLocaleString(english() ? 'en' : 'fa', { maximumFractionDigits: digits }) : '—';
  const date = value => number(value) ? new Date(value * 1000).toLocaleString(english() ? 'en' : 'fa') : '—';

  async function request(path, options = {}) {
    const response = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...options });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'request_failed');
    return data;
  }

  function text(parent, tag, value) {
    const node = document.createElement(tag);
    node.textContent = value;
    parent.append(node);
    return node;
  }

  const armLabels = [
    ['baseline', 'ادامهٔ روند', 'Continuation'],
    ['challenger', 'ادامهٔ روند + برگشت پس از Retest', 'Continuation + retest reversal']
  ];

  if (research) {
    const cards = research.querySelector('#lowTfCards');
    const singleTarget = research.querySelector('#singleTargetForward');
    const message = research.querySelector('#lowTfMessage');
    const button = research.querySelector('#refreshLowTfForward');
    const market = research.querySelector('#lowTfMarket');
    let last = null;
    let requestId = 0;

    function metricLine(card, fa, en, value) {
      text(card, 'p', tr(fa, en) + ' · ' + value);
    }

    function renderSingleTarget(data) {
      if (!singleTarget) return;
      singleTarget.replaceChildren();
      const single = data.single_target;
      if (!single) return;
      const wrapper = text(singleTarget, 'div', '');
      wrapper.className = 'reportTable';
      wrapper.tabIndex = 0;
      wrapper.setAttribute('role', 'region');
      wrapper.setAttribute('aria-label', tr('نتایج Forward تک‌هدفه', 'Single-target Forward results'));
      const table = text(wrapper, 'table', '');
      const head = text(text(table, 'thead', ''), 'tr', '');
      for (const [fa, en] of [
        ['تایم‌فریم', 'Timeframe'], ['وضعیت جمع‌آوری', 'Collection status'],
        ['کندل بررسی‌شده', 'Observed closes'], ['نتیجه / در انتظار', 'Settled / pending'],
        ['هدف نزدیک کوچک‌تر از هزینه', 'Near targets below costs'],
        ['تعداد TP نزدیک · میانگین خالص R', 'Near TP hits · mean net R'],
        ['تعداد TP استاندارد · میانگین خالص R', 'Standard TP hits · mean net R'],
        ['جفت‌های دارای مظنهٔ هزینه‌دار', 'Pairs with costed quote replay'],
      ]) {
        text(head, 'th', tr(fa, en)).scope = 'col';
      }
      const body = text(table, 'tbody', '');
      for (const frame of single.timeframes || []) {
        const row = text(body, 'tr', '');
        const result = single.frames?.[frame] || {};
        const state = single.worker?.frames?.[frame] || {};
        const label = frame === 'D' ? tr('روزانه', 'Daily')
          : Number(frame) < 60 ? format(Number(frame)) + tr(' دقیقه', ' min')
          : format(Number(frame) / 60) + tr(' ساعت', ' h');
        text(row, 'th', label).scope = 'row';
        const status = !single.worker?.enabled ? tr('خاموش', 'Off')
          : !single.worker.running ? tr('گردآورنده در دسترس نیست', 'Collector unavailable')
          : state.state === 'collecting' ? tr('در حال جمع‌آوری', 'Collecting')
          : state.reason === 'single_target_session_calendar_required'
            ? tr('نیاز به تقویم معاملاتی همین منبع', 'A trading calendar is needed for this feed')
          : state.state === 'unavailable' ? tr('منبع معتبر در دسترس نیست', 'Qualified source unavailable')
          : state.reason === 'market_session_closed' ? tr('بازار بسته', 'Session closed')
          : state.reason === 'single_target_history_gap' ? tr('وقفه در تاریخچهٔ کندل', 'Candle history gap')
          : tr('در انتظار کندل معتبر', 'Awaiting a qualified close');
        text(row, 'td', status + (state.provider ? ' · ' + state.provider : ''));
        text(row, 'td', format(result.observed_origins ?? 0));
        text(row, 'td', format(result.paired_fills ?? 0) + ' / ' + format(result.pending_pairs ?? 0));
        text(row, 'td', format(result.near_target_below_cost_pairs ?? 0));
        for (const arm of ['near', 'standard']) {
          const stats = result.metrics?.[arm];
          text(row, 'td', stats ? format(stats.tp_before_stop) + ' · ' + format(stats.mean_net_r, 3) : '—');
        }
        text(row, 'td', format(result.broker_replay?.costed_pairs ?? 0));
      }
    }

    function show(data) {
      renderSingleTarget(data);
      cards.replaceChildren();
      for (const frame of ['5', '15']) {
        const result = data.study?.[frame] || {};
        const worker = data.worker?.frames?.[frame] || {};
        const provider = worker.provider || data.worker?.provider || result.context?.provider;
        const replay = result.broker_replay || {};
        const card = text(cards, 'article', '');
        text(card, 'h3', data.symbol + ' · ' + tr(frame + ' دقیقه', frame + ' min'));
        let status;
        if (!data.worker?.enabled) status = tr('جمع‌آوری خودکار خاموش است.', 'Automatic collection is off.');
        else if (!data.worker.running) status = tr('گردآورنده در دسترس نیست.', 'Collector unavailable.');
        else if (worker.state === 'unavailable' || data.worker.state === 'unavailable') {
          status = tr('منبع مستقیم و معتبر برای این نماد فعلاً در دسترس نیست.',
                      'A qualified direct source is currently unavailable for this market.');
        } else if (worker.state === 'collecting') {
          status = tr('در حال جمع‌آوری داده.', 'Collecting data.');
        } else {
          status = tr('در انتظار نوبت یا کندل معتبر.', 'Waiting for the next collection slot or qualified candle.');
        }
        text(card, 'p', provider ? status + ' · ' + provider : status);
        metricLine(card, 'آخرین کندل بررسی‌شده', 'Last evaluated close', date(result.last_origin));
        metricLine(card, 'جفت‌های ارزیابی‌شده / حداقل', 'Evaluated pairs / minimum',
          format(result.paired_eligible_n ?? 0) + ' / ' + format(result.minimum_paired_outcomes));
        metricLine(card, 'جفت‌های در انتظار نتیجه', 'Pending pairs', format(result.pending_pairs ?? 0));
        metricLine(card, 'ورودهای Retest', 'Retest fills', format(result.retest_fills ?? 0));
        if (result.historical_cohorts?.length) {
          const history = text(card, 'details', '');
          text(history, 'summary', tr('دوره‌های قبلی', 'Earlier cohorts'));
          for (const cohort of result.historical_cohorts) {
            metricLine(history, 'جفت‌های ارزیابی‌شده', 'Evaluated pairs',
              format(cohort.paired_eligible_n ?? cohort.settled ?? 0));
          }
        }
        if (!result.sample_sufficient || !result.metrics?.arms) {
          text(card, 'p', tr('برای مقایسهٔ سود خالص هنوز نمونهٔ کافی نداریم.',
                           'Insufficient observations for an expectancy comparison.'));
        } else {
          for (const [arm, labelFa, labelEn] of armLabels) {
            const row = result.metrics.arms[arm] || {};
            text(card, 'h4', tr(labelFa, labelEn));
            metricLine(card, 'میانگین خالص هر فرصت (R)', 'Mean net R per opportunity',
              format(row.mean_net_r_per_opportunity, 3));
            const perTrade = number(row.net_r) && number(row.fills) && row.fills > 0 ? row.net_r / row.fills : null;
            metricLine(card, 'میانگین خالص هر معامله (R)', 'Mean net R per filled trade', format(perTrade, 3));
            metricLine(card, 'بیشترین افت (R)', 'Max drawdown (R)', format(row.max_drawdown_r, 3));
          }
        }
        text(card, 'h4', tr('بازپخش مظنهٔ cTrader', 'cTrader quote replay'));
        if (replay.state !== 'sampled_quote_replay') {
          text(card, 'p', tr('برای این نماد هنوز CSV مظنه انتخاب نشده است.',
                           'No broker quote CSV has been selected for this market.'));
        } else {
          if (replay.environment) metricLine(card, 'محیط مظنه', 'Quote environment', replay.environment.toUpperCase());
          metricLine(card, 'جفت‌های بررسی‌شده با مظنه', 'Pairs checked against quote data', format(replay.plans_checked));
          metricLine(card, 'جفت‌های دارای هزینهٔ برآوردی', 'Pairs with estimated cost', format(replay.costed_pairs));
          for (const [arm, labelFa, labelEn] of armLabels) {
            const row = replay.arms?.[arm] || {};
            const detail = tr(
              format(row.resolved ?? 0) + ' نتیجهٔ شبیه‌سازی، ' + format(row.unknown ?? 0) + ' نامشخص',
              format(row.resolved ?? 0) + ' simulated outcomes, ' + format(row.unknown ?? 0) + ' unknown');
            metricLine(card, labelFa, labelEn, detail);
          }
        }
      }
    }

    async function refresh() {
      const current = ++requestId;
      button.disabled = true;
      message.textContent = '';
      cards.replaceChildren();
      try {
        const data = await request('/api/low-tf-forward?symbol=' + encodeURIComponent(market.value));
        if (current !== requestId) return;
        last = data;
        if (market.options.length !== data.markets.length) {
          market.replaceChildren(...data.markets.map(symbol => new Option(symbol, symbol)));
          market.value = data.symbol;
        }
        show(last);
      } catch {
        if (current === requestId) message.textContent = tr('دریافت گزارش Forward ممکن نشد. دوباره تلاش کنید.',
                                                            'Could not load the Forward report. Try again.');
      } finally {
        if (current === requestId) button.disabled = false;
      }
    }
    market.addEventListener('change', refresh);
    button.addEventListener('click', refresh);
    document.querySelector('#researchLanguage')?.addEventListener('click', () => {
      if (last) queueMicrotask(() => show(last));
    });
    refresh();
  }

  if (upload) {
    const status = document.querySelector('#lowTfQuoteStatus');
    const rows = document.querySelector('#lowTfQuoteFiles');
    const message = document.querySelector('#lowTfQuoteMessage');
    const input = upload.elements.namedItem('quotes');
    const account = upload.elements.namedItem('account_context');
    const submit = upload.querySelector('button[type=submit]');
    let markets = [];
    let captures = [];
    let selectionId = 0;

    function errorLabel(code) {
      const messages = {
        missing_mapping: ['نماد سایت را برای این فایل انتخاب کن.', 'Select the site market for this file.'],
        broker_symbol_needs_mapping: ['نماد سایت را برای این فایل انتخاب کن.', 'Select the site market for this file.'],
        broker_symbol_mapping_mismatch: ['نماد انتخاب‌شده با نماد فایل تطابق ندارد.', 'The selected market differs from the CSV symbol.'],
        broker_quote_conflicting_sample: ['در این زمان قبلاً مظنهٔ متفاوتی ثبت شده است.', 'A different quote was already imported for this time.'],
        invalid_quote_csv: ['CSV مظنه معتبر نیست.', 'Invalid quote CSV.'],
        invalid_broker_quote_upload_size: ['فایل بیش از حد بزرگ است.', 'The file is too large.'],
        rate_limit: ['سقف موقت بارگذاری پر شد. یک دقیقه صبر کن.', 'Upload rate limit reached. Retry in one minute.'],
        unauthorized: ['دوباره وارد پنل مدیر شو.', 'Sign in to the admin panel again.'],
        forbidden: ['این عملیات به نشست مدیر نیاز دارد.', 'This operation requires an admin session.'],
        origin_required: ['بارگذاری را از همان دامنهٔ سایت انجام بده.', 'Upload from the site domain.'],
        cross_origin_request_denied: ['بارگذاری را از همان دامنهٔ سایت انجام بده.', 'Upload from the site domain.']
      };
      return tr(...(messages[code] || ['ثبت فایل ممکن نشد. ساختار CSV و اتصال سایت را بررسی کن.',
                                      'File could not be imported. Check CSV format and the connection.']));
    }

    async function loadMarkets() {
      const data = await request('/api/admin/low-tf-broker-quotes');
      markets = data.markets;
      if (!account.value) account.value = data.selected_context?.account_context || 'opo-eth';
      status.textContent = tr('نمادهای دارای منبع انتخاب‌شده', 'Markets with selected quote sources') +
        ' · ' + format(data.selected_markets.length) + ' / ' + format(data.markets.length);
    }

    const catalog = loadMarkets().catch(error => {
      message.textContent = errorLabel(error.message);
    });

    input.addEventListener('change', async () => {
      const current = ++selectionId;
      const files = Array.from(input.files || []);
      captures = [];
      rows.replaceChildren();
      submit.disabled = true;
      message.textContent = '';
      await catalog;
      if (current !== selectionId) return;
      if (files.length > 32) {
        message.textContent = tr('حداکثر ۳۲ CSV را با هم انتخاب کن.', 'Select up to 32 CSVs at once.');
        return;
      }
      for (const file of files) {
        const row = document.createElement('li');
        text(row, 'bdi', file.name);
        const picker = document.createElement('select');
        picker.setAttribute('aria-label', tr('نماد سایت برای ' + file.name, 'Site market for ' + file.name));
        picker.append(new Option(tr('تشخیص خودکار نماد از CSV', 'Match the market automatically'), ''),
                      ...markets.map(symbol => new Option(symbol, symbol)));
        row.append(' ', picker, ' ');
        const notice = text(row, 'span', '');
        rows.append(row);
        if (!file.size || file.size > 800000) {
          notice.textContent = tr('فایل خالی یا بزرگ‌تر از ۸۰۰ کیلوبایت است.', 'Empty file or over 800 KB.');
          continue;
        }
        try {
          const csv = await file.text();
          if (current !== selectionId) return;
          captures.push({ csv, picker, notice, accepted: false });
        } catch {
          if (current !== selectionId) return;
          notice.textContent = tr('مرورگر نتوانست فایل را بخواند. پس از توقف ثبت، دوباره انتخابش کن.',
                                  'Browser could not read the file. Select it again after capture stops.');
        }
      }
      if (current === selectionId) submit.disabled = !captures.length;
    });

    function batchBody(settings, files) {
      return JSON.stringify({ ...settings, captures: files.map(item => ({
        csv: item.csv, market_symbol: item.picker.value || null,
      })) });
    }

    upload.addEventListener('submit', async event => {
      event.preventDefault();
      const waiting = captures.filter(item => !item.accepted);
      if (!waiting.length) return;
      const fields = new FormData(upload);
      const rawCost = fields.get('cost').trim();
      const settings = {
        account_context: fields.get('account_context').trim(),
        extra_round_trip_bps: rawCost === '' ? null : Number(rawCost),
        select_for_forward: fields.has('select_for_forward'),
      };
      let imported = 0;
      submit.disabled = true;
      input.disabled = true;
      message.textContent = tr('در حال ثبت مظنه‌ها…', 'Importing quotes…');
      try {
        let offset = 0;
        while (offset < waiting.length) {
          const group = [];
          while (offset < waiting.length && group.length < 24) {
            const item = waiting[offset];
            if (encoder.encode(batchBody(settings, [...group, item])).length > 900000) {
              if (group.length) break;
              item.notice.textContent = errorLabel('invalid_broker_quote_upload_size');
              offset++;
              continue;
            }
            group.push(item);
            offset++;
          }
          if (!group.length) continue;
          const response = await request('/api/admin/low-tf-broker-quotes/batch', {
            method: 'POST', headers: { 'Content-Type': 'application/json' }, body: batchBody(settings, group),
          });
          for (const [index, result] of response.imports.entries()) {
            const item = group[index];
            if (result.status === 'accepted') {
              imported++;
              item.accepted = true;
              item.picker.disabled = true;
              item.notice.textContent = result.market_symbol + ' · ' +
                tr(format(result.inserted_samples) + ' نمونهٔ تازه', format(result.inserted_samples) + ' new samples');
            } else {
              item.notice.textContent = errorLabel(result.error);
            }
          }
        }
        message.textContent = tr(format(imported) + ' فایل پذیرفته شد.', format(imported) + ' files accepted.');
        await loadMarkets();
      } catch (error) {
        message.textContent = errorLabel(error.message);
      } finally {
        input.disabled = false;
        submit.disabled = captures.every(item => item.accepted);
      }
    });
  }
})();

