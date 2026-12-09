"""HTTP adapters for the standalone lower-timeframe comparison."""
from contextlib import closing
import csv
from datetime import datetime
import io
import json
import math
import re
import time
from urllib.parse import parse_qs

from broker_quote_replay import BrokerQuoteArchive
import low_tf_forward as study
import single_target_forward
from low_tf_runtime import FRAMES, SYMBOL, catalog, connection as _connection
from market_feeds import instrument
from timeframes import SIGNAL_TIMEFRAMES
from tools.ctrader.summarize_capture import COLUMNS


BATCH_UPLOAD = '/api/admin/low-tf-broker-quotes/batch'
ROUTES = {'/api/low-tf-forward': {'GET'}, '/api/admin/low-tf-broker-quotes': {'GET', 'POST'},
          BATCH_UPLOAD: {'POST'}}
CONTEXT_FIELDS = ('broker', 'broker_symbol', 'environment', 'account_context')
MAX_UPLOAD_CHARS = 800_000
MAX_BATCH_FILES = 24
REPLAY_LIMIT = 12


def _init(connection):
    study.init_tables(connection)
    connection.execute('''CREATE TABLE IF NOT EXISTS low_tf_broker_selection (
        id INTEGER PRIMARY KEY CHECK(id=1),
        context_json TEXT NOT NULL,
        extra_round_trip_bps REAL
    )''')
    connection.execute("""CREATE TABLE IF NOT EXISTS low_tf_market_broker_selection (
        symbol TEXT PRIMARY KEY,
        context_json TEXT NOT NULL,
        extra_round_trip_bps REAL
    )""")


def _archive(core):
    return BrokerQuoteArchive(core.DB_PATH.parent / 'broker_quotes.db')


def _selection(connection, symbol=SYMBOL):
    row = connection.execute('SELECT * FROM low_tf_market_broker_selection WHERE symbol=?', (symbol,)).fetchone()
    if row is None and symbol == SYMBOL:
        row = connection.execute('SELECT * FROM low_tf_broker_selection WHERE id=1').fetchone()
    if row is None:
        return None, None
    context = json.loads(row['context_json'])
    return (context, row['extra_round_trip_bps']) if context.get('market_symbol') == symbol else (None, None)


def _broker_summary(archive, context, pairs, cost, *, arm_names=study.ARMS, evidence=None):
    if not context:
        return {'state': 'awaiting_broker_quotes', 'basis': 'sampled_bid_ask_replay'}
    evidence = archive.evidence(context) if evidence is None else evidence
    if not evidence.get('available'):
        return {'state': 'awaiting_broker_quotes', 'basis': 'sampled_bid_ask_replay'}
    arms = {arm: {'plans': 0, 'resolved': 0, 'tp1_hits': 0, 'unknown': 0, 'no_fill': 0}
            for arm in arm_names}
    compared_pairs = 0
    for pair in pairs:
        results = {}
        replays = {}
        for arm, tally in arms.items():
            plan = pair[arm]
            if not plan:
                results[arm] = 0.0
                continue
            tally['plans'] += 1
            identity = json.dumps(plan, sort_keys=True)
            if identity not in replays:
                try:
                    replays[identity] = archive.replay({**plan, 'observed_at': pair['observed_at']},
                                                       context, extra_round_trip_bps=cost)
                except ValueError:
                    replays[identity] = {}
            replay = replays[identity]
            if replay.get('status') in {'EXPIRED', 'INVALIDATED'}:
                tally['no_fill'] += 1
                results[arm] = 0.0
            elif replay.get('price_path_r_after_spread') is not None:
                tally['resolved'] += 1
                tally['tp1_hits'] += replay.get('tp1_before_stop') is True
                results[arm] = replay.get('net_r')
            else:
                tally['unknown'] += 1
        entries = [replay.get('entry_price') for replay in replays.values()]
        matched_entry = (arm_names == study.ARMS or len(entries) == len(arm_names)
                         and entries[0] is not None and len(set(entries)) == 1)
        if (matched_entry and cost is not None and len(results) == len(arms)
                and all(value is not None for value in results.values())):
            compared_pairs += 1
    return {'state': 'sampled_quote_replay', 'basis': 'sampled_bid_ask_replay',
            'samples': evidence.get('samples', 0), 'plans_checked': len(pairs), 'arms': arms,
            'environment': context.get('environment'),
            'extra_cost_declared': cost is not None, 'costed_pairs': compared_pairs,
            'actual_execution_observed': False, 'entry_authority': False}


