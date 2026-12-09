"""Prospective, bounded holding challenger; no live plan or order authority.

Only first receipt of an existing exact supervisor observation can register.
All horizons share the same frozen geometry, future Open and cost budget.
Caller owns SQLite transactions. Reads never train, fetch or write.
"""
from collections import Counter
import copy
import hashlib
import json
import math
from pathlib import Path

from holding_policy import fit_policy, horizons, score_policy
from timeframes import TIMEFRAME_SECONDS
from trade_archive import canonical_json, data_fingerprint, source_context, validate_closed_bars
from trade_outcome_model import CONTEXT_KEYS, candidate_features, _lower_bound, _trade_metrics
from trade_tracker import parse_utc_timestamp

REVISION = 'prospective_holding_challenger_v49'
MAX_ACTIVE = 8
MAX_AUDITS = 2
MAX_ROWS = 5000
MIN_NEW_SAMPLES = 30
MIN_PAIRS = 30
_RECIPE = None


def _json(value):
    return canonical_json(value)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _recipe():
    global _RECIPE
    if _RECIPE is None:
        root = Path(__file__).resolve().parent
        names = ('holding_policy_service.py', 'holding_policy.py', 'trade_research.py',
                 'trade_tracker.py', 'trade_outcome_model.py', 'trade_archive.py', 'timeframes.py')
        _RECIPE = _hash({name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in names})
    return _RECIPE


