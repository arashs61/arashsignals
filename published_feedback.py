"""Frozen site-publication feedback; research evidence without entry authority.

Capture is a trusted insertion hook, not a migration or an HTTP input adapter.
PAPER scenarios and issued server signals are distinct populations. Their OHLC
outcomes are hypothetical, including for an issued signal. No account profit,
causal explanation, automatic promotion or profitability guarantee is inferred.
"""
from collections import Counter
import ast
import hashlib
import json
import math
from functools import lru_cache
from pathlib import Path

from performance import CLOSED, qualify_closed_outcome
from market_feeds import NAMES
from timeframes import TIMEFRAME_SECONDS
from trade_archive import data_fingerprint, source_context, validate_closed_bars
from trade_tracker import TARGET_WEIGHTS, parse_utc_timestamp
import trade_outcome_model as base


REVISION = 'published_feedback_v57'
MAX_COLLECT = 256
MAX_RECORDS = 5000
GEOMETRY = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')
SIGNAL_FIELDS = ('id', 'symbol', 'source_symbol', 'timeframe', *GEOMETRY,
    'score', 'regime', 'entry_mode', 'model_version', 'signal_source', 'signal_time',
    'expires_at', 'max_hold_bars', 'anchored_at', 'policy_id', 'round_trip_cost_bps',
    'data_provider', 'fingerprint', 'created_at')
STATE_FIELDS = ('status', 'target_stage', 'entry_fill', 'entry_hit_at', 'tp1_hit_at',
    'tp2_hit_at', 'tp3_hit_at', 'stop_hit_at', 'closed_at', 'exit_price', 'gross_r',
    'bars_held', 'max_hold_bars', 'last_candle_time', 'provider', 'exact_source',
    'ambiguous', 'close_reason','last_error')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if isinstance(value, bool) or value is None:
        raise ValueError('invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_number')
    return value


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _rows(con, sql, args=()):
    cursor = con.execute(sql, args)
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _row(con, sql, args=()):
    rows = _rows(con, sql, args)
    return rows[0] if rows else None


def _tables(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def semantic_manifest():
    """Explicit executable identities, separate from the broad release recipe.

    Every identity is recorded at capture, so later releases can retain old
    compatible data without assigning today's rules to an unrecorded old plan.
    Conservative whole-file hashes intentionally reject uncertain compatibility.
    """
    root = Path(__file__).resolve().parent
    names=('app.py','trade_outcome_model.py','trade_entry_model.py','feedback_learner.py',
        'published_feedback.py','signal_engine.py','decision_policy.py','signal_policy.py',
        'paper_geometry.py','stop_policy.py','performance.py','trade_tracker.py','paper_tracking.py',
        'tracking_recovery.py','target_path_model.py','requirements.txt','ml_engine.py','model_selection.py',
        'direction_features.py','direction_history.py','ai_decision.py','agent_runtime.py','agent_application.py',
        'outcome_memory.py','successor_setup.py')
    key=tuple((name,(root/name).stat().st_mtime_ns,(root/name).stat().st_size)for name in names)
    return json.loads(_cached_manifest(key))


@lru_cache(maxsize=2)
def _cached_manifest(key):
    root=Path(__file__).resolve().parent
    def files(names):
        return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names}
    tree = ast.parse((root / 'app.py').read_text(encoding='utf-8-sig'))
    producer = {}
    for name in ('generate_server_signal','store_server_signal','active_market_signal','feedback_publication_available','assess_successor_publication'):
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
        if len(nodes) != 1:
            raise ValueError('publication_producer_identity_missing')
        producer[name] = hashlib.sha256(ast.dump(nodes[0], include_attributes=False).encode()).hexdigest()
    result={'feature_schema': list(base.FEATURE_NAMES), 'feature_version': base.MODEL_VERSION,
        'feature_hashes': files(('trade_outcome_model.py',)),
        'producer_hashes': files(('signal_engine.py', 'decision_policy.py', 'signal_policy.py',
            'paper_geometry.py','stop_policy.py','ml_engine.py','model_selection.py','direction_features.py',
            'direction_history.py','ai_decision.py','agent_runtime.py','agent_application.py','outcome_memory.py','successor_setup.py')),
        'publication_producer_hashes': producer,
        'target_hashes': files(('performance.py',)),
        'tracker_hashes': files(('trade_tracker.py', 'paper_tracking.py','tracking_recovery.py')),
        'learning_procedure_hashes':files(('trade_entry_model.py','feedback_learner.py','published_feedback.py','target_path_model.py','requirements.txt')),
        'training_decision_time':'declared_first_eligible_open_with_features_frozen_before_publication',
        'target': 'terminal_net_positive_after_recorded_costs_v1',
        'entry_protocol': 'observed_closed_bars_v1',
        'entry_rule': 'first_bar_open_strictly_after_publication',
        'cost_rule': 'recorded_round_trip_bps_over_actual_fill_risk',
        'partial_weights': list(TARGET_WEIGHTS)}
    return _json(result)


