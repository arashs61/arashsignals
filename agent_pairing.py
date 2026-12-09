"""Prospective paired agent decisions, with no entry, fitting or order authority.

Origins are selected before review availability and before outcomes. Both arms
share the next future Open, original stop/risk and hard holding horizon. This
measures the observed bounded plan choice/explicit abstention in an OHLC model;
it is not a randomized causal experiment, a live portfolio, or broker profit.
"""
from collections import Counter
import copy
import hashlib
import json
import math
import sqlite3
import statistics

from performance import qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS
from trade_archive import data_fingerprint, validate_closed_bars
from trade_tracker import TERMINAL_STATES, evaluate_tracking, sql_time

REVISION = 'prospective_agent_pairs_v49'
MIN_PAIRS = 30
ACTIVE_PER_TICK = 32
AUDITS_PER_TICK = 8
REPORT_LIMIT = 5000
GEOMETRY = ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if isinstance(value, bool):
        raise ValueError('pair_invalid_number')
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('pair_invalid_number')
    return value


def _dictrow(con, query, args=()):
    cursor = con.execute(query, args)
    row = cursor.fetchone()
    return dict(zip((c[0] for c in cursor.description), row)) if row else None


def _rows(con, query, args=()):
    cursor = con.execute(query, args)
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def init_tables(con):
    con.executescript('''
      CREATE TABLE IF NOT EXISTS agent_pair_origins(
        observation_id TEXT PRIMARY KEY,cohort_id TEXT NOT NULL,observed_at REAL NOT NULL,
        independent INTEGER NOT NULL,busy_until REAL NOT NULL,origin_json TEXT NOT NULL,
        origin_digest TEXT NOT NULL,uncovered_reason TEXT NOT NULL DEFAULT 'review_not_observed',
        pair_json TEXT NOT NULL DEFAULT '{}',pair_digest TEXT NOT NULL DEFAULT '',
        state_json TEXT NOT NULL DEFAULT '{}',state_digest TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'UNCOVERED',
        processed_end INTEGER NOT NULL DEFAULT 0,processed_digest TEXT NOT NULL DEFAULT '',
        exclusion_reason TEXT NOT NULL DEFAULT '',last_error TEXT NOT NULL DEFAULT '',
        last_checked_at REAL NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS agent_pair_context ON agent_pair_origins(cohort_id,observed_at);
      CREATE INDEX IF NOT EXISTS agent_pair_queue ON agent_pair_origins(status,last_checked_at);
    ''')


def register_origin(con, identifier):
    """Called only after a NEW authoritative observation; never backfill history."""
    row = _dictrow(con, '''SELECT o.*,c.context_json FROM performance_supervisor_observations o
      JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (identifier,))
    if not row or con.execute('SELECT 1 FROM agent_pair_origins WHERE observation_id=?', (identifier,)).fetchone():
        return False
    plan = json.loads(row['plan_json'])
    if not plan or row['plan_exclusion']:
        return False  # No technical opportunity exists, so no counterfactual trade is invented.
    context = json.loads(row['context_json'])
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    max_hold = int(plan['max_hold_bars'])
    if not 1 <= max_hold <= 1200:
        return False
    previous = con.execute('SELECT max(busy_until) FROM agent_pair_origins WHERE cohort_id=? AND independent=1',
                           (row['cohort_id'],)).fetchone()[0] or 0
    independent = row['observed_at'] >= previous
    # Reserve the FULL original horizon plus one boundary candle, regardless of
    # missing reviews, early exits, exclusions or the subsequently realized PnL.
    busy_until = int(plan['signal_time']) + (max_hold + 1) * seconds
    origin = {'revision': REVISION, 'context': context, 'snapshot': json.loads(row['snapshot_json']),
              'plan': plan, 'closed_bar': row['closed_bar'], 'observed_at': row['observed_at'],
              'independent': independent, 'busy_until': busy_until,
              'observation_digests': {k: row[k] for k in ('snapshot_digest', 'plan_digest', 'forecast_digest')}}
    con.execute('''INSERT INTO agent_pair_origins(observation_id,cohort_id,observed_at,independent,
       busy_until,origin_json,origin_digest) VALUES(?,?,?,?,?,?,?)''',
                (identifier, row['cohort_id'], row['observed_at'], int(independent), busy_until, _json(origin), _hash(origin)))
    return True


def _same_geometry(first, second):
    try:
        return first['side'] == second['side'] and all(
            _number(first[k]) == _number(second[k]) for k in GEOMETRY[1:])
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def _integrity(con, row):
    origin = json.loads(row['origin_json'])
    if _hash(origin) != row['origin_digest'] or origin['revision'] != REVISION:
        raise ValueError('pair_origin_integrity_failed')
    if (bool(row['independent']) != origin['independent'] or row['busy_until'] != origin['busy_until']
            or row['observed_at'] != origin['observed_at']):
        raise ValueError('pair_origin_integrity_failed')
    current = _dictrow(con, '''SELECT o.*,c.context_json FROM performance_supervisor_observations o
       JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (row['observation_id'],))
    if not current or current['plan_exclusion'] or current['cohort_id'] != row['cohort_id']:
        raise ValueError('pair_source_observation_unavailable')
    if (json.loads(current['context_json']) != origin['context']
            or current['closed_bar'] != origin['closed_bar'] or current['observed_at'] != origin['observed_at']):
        raise ValueError('pair_source_context_changed')
    for field in ('snapshot', 'plan', 'forecast'):
        digest = _hash(json.loads(current[field + '_json']))
        if digest != current[field + '_digest'] or digest != origin['observation_digests'][field + '_digest']:
            raise ValueError('pair_source_observation_changed')
    if row['pair_digest'] and _hash(json.loads(row['pair_json'])) != row['pair_digest']:
        raise ValueError('pair_decision_integrity_failed')
    if row['state_digest'] and _hash(json.loads(row['state_json'])) != row['state_digest']:
        raise ValueError('pair_tracking_integrity_failed')
    return origin