def _single_target_report(core, archive, symbol, context, cost):
    runtime = getattr(core, 'SINGLE_TARGET_RUNTIME', None)
    worker = runtime.state(symbol) if runtime else {'enabled': False, 'running': False}
    reports = {}
    if (core.DB_PATH.parent / 'single_target_forward.db').is_file():
        evidence = archive.evidence(context) if context else {}
        bounds = None
        if evidence.get('available'):
            bounds = [datetime.fromisoformat(evidence[key]).timestamp()
                      for key in ('first_utc', 'last_utc')]
        with closing(single_target_forward.connection(core)) as con, con:
            single_target_forward.init_tables(con)
            for frame in SIGNAL_TIMEFRAMES:
                result = single_target_forward.report(con, symbol, frame)
                plans = (single_target_forward.recent_plans(con, symbol, frame, *bounds)
                         if bounds else [])
                result['broker_replay'] = _broker_summary(archive, context, plans, cost,
                    arm_names=single_target_forward.ARMS, evidence=evidence)
                reports[frame] = result
    return {'frames': reports, 'timeframes': SIGNAL_TIMEFRAMES, 'worker': worker,
            'research_only': True, 'entry_authority': False, 'actual_execution_observed': False}


def _public_report(core, symbol=SYMBOL):
    with closing(_connection(core)) as connection, connection:
        _init(connection)
        context, cost = _selection(connection, symbol)
        reports = {frame: study.report(connection, symbol, frame) for frame in FRAMES}
        pairs = {frame: study.recent_plans(connection, symbol, frame, limit=REPLAY_LIMIT)
                 for frame in FRAMES} if context else {}
    archive = _archive(core)
    for frame, report in reports.items():
        report['broker_replay'] = _broker_summary(archive, context, pairs.get(frame, ()), cost)
    runtime = getattr(core, 'LOW_TF_RUNTIME', None)
    return {'symbol': symbol, 'markets': catalog(core), 'study': reports,
            'worker': runtime.state(symbol=symbol) if runtime else {'enabled': False, 'running': False},
            'single_target': _single_target_report(core, archive, symbol, context, cost),
            'research_only': True, 'entry_authority': False}


def _validate_cost(cost):
    if cost is not None and (type(cost) not in (float, int) or not math.isfinite(cost) or not 0 <= cost <= 1000):
        raise ValueError('invalid_broker_replay_cost')


def _validate_capture(text):
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_UPLOAD_CHARS:
        raise ValueError('invalid_broker_quote_upload_size')
    return text.encode('utf-8')


def _import(core, csv_bytes, context, cost, select):
    result = _archive(core).ingest_csv(csv_bytes, context, now=time.time())
    if select:
        with closing(_connection(core)) as connection, connection:
            _init(connection)
            previous, previous_cost = _selection(connection, context['market_symbol'])
            if cost is None and previous == context:
                cost = previous_cost
            connection.execute("""INSERT INTO low_tf_market_broker_selection
                (symbol,context_json,extra_round_trip_bps) VALUES (?,?,?)
                ON CONFLICT(symbol) DO UPDATE SET context_json=excluded.context_json,
                    extra_round_trip_bps=excluded.extra_round_trip_bps""",
                (context['market_symbol'], json.dumps(context, sort_keys=True), cost))
    return result


def _upload(core, body):
    fields = {*CONTEXT_FIELDS, 'csv', 'extra_round_trip_bps', 'select_for_forward'}
    if not isinstance(body, dict) or set(body) != fields or type(body['select_for_forward']) is not bool:
        raise ValueError('invalid_broker_quote_upload')
    raw = _validate_capture(body['csv'])
    context = {field: body[field] for field in CONTEXT_FIELDS}
    context['market_symbol'] = SYMBOL
    cost = body['extra_round_trip_bps']
    _validate_cost(cost)
    return _import(core, raw, context, cost, body['select_for_forward'])


def _capture_identity(content):
    try:
        reader = csv.reader(io.StringIO(content.removeprefix(chr(65279)), newline=''), strict=True)
        header, row = next(reader), next(reader)
    except (StopIteration, csv.Error) as exc:
        raise ValueError('invalid_quote_csv') from exc
    if tuple(header) != COLUMNS or len(row) != len(header):
        raise ValueError('invalid_quote_csv')
    return row[1], row[2], row[3]


