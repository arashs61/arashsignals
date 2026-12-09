"""First-receipt Forward for costed entry models; no entry or order authority.

Both frozen predictions refer to the same technical opportunity and immutable
plan. A full original holding window is reserved before prediction coverage or
outcome is known. Selected-opportunity R is a proxy, not strategy equity. The
caller owns transactions; report() is read only and never backfills origins.
"""
from collections import Counter
import copy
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
from trade_outcome_model import CONTEXT_KEYS, candidate_features
from trade_tracker import evaluate_tracking, parse_utc_timestamp, TERMINAL_STATES

REVISION = 'prospective_entry_models_v52'
CONTEXT_BINDING_REVISION = 'exact_or_canonical_research_policy_v52'
# Verified Ready51 AI release receipts. These pins permit only existing frozen
# v51 origins to finish under unchanged tracking/feature/target semantics.
# They never authorize new v51 origins or apply v52 context rules to old rows.
LEGACY_V51_SOURCE_SHA256 = {
    'entry_model_forward.py':'f7609372217737f6635335ee385c576e3ce393cea5505516cc37b97c61262238',
    'trade_tracker.py':'5cabe7e9030bf85ec63375e93dee86220de1bbb9cbc34fec8672b05c825cbd31',
    'paper_tracking.py':'86a1fca38f6102f019aa4b1c276fb8ac07b549fcee356d8e61d1da7129505795',
    'trade_archive.py':'81dd1b39cf99ead82a50bf800fd5c9193699823260712ccb1dd29b7d10f2a9d7',
    'performance.py':'224b279217ec087a3907331b7abf005fc8b6657460898e421cdd80e9bdfbcf36',
    'timeframes.py':'50243b8b154fb6504f26bd8651bb2a971246157db05fad7425f1879518e4dc74',
    'trade_entry_model.py':'99db725eab0ab99b119c797694907b6f4df98286c699694320c50847f9a3f8b9',
    'trade_outcome_model.py':'e55fada31bd568725760bfa55fb3c6b1e985cc71a8e03340608d289ae4b8db94',
    'entry_path_model.py':'13338c3cc90990484fdb8cb01f3397a5fff86d99a06bd2ec2598d41ac0fdfa37',
    'target_path_model.py':'553876f69568310691793c9f2a6691a779f3b4051bb4c1823393a950e70f03e5',
}
MIN_PAIRS = 50
REPORT_LIMIT = 5000
ACTIVE_PER_TICK = 8
AUDITS_PER_TICK = 2
ARMS = ('baseline', 'challenger')


def _json(value):
    return canonical_json(value)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if isinstance(value, bool):
        raise ValueError('entry_forward_invalid_number')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('entry_forward_invalid_number')
    return result


def _rows(con, sql, args=()):
    cursor = con.execute(sql, args)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _row(con, sql, args=()):
    rows = _rows(con, sql, args)
    return rows[0] if rows else None


def _code(exc):
    value = str(exc)
    return value if re.fullmatch('[a-z0-9_]{1,100}', value) else 'entry_forward_evidence_invalid'


def _recipe():
    root = Path(__file__).resolve().parent
    names = ('entry_model_forward.py', 'trade_tracker.py', 'paper_tracking.py',
             'trade_archive.py', 'performance.py', 'timeframes.py',
             'trade_entry_model.py', 'trade_outcome_model.py', 'entry_path_model.py', 'target_path_model.py',
             'trade_model_service.py', 'trade_research.py', 'decision_policy.py', 'stop_policy.py')
    return _hash({name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names})


def legacy_v51_protocol():
    """Exact historical declaration; no current-code defaults enter this value."""
    return {'revision':'prospective_entry_models_v51', 'recipe':_hash(LEGACY_V51_SOURCE_SHA256),
        'baseline_model_version':'trade_entry_side_normalized_v1',
        'challenger_model_version':'entry_path_outcome_v51',
        'model_source_sha256':{n:LEGACY_V51_SOURCE_SHA256[n] for n in
            ('trade_entry_model.py','trade_outcome_model.py','entry_path_model.py','target_path_model.py')},
        'probability_profit_min':.60, 'expected_net_r_min':.05,
        'challenger_tp1_probability_min':.55,
        'independence':'full_original_hold_reserved_before_prediction_coverage',
        'entry':'first_bar_open_strictly_after_observation','execution_delay_bars':1,
        'scope':'paired_same_opportunity_prediction_and_selection_proxy',
        'rolling_refits':'same_declared_code_each_artifact_frozen_before_feature_cutoff',
        'model_availability':'fit_evaluation_and_publication_no_later_than_feature_cutoff',
        'automatic_promotion':False,'entry_authority':False}