def context_for(status, candidate, population):
    """Build the exact context for prospective inference or publication capture.

    The candidate must use the actual publication policy (including the paper
    geometry revision for a scenario). Absolute prices/times and broad release
    recipe IDs stay in each receipt, outside this compatibility identity.
    """
    if population not in ('server_native', 'server_shadow'):
        raise ValueError('unsupported_population')
    baseline = status.get('feedback_baseline_ready') is True
    if population=='server_native' and not baseline:
        raise ValueError('original_native_gate_proof_missing')
    if population=='server_shadow' and baseline and 'learned_loss_risk' not in (
            status.get('reason'), candidate.get('setup_reason')):
        raise ValueError('baseline_trial_shadow_reason_unverified')
    trial_population = 'baseline_eligible' if baseline else 'server_shadow'
    policy = candidate.get('policy_snapshot') or status.get('policy') or {}
    source = source_context({'symbol': candidate.get('source_symbol') or candidate.get('symbol'),
        'timeframe': candidate.get('timeframe'), 'provider': status.get('provider_key'),
        'source_id': status.get('source_id')})
    cost = _number(candidate.get('round_trip_cost_bps', policy.get('round_trip_cost_bps')))
    hold = _number(candidate.get('max_hold_bars'))
    if not 0 <= cost <= 600 or hold != int(hold) or not 1 <= hold <= 1200:
        raise ValueError('publication_cost_or_horizon_unverified')
    compatibility = {'revision': REVISION, 'source': source, 'population': trial_population,
        'declared_policy':{k:v for k,v in policy.items()if k not in {'policy_id','shadow_sampling'}and not k.startswith('paper_')},
        'review_gate_identity':status.get('feedback_review_identity'),
        'semantics': semantic_manifest(), 'max_hold_bars': int(hold), 'expiry_bars': 3,
        'round_trip_cost_bps': cost,
        'sampling': 'baseline_gate_eligible_v1' if baseline else 'fixed_plan_v2',
        'baseline_selection': 'all_original_native_gates_pass_before_learned_veto_v1' if baseline else None,
        'paper_geometry': (policy.get('paper_geometry')or status.get('paper_geometry_revision'))if not baseline else None,
        'paper_minimum_score':status.get('paper_min_score')if not baseline else None}
    identity = _hash(compatibility)
    return {'context_id': identity, 'context': {**source, 'policy_id': identity},
            'compatibility': compatibility, 'population': trial_population}


