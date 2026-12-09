"""Prospective comparison of an independent AI filter and frozen engine plans.

This additive ledger has no order, entry, model-promotion or network authority.
AI opposition means zero exposure to the ORIGINAL engine plan, never a made-up
opposite trade. Actual reply receipt precedes execution; old TP touches are not
backfilled. Existing native tracking defines partial exits, fees and collisions.
"""
from collections import Counter
import copy
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import statistics
import time

from performance import qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS
from trade_archive import canonical_json, data_fingerprint, source_context, validate_closed_bars
from trade_tracker import evaluate_tracking, parse_utc_timestamp, TERMINAL_STATES, TARGET_WEIGHTS

REVISION = 'independent_ai_original_plan_filter_v55'
MIN_PAIRS = 50
MAX_ROWS = 5000
MAX_COHORTS = 3
MAX_ACTIVE = 8
MAX_AUDITS = 2
PLAN_FIELDS = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3', 'signal_time',
               'max_hold_bars', 'round_trip_cost_bps', 'expires_at', 'symbol',
               'source_symbol', 'timeframe', 'data_provider', 'input_digest', 'holding_policy',
               'exit_policy', 'target_count', 'target_weights')


def _json(value):
    return canonical_json(value)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('independent_forward_invalid_number')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('independent_forward_invalid_number')
    return result


def _text(value, name, maximum=256):
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise ValueError('independent_forward_invalid_' + name)
    return value


def _code(exc):
    value = str(exc)
    return value if re.fullmatch(r'[a-z][a-z0-9_]{0,99}', value) else 'independent_forward_evidence_invalid'


def _rows(con, sql, args=()):
    cursor = con.execute(sql, args)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _row(con, sql, args=()):
    return next(iter(_rows(con, sql, args)), None)


@lru_cache(maxsize=1)
def protocol():
    root = Path(__file__).resolve().parent
    names = ('independent_ai_forward.py', 'trade_tracker.py', 'performance.py',
             'trade_archive.py', 'timeframes.py')
    return {'revision': REVISION,
            'source_sha256': {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names},
            'execution': 'first_source_aligned_open_strictly_after_ai_reply',
            'pre_entry_guard': 'original_tp1_or_sl_touch_expires_opportunity',
            'exit': 'frozen_explicit_target_allocation_or_pinned_native_default_original_stop_and_hold',
            'collision': 'stop_first_and_ambiguous_excluded',
            'cost': 'frozen_declared_round_trip_bps_not_broker_fills',
            'independence': 'full_original_hold_reserved_before_outcome',
            'comparison': 'agree_keeps_original_plan_opposite_or_wait_is_flat_zero',
            'entry_authority': False, 'automatic_promotion': False}


def init_tables(con):
    # No executescript: do not commit the caller's existing transaction.
    con.execute('''CREATE TABLE IF NOT EXISTS independent_ai_forward_cohorts(
      id TEXT PRIMARY KEY,symbol TEXT NOT NULL,timeframe TEXT NOT NULL,
      context_json TEXT NOT NULL,protocol_json TEXT NOT NULL,activated_at REAL NOT NULL)''')
    con.execute('''CREATE TABLE IF NOT EXISTS independent_ai_forward_origins(
      review_id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,received_at REAL NOT NULL,registered_at REAL NOT NULL,
      execution_time INTEGER NOT NULL,independent INTEGER NOT NULL,
      receipt_json TEXT NOT NULL,receipt_digest TEXT NOT NULL,
      plan_json TEXT NOT NULL,plan_digest TEXT NOT NULL,
      prefix_json TEXT NOT NULL,prefix_digest TEXT NOT NULL,
      comparison TEXT NOT NULL,status TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',
      state_json TEXT NOT NULL,state_digest TEXT NOT NULL,
      processed_end INTEGER NOT NULL DEFAULT 0,processed_digest TEXT NOT NULL DEFAULT '',
      last_checked_at REAL NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '')''')
    con.execute('CREATE INDEX IF NOT EXISTS independent_ai_forward_queue ON independent_ai_forward_origins(status,last_checked_at)')
    con.execute('CREATE INDEX IF NOT EXISTS independent_ai_forward_cohort ON independent_ai_forward_origins(cohort_id,execution_time)')