def _legacy_dependencies_match():
    root = Path(__file__).resolve().parent
    return all(hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
               for name,digest in LEGACY_V51_SOURCE_SHA256.items() if name != 'entry_model_forward.py')


def _advancement_protocol_supported(protocol):
    return protocol == default_protocol() or (protocol == legacy_v51_protocol() and _legacy_dependencies_match())


def default_protocol():
    """Fixed before collecting outcomes; no fitted threshold or Audit selection."""
    from trade_entry_model import MODEL_VERSION as baseline_version
    from entry_path_model import MODEL_VERSION as challenger_version
    root = Path(__file__).resolve().parent
    source_hashes = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in
                     ('trade_entry_model.py', 'trade_outcome_model.py', 'entry_path_model.py', 'target_path_model.py')}
    producer_hashes = {name:hashlib.sha256((root / name).read_bytes()).hexdigest() for name in
                       ('trade_model_service.py','trade_research.py','decision_policy.py','stop_policy.py')}
    return {'revision': REVISION, 'recipe': _recipe(),
            'baseline_model_version': baseline_version,
            'challenger_model_version': challenger_version,
            'model_source_sha256': source_hashes,
            'prediction_producer_source_sha256': producer_hashes,
            'context_binding_revision':CONTEXT_BINDING_REVISION,
            'training_context_selection':'exact_decision_context_first_canonical_research_only_if_no_exact_run',
            'training_context_scope':'shadow_price_only_same_symbol_frame_provider_source_and_cost',
            'probability_profit_min': .60, 'expected_net_r_min': .05,
            'challenger_tp1_probability_min': .55,
            'independence': 'full_original_hold_reserved_before_prediction_coverage',
            'entry': 'first_bar_open_strictly_after_observation',
            'execution_delay_bars': 1,
            'scope': 'paired_same_opportunity_prediction_and_selection_proxy',
            'rolling_refits': 'same_declared_code_each_artifact_frozen_before_feature_cutoff',
            'model_availability': 'fit_evaluation_and_publication_no_later_than_feature_cutoff',
            'automatic_promotion': False, 'entry_authority': False}


def init_tables(con):
    # execute(), rather than executescript(), preserves a caller's transaction.
    con.execute('''CREATE TABLE IF NOT EXISTS entry_forward_studies(
      id TEXT PRIMARY KEY,parent_cohort_id TEXT NOT NULL,context_json TEXT NOT NULL,
      context_digest TEXT NOT NULL,protocol_json TEXT NOT NULL,protocol_digest TEXT NOT NULL,
      activated_at REAL NOT NULL)''')
    con.execute('''CREATE TABLE IF NOT EXISTS entry_forward_origins(
      observation_id TEXT PRIMARY KEY,parent_cohort_id TEXT NOT NULL,study_id TEXT NOT NULL,
      received_at REAL NOT NULL,execution_time INTEGER NOT NULL,independent INTEGER NOT NULL,
      plan_json TEXT NOT NULL,plan_digest TEXT NOT NULL,source_snapshot_digest TEXT NOT NULL,
      prefix_json TEXT NOT NULL,prefix_digest TEXT NOT NULL,
      predictions_json TEXT NOT NULL,predictions_digest TEXT NOT NULL,
      status TEXT NOT NULL,state_json TEXT NOT NULL,state_digest TEXT NOT NULL,
      processed_end INTEGER NOT NULL DEFAULT 0,processed_digest TEXT NOT NULL DEFAULT '',
      exclusion_reason TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',
      last_checked_at REAL NOT NULL DEFAULT 0)''')
    con.execute('CREATE INDEX IF NOT EXISTS entry_forward_queue ON entry_forward_origins(status,last_checked_at)')
    con.execute('CREATE INDEX IF NOT EXISTS entry_forward_study ON entry_forward_origins(study_id,execution_time)')


def _context(raw):
    context = source_context(raw)
    for key in ('policy_id', 'model_version', 'configuration_id', 'recipe_id'):
        value = raw.get(key)
        if not isinstance(value, str) or not value or len(value) > 256:
            raise ValueError('entry_forward_context_incomplete')
        context[key] = value
    cost = _number(raw.get('cost_bps'))
    if not 0 <= cost <= 600:
        raise ValueError('entry_forward_invalid_cost')
    context['cost_bps'] = cost
    return context