def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS published_feedback_origins(
        signal_id INTEGER PRIMARY KEY,compatibility_id TEXT NOT NULL,
        origin_json TEXT NOT NULL,origin_digest TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING',exclusion_reason TEXT NOT NULL DEFAULT '',
        label_json TEXT NOT NULL DEFAULT '{}',label_digest TEXT NOT NULL DEFAULT '',
        label_available_at REAL,last_checked_at REAL NOT NULL DEFAULT 0,revoked_at REAL)''')
    con.execute('CREATE INDEX IF NOT EXISTS published_feedback_queue ON published_feedback_origins(last_checked_at,signal_id)')


def _published(con, identifier):
    signal = _row(con, 'SELECT * FROM signals WHERE id=?', (identifier,))
    protocol = _row(con, 'SELECT protocol,observed_at,first_eligible_open FROM signal_tracking_protocols WHERE signal_id=?', (identifier,))
    if not signal or not protocol:
        raise ValueError('publication_evidence_missing')
    public = {k: signal.get(k) for k in SIGNAL_FIELDS}
    public['policy'] = json.loads(signal.get('policy_json') or '{}')
    return public, protocol


def capture(con, signal_id, status, candles, observed_at):
    """Freeze NEW publication in its insertion transaction, before any outcome.

    observed_at must equal the just-created timing receipt's observed_at. status
    must describe this saved plan and the closed analysis prefix. Reused plans,
    later polls, missing provenance and old rows cannot acquire new features.
    Caller initializes tables during application setup; this hook never commits.
    """
    try:
        if con.execute('SELECT 1 FROM published_feedback_origins WHERE signal_id=?', (signal_id,)).fetchone():
            return False
        now = _number(observed_at)
        signal, timing = _published(con, signal_id)
        if signal['signal_source'] not in ('server_native', 'server_shadow'):
            raise ValueError('unsupported_population')
        seconds = TIMEFRAME_SECONDS[signal['timeframe']]
        if (timing['protocol'] != 'observed_closed_bars_v1' or now != timing['observed_at']
                or timing['first_eligible_open'] != (int(now)//seconds+1)*seconds
                or not 0 < parse_utc_timestamp(signal['created_at']) <= now
                or not 0 < _number(signal['signal_time']) <= now):
            raise ValueError('publication_timing_unverified')
        state = _row(con, 'SELECT * FROM signal_tracking WHERE signal_id=?', (signal_id,))
        if not state or state['status'] != 'PENDING_ENTRY' or state.get('entry_hit_at') or state.get('closed_at'):
            raise ValueError('publication_not_new')
        if any(status.get(k) is not True for k in ('exact', 'sources_consistent', 'confirmation_history_complete')):
            raise ValueError('nonexact_publication')
        candidate = status.get('candidate') or {}
        if (candidate.get('side') != signal['side']
                or any(_number(candidate.get(k)) != _number(signal[k]) for k in GEOMETRY[1:])
                or int(candidate.get('max_hold_bars') or 0) != signal['max_hold_bars']):
            raise ValueError('published_geometry_mismatch')
        for key in ('configuration_id', 'recipe_id'):
            if not isinstance(status.get(key), str) or not status[key] or len(status[key]) > 256:
                raise ValueError('publication_identity_missing')
        if not _digest(status.get('input_digest')):
            raise ValueError('publication_input_missing')
        context = source_context({'symbol': signal['source_symbol'], 'timeframe': signal['timeframe'],
            'provider': status.get('provider_key'), 'source_id': status.get('source_id')})
        if context['provider'] != signal['data_provider']:
            raise ValueError('publication_source_mismatch')
        cost = _number(signal['round_trip_cost_bps'])
        policy = signal['policy']
        if (not 0 <= cost <= 600 or not signal['policy_id'] or policy.get('policy_id') != signal['policy_id']
                or _number(policy.get('round_trip_cost_bps')) != cost):
            raise ValueError('publication_cost_unverified')
        closed = parse_utc_timestamp(status.get('last_closed_time'))
        if (closed <= 0 or not closed+seconds <= now < closed+2*seconds
                or not candles or int(candles[-1]['time']) != closed):
            raise ValueError('feature_cutoff_unverified')
        prefix = validate_closed_bars(candles, context, now=closed+seconds)
        if any(b['time'] != prefix[0]['time']+i*seconds for i, b in enumerate(prefix)):
            raise ValueError('feature_history_gap')
        hold = _number(signal['max_hold_bars'])
        expiry = parse_utc_timestamp(signal['expires_at'])
        if (int(hold) != hold or not 1 <= hold <= 1200 or expiry <= timing['first_eligible_open']
                or expiry-signal['signal_time'] != 3*seconds):
            raise ValueError('publication_horizon_unverified')
        bound = {**candidate, **{k: signal[k] for k in GEOMETRY}, 'timeframe': context['timeframe'],
            'max_hold_bars': int(hold), 'round_trip_cost_bps': cost, 'decision_time': closed+seconds}
        features = base.candidate_features(bound, prefix, context['timeframe'])
        base._feature_vector(features)
        bound_context = context_for(status, {**signal, 'policy_snapshot': policy}, signal['signal_source'])
        compatibility = bound_context['compatibility']
        if signal['signal_source'] == 'server_shadow' and policy.get('shadow_sampling') != 'fixed_plan_v2':
            raise ValueError('paper_sampling_unverified')
        compatibility_id = _hash(compatibility)
        origin = {'revision': REVISION, 'signal': signal, 'timing': timing, 'observed_at': now,
            'feature_cutoff_time': closed+seconds, 'feature_prefix_digest': data_fingerprint(prefix),
            'features': features, 'input_digest': _hash(status['input_digest']),
            'configuration_id': status['configuration_id'], 'recipe_id': status['recipe_id'],
            'baseline_gate_proof': {'original_native_ready': status.get('feedback_baseline_ready') is True,
                'learned_veto': signal['signal_source']=='server_shadow' and status.get('feedback_baseline_ready') is True},
            'compatibility': compatibility, 'compatibility_id': compatibility_id}
        con.execute('''INSERT INTO published_feedback_origins(signal_id,compatibility_id,origin_json,origin_digest)
            VALUES(?,?,?,?)''', (signal_id, compatibility_id, _json(origin), _hash(origin)))
        return True
    except (ValueError, TypeError, KeyError, OverflowError, OSError, SyntaxError):
        return False


def _origin(row):
    origin = json.loads(row['origin_json'])
    if (origin.get('revision') != REVISION or _hash(origin) != row['origin_digest']
            or _hash(origin['compatibility']) != row['compatibility_id']
            or origin['compatibility_id'] != row['compatibility_id']
            or origin['signal']['id'] != row['signal_id']):
        raise ValueError('publication_receipt_integrity_failed')
    base._feature_vector(origin['features'])
    return origin


def _source(con, row, origin):
    signal, timing = _published(con, row['signal_id'])
    if signal != origin['signal'] or timing != origin['timing']:
        raise ValueError('published_plan_or_timing_changed')
    state = _row(con, 'SELECT * FROM signal_tracking WHERE signal_id=?', (row['signal_id'],))
    if not state:
        raise ValueError('published_tracking_missing')
    return state, _hash({k: state.get(k) for k in STATE_FIELDS})


def _label(origin, state, source_digest, now):
    signal, timing = origin['signal'], origin['timing']
    seconds = TIMEFRAME_SECONDS[signal['timeframe']]
    status = state['status']
    if status not in CLOSED | {'EXPIRED', 'INVALIDATED'}:
        return None
    assessment = qualify_closed_outcome({**signal, **state, 'tracking_status': status,
        'tracking_protocol': timing['protocol'], 'exact_source': state.get('exact_source') in (1, True)})
    reason = assessment['exclusion_reason'] or ''
    fill, close = parse_utc_timestamp(state.get('entry_hit_at')), parse_utc_timestamp(state.get('closed_at'))
    created = parse_utc_timestamp(signal['created_at'])
    first = max(timing['first_eligible_open'], (int(max(created, signal['signal_time'], timing['observed_at']))//seconds+1)*seconds)
    if status not in CLOSED:
        reason = 'no_fill'
    elif state.get('last_error'):
        reason = 'tracking_evidence_error'
    elif str(state.get('provider') or '').split(' · ')[0].strip() not in (
            origin['compatibility']['source']['provider'],
            NAMES.get(origin['compatibility']['source']['provider'])):
        reason = 'tracking_provider_unverified'
    elif (not fill or fill != first or not close or close < fill or close+seconds > now
            or not state.get('last_candle_time') or state['last_candle_time'] < close
            or state['last_candle_time']+seconds > now):
        reason = 'closing_time_unverified'
    elif state.get('max_hold_bars') != signal['max_hold_bars']:
        reason = 'tracking_horizon_changed'
    eligible = not reason and assessment['eligible'] and assessment['net_r'] is not None
    risk = abs(_number(state['entry_fill'])-_number(signal['stop'])) if eligible else None
    cost_r = _number(state['entry_fill'])*signal['round_trip_cost_bps']/10000/risk if eligible else None
    return {'source_digest': source_digest, 'status': status, 'eligible': bool(eligible),
        'tracking':{k:state.get(k)for k in STATE_FIELDS},
        'exclusion_reason': reason, 'net_r': assessment['net_r'] if eligible else None,
        'cost_r': cost_r, 'double_cost_net_r': assessment['net_r']-cost_r if eligible else None,
        'label_end_time': close+seconds if close else None, 'label_available_at': now,
        'target': 'terminal_net_positive_after_recorded_costs_v1'}


def collect(db_factory, now, limit=MAX_COLLECT):
    """Bounded settlement/audit; labels never acquire retrospective availability.

    A correction revokes the original sample permanently. Original features,
    original labels and first availability timestamps are never overwritten.
    """
    now = _number(now)
    if now <= 0 or type(limit) is not int or not 1 <= limit <= MAX_COLLECT:
        raise ValueError('invalid_feedback_collection_limit_or_time')
    counts = Counter()
    with db_factory() as con:
        if 'published_feedback_origins' not in _tables(con):
            return {'checked': 0, 'labeled': 0, 'revoked': 0, 'entry_authority': False}
        rows = _rows(con, '''SELECT * FROM published_feedback_origins WHERE status<>'REVOKED'
            ORDER BY last_checked_at,signal_id LIMIT ?''', (limit,))
        for row in rows:
            counts['checked'] += 1
            try:
                origin = _origin(row)
                if now < origin['observed_at'] or (row['label_available_at'] is not None and now < row['label_available_at']):
                    continue
                state, source_digest = _source(con, row, origin)
                if row['label_digest']:
                    label = json.loads(row['label_json'])
                    if _hash(label) != row['label_digest'] or label['source_digest'] != source_digest:
                        raise ValueError('published_outcome_changed')
                else:
                    current = semantic_manifest()
                    if any(current[k] != origin['compatibility']['semantics'][k] for k in ('target_hashes', 'tracker_hashes')):
                        raise ValueError('settlement_semantics_changed')
                    label = _label(origin, state, source_digest, now)
                    if label is not None:
                        con.execute('''UPDATE published_feedback_origins SET label_json=?,label_digest=?,
                            label_available_at=?,status=?,exclusion_reason=? WHERE signal_id=? AND label_digest='' ''',
                            (_json(label), _hash(label), now, 'LABELED' if label['eligible'] else 'EXCLUDED',
                             label['exclusion_reason'], row['signal_id']))
                        counts['labeled' if label['eligible'] else 'excluded'] += 1
                con.execute('UPDATE published_feedback_origins SET last_checked_at=? WHERE signal_id=?', (now, row['signal_id']))
            except (ValueError, TypeError, KeyError, OverflowError, OSError, SyntaxError):
                con.execute("UPDATE published_feedback_origins SET status='REVOKED',exclusion_reason='frozen_evidence_changed',revoked_at=?,last_checked_at=? WHERE signal_id=?",
                            (now, now, row['signal_id']))
                counts['revoked'] += 1
    return {**{k: counts[k] for k in ('checked', 'labeled', 'excluded', 'revoked')}, 'entry_authority': False}


def records(db_factory, *, now, context_id=None, limit=MAX_RECORDS):
    """Read-only base-trainer records, including ineligible candidate occupancy.

    Context policy_id is the explicit compatibility identity. Original policy,
    recipe and model identities remain in provenance and performance reporting.
    No observer, agent-pair arm or legacy signal is adopted into this ledger.
    """
    now = _number(now)
    if now <= 0 or type(limit) is not int or not 1 <= limit <= MAX_RECORDS:
        raise ValueError('invalid_feedback_record_limit_or_time')
    if context_id is not None and not _digest(context_id):
        raise ValueError('invalid_feedback_context')
    output = []
    current_semantics=semantic_manifest()
    with db_factory() as con:
        if 'published_feedback_origins' not in _tables(con):
            return []
        where, args = (' WHERE compatibility_id=?', [context_id]) if context_id else ('', [])
        rows = _rows(con, 'SELECT * FROM published_feedback_origins'+where+' ORDER BY signal_id DESC LIMIT ?', (*args, limit))
        for row in rows:
            try:
                origin = _origin(row)
                if origin['observed_at'] > now:
                    continue
                label, reason = {}, row['exclusion_reason'] or 'outcome_not_observed'
                try:
                    _, source_digest = _source(con, row, origin)
                    if row['label_digest']:
                        label = json.loads(row['label_json'])
                        if (_hash(label) != row['label_digest'] or label['source_digest'] != source_digest
                                or label['label_available_at'] != row['label_available_at']):
                            raise ValueError('published_outcome_changed')
                except (ValueError, TypeError, KeyError, OverflowError):
                    label, reason = {}, 'frozen_evidence_changed'
                eligible = (row['status']=='LABELED' and label.get('eligible') is True
                    and label.get('label_available_at', math.inf) <= now
                    and label.get('label_end_time', math.inf) <= now)
                if label and label.get('label_available_at', math.inf) > now:
                    label, reason = {}, 'label_not_yet_available'
                source = origin['compatibility']['source']
                signal = origin['signal']
                status = ('REVOKED' if row['status']=='REVOKED' or reason=='frozen_evidence_changed'
                    else 'CLOSED' if eligible else 'EXCLUDED' if label else 'PENDING')
                available = label.get('label_available_at') or 0
                label_digest = row['label_digest'] if label else ''
                output.append({'id': 'published:'+str(row['signal_id']),
                    'context_id': row['compatibility_id'],
                    'current_semantics_match':origin['compatibility']['semantics']==current_semantics,
                    'status': status, 'label_status': row['status'] if label else status,
                    'population': origin['compatibility']['population'],
                    'signal_source': signal['signal_source'],
                    'decision_time': math.ceil(origin['observed_at']),
                    'entry_decision_time':origin['timing']['first_eligible_open'],
                    'candidate':{k:signal[k]for k in ('symbol','timeframe',*GEOMETRY,'max_hold_bars')},
                    'tracking':label.get('tracking',{}),
                    'reserved_until': origin['timing']['first_eligible_open']+(signal['max_hold_bars']+3)*TIMEFRAME_SECONDS[signal['timeframe']],
                    'label_end_time': label.get('label_end_time'), 'features': origin['features'],
                    'net_r': label.get('net_r') if eligible else None, 'eligible': bool(eligible),
                    'cost_r': label.get('cost_r') if eligible else None,
                    'double_cost_net_r': label.get('double_cost_net_r') if eligible else None,
                    'label_available_at': available,
                    'receipt_digest': row['origin_digest'],
                    'record_digest': _hash({'receipt_digest': row['origin_digest'], 'label_digest': label_digest,
                        'status': status, 'eligible': bool(eligible), 'exclusion_reason': '' if eligible else reason}),
                    'exclusion_reason': '' if eligible else reason,
                    'context': {**source, 'policy_id': row['compatibility_id']},
                    'provenance': {'population': origin['compatibility']['population'],
                        'signal_source': signal['signal_source'], 'policy_id': signal['policy_id'],
                        'model_version': signal['model_version'], 'recipe_id': origin['recipe_id'],
                        'configuration_id': origin['configuration_id'], 'origin_digest': row['origin_digest'],
                        'label_digest': label_digest, 'label_available_at': available,
                        'feature_cutoff_time': origin['feature_cutoff_time']}})
            except (ValueError, TypeError, KeyError, OverflowError):
                continue
    return sorted(output, key=lambda item: (item['decision_time'], item['id']))


def report(db_factory, *, now, limit=MAX_RECORDS):
    """Safe aggregate receipt status; null rates when no qualified sample exists."""
    grouped = {}
    for row in records(db_factory, now=now, limit=limit):
        identity = row['context']['policy_id']
        group = grouped.setdefault(identity, {'compatibility_id': identity, 'context': row['context'],
            'population': row['provenance']['population'], 'origins': 0, 'samples': 0,
            'wins': 0, 'losses': 0, 'breakeven': 0, 'net_r': 0., 'exclusions': Counter()})
        group.setdefault('signal_source_counts', Counter())[row['signal_source']] += 1
        group['origins'] += 1
        if row['eligible']:
            value = row['net_r']
            group['samples'] += 1
            group['net_r'] += value
            group['wins' if value>1e-9 else 'losses' if value < -1e-9 else 'breakeven'] += 1
        else:
            group['exclusions'][row['exclusion_reason']] += 1
    for group in grouped.values():
        n = group['samples']
        group.update(win_rate=group['wins']/n if n else None,
                     expectancy_r=group['net_r']/n if n else None,
                     exclusions=dict(group['exclusions']))
        group['signal_source_counts'] = dict(group['signal_source_counts'])
    return {'revision': REVISION, 'groups': list(grouped.values()), 'entry_authority': False,
        'automatic_promotion': False, 'future_profitability_verified': False,
        'metric_basis': 'published_plan_hypothetical_net_after_recorded_costs',
        'record_limit': limit}
