"""Prospective paired one-target research on exact market closes."""
from collections import Counter
import json
import math
import sqlite3

from low_tf_forward import supports_source
from market_feeds import CRYPTO_VENUES, instrument
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS
from trade_archive import canonical_json, data_fingerprint, source_context, validate_closed_bars


REVISION = 'all_frame_single_target_v1'
# Ready87 sealed this exact receipt. Collector scheduling and recovery can
# improve without moving an open pair to a different research cohort. A change
# to plan geometry, admission rules for that cohort, or outcomes needs a new ID.
RECIPE_ID = '509192122e21c3fcba4c036550ddb0b261a1c4a34e02034ecae1c73bd4064daa'
ARMS = ('near', 'standard')
TARGET_ATR = {'near': 0.75, 'standard': 1.25}
STOP_ATR = 1.0
HOLD_BARS = 6
ATR_BARS = 14
DECISION_BARS = ATR_BARS + 1
DIRECTION_BARS = 3
MIN_MOVE_ATR = 0.25
SETTLEMENT_SECONDS = 20
MIN_PAIRED_FILLS = 50
MIN_OBSERVATION_DAYS = 8
MAX_REPORT_PAIRS = 5_000
MAX_SETTLEMENT_BARS = 5_000
SESSION_CALENDAR_REQUIRED = 'single_target_session_calendar_required'
TWELVE_DATA_METALS = frozenset({'XAUUSD', 'XAGUSD'})


def continuous_feed(symbol, provider):
    if provider in CRYPTO_VENUES:
        return True
    prefix, ticker, _, _, _ = instrument(symbol)
    # Twelve Data's Forex v2 composite provides candles through non-trading
    # weekends, including precious metals. Do not extend this to its indices
    # or oil, or substitute these quotes for OANDA's session data.
    return provider == 'TWELVEDATA' and (prefix == 'FX' or ticker in TWELVE_DATA_METALS)


def needs_session_calendar(symbol, provider, frame):
    return frame in {'960', 'D'} and not continuous_feed(symbol, provider)


def connection(core):
    con = sqlite3.connect(core.DB_PATH.parent / 'single_target_forward.db', timeout=5)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con


def init_tables(con):
    con.execute("""CREATE TABLE IF NOT EXISTS single_target_cohorts (
        id TEXT PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
        provider TEXT NOT NULL, source_id TEXT NOT NULL, protocol TEXT NOT NULL,
        created_at REAL NOT NULL, last_origin INTEGER NOT NULL DEFAULT 0,
        observed INTEGER NOT NULL DEFAULT 0, reserved_until INTEGER NOT NULL DEFAULT 0,
        no_direction INTEGER NOT NULL DEFAULT 0, overlap INTEGER NOT NULL DEFAULT 0,
        cost_exceeds_near INTEGER NOT NULL DEFAULT 0
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS single_target_pairs (
        cohort_id TEXT NOT NULL REFERENCES single_target_cohorts(id), origin INTEGER NOT NULL,
        observed_at REAL NOT NULL, first_open INTEGER NOT NULL, mature_at INTEGER NOT NULL,
        plans TEXT NOT NULL, input_digest TEXT NOT NULL, frozen_digest TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending', result TEXT NOT NULL DEFAULT '{}',
        PRIMARY KEY (cohort_id, origin)
    )""")
    con.execute("""CREATE INDEX IF NOT EXISTS single_target_market
        ON single_target_cohorts(symbol,timeframe,last_origin DESC)""")
    con.execute("""CREATE INDEX IF NOT EXISTS single_target_pending
        ON single_target_pairs(cohort_id,state,mature_at)""")


def _protocol(context, cost_bps):
    return {
        'revision': REVISION, 'recipe': RECIPE_ID, 'context': context,
        'cost_bps': cost_bps, 'target_atr': TARGET_ATR, 'stop_atr': STOP_ATR,
        'hold_bars': HOLD_BARS, 'entry': 'first_full_candle_open_inside_both_arms',
        'direction': 'three_closed_candle_momentum', 'minimum_move_atr': MIN_MOVE_ATR,
        'cost_basis': 'assumed_model_cost', 'same_candle_collision': 'stop_first',
    }


def _digest(row, protocol):
    fields = ('origin', 'observed_at', 'first_open', 'mature_at', 'plans', 'input_digest')
    return data_fingerprint({'protocol': protocol, **{field: row[field] for field in fields}})