def _number(value):
    if isinstance(value, bool):
        raise ValueError('invalid_holding_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('invalid_holding_number')
    return value


def _code(error):
    text = str(error)
    return text if text and len(text) <= 100 and all(c.islower() or c.isdigit() or c == '_' for c in text) else 'holding_evidence_invalid'


def _rows(con, sql, args=()):
    cursor = con.execute(sql, args)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def _row(con, sql, args=()):
    rows = _rows(con, sql, args)
    return rows[0] if rows else None


def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS holding_forward_origins(
      observation_id TEXT PRIMARY KEY,parent_cohort_id TEXT NOT NULL,study_id TEXT NOT NULL,
      context_json TEXT NOT NULL,context_digest TEXT NOT NULL,plan_json TEXT NOT NULL,plan_digest TEXT NOT NULL,
      features_json TEXT NOT NULL,features_digest TEXT NOT NULL,received_at REAL NOT NULL,
      execution_time INTEGER NOT NULL,independent INTEGER NOT NULL,selected_cap INTEGER NOT NULL,
      selection_json TEXT NOT NULL,selection_digest TEXT NOT NULL,status TEXT NOT NULL,
      sample_json TEXT NOT NULL DEFAULT '{}',sample_digest TEXT NOT NULL DEFAULT '',
      processed_end INTEGER NOT NULL DEFAULT 0,processed_digest TEXT NOT NULL DEFAULT '',
      exclusion_reason TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',last_checked_at REAL NOT NULL DEFAULT 0)''')
    con.execute('CREATE INDEX IF NOT EXISTS holding_forward_queue ON holding_forward_origins(status,last_checked_at)')
    con.execute('CREATE INDEX IF NOT EXISTS holding_forward_cohort ON holding_forward_origins(study_id,execution_time)')
    con.execute('''CREATE TABLE IF NOT EXISTS holding_forward_models(
      study_id TEXT PRIMARY KEY,artifact_json TEXT NOT NULL,artifact_digest TEXT NOT NULL,
      fitted_samples INTEGER NOT NULL,fitted_at REAL NOT NULL,invalidated INTEGER NOT NULL DEFAULT 0)''')
    con.execute('''CREATE TABLE IF NOT EXISTS holding_forward_artifacts(
      artifact_id TEXT PRIMARY KEY,study_id TEXT NOT NULL,artifact_json TEXT NOT NULL,
      artifact_digest TEXT NOT NULL,fitted_at REAL NOT NULL)''')


def _context(value):
    context = {**source_context(value)}
    for key in ('policy_id', 'model_version', 'configuration_id', 'recipe_id'):
        item = value.get(key)
        if not isinstance(item, str) or not item or len(item) > 256:
            raise ValueError('holding_context_incomplete')
        context[key] = item
    cost = _number(value.get('cost_bps'))
    if not 0 <= cost <= 600:
        raise ValueError('holding_cost_invalid')
    context['cost_bps'] = cost
    return context


def _model_context(context):
    return {key: context[key] for key in CONTEXT_KEYS}


def _study(parent):
    return _hash([REVISION, _recipe(), parent])


def _check(con, row):
    for key in ('context', 'plan', 'features', 'selection'):
        value = json.loads(row[key + '_json'])
        if _hash(value) != row[key + '_digest']:
            raise ValueError('holding_snapshot_integrity_failed')
    if row['sample_digest'] and _hash(json.loads(row['sample_json'])) != row['sample_digest']:
        raise ValueError('holding_sample_integrity_failed')
    source = _row(con, '''SELECT o.*,c.context_json FROM performance_supervisor_observations o
      JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (row['observation_id'],))
    context, plan, selection = (json.loads(row[k+'_json']) for k in ('context','plan','selection'))
    if (not source or source['plan_exclusion'] or source['cohort_id'] != row['parent_cohort_id']
            or _context(json.loads(source['context_json'])) != context
            or json.loads(source['plan_json']) != plan
            or _hash(plan) != source['plan_digest']
            or _hash(json.loads(source['snapshot_json'])) != source['snapshot_digest']
            or source['snapshot_digest'] != selection.get('source_snapshot_digest')
            or row['received_at'] != source['observed_at']
            or row['execution_time'] != plan['signal_time']
            or row['study_id'] != _study(row['parent_cohort_id'])
            or bool(row['independent']) != selection.get('independent')
            or row['selected_cap'] != selection.get('proposed_max_hold_bars')
            or row['selected_cap'] not in horizons(plan['max_hold_bars'])):
        raise ValueError('holding_snapshot_integrity_failed')


def freeze(con, observation_id, status, bars, received_at):
    """No late registration, duplicate replacement, fitting or market retrieval."""
    if con.execute('SELECT 1 FROM holding_forward_origins WHERE observation_id=?', (observation_id,)).fetchone():
        return {'recorded': False, 'reason': 'holding_origin_already_frozen'}
    row = _row(con, '''SELECT o.*,c.context_json FROM performance_supervisor_observations o
      JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (observation_id,))
    if not row:
        return {'recorded': False, 'reason': 'holding_observation_missing'}
    try:
        received = _number(received_at)
        if received <= 0 or received != row['observed_at']:
            raise ValueError('holding_first_receipt_required')
        if any(status.get(key) is not True for key in ('exact', 'sources_consistent', 'confirmation_history_complete')):
            raise ValueError('holding_exact_input_required')
        snapshot, plan = json.loads(row['snapshot_json']), json.loads(row['plan_json'])
        if _hash(snapshot) != row['snapshot_digest'] or _hash(plan) != row['plan_digest'] or row['plan_exclusion'] or not plan:
            raise ValueError('holding_observation_invalid')
        context = _context(json.loads(row['context_json']))
        for key in ('source_id', 'configuration_id', 'recipe_id'):
            if status.get(key) != context[key]:
                raise ValueError('holding_context_mismatch')
        closed = parse_utc_timestamp(status.get('last_closed_time'))
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        if (closed != snapshot.get('closed_bar') or closed + seconds > received
                or received - (closed + seconds) >= 2 * seconds
                or snapshot.get('input_digest') != hashlib.sha256(str(status.get('input_digest') or '').encode()).hexdigest()):
            raise ValueError('holding_input_mismatch')
        candidate = status.get('candidate') or {}
        original = status.get('agent_original_plan') if 'agent_original_plan' in status else candidate
        if not isinstance(candidate,dict) or not isinstance(original,dict):
            raise ValueError('holding_original_plan_mismatch')
        # Native snapshots freeze original geometry only. The server candidate
        # retains its market, costs, candle cutoff and cap after bounded AI choice.
        raw = {**candidate,**original}
        if raw.get('side') != plan.get('side'):
            raise ValueError('holding_original_plan_mismatch')
        if any(_number(raw[key]) != _number(plan[key]) for key in ('entry', 'stop', 'tp1', 'tp2', 'tp3')):
            raise ValueError('holding_original_plan_mismatch')
        if (str(raw.get('source_symbol') or raw.get('symbol')) != context['symbol']
                or str(raw.get('timeframe')) != context['timeframe']
                or raw.get('data_provider') != context['provider']
                or _number(raw.get('signal_time')) != closed + seconds
                or _number(raw.get('round_trip_cost_bps')) != context['cost_bps']):
            raise ValueError('holding_original_context_mismatch')
        hold = plan['max_hold_bars']; horizons(hold)
        if raw.get('max_hold_bars') != hold:
            raise ValueError('holding_original_cap_mismatch')
        execution = (int(received) // seconds + 1) * seconds
        if plan.get('signal_time') != execution or plan.get('recorded_at') != received:
            raise ValueError('holding_execution_mismatch')
        study = _study(row['cohort_id'])
        previous = con.execute('SELECT received_at FROM holding_forward_origins WHERE study_id=? ORDER BY received_at DESC LIMIT 1', (study,)).fetchone()
        if previous and received < previous[0]:
            raise ValueError('holding_out_of_order_receipt')
        occupied = con.execute('SELECT plan_json,execution_time FROM holding_forward_origins WHERE study_id=? AND independent=1 ORDER BY execution_time DESC LIMIT 1', (study,)).fetchone()
        independent = not occupied or execution >= occupied[1] + json.loads(occupied[0])['max_hold_bars'] * seconds
        # Occupancy is reserved before feature availability/outcome checks.
        features, exclusion = {}, ''
        try:
            prefix = [bar for bar in bars if _number(bar['time']) + seconds <= closed + seconds]
            prefix = validate_closed_bars(prefix[-200:], context, now=received)
            if (not prefix or prefix[-1]['time'] != closed
                    or any(b['time'] - a['time'] != seconds for a, b in zip(prefix, prefix[1:]))
                    or data_fingerprint(prefix[-1:]) != snapshot.get('reference_digest')):
                raise ValueError('holding_feature_prefix_invalid')
            features = candidate_features({**raw, 'max_hold_bars': hold}, prefix, context['timeframe'])
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            exclusion = _code(exc)
        selection = {'available': False, 'reason': 'holding_model_unavailable',
                     'policy_basis': 'fixed_fallback', 'proposed_max_hold_bars': hold,
                     'original_max_hold_bars': hold, 'recorded_at': received, 'artifact_digest': None}
        model = _row(con, 'SELECT * FROM holding_forward_models WHERE study_id=?', (study,))
        if model and not model['invalidated'] and not exclusion:
            try:
                artifact = json.loads(model['artifact_json'])
                if _hash(artifact) != model['artifact_digest'] or model['fitted_at'] > received:
                    raise ValueError('holding_model_receipt_integrity')
                score = score_policy(artifact, features, context={**_model_context(context), 'cost_bps': context['cost_bps']},
                                     as_of=int(received), max_hold_bars=hold)
                if score.get('available') is True and score.get('proposed_max_hold_bars') in horizons(hold):
                    selection.update(score, policy_basis='learned_shadow', recorded_at=received)
                else:
                    selection['reason'] = score.get('reason') or 'holding_model_unavailable'
            except (ValueError, TypeError, KeyError, OverflowError):
                selection['reason'] = 'holding_model_integrity_failed'
        selection.update(independent=bool(independent),source_snapshot_digest=row['snapshot_digest'])
        if not exclusion:
            selection['feature_prefix']={'start':prefix[0]['time'],'end':closed+seconds,
                                         'digest':data_fingerprint(prefix)}
        con.execute('''INSERT INTO holding_forward_origins
          (observation_id,parent_cohort_id,study_id,context_json,context_digest,plan_json,plan_digest,
           features_json,features_digest,received_at,execution_time,independent,selected_cap,
           selection_json,selection_digest,status,exclusion_reason)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
          (observation_id, row['cohort_id'], study, _json(context), _hash(context), _json(plan), _hash(plan),
           _json(features), _hash(features), received, execution, int(independent), selection['proposed_max_hold_bars'],
           _json(selection), _hash(selection), 'EXCLUDED' if exclusion else 'PENDING', exclusion))
        return {'recorded': True, 'independent': bool(independent), 'policy_basis': selection['policy_basis'],
                'reason': exclusion or 'holding_challenger_frozen', 'entry_authority': False}
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return {'recorded': False, 'reason': _code(exc)}


def _sample(row):
    context, plan = json.loads(row['context_json']), json.loads(row['plan_json'])
    return {'id': row['observation_id'], 'context': _model_context(context),
            'decision_time': row['execution_time'], 'max_hold_bars': plan['max_hold_bars'],
            'round_trip_cost_bps': context['cost_bps'],
            'label_end_time': row['execution_time'] + plan['max_hold_bars'] * TIMEFRAME_SECONDS[context['timeframe']],
            'features': json.loads(row['features_json']), 'eligible': False, 'complete_horizon': False,
            'exclusion_reason': row['exclusion_reason'] or 'holding_common_horizon_pending', 'arms': []}


def _advance_row(con, row, archive, now):
    _check(con, row)
    context, plan = json.loads(row['context_json']), json.loads(row['plan_json'])
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    feature_prefix=json.loads(row['selection_json'])['feature_prefix']
    original=validate_closed_bars(archive.read(context,start=feature_prefix['start'],end=feature_prefix['end']),context,now=now)
    if data_fingerprint(original)!=feature_prefix['digest']:
        raise ValueError('holding_archive_changed')
    start = row['execution_time']; end = start + plan['max_hold_bars'] * seconds
    limit = min(end, int(now) // seconds * seconds)
    if limit <= start:
        return False
    bars = validate_closed_bars(archive.read(context, start=start, end=limit), context, now=now)
    if not bars or len(bars) != (limit - start) // seconds or any(bar['time'] != start + i * seconds for i, bar in enumerate(bars)):
        raise ValueError('holding_common_history_incomplete')
    if row['processed_end']:
        prefix = [bar for bar in bars if bar['time'] < row['processed_end']]
        if data_fingerprint(prefix) != row['processed_digest']:
            raise ValueError('holding_archive_changed')
    digest = data_fingerprint(bars)
    con.execute('UPDATE holding_forward_origins SET processed_end=?,processed_digest=?,last_checked_at=?,last_error=? WHERE observation_id=?',
                (limit, digest, now, '', row['observation_id']))
    if now < end:
        return False
    if row['status'] == 'LABELED':
        return False
    from trade_research import label_candidate
    sample = _sample(row); sample.update(complete_horizon=True, exclusion_reason='')
    for cap in horizons(plan['max_hold_bars']):
        labeled = label_candidate({**plan, 'max_hold_bars': cap}, bars, context=_model_context(context),
                                  round_trip_cost_bps=context['cost_bps'], as_of=end, features=sample['features'])
        if not labeled['eligible']:
            raise ValueError('holding_arm_' + (labeled['exclusion_reason'] or 'invalid'))
        sample['arms'].append({'max_hold_bars': cap, 'net_r': labeled['net_r'], 'cost_r': labeled['cost_r'],
                               'terminal_status': labeled['tracking']['status'], 'outcome_end_time': labeled['label_end_time']})
    sample['eligible'] = True
    con.execute('UPDATE holding_forward_origins SET status=?,sample_json=?,sample_digest=?,last_error=? WHERE observation_id=?',
                ('LABELED', _json(sample), _hash(sample), '', row['observation_id']))
    return True


def _fit_one(con, now):
    studies = _rows(con, '''SELECT study_id,count(*) AS mature FROM holding_forward_origins
      WHERE independent=1 AND status='LABELED' AND exclusion_reason='' GROUP BY study_id ORDER BY min(last_checked_at) LIMIT 40''')
    for group in studies:
        cached = _row(con, 'SELECT * FROM holding_forward_models WHERE study_id=?', (group['study_id'],))
        previous = cached['fitted_samples'] if cached else 0
        if cached and cached['invalidated']:
            continue  # Corrected evidence requires a new study, never recycling its Audit.
        if group['mature'] - previous < MIN_NEW_SAMPLES:
            continue
        rows = _rows(con, 'SELECT * FROM holding_forward_origins WHERE study_id=? AND independent=1 ORDER BY execution_time DESC LIMIT 2000', (group['study_id'],))
        rows.reverse()
        samples = []
        for row in rows:
            _check(con, row)
            samples.append(json.loads(row['sample_json']) if row['status'] == 'LABELED' and not row['exclusion_reason'] else _sample(row))
        context = json.loads(rows[0]['context_json'])
        artifact = fit_policy(samples, context={**_model_context(context), 'cost_bps': context['cost_bps']}, as_of=int(now))
        con.execute('INSERT OR IGNORE INTO holding_forward_artifacts VALUES(?,?,?,?,?)',
                    (artifact['artifact_digest'], group['study_id'], _json(artifact), _hash(artifact), now))
        con.execute('''INSERT INTO holding_forward_models VALUES(?,?,?,?,?,0)
          ON CONFLICT(study_id) DO UPDATE SET artifact_json=excluded.artifact_json,artifact_digest=excluded.artifact_digest,
          fitted_samples=excluded.fitted_samples,fitted_at=excluded.fitted_at''',
                    (group['study_id'], _json(artifact), _hash(artifact), group['mature'], now))
        return 1
    return 0


def advance(con, archive, now):
    """Scheduled worker only: at most 8 active origins, 2 audits, one fit."""
    now = _number(now)
    if now <= 0:
        raise ValueError('invalid_holding_time')
    active = _rows(con, "SELECT * FROM holding_forward_origins WHERE status='PENDING' ORDER BY last_checked_at,execution_time LIMIT ?", (MAX_ACTIVE,))
    audits = _rows(con, "SELECT * FROM holding_forward_origins WHERE status='LABELED' AND exclusion_reason='' ORDER BY last_checked_at,execution_time LIMIT ?", (MAX_AUDITS,))
    labeled = revoked = 0
    for raw in list(active) + list(audits):
        row = raw
        try:
            labeled += int(_advance_row(con, row, archive, now))
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            reason = _code(exc)
            terminal = row['status'] == 'LABELED'
            revoke = reason in {'holding_archive_changed', 'holding_snapshot_integrity_failed', 'holding_sample_integrity_failed'}
            exclude = revoke or reason.startswith('holding_arm_')
            con.execute('UPDATE holding_forward_origins SET status=?,exclusion_reason=?,last_error=?,last_checked_at=? WHERE observation_id=?',
                        ('EXCLUDED' if exclude else row['status'], reason if exclude else row['exclusion_reason'], reason, now, row['observation_id']))
            if revoke:
                con.execute('UPDATE holding_forward_models SET invalidated=1 WHERE study_id=?', (row['study_id'],))
                revoked += int(terminal)
        except (OSError, RuntimeError):
            con.execute('UPDATE holding_forward_origins SET last_error=?,last_checked_at=? WHERE observation_id=?', ('holding_archive_unavailable', now, row['observation_id']))
    try:
        fitted = _fit_one(con, now)
    except (ValueError, TypeError, KeyError, OverflowError):
        fitted = 0
    return {'processed': len(active), 'audited': len(audits), 'labeled': labeled, 'revoked': revoked,
            'fitted': fitted, 'maximum_active': MAX_ACTIVE, 'maximum_audits': MAX_AUDITS, 'entry_authority': False}


def report(con, cohort_id):
    """Read-only summary; absent or corrected evidence never becomes a win."""
    result = {'revision': REVISION, 'available': False, 'reason': 'awaiting_new_holding_origins',
              'entry_authority': False, 'automatic_promotion': False, 'live_predictor_changed': False,
              'improvement_proven': False, 'active_policy': 'fixed_original_hard_cap',
              'scope': 'prospective_fixed_opportunity_holding_challenger',
              'cost_basis': 'declared_constant_bps_not_broker_fills', 'paid_ai_calls': 0,
              'minimum_pairs': MIN_PAIRS, 'sample_sufficient': False,
              'registered_origins': 0, 'independent_origins': 0, 'qualified_closed_pairs': 0,
              'pending_independent_origins': 0, 'excluded_independent_origins': 0,
              'learned_shadow_selected': 0, 'fixed_fallback_selected': 0,
              'latest_selection': None, 'training': {'state': 'awaiting_mature_samples', 'artifact_available': False,
                  'independent_mature_samples': 0, 'minimum_new_samples': MIN_NEW_SAMPLES},
              'historical_backfill': False, 'live_policy_reentry_replayed': False}
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='holding_forward_origins'").fetchone():
        return result
    study = _study(cohort_id)
    total = con.execute('SELECT count(*) FROM holding_forward_origins WHERE study_id=?', (study,)).fetchone()[0]
    rows = _rows(con, 'SELECT * FROM holding_forward_origins WHERE study_id=? ORDER BY execution_time DESC LIMIT ?', (study, MAX_ROWS))
    rows.reverse(); values = []; baseline = []; stress = []; base_stress = []; excluded = Counter()
    result.update(registered_origins=total, window_may_be_truncated=total > MAX_ROWS)
    for row in rows:
        if not row['independent']:
            continue
        result['independent_origins'] += 1
        try:
            _check(con, row)
            selection = json.loads(row['selection_json'])
            result['latest_selection'] = {key: selection.get(key) for key in ('policy_basis', 'original_max_hold_bars', 'proposed_max_hold_bars', 'recorded_at', 'reason')}
            result['learned_shadow_selected' if selection.get('policy_basis') == 'learned_shadow' else 'fixed_fallback_selected'] += 1
            if row['status'] == 'PENDING':
                result['pending_independent_origins'] += 1; continue
            if row['status'] != 'LABELED' or row['exclusion_reason']:
                raise ValueError(row['exclusion_reason'] or 'holding_origin_excluded')
            sample = json.loads(row['sample_json'])
            if sample.get('eligible') is not True:
                raise ValueError('holding_sample_unqualified')
            arm = next(a for a in sample['arms'] if a['max_hold_bars'] == row['selected_cap'])
            full = sample['arms'][-1]
            values.append(arm['net_r']); baseline.append(full['net_r'])
            stress.append(arm['net_r'] - arm['cost_r']); base_stress.append(full['net_r'] - full['cost_r'])
        except (ValueError, KeyError, TypeError, StopIteration, OverflowError) as exc:
            result['excluded_independent_origins'] += 1; excluded[_code(exc)] += 1
    deltas = [a - b for a, b in zip(values, baseline)]
    lower = _lower_bound(deltas)[0] if deltas else None
    result.update(available=bool(rows), reason='prospective_holding_challenger_recorded' if rows else result['reason'],
                  qualified_closed_pairs=len(values), sample_sufficient=len(values) >= MIN_PAIRS,
                  exclusions=dict(excluded), metrics={'policy': _trade_metrics(values), 'baseline': _trade_metrics(baseline),
                      'policy_double_cost': _trade_metrics(stress), 'baseline_double_cost': _trade_metrics(base_stress),
                      'paired_mean_delta_r': sum(deltas) / len(deltas) if deltas else None,
                      'paired_net_delta_r': sum(deltas) if deltas else None, 'paired_lower_95_mean_delta_r': lower})
    cached = _row(con, 'SELECT * FROM holding_forward_models WHERE study_id=?', (study,))
    if cached:
        try:
            artifact = json.loads(cached['artifact_json'])
            if _hash(artifact) != cached['artifact_digest'] or cached['invalidated']:
                raise ValueError('holding_model_revoked')
            result['training'].update(state=artifact.get('reason'), artifact_available=artifact.get('available') is True,
                independent_mature_samples=cached['fitted_samples'], model_family=(artifact.get('model') or {}).get('family'),
                trained_as_of=artifact.get('trained_as_of'), historical_audit_samples=(artifact.get('audit') or {}).get('samples', 0))
        except (ValueError, TypeError, KeyError):
            result['training'].update(state='holding_model_revoked', artifact_available=False)
    else:
        result['training']['independent_mature_samples'] = len(values)
    return result