def _sanitize(receipt):
    if not isinstance(receipt, dict):
        raise ValueError('independent_forward_invalid_receipt')
    source = source_context(receipt)
    result = {**source, 'review_id': _text(receipt.get('review_id'), 'review_id', 160)}
    for name in ('configuration_id', 'recipe_id', 'ai_provider', 'ai_model'):
        result[name] = _text(receipt.get(name), name)
    result['ai_identity'] = _text(receipt.get('ai_identity', receipt.get('analysis_revision', REVISION)), 'ai_identity')
    result['input_digest'] = _text(receipt.get('input_digest'), 'input_digest')
    if not re.fullmatch(r'[a-f0-9]{64}', result['input_digest']):
        raise ValueError('independent_forward_invalid_input_digest')
    for name in ('received_at', 'request_started_at', 'last_closed_time'):
        result[name] = _number(receipt.get(name))
    result['engine_entry_ready'] = receipt.get('engine_entry_ready') is True
    result['exact'] = receipt.get('exact') is True
    result['sources_consistent'] = receipt.get('sources_consistent') is True
    opinion = receipt.get('ai_opinion')
    direction = opinion.get('direction') if isinstance(opinion, dict) else None
    if direction not in ('LONG', 'SHORT', 'WAIT'):
        raise ValueError('independent_forward_invalid_ai_direction')
    result['ai_opinion'] = {'direction': direction}
    raw = receipt.get('frozen_engine_candidate')
    result['frozen_engine_candidate'] = {key: copy.deepcopy(raw[key]) for key in PLAN_FIELDS if key in raw} if isinstance(raw, dict) else {}
    bars = receipt.get('closed_candles')
    if not isinstance(bars, list) or len(bars) > 400:
        bars = []
    keys = ('time', 'open', 'high', 'low', 'close', 'volume', 'symbol', 'timeframe', 'provider', 'source_id')
    result['closed_candles'] = [{key: copy.deepcopy(bar[key]) for key in keys if key in bar}
                                if isinstance(bar, dict) else None for bar in bars[-40:]]
    return result


def _exit_policy(raw):
    explicit = raw.get('exit_policy')
    if explicit is not None and not isinstance(explicit, dict):
        raise ValueError('independent_forward_exit_policy_unsupported')
    explicit = explicit or {}
    allowed = {'target_count', 'target_weights', 'weights', 'stop_policy', 'revision', 'protocol', 'name',
               'mode', 'move_stop_to_entry', 'break_even_after_target'}
    if set(explicit) - allowed or explicit.get('stop_policy', 'original') not in ('original', 'fixed', 'original_stop'):
        raise ValueError('independent_forward_exit_policy_unsupported')
    if (explicit.get('move_stop_to_entry') or explicit.get('break_even_after_target')
            or explicit.get('mode', 'fixed') not in ('fixed', 'partial_targets', 'fixed_targets', 'staged_targets', 'native', 'native_targets')):
        raise ValueError('independent_forward_exit_policy_unsupported')
    weights = raw.get('target_weights', explicit.get('target_weights', explicit.get('weights')))
    count = raw.get('target_count', explicit.get('target_count', len(weights) if isinstance(weights, (list, tuple)) else 3))
    if type(count) is not int or count not in (2, 3):
        raise ValueError('independent_forward_exit_policy_unsupported')
    if weights is None:
        if count != 3:
            raise ValueError('independent_forward_exit_weights_missing')
        weights = list(TARGET_WEIGHTS)
    if not isinstance(weights, (list, tuple)) or len(weights) != count:
        raise ValueError('independent_forward_exit_policy_unsupported')
    weights = [_number(value) for value in weights]
    total = sum(weights)
    if math.isclose(total, 100., abs_tol=1e-8):
        weights = [value / 100. for value in weights]
    if not math.isclose(sum(weights), 1., abs_tol=1e-8) or any(not 0 < value <= 1 for value in weights):
        raise ValueError('independent_forward_exit_policy_unsupported')
    # Conflicting duplicated declarations must not silently select one policy.
    for key in ('target_count', 'target_weights'):
        if key in raw and key in explicit and raw[key] != explicit[key]:
            raise ValueError('independent_forward_exit_policy_conflict')
    return {'target_count': count, 'target_weights': weights, 'stop_policy': 'original',
            'declaration_digest': _hash({key: raw[key] for key in ('exit_policy', 'target_count', 'target_weights') if key in raw})}