def _source(con, identifier):
    return _row(con, '''SELECT o.*,c.context_json FROM performance_supervisor_observations o
      JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (identifier,))


def activate(con, parent_cohort_id, *, now):
    """Idempotently lock this context and declared model protocol, never labels."""
    now = _number(now)
    if now <= 0:
        raise ValueError('entry_forward_invalid_time')
    parent = _row(con, 'SELECT context_json FROM performance_supervisor_cohorts WHERE id=?', (parent_cohort_id,))
    if not parent:
        raise ValueError('entry_forward_parent_missing')
    context = _context(json.loads(parent['context_json']))
    protocol = default_protocol()
    identifier = _hash([parent_cohort_id, context, protocol])
    con.execute('INSERT OR IGNORE INTO entry_forward_studies VALUES(?,?,?,?,?,?,?)',
                (identifier, parent_cohort_id, _json(context), _hash(context),
                 _json(protocol), _hash(protocol), now))
    return identifier


def _prediction(raw, arm, protocol, received, context, plan, cutoff, feature_digest):
    """Sanitize estimates and derive selection; missing estimates are uncovered."""
    result = {'available': False, 'selected': None, 'reason': 'entry_model_prediction_unavailable'}
    if not isinstance(raw, dict) or raw.get('available') is not True:
        if isinstance(raw, dict):
            result['reason'] = _code(raw.get('reason') or result['reason'])
        return result
    try:
        if type(raw.get('execution_delay_bars')) is not int or raw['execution_delay_bars'] != protocol['execution_delay_bars']:
            raise ValueError('entry_forward_execution_contract_mismatch')
        expected_context = {key: context[key] for key in CONTEXT_KEYS}
        training_context = raw.get('context')
        decision_context = raw.get('decision_context')
        v52 = protocol.get('context_binding_revision') == CONTEXT_BINDING_REVISION
        if v52:
            from trade_research import research_policy_id
            if (raw.get('context_binding_revision') != CONTEXT_BINDING_REVISION
                    or not isinstance(decision_context,dict) or set(decision_context) != set(CONTEXT_KEYS)
                    or decision_context != expected_context
                    or not isinstance(training_context,dict) or set(training_context) != set(CONTEXT_KEYS)
                    or any(training_context[k] != expected_context[k] for k in CONTEXT_KEYS if k != 'policy_id')
                    or (training_context['policy_id'] != expected_context['policy_id']
                        and training_context['policy_id'] != research_policy_id(context['timeframe'],context['cost_bps']))):
                raise ValueError('entry_forward_training_context_mismatch')
        elif protocol != legacy_v51_protocol():
            raise ValueError('entry_forward_context_protocol_unsupported')
        binding = raw.get('plan_binding')
        fields = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3', 'symbol', 'timeframe')
        if (not isinstance(raw.get('context'), dict) or set(raw['context']) != set(CONTEXT_KEYS)
                or (not v52 and raw['context'] != expected_context)
                or type(raw.get('cost_bps')) not in (int, float)
                or _number(raw['cost_bps']) != context['cost_bps']
                or type(raw.get('feature_cutoff')) is not int or raw['feature_cutoff'] != cutoff
                or not isinstance(feature_digest, str) or raw.get('feature_digest') != feature_digest
                or not isinstance(binding, dict) or set(binding) != set(fields)
                or any(binding.get(key) != plan.get(key) for key in ('side', 'symbol', 'timeframe'))
                or any(type(binding[key]) not in (int, float) or _number(binding[key]) != _number(plan[key])
                       for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3'))):
            raise ValueError('entry_forward_prediction_binding_mismatch')
        version = protocol[arm + '_model_version']
        if raw.get('model_version') != version:
            raise ValueError('entry_forward_model_version_mismatch')
        digest = raw.get('artifact_digest')
        if not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest):
            raise ValueError('entry_forward_artifact_digest_missing')
        for key in ('trained_as_of', 'published_at', 'expires_at', 'probability_profit', 'expected_net_r'):
            if type(raw.get(key)) not in (int, float):
                raise ValueError('entry_forward_prediction_numeric_type')
        trained, expiry = _number(raw.get('trained_as_of')), _number(raw.get('expires_at'))
        evaluation_end = raw.get('evaluation_end_time')
        published = _number(raw.get('published_at'))
        if (type(evaluation_end) is not int or not 0 < evaluation_end <= trained <= cutoff
                or not 0 < published <= min(cutoff, received) or not received < expiry):
            raise ValueError('entry_forward_artifact_not_point_in_time')
        probability, expectation = _number(raw.get('probability_profit')), _number(raw.get('expected_net_r'))
        if not 0 <= probability <= 1 or abs(expectation) > 100:
            raise ValueError('entry_forward_prediction_out_of_bounds')
        tp = raw.get('probability_tp1_before_sl')
        if tp is not None:
            if type(tp) not in (int, float):
                raise ValueError('entry_forward_prediction_numeric_type')
            tp = _number(tp)
            if not 0 <= tp <= 1:
                raise ValueError('entry_forward_prediction_out_of_bounds')
        if arm == 'challenger' and tp is None:
            raise ValueError('entry_forward_tp1_prediction_missing')
        selected = probability >= protocol['probability_profit_min'] and expectation >= protocol['expected_net_r_min']
        if arm == 'challenger':
            selected = selected and tp >= protocol['challenger_tp1_probability_min']
        if type(raw.get('selected')) is not bool or raw['selected'] != selected:
            raise ValueError('entry_forward_selection_mismatch')
        result.update(available=True, selected=bool(selected), reason='frozen_research_selection',
                      model_version=version, artifact_digest=digest, trained_as_of=trained,
                      evaluation_end_time=evaluation_end, published_at=published,
                      expires_at=expiry, probability_profit=probability, expected_net_r=expectation,
                      probability_tp1_before_sl=tp, context=copy.deepcopy(training_context),
                      cost_bps=context['cost_bps'], feature_cutoff=cutoff, feature_digest=feature_digest,
                      execution_delay_bars=protocol['execution_delay_bars'],
                      plan_binding=copy.deepcopy(binding))
        if v52:
            result.update(decision_context=copy.deepcopy(expected_context),
                context_binding_revision=CONTEXT_BINDING_REVISION,
                context_binding_mode='exact' if training_context == expected_context else 'canonical_price_only_research')
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        result['reason'] = _code(exc)
    return result


def freeze(con, observation_id, status, bars, predictions, received_at, *, now=None):
    """Register only a synchronous fresh supervisor receipt, before future Open."""
    if con.execute('SELECT 1 FROM entry_forward_origins WHERE observation_id=?', (observation_id,)).fetchone():
        return {'recorded': False, 'reason': 'entry_forward_origin_already_frozen'}
    source = _source(con, observation_id)
    if source is None:
        return {'recorded': False, 'reason': 'entry_forward_observation_missing'}
    try:
        received = _number(received_at); current = _number(time.time() if now is None else now)
        if received <= 0 or received != source['observed_at'] or received > current + 5 or received < current - 120:
            raise ValueError('entry_forward_first_realtime_receipt_required')
        if any(status.get(key) is not True for key in ('exact', 'sources_consistent', 'confirmation_history_complete')):
            raise ValueError('entry_forward_exact_input_required')
        context = _context(json.loads(source['context_json']))
        snapshot, plan = json.loads(source['snapshot_json']), json.loads(source['plan_json'])
        if (not plan or source['plan_exclusion'] or _hash(plan) != source['plan_digest']
                or _hash(snapshot) != source['snapshot_digest']):
            raise ValueError('entry_forward_source_integrity_failed')
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        closed = int(_number(status.get('last_closed_time')))
        if (closed != snapshot.get('closed_bar') or closed + seconds > received
                or received - (closed + seconds) >= 2 * seconds
                or snapshot.get('input_digest') != hashlib.sha256(str(status.get('input_digest') or '').encode()).hexdigest()
                or any(status.get(key) != context[key] for key in ('source_id', 'configuration_id', 'recipe_id'))):
            raise ValueError('entry_forward_input_mismatch')
        raw = status.get('candidate')
        original = status.get('agent_original_plan') if 'agent_original_plan' in status else raw
        if not isinstance(raw, dict) or not isinstance(original, dict):
            raise ValueError('entry_forward_original_plan_missing')
        raw = {**raw, **original}
        if (raw.get('side') != plan.get('side')
                or any(_number(raw[key]) != _number(plan[key]) for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3'))
                or str(raw.get('source_symbol') or raw.get('symbol')) != context['symbol']
                or str(raw.get('timeframe')) != context['timeframe']
                or raw.get('data_provider') != context['provider']
                or _number(raw.get('round_trip_cost_bps')) != context['cost_bps']
                or _number(raw.get('signal_time')) != closed + seconds
                or raw.get('max_hold_bars') != plan.get('max_hold_bars')):
            raise ValueError('entry_forward_original_plan_mismatch')
        execution = (int(received) // seconds + 1) * seconds
        hold = plan.get('max_hold_bars')
        if (type(hold) is not int or not 1 <= hold <= 1200 or plan.get('signal_time') != execution
                or plan.get('recorded_at') != received or execution <= current):
            raise ValueError('entry_forward_future_execution_required')
        if execution != closed + 2 * seconds:
            raise ValueError('entry_forward_execution_contract_mismatch')
        evaluate_tracking(plan, None, [], int(received), TIMEFRAME_SECONDS)
        study = activate(con, source['cohort_id'], now=received)
        study_row = _row(con, 'SELECT * FROM entry_forward_studies WHERE id=?', (study,))
        if received < study_row['activated_at']:
            raise ValueError('entry_forward_before_activation')
        previous = _row(con, 'SELECT * FROM entry_forward_origins WHERE study_id=? ORDER BY received_at DESC LIMIT 1', (study,))
        if previous and received < previous['received_at']:
            raise ValueError('entry_forward_out_of_order_receipt')
        occupied = _row(con, 'SELECT plan_json,execution_time FROM entry_forward_origins WHERE study_id=? AND independent=1 ORDER BY execution_time DESC LIMIT 1', (study,))
        independent = not occupied or execution >= occupied['execution_time'] + json.loads(occupied['plan_json'])['max_hold_bars'] * seconds
        # Reserve occupancy even when predictions or features are unavailable.
        exclusion = ''; prefix = {}
        try:
            closed_prefix = [dict(bar) for bar in bars if _number(bar['time']) + seconds <= closed + seconds][-200:]
            closed_prefix = validate_closed_bars(closed_prefix, context, now=received)
            if (len(closed_prefix) < 26 or closed_prefix[-1]['time'] != closed
                    or any(b['time'] - a['time'] != seconds for a, b in zip(closed_prefix, closed_prefix[1:]))
                    or data_fingerprint(closed_prefix[-1:]) != snapshot.get('reference_digest')):
                raise ValueError('entry_forward_feature_prefix_invalid')
            prefix = {'start': closed_prefix[0]['time'], 'end': closed + seconds,
                      'digest': data_fingerprint(closed_prefix),
                      'feature_digest': _hash(candidate_features({**raw, **plan, 'decision_time': closed + seconds},
                                                                 closed_prefix, context['timeframe']))}
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            exclusion = _code(exc)
        protocol = json.loads(study_row['protocol_json'])
        predictions = predictions if isinstance(predictions, dict) else {}
        frozen = {arm: _prediction(predictions.get(arm), arm, protocol, received, context, plan, closed + seconds,
                                  prefix.get('feature_digest')) for arm in ARMS}
        if (protocol.get('context_binding_revision') == CONTEXT_BINDING_REVISION
                and all(frozen[arm]['available'] for arm in ARMS)
                and frozen['baseline']['context'] != frozen['challenger']['context']):
            frozen = {arm:{'available':False,'selected':None,
                           'reason':'entry_forward_pair_training_context_mismatch'} for arm in ARMS}
        state = {}
        con.execute('''INSERT INTO entry_forward_origins
          (observation_id,parent_cohort_id,study_id,received_at,execution_time,independent,
           plan_json,plan_digest,source_snapshot_digest,prefix_json,prefix_digest,
           predictions_json,predictions_digest,status,state_json,state_digest,exclusion_reason)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                    (observation_id, source['cohort_id'], study, received, execution, int(independent),
                     _json(plan), _hash(plan), source['snapshot_digest'], _json(prefix), _hash(prefix),
                     _json(frozen), _hash(frozen), 'EXCLUDED' if exclusion else 'PENDING',
                     _json(state), _hash(state), exclusion))
        return {'recorded': True, 'study_id': study, 'independent': bool(independent),
                'paired_predictions_available': all(frozen[a]['available'] for a in ARMS),
                'entry_authority': False}
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return {'recorded': False, 'reason': _code(exc), 'entry_authority': False}