def _plans(prefix, protocol, origin, first_open):
    context = protocol['context']
    atr = sum(max(new['high'] - new['low'], abs(new['high'] - old['close']),
                  abs(new['low'] - old['close']))
              for old, new in zip(prefix, prefix[1:])) / ATR_BARS
    entry = prefix[-1]['close']
    change = entry - prefix[-1 - DIRECTION_BARS]['close']
    if atr <= 0 or abs(change) < MIN_MOVE_ATR * atr:
        return None
    direction = 1 if change > 0 else -1
    stop = entry - direction * STOP_ATR * atr
    targets = {arm: entry + direction * multiple * atr for arm, multiple in TARGET_ATR.items()}
    if stop <= 0 or min(targets.values()) <= 0 or abs(entry - stop) <= 1e-18:
        return None
    shared = {'symbol': context['symbol'], 'timeframe': context['timeframe'],
              'data_provider': context['provider'], 'source_id': context['source_id'],
              'side': 'LONG' if direction == 1 else 'SHORT', 'entry': entry, 'stop': stop,
              'signal_time': origin, 'expires_at': first_open,
              'tracking_expected_first_open': first_open, 'max_hold_bars': HOLD_BARS,
              'target_count': 1, 'round_trip_cost_bps': protocol['cost_bps']}
    return {arm: {**shared, 'tp1': target} for arm, target in targets.items()}


def _evaluate(plan, candles):
    direction = 1 if plan['side'] == 'LONG' else -1
    stop, target = plan['stop'], plan['tp1']
    for bar in candles:
        if direction * (bar['open'] - stop) <= 0:
            return bar['open'], 'stop', False
        if direction * (bar['open'] - target) >= 0:
            return target, 'tp', False
        adverse = bar['low'] if direction == 1 else bar['high']
        favorable = bar['high'] if direction == 1 else bar['low']
        stopped = direction * (adverse - stop) <= 0
        targeted = direction * (favorable - target) >= 0
        if stopped:
            return stop, 'stop', targeted
        if targeted:
            return target, 'tp', False
    return candles[-1]['close'], 'time_exit', False


def _settle(plans, candles):
    entry = candles[0]['open']
    shared = plans['near']
    direction = 1 if shared['side'] == 'LONG' else -1
    if direction * (entry - shared['stop']) <= 0 or direction * (entry - shared['tp1']) >= 0:
        # Both arms reject the same gap to preserve the paired entry.
        return 'no_fill', {}
    risk = abs(shared['entry'] - shared['stop'])
    cost = entry * shared['round_trip_cost_bps'] / 10_000 / risk
    arms = {}
    for name, plan in plans.items():
        exit_price, reason, ambiguous = _evaluate(plan, candles)
        arms[name] = {'exit': reason, 'ambiguous_stop_first': ambiguous,
                      'net_r': direction * (exit_price - entry) / risk - cost}
    return 'settled', {'arms': arms, 'outcome_digest': data_fingerprint(candles),
                       'cost_r': cost}


def _advance(con, protocol, cohort, indexed, now, seconds):
    rows = con.execute("""SELECT * FROM single_target_pairs
        WHERE cohort_id=? AND state='pending' AND mature_at+?<=?
        ORDER BY origin LIMIT 100""", (cohort['id'], SETTLEMENT_SECONDS, now)).fetchall()
    for row in rows:
        stamps = range(row['first_open'], row['mature_at'], seconds)
        if row['frozen_digest'] != _digest(row, protocol):
            state, result = 'excluded', {'reason': 'frozen_digest_mismatch'}
        elif any(stamp not in indexed for stamp in stamps):
            if now < row['mature_at'] + 2 * seconds:
                continue
            state, result = 'excluded', {'reason': 'outcome_history_gap'}
        else:
            state, result = _settle(json.loads(row['plans']), [indexed[t] for t in stamps])
        con.execute("""UPDATE single_target_pairs SET state=?,result=?
            WHERE cohort_id=? AND origin=? AND state='pending'""",
                    (state, canonical_json(result), cohort['id'], row['origin']))


def oldest_pending_open(con, context):
    row = con.execute('''SELECT MIN(p.first_open) FROM single_target_pairs p
        JOIN single_target_cohorts c ON c.id=p.cohort_id
        WHERE c.symbol=? AND c.timeframe=? AND c.provider=? AND c.source_id=? AND p.state='pending' ''',
            (context['symbol'], context['timeframe'], context['provider'], context['source_id'])).fetchone()
    return row[0]