def freeze(con, observation_id, status, evidence, run, received_at):
    """Internal trusted hook only; no HTTP adapter accepts these objects.

    In addition to the authoritative hook, the actual durable completed agent
    run and its canonical evidence must match. The first accepted publication
    is immutable. UNKNOWN/CAUTION and failed/missing reviews stay uncovered.
    """
    row = _dictrow(con, 'SELECT * FROM agent_pair_origins WHERE observation_id=?', (observation_id,))
    if not row:
        return {'recorded': False, 'reason': 'no_new_prospective_origin'}
    if row['pair_digest']:
        return {'recorded': False, 'reason': 'pair_already_frozen'}
    try:
        from agent_application import project_selection
        from agent_runtime import _public, fingerprint
        from ai_client import AIError
        origin = _integrity(con, row)
        moment = _number(received_at)
        context = origin['context']
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        if not origin['observed_at'] <= moment < origin['closed_bar'] + 2 * seconds:
            raise ValueError('pair_review_late_or_nonprospective')
        if (status.get('exact') is not True or status.get('sources_consistent') is not True
                or status.get('confirmation_history_complete') is not True
                or status.get('source_id') != context['source_id']
                or status.get('configuration_id') != context['configuration_id']
                or status.get('recipe_id') != context['recipe_id']
                or status.get('last_closed_time') != origin['closed_bar']
                or hashlib.sha256(str(status.get('input_digest') or '').encode()).hexdigest() != origin['snapshot']['input_digest']
                or not _same_geometry(status.get('agent_original_plan') or status.get('candidate') or {}, origin['plan'])):
            raise ValueError('pair_current_input_mismatch')
        if (not isinstance(run, dict) or run.get('state') != 'complete'
                or not all((run.get('agents') or {}).get(r, {}).get('state') == 'complete'
                           for r in ('news', 'research', 'critic', 'coordinator'))):
            raise ValueError('pair_review_unavailable')
        stored = _dictrow(con, 'SELECT * FROM agent_runs WHERE id=?', (str(run.get('id') or ''),))
        if not stored or stored['state'] != 'complete' or json.loads(stored['evidence_json']) != evidence:
            raise ValueError('pair_durable_run_mismatch')
        persisted = _public(stored)
        if persisted.get('context_hash') != fingerprint(context):
            raise ValueError('pair_durable_context_mismatch')
        if any(run.get(k) != persisted.get(k) for k in ('id', 'state', 'symbol', 'timeframe',
                'closed_candle_time', 'input_digest', 'evidence_hash', 'completed_at', 'agents')):
            raise ValueError('pair_durable_run_mismatch')
        completed = _number(persisted['completed_at'])
        if not origin['closed_bar'] + seconds <= completed <= moment:
            raise ValueError('pair_completion_not_yet_observed')
        if (evidence.get('configuration_id') != context['configuration_id']
                or evidence.get('policy_id') != context['policy_id']
                or not _same_geometry(evidence.get('technical_plan') or {}, origin['plan'])
                or (evidence.get('observed_source') or {}).get('source_id') != context['source_id']):
            raise ValueError('pair_evidence_context_mismatch')
        selection = project_selection(persisted, evidence)
        if selection['decision'] not in ('APPROVE', 'REJECT'):
            raise ValueError('pair_uncertain_is_uncovered')
        start = (int(moment) // seconds + 1) * seconds
        if start < origin['plan']['signal_time'] or start >= origin['busy_until']:
            raise ValueError('pair_common_execution_invalid')
        baseline = copy.deepcopy(origin['plan'])
        baseline.update(signal_time=start, recorded_at=moment, tracking_expected_first_open=start,
                        expires_at=sql_time(start + seconds), plan_basis='paired_original_plan')
        selected = None
        if selection['decision'] == 'APPROVE':
            geometry = (evidence.get('plans') or {}).get(selection.get('plan_id'))
            if not isinstance(geometry, dict):
                raise ValueError('pair_selected_plan_unavailable')
            # project_selection only selects a server-defined plan. Its price
            # options must additionally preserve the ORIGINAL side/Entry/SL/TP1.
            if any(geometry.get(k) != baseline[k] for k in ('side', 'entry', 'stop', 'tp1')):
                raise ValueError('pair_original_risk_changed')
            from ai_decision import plans as bounded_plans
            expected_geometry = bounded_plans(baseline).get(selection.get('plan_id'))
            if not _same_geometry(geometry, expected_geometry or {}):
                raise ValueError('pair_not_server_bounded_plan')
            selected = {**baseline, **{k: geometry[k] for k in GEOMETRY}, 'plan_basis': 'paired_agent_selection'}
            evaluate_tracking(selected, None, [], int(moment), TIMEFRAME_SECONDS)
        evaluate_tracking(baseline, None, [], int(moment), TIMEFRAME_SECONDS)
        pair = {'revision': REVISION, 'run_id': persisted['id'], 'run_revision': persisted.get('revision'),
                'agent_configuration_hash': persisted.get('config_hash'), 'evidence_hash': persisted['evidence_hash'],
                'agent_provider': persisted.get('provider'), 'agent_model': persisted.get('model'),
                'completed_at': completed, 'received_at': moment, 'execution_open': start,
                'decision': selection['decision'], 'plan_id': selection.get('plan_id'),
                'role_assessments': {k: v.get('assessment') for k, v in persisted['agents'].items()},
                'baseline': baseline, 'selected': selected, 'cost_basis': 'declared_constant_round_trip_bps',
                'hard_max_hold_bars': baseline['max_hold_bars']}
        pair['comparison_protocol_id'] = _hash({'revision': REVISION, 'context': context,
            **{k: pair[k] for k in ('run_revision', 'agent_configuration_hash', 'agent_provider', 'agent_model')}})
        con.execute('''UPDATE agent_pair_origins SET pair_json=?,pair_digest=?,state_json=?,state_digest=?,status='PENDING',
           uncovered_reason='' WHERE observation_id=? AND pair_digest='' ''',
                    (_json(pair), _hash(pair), _json({}), _hash({}), observation_id))
        return {'recorded': True, 'reason': 'prospective_pair_frozen', 'independent': bool(row['independent']),
                'execution_open': start, 'entry_authority': False}
    except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error, AIError) as exc:
        reason = str(getattr(exc, 'code', str(exc)))[:100] or 'pair_review_unavailable'
        con.execute('UPDATE agent_pair_origins SET uncovered_reason=? WHERE observation_id=? AND pair_digest=\'\'',
                    (reason, observation_id))
        return {'recorded': False, 'reason': reason, 'entry_authority': False}