def _integrity(con, row):
    study = _row(con, 'SELECT * FROM entry_forward_studies WHERE id=?', (row['study_id'],))
    source = _source(con, row['observation_id'])
    if not study or not source:
        raise ValueError('entry_forward_snapshot_integrity_failed')
    context, protocol = json.loads(study['context_json']), json.loads(study['protocol_json'])
    for key in ('context', 'protocol'):
        if _hash(json.loads(study[key + '_json'])) != study[key + '_digest']:
            raise ValueError('entry_forward_snapshot_integrity_failed')
    for key in ('plan', 'prefix', 'predictions', 'state'):
        if _hash(json.loads(row[key + '_json'])) != row[key + '_digest']:
            raise ValueError('entry_forward_snapshot_integrity_failed')
    plan = json.loads(row['plan_json'])
    if (source['cohort_id'] != row['parent_cohort_id'] or study['parent_cohort_id'] != row['parent_cohort_id']
            or _context(json.loads(source['context_json'])) != context or source['plan_exclusion']
            or source['observed_at'] != row['received_at'] or row['received_at'] < study['activated_at']
            or source['plan_digest'] != row['plan_digest'] or json.loads(source['plan_json']) != plan
            or source['snapshot_digest'] != row['source_snapshot_digest']
            or _hash(json.loads(source['snapshot_json'])) != source['snapshot_digest']
            or row['execution_time'] != plan['signal_time']
            or plan['signal_time'] != json.loads(source['snapshot_json'])['closed_bar'] + 2 * TIMEFRAME_SECONDS[context['timeframe']]
            or row['study_id'] != _hash([row['parent_cohort_id'], context, protocol])):
        raise ValueError('entry_forward_snapshot_integrity_failed')
    predictions = json.loads(row['predictions_json'])
    prefix = json.loads(row['prefix_json'])
    cutoff, feature_digest = prefix.get('end'), prefix.get('feature_digest')
    if any(_prediction(predictions.get(arm), arm, protocol, row['received_at'], context, plan, cutoff, feature_digest) != predictions.get(arm) for arm in ARMS):
        raise ValueError('entry_forward_snapshot_integrity_failed')
    return context, plan, predictions