def observe(con, *, context, candles, now, cost_bps):
    """Settle matching cohorts and freeze a decision following a new closed candle."""
    context = source_context(context)
    frame, symbol, provider = (context[key] for key in ('timeframe', 'symbol', 'provider'))
    if frame not in SIGNAL_TIMEFRAMES or not supports_source(symbol, provider):
        raise ValueError('unsupported_single_target_context')
    if (type(now) not in (int, float) or not math.isfinite(now)
            or type(cost_bps) not in (int, float) or not math.isfinite(cost_bps) or not 0 <= cost_bps <= 5000):
        raise ValueError('invalid_single_target_receipt')
    now, cost_bps = float(now), float(cost_bps)
    # Pending pairs can be older than the recent decision window after a
    # delayed scan or a restart. Never discard supplied exact outcome bars
    # just because they precede the 15 candles used for a new decision.
    bars = validate_closed_bars(candles[-MAX_SETTLEMENT_BARS:], context, now=now)
    indexed = {bar['time']: bar for bar in bars}
    if list(indexed) != sorted(indexed) or len(indexed) != len(bars):
        raise ValueError('non_monotonic_single_target_history')
    seconds = TIMEFRAME_SECONDS[frame]
    if not bars:
        raise ValueError('single_target_history_unavailable')
    origin = bars[-1]['time'] + seconds
    protocol = _protocol(context, cost_bps)
    identity = data_fingerprint(protocol)
    con.execute("""INSERT OR IGNORE INTO single_target_cohorts
        (id,symbol,timeframe,provider,source_id,protocol,created_at) VALUES (?,?,?,?,?,?,?)""",
                (identity, symbol, frame, provider, context['source_id'], canonical_json(protocol), now))
    cohort = con.execute('SELECT * FROM single_target_cohorts WHERE id=?', (identity,)).fetchone()
    eligible = con.execute("""SELECT * FROM single_target_cohorts
        WHERE symbol=? AND timeframe=? AND provider=? AND source_id=? AND id!=?
        AND EXISTS (SELECT 1 FROM single_target_pairs
            WHERE cohort_id=single_target_cohorts.id AND state='pending' AND mature_at+?<=?)
        ORDER BY last_origin DESC LIMIT 10""",
                           (symbol, frame, provider, context['source_id'], identity,
                            SETTLEMENT_SECONDS, now)).fetchall()
    _advance(con, protocol, cohort, indexed, now, seconds)
    for other in eligible:
        earlier = json.loads(other['protocol'])
        if earlier == {**protocol, 'cost_bps': earlier.get('cost_bps')}:
            _advance(con, earlier, other, indexed, now, seconds)
    result = {'state': 'already_observed', 'origin': origin, 'cohort_id': identity}
    if needs_session_calendar(symbol, provider, frame):
        return {**result, 'state': 'waiting', 'reason': SESSION_CALENDAR_REQUIRED}
    if not origin + SETTLEMENT_SECONDS <= now < origin + seconds:
        return {**result, 'state': 'waiting', 'reason': 'single_target_waiting_for_close'}
    if origin <= cohort['last_origin']:
        return result
    if len(bars) < DECISION_BARS:
        return {**result, 'state': 'waiting', 'reason': 'single_target_history_unavailable'}
    # A weekday gap or holiday can make a session instrument unusable. Missing
    # market candles are excluded and are never synthesized.
    prefix = bars[-DECISION_BARS:]
    if any(b['time'] - a['time'] != seconds for a, b in zip(prefix, prefix[1:])):
        return {**result, 'state': 'waiting', 'reason': 'single_target_history_gap'}
    first_open, mature_at = origin + seconds, origin + (HOLD_BARS + 1) * seconds
    plans = _plans(prefix, protocol, origin, first_open)
    reserved_until, no_direction, overlap, exceeds = cohort['reserved_until'], 0, 0, 0
    if not plans:
        result['state'], no_direction = 'no_direction', 1
    elif first_open < reserved_until:
        result['state'], overlap = 'overlap', 1
    else:
        near = plans['near']
        # Keep costly pairs to measure the trade-off, with an explicit coverage counter.
        exceeds = int(abs(near['tp1'] - near['entry']) <= near['entry'] * cost_bps / 10_000)
        record = {'origin': origin, 'observed_at': now, 'first_open': first_open, 'mature_at': mature_at,
                  'plans': canonical_json(plans), 'input_digest': data_fingerprint(prefix)}
        con.execute("""INSERT INTO single_target_pairs
            (cohort_id,origin,observed_at,first_open,mature_at,plans,input_digest,frozen_digest)
            VALUES(?,?,?,?,?,?,?,?)""",
                    (identity, origin, now, first_open, mature_at, record['plans'], record['input_digest'],
                     _digest(record, protocol)))
        reserved_until, result['state'] = mature_at, 'pair_frozen'
    con.execute("""UPDATE single_target_cohorts SET last_origin=?,reserved_until=?,observed=observed+1,
        no_direction=no_direction+?,overlap=overlap+?,cost_exceeds_near=cost_exceeds_near+?
        WHERE id=?""", (origin, reserved_until, no_direction, overlap, exceeds, identity))
    return result