def _advance_one(con, archive, row, now):
    origin = _integrity(con, row)
    pair = json.loads(row['pair_json'])
    context = origin['context']
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    reference = validate_closed_bars(archive.read(context, start=origin['closed_bar'],
                                    end=origin['closed_bar'] + seconds), context, now=now)
    if len(reference) != 1 or data_fingerprint(reference) != origin['snapshot']['reference_digest']:
        raise ValueError('pair_reference_archive_changed')
    start = pair['execution_open']
    if now < start + seconds:
        return False
    end = row['processed_end'] if row['status'] in ('CLOSED', 'NO_FILL') else min(
        int(now) // seconds * seconds, start + pair['hard_max_hold_bars'] * seconds)
    bars = validate_closed_bars(archive.read(context, start=start, end=end), context, now=now)
    previous = [b for b in bars if b['time'] < row['processed_end']]
    if row['processed_digest'] and data_fingerprint(previous) != row['processed_digest']:
        raise ValueError('pair_future_archive_changed')
    if row['status'] in ('CLOSED', 'NO_FILL'):
        return False
    state = json.loads(row['state_json'])
    consumed = list(previous)
    expected = row['processed_end'] or start
    future = [b for b in bars if b['time'] >= expected]
    if not future:
        con.execute("UPDATE agent_pair_origins SET last_error='awaiting_closed_archive' WHERE observation_id=?", (row['observation_id'],))
        return False
    for bar in future:
        if bar['time'] != expected:
            raise ValueError('pair_archive_gap')
        for arm in ('baseline', 'selected'):
            if pair[arm] is None:
                continue
            prior = state.get(arm) or {}
            prior.update(exact_source=1, provider=context['provider'])
            state[arm], _ = evaluate_tracking(pair[arm], prior, [bar], bar['time'] + seconds, TIMEFRAME_SECONDS)
        consumed.append(bar)
        expected += seconds
        if all(pair[a] is None or state[a]['status'] in TERMINAL_STATES for a in ('baseline', 'selected')):
            break
    done = all(pair[a] is None or state.get(a, {}).get('status') in TERMINAL_STATES for a in ('baseline', 'selected'))
    no_fill = done and state['baseline']['status'] in ('INVALIDATED', 'EXPIRED')
    con.execute('''UPDATE agent_pair_origins SET state_json=?,state_digest=?,status=?,processed_end=?,processed_digest=?,
       last_error='' WHERE observation_id=?''', (_json(state), _hash(state), 'NO_FILL' if no_fill else 'CLOSED' if done else 'OPEN',
                                               expected, data_fingerprint(consumed), row['observation_id']))
    return True


def advance(con, archive, now):
    """Only the existing bounded supervisor worker calls this archive-only path."""
    result = {'processed': 0, 'excluded': 0, 'paid_ai_calls': 0, 'entry_authority': False}
    for active, limit in ((True, ACTIVE_PER_TICK), (False, AUDITS_PER_TICK)):
        clause = "status IN ('PENDING','OPEN')" if active else "status IN ('CLOSED','NO_FILL')"
        rows = _rows(con, 'SELECT * FROM agent_pair_origins WHERE ' + clause +
                     " AND exclusion_reason='' ORDER BY last_checked_at,observed_at,observation_id LIMIT ?", (limit,))
        for row in rows:
            try:
                result['processed'] += int(_advance_one(con, archive, row, now))
            except (ValueError, TypeError, KeyError, OverflowError) as exc:
                reason = str(exc)[:100] or 'pair_evidence_invalid'
                con.execute('UPDATE agent_pair_origins SET exclusion_reason=?,last_error=? WHERE observation_id=?',
                            (reason, reason, row['observation_id']))
                result['excluded'] += 1
            except (OSError, sqlite3.Error):
                con.execute("UPDATE agent_pair_origins SET last_error='archive_unavailable' WHERE observation_id=?", (row['observation_id'],))
            con.execute('UPDATE agent_pair_origins SET last_checked_at=? WHERE observation_id=?', (now, row['observation_id']))
    return result


def _metrics(values):
    equity = peak = drawdown = 0.
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return {'samples': len(values), 'net_r': round(sum(values), 6),
            'expectancy_r': round(statistics.mean(values), 6) if values else None,
            'max_drawdown_r': round(drawdown, 6)}


def report(con, cohort_id):
    """Read only; never initialize, train, fetch, backfill or advance results."""
    base = {'revision': REVISION, 'entry_authority': False, 'automatic_promotion': False,
            'profitability_verified': False, 'paid_ai_calls': 0, 'minimum_independent_pairs': MIN_PAIRS,
            'scope': 'same_origin_original_vs_observed_agent_choice',
            'is_causal_agent_effect': False, 'is_broker_profit': False,
            'unknown_review_is_abstention': False, 'historical_reviews_backfilled': False,
            'independence': 'full_original_hold_window_reserved_before_review_and_outcome',
            'cost_basis': 'declared_constant_round_trip_bps_not_broker_fills'}
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_pair_origins'").fetchone():
        return {**base, 'state': 'not_initialized', 'independent_origins': 0, 'paired_eligible_n': 0}
    total = con.execute('SELECT count(*) FROM agent_pair_origins WHERE cohort_id=?', (cohort_id,)).fetchone()[0]
    rows = _rows(con, '''SELECT * FROM agent_pair_origins WHERE cohort_id=?
       ORDER BY observed_at DESC,observation_id DESC LIMIT ?''', (cohort_id, REPORT_LIMIT))
    rows.reverse()
    covered = independent = pending = no_fill = overlap = 0
    def empty_values():
        return {'baseline': [], 'selected': [], 'baseline_double_cost': [], 'selected_double_cost': []}
    protocols = {}
    latest_protocol = None
    excluded = Counter()
    uncovered = Counter()
    for row in rows:
        if not row['independent']:
            overlap += 1
            continue
        independent += 1
        if not row['pair_digest']:
            uncovered[row['uncovered_reason']] += 1
            continue
        covered += 1
        try:
            _integrity(con, row)
            pair = json.loads(row['pair_json'])
            state = json.loads(row['state_json'])
            protocol_id = pair['comparison_protocol_id']
            latest_protocol = protocol_id
            bucket = protocols.setdefault(protocol_id, {'values': empty_values(), 'covered': 0,
                'decisions': Counter(), 'metadata': {k: pair[k] for k in
                    ('run_revision', 'agent_configuration_hash', 'agent_provider', 'agent_model')}})
            bucket['covered'] += 1
            bucket['decisions'][pair['decision']] += 1
            if row['exclusion_reason']:
                excluded[row['exclusion_reason']] += 1
                continue
            if row['status'] == 'NO_FILL':
                no_fill += 1
                continue
            if row['status'] != 'CLOSED':
                pending += 1
                continue
            nets, stressed = {}, {}
            for arm in ('baseline', 'selected'):
                if pair[arm] is None:
                    nets[arm] = stressed[arm] = 0.
                    continue
                assessment = qualify_closed_outcome({**pair[arm], **state[arm]})
                if not assessment['eligible'] or assessment['net_r'] is None:
                    raise ValueError(assessment['exclusion_reason'] or 'pair_result_unqualified')
                risk = abs(state[arm]['entry_fill'] - pair[arm]['stop'])
                cost = state[arm]['entry_fill'] * pair[arm]['round_trip_cost_bps'] / 10000 / risk
                nets[arm] = assessment['net_r']
                stressed[arm] = nets[arm] - cost
            for arm in ('baseline', 'selected'):
                bucket['values'][arm].append(nets[arm])
                bucket['values'][arm + '_double_cost'].append(stressed[arm])
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            excluded[str(exc)[:100]] += 1
    current = protocols.get(latest_protocol) or {'values': empty_values(), 'decisions': {}, 'metadata': {}}
    values = current['values']
    delta = [b - a for a, b in zip(values['baseline'], values['selected'])]
    stress_delta = [b - a for a, b in zip(values['baseline_double_cost'], values['selected_double_cost'])]
    return {**base, 'state': 'awaiting_new_prospective_reviews' if not covered else 'collecting' if len(delta) < MIN_PAIRS else 'sufficient_count_requires_independent_review',
            'total_registered_origins': total, 'included_latest_origins': len(rows), 'metric_window_truncated': total > len(rows),
            'independent_origins': independent, 'overlapping_origins_excluded': overlap,
            'covered_independent_origins': covered, 'review_coverage': covered / independent if independent else None,
            'paired_eligible_n': len(delta), 'sample_sufficient': len(delta) >= MIN_PAIRS,
            'pending_pairs': pending, 'no_fill_pairs': no_fill,
            'uncovered_reasons': dict(uncovered), 'excluded_reasons': dict(excluded), 'decisions': dict(current['decisions']),
            'review_coverage_scope': 'all_independent_technical_origins_in_numerical_context',
            'comparison_protocol_id': latest_protocol, 'agent_protocol': current['metadata'],
            'trade_metrics_scope': 'latest_observed_agent_configuration_protocol_only',
            'other_agent_protocols': [{'id': key, **bucket['metadata'], 'covered_independent_origins': bucket['covered'],
                                      'paired_eligible_n': len(bucket['values']['baseline'])}
                                     for key, bucket in list(protocols.items())[-4:] if key != latest_protocol],
            'arms': {key: _metrics(v) for key, v in values.items()},
            'paired_mean_delta_r': round(statistics.mean(delta), 6) if delta else None,
            'paired_sum_delta_r': round(sum(delta), 6),
            'paired_double_cost_mean_delta_r': round(statistics.mean(stress_delta), 6) if stress_delta else None,
            'statistical_superiority_established': False,
            'limitations': ['Same OHLC next-Open execution, SL-first ambiguity exclusion, fixed original hard horizon.',
                           'Explicit abstention is zero modeled exposure; missing/uncertain reviews are uncovered.',
                           'Both arms reuse observed opportunities; this is not randomized or measured broker execution.']}