def _track(plan, state, bar, now):
    """Reuse native fill/collision/horizon semantics with declared target allocation."""
    policy = plan['frozen_exit_policy']
    count, weights = policy['target_count'], policy['target_weights']
    native = dict(plan)
    if count == 2:
        # Only an internal evaluator slot aliases TP2; the immutable native
        # plan and public receipt retain exactly their original two levels.
        native['tp3'] = native['tp2']
    state, events = evaluate_tracking(native, state, [bar], now, TIMEFRAME_SECONDS)
    if count == 2 and state.get('target_stage', 0) >= 2:
        state.update(target_stage=2, tp3_hit_at='')
        if state['status'] == 'TARGET_COMPLETE':
            state['close_reason'] = 'tp2_hit'
    if state['status'] in ('TARGET_COMPLETE', 'STOPPED', 'TIME_EXIT'):
        fill, stop = state['entry_fill'], plan['stop']
        risk = abs(fill - stop)
        sign = 1 if plan['side'] == 'LONG' else -1
        stage = min(count, state['target_stage'])
        gross = sum(weights[index] * sign * (plan['tp' + str(index + 1)] - fill) / risk for index in range(stage))
        gross += sum(weights[stage:]) * sign * (state['exit_price'] - fill) / risk
        state['gross_r'] = gross
        state['result'] = 'WIN' if gross > 1e-9 else 'LOSS' if gross < -1e-9 else 'BREAKEVEN'
    return state, events


def _prepare(receipt, now):
    context = {key: receipt[key] for key in ('symbol', 'timeframe', 'provider', 'source_id',
               'configuration_id', 'recipe_id', 'ai_provider', 'ai_model', 'ai_identity', 'engine_entry_ready')}
    raw = receipt['frozen_engine_candidate']
    side = raw.get('side')
    direction = receipt['ai_opinion']['direction']
    comparison = ('wait' if direction == 'WAIT' else 'no_engine_plan' if side not in ('LONG', 'SHORT')
                  else 'agree' if direction == side else 'opposite')
    context['cost_bps'] = None
    context['exit_policy'] = None
    try:
        context['exit_policy'] = _exit_policy(raw)
    except (ValueError, TypeError, OverflowError):
        pass
    try:
        cost = _number(raw.get('round_trip_cost_bps'))
        if not 0 <= cost <= 600:
            raise ValueError('independent_forward_cost_unknown')
        context['cost_bps'] = cost
    except (ValueError, TypeError, OverflowError):
        pass
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    received, started, closed = (receipt[key] for key in ('received_at', 'request_started_at', 'last_closed_time'))
    execution = int(closed + (math.floor((received - closed) / seconds) + 1) * seconds)
    plan, prefix = {}, {}
    reason = ''
    try:
        if (received <= 0 or started <= 0 or started > received or received > now + 5
                or now - received > 120 or execution <= now or closed != int(closed)):
            raise ValueError('independent_forward_first_realtime_receipt_required')
        if not receipt['exact'] or not receipt['sources_consistent']:
            raise ValueError('independent_forward_exact_source_required')
        if not closed + seconds <= started <= received < closed + 3 * seconds:
            raise ValueError('independent_forward_stale_input')
        if side not in ('LONG', 'SHORT'):
            raise ValueError('independent_forward_no_engine_plan')
        if context['cost_bps'] is None:
            raise ValueError('independent_forward_cost_unknown')
        if context['exit_policy'] is None:
            raise ValueError('independent_forward_exit_policy_unsupported')
        if (str(raw.get('source_symbol') or raw.get('symbol')) != context['symbol']
                or str(raw.get('timeframe')) != context['timeframe']
                or raw.get('data_provider') != context['provider']):
            raise ValueError('independent_forward_plan_source_mismatch')
        if _number(raw.get('signal_time')) != closed + seconds:
            raise ValueError('independent_forward_stale_engine_plan')
        if 'input_digest' in raw and raw['input_digest'] != receipt['input_digest']:
            raise ValueError('independent_forward_plan_input_mismatch')
        hold = raw.get('max_hold_bars')
        if type(hold) is not int or not 1 <= hold <= 1200:
            raise ValueError('independent_forward_holding_policy_missing')
        if (isinstance(raw.get('holding_policy'), dict) and 'max_hold_bars' in raw['holding_policy']
                and raw['holding_policy']['max_hold_bars'] != hold):
            raise ValueError('independent_forward_holding_policy_mismatch')
        expiry = raw.get('expires_at')
        if expiry and (not parse_utc_timestamp(expiry) or parse_utc_timestamp(expiry) < execution):
            raise ValueError('independent_forward_entry_expired')
        plan = {**copy.deepcopy(raw), 'symbol': context['symbol'], 'timeframe': context['timeframe'],
                'signal_time': execution, 'tracking_expected_first_open': execution,
                'recorded_at': received, 'round_trip_cost_bps': context['cost_bps'],
                'frozen_exit_policy': context['exit_policy']}
        native = dict(plan)
        if context['exit_policy']['target_count'] == 2:
            native['tp3'] = native['tp2']
        evaluate_tracking(native, None, [], int(received), TIMEFRAME_SECONDS)
        rows = validate_closed_bars(receipt['closed_candles'], context, now=started)
        if (len(rows) < 2 or rows[-1]['time'] != closed
                or any(b['time'] - a['time'] != seconds for a, b in zip(rows, rows[1:]))):
            raise ValueError('independent_forward_reference_history_invalid')
        prefix = {'start': rows[0]['time'], 'end': int(closed + seconds),
                  'digest': data_fingerprint(rows)}
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        reason = _code(exc)
    return context, comparison, execution, plan, prefix, reason