def _selected(con, symbol, timeframe):
    return con.execute("""SELECT * FROM single_target_cohorts WHERE symbol=? AND timeframe=? AND last_origin>0
        ORDER BY last_origin DESC,created_at DESC,id DESC LIMIT 1""", (symbol, timeframe)).fetchone()


def report(con, symbol, timeframe):
    result = {'observed_origins': 0, 'paired_fills': 0, 'pending_pairs': 0, 'no_fill_pairs': 0,
              'excluded_pairs': 0, 'near_target_below_cost_pairs': 0, 'metrics': None,
              'sample_sufficient': False, 'holding_bars': HOLD_BARS,
              'minimum_paired_fills': MIN_PAIRED_FILLS, 'target_atr': TARGET_ATR, 'stop_atr': STOP_ATR}
    cohort = _selected(con, symbol, timeframe)
    if cohort is None:
        return result
    counts = dict(con.execute("""SELECT state,COUNT(*) FROM single_target_pairs
        WHERE cohort_id=? GROUP BY state""", (cohort['id'],)).fetchall())
    result.update(last_origin=cohort['last_origin'], observed_origins=cohort['observed'],
                  no_direction_origins=cohort['no_direction'], overlap_origins=cohort['overlap'],
                  near_target_below_cost_pairs=cohort['cost_exceeds_near'], provider=cohort['provider'],
                  round_trip_cost_bps=json.loads(cohort['protocol'])['cost_bps'],
                  paired_fills=counts.get('settled', 0), pending_pairs=counts.get('pending', 0),
                  no_fill_pairs=counts.get('no_fill', 0), excluded_pairs=counts.get('excluded', 0))
    if not counts.get('settled'):
        return result
    rows = con.execute("""SELECT origin,result FROM single_target_pairs WHERE cohort_id=? AND state='settled'
        ORDER BY origin DESC LIMIT ?""", (cohort['id'], MAX_REPORT_PAIRS)).fetchall()
    days = len({row['origin'] // 86_400 for row in rows})
    arms = [json.loads(row['result'])['arms'] for row in rows]
    metrics = {}
    for name in ARMS:
        outcomes = Counter(item[name]['exit'] for item in arms)
        metrics[name] = {'tp_before_stop': outcomes['tp'], 'stop': outcomes['stop'],
                         'time_exit': outcomes['time_exit'],
                         'ambiguous_stop_first': sum(item[name]['ambiguous_stop_first'] for item in arms),
                         'mean_net_r': math.fsum(item[name]['net_r'] for item in arms) / len(rows)}
    result.update(metrics=metrics, scored_pairs=len(rows), observation_days=days,
                  sample_sufficient=len(rows) >= MIN_PAIRED_FILLS and days >= MIN_OBSERVATION_DAYS)
    return result


def recent_plans(con, symbol, timeframe, first_covered, last_covered, *, limit=2):
    cohort = _selected(con, symbol, timeframe)
    if cohort is None:
        return []
    protocol = json.loads(cohort['protocol'])
    rows = con.execute("""SELECT * FROM single_target_pairs WHERE cohort_id=? AND first_open BETWEEN ? AND ?
        ORDER BY origin DESC LIMIT ?""", (cohort['id'], first_covered, last_covered, limit)).fetchall()
    return [{'observed_at': row['observed_at'], **json.loads(row['plans'])}
            for row in rows if row['frozen_digest'] == _digest(row, protocol)]