def _advance_one(con, row, archive, now):
    context, plan, _ = _integrity(con, row)
    study = _row(con, 'SELECT protocol_json FROM entry_forward_studies WHERE id=?', (row['study_id'],))
    if not _advancement_protocol_supported(json.loads(study['protocol_json'])):
        raise ValueError('entry_forward_protocol_changed')
    prefix = json.loads(row['prefix_json'])
    old = validate_closed_bars(archive.read(context, start=prefix['start'], end=prefix['end']), context, now=now)
    if data_fingerprint(old) != prefix['digest']:
        raise ValueError('entry_forward_archive_changed')
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    start = row['execution_time']; end = min(start + plan['max_hold_bars'] * seconds, int(now) // seconds * seconds)
    if row['status'] in {'CLOSED', 'NO_FILL'}:
        recorded = json.loads(row['state_json'])
        end = min(end, parse_utc_timestamp(recorded['closed_at']) + seconds)
    if end <= start:
        return False
    bars = validate_closed_bars(archive.read(context, start=start, end=end), context, now=now)
    if row['processed_end'] and data_fingerprint([bar for bar in bars if bar['time'] < row['processed_end']]) != row['processed_digest']:
        raise ValueError('entry_forward_archive_changed')
    expected = start; consumed = []; state = None
    for bar in bars:
        if bar['time'] != expected:
            raise ValueError('entry_forward_common_history_incomplete')
        state, _ = evaluate_tracking(plan, state, [bar], bar['time'] + seconds, TIMEFRAME_SECONDS)
        expected += seconds; consumed.append(bar)
        if state['status'] in TERMINAL_STATES:
            break
    if not consumed or (expected < end and state['status'] not in TERMINAL_STATES):
        raise ValueError('entry_forward_common_history_incomplete')
    terminal = state['status'] in TERMINAL_STATES
    status = 'NO_FILL' if terminal and state['status'] in {'EXPIRED', 'INVALIDATED'} else 'CLOSED' if terminal else 'OPEN'
    con.execute('''UPDATE entry_forward_origins SET status=?,state_json=?,state_digest=?,
      processed_end=?,processed_digest=?,last_checked_at=?,last_error='' WHERE observation_id=?''',
                (status, _json(state), _hash(state), expected, data_fingerprint(consumed), now, row['observation_id']))
    return True


def advance(con, archive, now):
    """Bounded archive-only worker; rechecks old evidence for corrections."""
    now = _number(now)
    if now <= 0:
        raise ValueError('entry_forward_invalid_time')
    result = {'processed': 0, 'excluded': 0, 'entry_authority': False, 'paid_ai_calls': 0}
    for states, limit in (("('PENDING','OPEN')", ACTIVE_PER_TICK), ("('CLOSED','NO_FILL')", AUDITS_PER_TICK)):
        rows = _rows(con, 'SELECT * FROM entry_forward_origins WHERE status IN ' + states +
                     " AND exclusion_reason='' ORDER BY last_checked_at,execution_time LIMIT ?", (limit,))
        for row in rows:
            try:
                result['processed'] += int(_advance_one(con, row, archive, now))
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                reason = _code(exc)
                revoke = reason in {'entry_forward_archive_changed', 'entry_forward_snapshot_integrity_failed'}
                con.execute('UPDATE entry_forward_origins SET status=?,exclusion_reason=?,last_error=? WHERE observation_id=?',
                            ('EXCLUDED' if revoke else row['status'], reason if revoke else row['exclusion_reason'], reason, row['observation_id']))
                result['excluded'] += int(revoke)
            except (OSError, RuntimeError, sqlite3.Error):
                con.execute("UPDATE entry_forward_origins SET last_error='entry_forward_archive_unavailable' WHERE observation_id=?", (row['observation_id'],))
            con.execute('UPDATE entry_forward_origins SET last_checked_at=? WHERE observation_id=?', (now, row['observation_id']))
    return result


def _calibration(pairs):
    bins = []
    for index in range(5):
        low, high = index / 5, (index + 1) / 5
        group = [(p, y) for p, y in pairs if low <= p and (p <= high if index == 4 else p < high)]
        bins.append({'lower': low, 'upper': high, 'samples': len(group),
                     'mean_probability': statistics.mean(p for p, _ in group) if group else None,
                     'observed_rate': statistics.mean(y for _, y in group) if group else None})
    return {'samples': len(pairs),
            'brier': statistics.mean((p - y) ** 2 for p, y in pairs) if pairs else None,
            'log_loss': -statistics.mean(y * math.log(max(1e-12, min(1 - 1e-12, p))) +
                                        (1 - y) * math.log(max(1e-12, min(1 - 1e-12, 1 - p))) for p, y in pairs) if pairs else None,
            'bins': bins}


def _metrics(values):
    return {'samples': len(values), 'net_r': sum(values),
            'mean_net_r': statistics.mean(values) if values else None}


def report(con, parent_cohort_id):
    """Read-only report of the latest current-code study, never a promotion."""
    empty = {'revision': REVISION, 'available': False, 'state': 'awaiting_new_entry_origins',
             'entry_authority': False, 'automatic_promotion': False, 'improvement_proven': False,
             'profitability_verified': False, 'historical_backfill': False, 'is_broker_profit': False,
             'scope': 'paired_same_opportunity_prediction_and_selection_proxy',
             'strategy_reentry_equity_replayed': False, 'minimum_independent_pairs': MIN_PAIRS,
             'sample_sufficient': False, 'registered_origins': 0, 'independent_origins': 0,
             'paired_prediction_origins': 0, 'prediction_coverage': None,
             'paired_eligible_n': 0, 'pending_independent_origins': 0, 'no_fill_independent_origins': 0,
             'excluded_reasons': {}, 'uncovered_reasons': {}, 'paired_mean_delta_r': None,
             'paired_double_cost_mean_delta_r': None, 'cost_basis': 'declared_constant_bps_not_broker_fills'}
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='entry_forward_studies'").fetchone():
        return empty
    studies = _rows(con, 'SELECT * FROM entry_forward_studies WHERE parent_cohort_id=? ORDER BY activated_at DESC', (parent_cohort_id,))
    protocol = default_protocol()
    study = next((item for item in studies if json.loads(item['protocol_json']) == protocol), None)
    if study is None:
        return empty
    rows = _rows(con, 'SELECT * FROM entry_forward_origins WHERE study_id=? ORDER BY execution_time DESC LIMIT ?', (study['id'], REPORT_LIMIT))
    rows.reverse()
    counts = Counter(); excluded = Counter(); uncovered = Counter()
    values = {arm: [] for arm in ARMS}; stress = {arm: [] for arm in ARMS}
    selected_values = {arm: [] for arm in ARMS}; probabilities = {arm: [] for arm in ARMS}
    tp_pairs = {arm: [] for arm in ARMS}; errors = {arm: [] for arm in ARMS}
    latest = None
    for row in rows:
        if not row['independent']:
            continue
        counts['independent'] += 1
        try:
            context, plan, predictions = _integrity(con, row)
            if row['exclusion_reason']:
                raise ValueError(row['exclusion_reason'])
            covered = all(predictions[a].get('available') is True for a in ARMS)
            latest = {arm: copy.deepcopy(predictions[arm]) for arm in ARMS}
            if covered:
                counts['covered'] += 1
            else:
                for arm in ARMS:
                    if predictions[arm].get('available') is not True:
                        uncovered[arm + ':' + str(predictions[arm].get('reason') or 'unavailable')] += 1
            if row['status'] == 'NO_FILL':
                counts['no_fill'] += 1
                continue
            if row['status'] != 'CLOSED':
                counts['pending'] += 1
                continue
            state = json.loads(row['state_json'])
            qualified = qualify_closed_outcome({**plan, **state, 'tracking_protocol': 'observed_closed_bars_v1', 'exact_source': True})
            if not qualified['eligible'] or qualified['net_r'] is None:
                raise ValueError(qualified['exclusion_reason'] or 'entry_forward_unqualified_result')
            counts['closed'] += 1
            if not covered:
                continue
            net = qualified['net_r']; outcome = float(net > 1e-9)
            tp_hit = float(state.get('target_stage', 0) >= 1)
            risk = abs(state['entry_fill'] - plan['stop'])
            cost = state['entry_fill'] * context['cost_bps'] / 10000 / risk
            counts['paired'] += 1
            for arm in ARMS:
                pred = predictions[arm]; selected = pred['selected']
                values[arm].append(net if selected else 0.)
                stress[arm].append(net - cost if selected else 0.)
                if selected:
                    selected_values[arm].append(net)
                probabilities[arm].append((pred['probability_profit'], outcome))
                errors[arm].append(abs(pred['expected_net_r'] - net))
                if pred.get('probability_tp1_before_sl') is not None:
                    tp_pairs[arm].append((pred['probability_tp1_before_sl'], tp_hit))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            excluded[_code(exc)] += 1
    delta = [right - left for left, right in zip(values['baseline'], values['challenger'])]
    stress_delta = [right - left for left, right in zip(stress['baseline'], stress['challenger'])]
    total = con.execute('SELECT count(*) FROM entry_forward_origins WHERE study_id=?', (study['id'],)).fetchone()[0]
    return {**empty, 'available': True, 'state': 'collecting' if len(delta) < MIN_PAIRS else 'count_sufficient_requires_independent_review',
            'study_id': study['id'], 'activated_at': study['activated_at'], 'protocol': protocol,
            'registered_origins': total, 'metric_window_truncated': total > len(rows),
            'independent_origins': counts['independent'], 'overlap_origins': len(rows) - counts['independent'],
            'paired_prediction_origins': counts['covered'],
            'prediction_coverage': counts['covered'] / counts['independent'] if counts['independent'] else None,
            'paired_eligible_n': len(delta), 'qualified_closed_independent_origins': counts['closed'],
            'sample_sufficient': len(delta) >= MIN_PAIRS,
            'pending_independent_origins': counts['pending'], 'no_fill_independent_origins': counts['no_fill'],
            'excluded_reasons': dict(excluded), 'uncovered_reasons': dict(uncovered),
            'latest_predictions': latest,
            'arms': {arm: {'opportunity_proxy': _metrics(values[arm]), 'double_cost_opportunity_proxy': _metrics(stress[arm]),
                           'selected_closed_trades': _metrics(selected_values[arm]),
                           'profit_probability': _calibration(probabilities[arm]),
                           'tp1_probability': _calibration(tp_pairs[arm]),
                           'expected_net_r_mae': statistics.mean(errors[arm]) if errors[arm] else None} for arm in ARMS},
            'paired_mean_delta_r': statistics.mean(delta) if delta else None,
            'paired_double_cost_mean_delta_r': statistics.mean(stress_delta) if stress_delta else None,
            'statistical_superiority_established': False,
            'limitations': ['Frozen first-receipt estimates; missing predictions are uncovered, not abstentions.',
                            'Full original holding window reserves a common nonoverlapping opportunity schedule.',
                            'Selected opportunity sums are not a full strategy replay or mark-to-market equity.',
                            'Same-source OHLC, SL-first ambiguity exclusion and assumed bps costs; no broker fills.',
                            'Model versions/code protocols are separate; rolling artifacts are fitted/evaluated/published no later than feature cutoff.']}