def _exact_markets(broker_symbol, markets):
    ticker = broker_symbol.strip().upper().replace('-', '').replace('/', '').replace('_', '')
    exact = []
    for symbol in markets:
        _, market_ticker, base, _, crypto = instrument(symbol)
        if ticker == market_ticker or (crypto and ticker in {base + 'USD', base + 'USDT'}):
            exact.append(symbol)
    return exact


def _batch_upload(core, body):
    fields = {'captures', 'account_context', 'extra_round_trip_bps', 'select_for_forward'}
    if not isinstance(body, dict) or set(body) != fields or type(body['select_for_forward']) is not bool:
        raise ValueError('invalid_broker_quote_upload')
    alias = body['account_context']
    if not isinstance(alias, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{1,47}', alias):
        raise ValueError('invalid_broker_account_name')
    cost = body['extra_round_trip_bps']
    _validate_cost(cost)
    captures = body['captures']
    if not isinstance(captures, list) or not 1 <= len(captures) <= MAX_BATCH_FILES:
        raise ValueError('invalid_broker_quote_batch')
    markets = catalog(core)
    rows = []
    for capture in captures:
        row = {'status': 'rejected'}
        rows.append(row)
        try:
            if not isinstance(capture, dict) or set(capture) != {'csv', 'market_symbol'}:
                raise ValueError('invalid_broker_quote_upload')
            raw = _validate_capture(capture['csv'])
            broker, broker_symbol, environment = _capture_identity(capture['csv'])
            picked = capture['market_symbol']
            if picked is not None and (not isinstance(picked, str) or picked not in markets):
                raise ValueError('unsupported_market')
            candidates = _exact_markets(broker_symbol, markets)
            if picked and candidates and picked not in candidates:
                raise ValueError('broker_symbol_mapping_mismatch')
            market = picked or (candidates[0] if len(candidates) == 1 else None)
            if not market:
                raise ValueError('broker_symbol_needs_mapping')
            context = {'broker': broker, 'broker_symbol': broker_symbol, 'environment': environment,
                       'account_context': alias, 'market_symbol': market}
            result = _import(core, raw, context, cost, body['select_for_forward'])
            row.update(status='accepted', market_symbol=market, samples=result['samples'],
                       inserted_samples=result['inserted_samples'])
        except (TypeError, ValueError, UnicodeError) as exc:
            code = str(exc)
            permitted = {'unsupported_market', 'broker_symbol_needs_mapping', 'broker_symbol_mapping_mismatch', 'invalid_quote_csv',
                         'invalid_broker_quote_upload_size', 'broker_quote_conflicting_sample',
                         'broker_quote_future_timestamp', 'broker_quote_capture_too_long'}
            row['error'] = code if code in permitted else 'invalid_broker_quote_upload'
    return rows


def dispatch(core, environ, start_response, user, path, method):
    def reply(payload, status=200):
        return core.json_response(start_response, payload, status)

    if path == '/api/low-tf-forward' or method == 'GET':
        query = parse_qs(environ.get('QUERY_STRING', ''))
        symbol = query.get('symbol', [SYMBOL])[0]
        if symbol not in catalog(core):
            return reply({'error': 'unsupported_market'}, 400)
    if path == '/api/low-tf-forward':
        if not core.LIMITS.allow('low_tf_forward_report', user['id'], 12, 60):
            return reply({'error': 'rate_limit'}, 429)
        return reply(_public_report(core, symbol))
    if user['role'] != 'admin':
        return reply({'error': 'forbidden'}, 403)
    if method == 'POST':
        is_batch = path == BATCH_UPLOAD
        scope = 'low_tf_broker_batch' if is_batch else 'low_tf_broker_quote_upload'
        if not core.LIMITS.allow(scope, user['id'], 24 if is_batch else 8, 60):
            return reply({'error': 'rate_limit'}, 429)
        try:
            body = core.read_body(environ)
            result = {'imports': _batch_upload(core, body)} if is_batch else {'import': _upload(core, body)}
            return reply(result, 201)
        except (ValueError, TypeError, UnicodeError):
            return reply({'error': 'invalid_broker_quote_upload'}, 400)
    with closing(_connection(core)) as connection, connection:
        _init(connection)
        context, cost = _selection(connection, symbol)
        markets = catalog(core)
        selected = [market for market in markets if _selection(connection, market)[0] is not None]
    return reply({'markets': markets, 'selected_markets': selected,
                  'contexts': _archive(core).contexts(symbol), 'selected_context': context,
                  'extra_round_trip_bps': cost, 'actual_execution_observed': False})