def register(core, receipt, *, now=None):
    """Observer callback after durable valid AI completion; duplicate IDs never rewrite."""
    now = _number(time.time() if now is None else now)
    try:
        frozen = _sanitize(receipt)
        context, comparison, execution, plan, prefix, reason = _prepare(frozen, now)
        # Reject non-JSON/nonfinite accidental callback data before opening a
        # transaction; it must never poison an already paid review result.
        for value in (frozen, context, plan, prefix):
            _json(value)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return {'recorded': False, 'reason': _code(exc), 'entry_authority': False}
    with core.db() as con:
        con.execute('BEGIN IMMEDIATE')
        init_tables(con)
        old = _row(con, 'SELECT receipt_digest FROM independent_ai_forward_origins WHERE review_id=?', (frozen['review_id'],))
        if old:
            return {'recorded': False, 'reason': 'already_recorded' if old['receipt_digest'] == _hash(frozen) else 'immutable_receipt_conflict',
                    'entry_authority': False}
        # When integrated, independently bind the callback to the committed
        # review. Pure ledger users without that service table remain trusted
        # local callers; there is deliberately no HTTP registration endpoint.
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_reviews'").fetchone():
            completed = _row(con, 'SELECT state,receipt_json FROM independent_reviews WHERE id=?', (frozen['review_id'],))
            try:
                valid_completed = (completed and completed['state'] == 'complete'
                                   and _sanitize(json.loads(completed['receipt_json'])) == frozen)
            except (ValueError, TypeError, KeyError, OverflowError):
                valid_completed = False
            if not valid_completed:
                return {'recorded': False, 'reason': 'independent_forward_completed_review_required', 'entry_authority': False}
        declared = protocol()
        cohort = _hash([context, declared])
        con.execute('INSERT OR IGNORE INTO independent_ai_forward_cohorts VALUES(?,?,?,?,?,?)',
                    (cohort, context['symbol'], context['timeframe'], _json(context), _json(declared), frozen['received_at']))
        previous = _row(con, 'SELECT received_at FROM independent_ai_forward_origins WHERE cohort_id=? ORDER BY received_at DESC LIMIT 1', (cohort,))
        if previous and frozen['received_at'] < previous['received_at']:
            reason = reason or 'independent_forward_out_of_order_receipt'
        occupied = _row(con, 'SELECT execution_time,plan_json FROM independent_ai_forward_origins WHERE cohort_id=? AND independent=1 ORDER BY execution_time DESC LIMIT 1', (cohort,))
        independent = bool(not reason and (not occupied or execution >= occupied['execution_time'] +
                           json.loads(occupied['plan_json'])['max_hold_bars'] * TIMEFRAME_SECONDS[context['timeframe']]))
        # Keep all valid completed opinions, including explicitly unscorable plans.
        state = {}
        con.execute('''INSERT INTO independent_ai_forward_origins
          (review_id,cohort_id,received_at,registered_at,execution_time,independent,receipt_json,receipt_digest,
           plan_json,plan_digest,prefix_json,prefix_digest,comparison,status,reason,state_json,state_digest)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (frozen['review_id'], cohort, frozen['received_at'], now, execution, int(independent),
                     _json(frozen), _hash(frozen), _json(plan), _hash(plan), _json(prefix), _hash(prefix),
                     comparison, 'DIRECTION_ONLY' if reason else 'PENDING', reason, _json(state), _hash(state)))
    return {'recorded': True, 'cohort_id': cohort, 'independent': independent,
            'status': 'DIRECTION_ONLY' if reason else 'PENDING', 'reason': reason,
            'entry_authority': False}


def _integrity(row):
    context, declared = json.loads(row['context_json']), json.loads(row['protocol_json'])
    if row['cohort_id'] != _hash([context, declared]):
        raise ValueError('independent_forward_integrity_failed')
    for name in ('receipt', 'plan', 'prefix', 'state'):
        if _hash(json.loads(row[name + '_json'])) != row[name + '_digest']:
            raise ValueError('independent_forward_integrity_failed')
    receipt, plan = json.loads(row['receipt_json']), json.loads(row['plan_json'])
    prepared = _prepare(receipt, row['registered_at'])
    if (prepared[0] != context or prepared[1] != row['comparison'] or prepared[2] != row['execution_time']
            or prepared[3] != plan or row['received_at'] != receipt['received_at']):
        raise ValueError('independent_forward_integrity_failed')
    return context, plan, receipt, declared


def _advance_one(con, row, archive, now):
    context, plan, receipt, declared = _integrity(row)
    if declared != protocol():
        raise ValueError('independent_forward_protocol_changed')
    prefix = json.loads(row['prefix_json'])
    old = validate_closed_bars(archive.read(context, start=prefix['start'], end=prefix['end']), context, now=now)
    if len(old) < (prefix['end'] - prefix['start']) // TIMEFRAME_SECONDS[context['timeframe']]:
        raise ValueError('independent_forward_reference_unavailable')
    if data_fingerprint(old) != prefix['digest']:
        raise ValueError('independent_forward_reference_changed')
    seconds, execution = TIMEFRAME_SECONDS[context['timeframe']], row['execution_time']
    if now < execution + seconds:
        return False
    end = min(execution + plan['max_hold_bars'] * seconds,
              execution + int((now - execution) // seconds) * seconds)
    if row['processed_end'] and row['status'] in ('CLOSED', 'NO_FILL'):
        end = row['processed_end']
    start = int(receipt['last_closed_time']) + seconds
    bars = validate_closed_bars(archive.read(context, start=start, end=end), context, now=now)
    if row['processed_end'] and data_fingerprint([bar for bar in bars if bar['time'] < row['processed_end']]) != row['processed_digest']:
        raise ValueError('independent_forward_history_changed')
    expected, consumed, state = start, [], None
    status, reason = '', ''
    for bar in bars:
        if bar['time'] != expected:
            raise ValueError('independent_forward_history_incomplete')
        consumed.append(bar)
        expected += seconds
        if bar['time'] < execution:
            stop_hit = bar['low'] <= plan['stop'] if plan['side'] == 'LONG' else bar['high'] >= plan['stop']
            tp_hit = bar['high'] >= plan['tp1'] if plan['side'] == 'LONG' else bar['low'] <= plan['tp1']
            if stop_hit or tp_hit:
                status, reason = 'NO_FILL', 'pre_entry_target_or_stop_reached'
                break
            continue
        state, _ = _track(plan, state, bar, bar['time'] + seconds)
        if state['status'] in TERMINAL_STATES:
            status = 'NO_FILL' if state['status'] in ('INVALIDATED', 'EXPIRED') else 'CLOSED'
            reason = state.get('close_reason', '') if status == 'NO_FILL' else ''
            break
    if not status and (not consumed or expected < end):
        raise ValueError('independent_forward_history_incomplete')
    if not status:
        status = 'OPEN'
    state = state or {}
    con.execute('''UPDATE independent_ai_forward_origins SET status=?,reason=?,state_json=?,
      state_digest=?,processed_end=?,processed_digest=?,last_checked_at=?,last_error='' WHERE review_id=?''',
                (status, reason, _json(state), _hash(state), expected, data_fingerprint(consumed), now, row['review_id']))
    return True


def advance(core, limit=MAX_ACTIVE, *, now=None):
    """Bounded exact archive-only advance; never fetch/fallback, call AI or edit old ledgers."""
    now = _number(time.time() if now is None else now)
    limit = min(MAX_ACTIVE, max(0, int(limit)))
    result = {'processed': 0, 'excluded': 0, 'entry_authority': False, 'paid_ai_calls': 0}
    archive = getattr(getattr(core, 'TRADE_MODELS', None), 'archive', None)
    if archive is None:
        return {**result, 'reason': 'independent_forward_archive_unavailable'}
    with core.db() as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_ai_forward_origins'").fetchone():
            return result
        con.execute('BEGIN IMMEDIATE')
        for states, count in (("('PENDING','OPEN')", limit), ("('CLOSED','NO_FILL')", min(limit, MAX_AUDITS))):
            rows = _rows(con, '''SELECT o.*,c.context_json,c.protocol_json FROM independent_ai_forward_origins o
              JOIN independent_ai_forward_cohorts c ON c.id=o.cohort_id WHERE o.status IN ''' + states +
                         ' ORDER BY o.last_checked_at,o.execution_time LIMIT ?', (count,))
            for row in rows:
                try:
                    result['processed'] += int(_advance_one(con, row, archive, now))
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    reason = _code(exc)
                    revoke = reason in {'independent_forward_integrity_failed', 'independent_forward_reference_changed',
                                        'independent_forward_history_changed', 'independent_forward_protocol_changed', 'mixed_archive_source'}
                    con.execute('UPDATE independent_ai_forward_origins SET status=?,last_error=?,last_checked_at=? WHERE review_id=?',
                                ('EXCLUDED' if revoke else row['status'], reason, now, row['review_id']))
                    result['excluded'] += int(revoke)
                except (OSError, RuntimeError, sqlite3.Error):
                    con.execute("UPDATE independent_ai_forward_origins SET last_error='independent_forward_archive_unavailable',last_checked_at=? WHERE review_id=?", (now, row['review_id']))
                else:
                    con.execute('UPDATE independent_ai_forward_origins SET last_checked_at=? WHERE review_id=?', (now, row['review_id']))
    return result


def _metrics(values):
    return {'samples': len(values), 'net_r': sum(values), 'mean_net_r': statistics.mean(values) if values else None,
            'wins': sum(value > 1e-9 for value in values), 'losses': sum(value < -1e-9 for value in values)}


def report(core, symbol, timeframe, review_id=None):
    """Read-only, bounded, separate exact-context cohorts; sample size never proves profit."""
    result = {'revision': REVISION, 'entry_authority': False, 'automatic_promotion': False,
              'profitability_verified': False, 'improvement_proven': False, 'minimum_independent_pairs': MIN_PAIRS,
              'scope': 'original_engine_plan_with_ai_filter_proxy', 'is_broker_profit': False,
              'directional_accuracy_available': False, 'strategy_reentry_equity_replayed': False,
              'cohorts': [], 'cohort_count': 0, 'cohorts_omitted': 0}
    with core.db() as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_ai_forward_cohorts'").fetchone():
            return result
        query = 'SELECT * FROM independent_ai_forward_cohorts WHERE symbol=? AND timeframe=?'
        args = [symbol, str(timeframe)]
        if review_id is not None:
            query += ' AND id IN (SELECT cohort_id FROM independent_ai_forward_origins WHERE review_id=?)'
            args.append(review_id)
        result['cohort_count'] = con.execute('SELECT count(*) FROM (' + query + ')', args).fetchone()[0]
        cohorts = _rows(con, query + ' ORDER BY activated_at DESC,id LIMIT ?', (*args, MAX_COHORTS))
        result['cohorts_omitted'] = max(0, result['cohort_count'] - len(cohorts))
        for cohort in cohorts[:MAX_COHORTS]:
            rows = _rows(con, 'SELECT * FROM independent_ai_forward_origins WHERE cohort_id=? ORDER BY received_at DESC LIMIT ?', (cohort['id'], MAX_ROWS))
            total = con.execute('SELECT count(*) FROM independent_ai_forward_origins WHERE cohort_id=?', (cohort['id'],)).fetchone()[0]
            counts, comparisons, excluded = Counter(), Counter(), Counter()
            engine, filtered, delta, latest = [], [], [], []
            for row in reversed(rows):
                comparisons[row['comparison']] += 1
                counts['independent'] += bool(row['independent'])
                counts['directional_only'] += row['status'] == 'DIRECTION_ONLY'
                counts['overlap'] += not row['independent'] and row['status'] != 'DIRECTION_ONLY'
                item = {'review_id': row['review_id'], 'received_at': row['received_at'], 'comparison': row['comparison'],
                        'status': row['status'], 'reason': row['last_error'] or row['reason'], 'net_r': None}
                try:
                    context, plan, receipt, declared = _integrity({**row, 'context_json': cohort['context_json'], 'protocol_json': cohort['protocol_json']})
                    if declared != protocol():
                        raise ValueError('independent_forward_protocol_changed')
                    if row['last_error'] or row['status'] in ('EXCLUDED', 'DIRECTION_ONLY'):
                        raise ValueError(row['last_error'] or row['reason'] or 'independent_forward_excluded')
                    if row['status'] == 'NO_FILL':
                        counts['no_fill'] += 1
                    elif row['status'] != 'CLOSED':
                        counts['pending'] += 1
                    else:
                        state = json.loads(row['state_json'])
                        outcome = qualify_closed_outcome({**plan, **state, 'tracking_protocol': 'observed_closed_bars_v1', 'exact_source': True})
                        if not outcome['eligible'] or outcome['net_r'] is None:
                            raise ValueError(outcome['exclusion_reason'] or 'independent_forward_unqualified')
                        item.update(net_r=outcome['net_r'], entry_fill=state.get('entry_fill'), target_stage=state.get('target_stage'))
                        if row['independent']:
                            net = outcome['net_r']
                            keep = row['comparison'] == 'agree'
                            engine.append(net); filtered.append(net if keep else 0.); delta.append((net if keep else 0.) - net)
                            counts['selected'] += keep
                            counts['abstentions'] += not keep
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    excluded[_code(exc)] += 1
                latest.append(item)
            result['cohorts'].append({'id': cohort['id'], 'context': json.loads(cohort['context_json']),
                'registered_reviews': total, 'metric_window_truncated': total > len(rows),
                'directional_only_reviews': counts['directional_only'], 'agreement_counts': dict(comparisons),
                'independent_origins': counts['independent'], 'overlap_origins': counts['overlap'],
                'pending': counts['pending'], 'no_fill': counts['no_fill'], 'excluded_reasons': dict(excluded),
                'paired_eligible_n': len(delta), 'minimum_independent_pairs': MIN_PAIRS,
                'sample_sufficient': len(delta) >= MIN_PAIRS,
                'engine': _metrics(engine), 'ai_filter': {**_metrics(filtered), 'selected_trades': counts['selected'],
                    'abstentions': counts['abstentions'], 'abstentions_are_wins': False},
                'paired_mean_delta_r': statistics.mean(delta) if delta else None,
                'improvement_proven': False, 'profitability_verified': False, 'latest': list(reversed(latest[-3:]))})
    return result
