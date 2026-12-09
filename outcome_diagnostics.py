"""Observable frozen-plan outcome groups, never causal claims or entry authority.

Post-entry fill/target groups describe execution after the decision. They are
never training features. Unknown legacy timing, features and gate observations
remain unknown; a missing review is not a rejection or a failed prediction.
"""
from collections import Counter, defaultdict
import hashlib
import json
import math
import re
import sqlite3
import time

from performance import CLOSED, qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS
from trade_tracker import default_max_hold_bars, parse_utc_timestamp

REVISION = 'frozen_outcome_diagnostics_v50'
CONTEXT_KEYS = ('symbol', 'timeframe', 'provider', 'source_id', 'policy_id', 'model_version',
                'configuration_id', 'recipe_id', 'cost_bps', 'population')
DIMENSIONS = ('side', 'regime', 'entry_mode', 'stop_distance_atr', 'fill_delay',
              'fill_displacement_r', 'target_stage', 'cost_r','news_gate','cost_evidence',
              'trade_path','net_outcome')
LIFECYCLE_STATES = ('PENDING_ENTRY','OPEN','PARTIAL_OPEN','NO_FILL_INVALIDATED',
                    'NO_FILL_EXPIRED','QUALIFIED_CLOSED','EXCLUDED_CLOSED','UNKNOWN_OR_EXCLUDED')
MINIMUM_GROUP_SAMPLES = 30
MAXIMUM_ROWS = 5000


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError, OverflowError):
        return None


def _stamp(value):
    number = _number(value)
    if number is not None:
        return number if number > 0 else None
    stamp = parse_utc_timestamp(value)
    return float(stamp) if stamp > 0 else None


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _context(raw, candidate):
    source = raw.get('context') if isinstance(raw.get('context'), dict) else {}
    context = {
        'symbol': source.get('symbol') or candidate.get('source_symbol') or candidate.get('symbol'),
        'timeframe': str(source.get('timeframe') or candidate.get('timeframe') or ''),
        'provider': source.get('provider') or candidate.get('data_provider'),
        'source_id': source.get('source_id') or candidate.get('source_id'),
        'policy_id': source.get('policy_id') or candidate.get('policy_id'),
        'model_version': source.get('model_version') or candidate.get('model_version'),
        'configuration_id': source.get('configuration_id') or 'legacy_unknown',
        'recipe_id': source.get('recipe_id') or 'legacy_unknown',
        'population': source.get('population') or raw.get('signal_source') or candidate.get('signal_source') or raw.get('kind') or 'unknown',
    }
    if any(not isinstance(v, str) or not v.strip() or len(v) > 160 for v in context.values()):
        raise ValueError('context_incomplete')
    if context['timeframe'] not in TIMEFRAME_SECONDS:
        raise ValueError('timeframe_unavailable')
    if not re.fullmatch('[a-fA-F0-9]{64}', context['source_id']):
        raise ValueError('source_identity_unavailable')
    context.update(symbol=context['symbol'].upper(), provider=context['provider'].upper(),
                   source_id=context['source_id'].lower())
    context['cost_bps'] = _number(source.get('cost_bps', candidate.get('round_trip_cost_bps')))
    return context


def _metrics(values):
    values = list(values)
    positive = sum(max(0., value) for value in values)
    negative = sum(max(0., -value) for value in values)
    equity = peak = drawdown = 0.
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
    n = len(values)
    return {'samples': n, 'wins': sum(v > 1e-9 for v in values),
            'losses': sum(v < -1e-9 for v in values),
            'breakeven': sum(abs(v) <= 1e-9 for v in values),
            'net_r': round(sum(values), 8),
            'expectancy_r': round(sum(values)/n, 8) if n else None,
            'profit_factor': round(positive/negative, 8) if negative else None,
            'max_drawdown_r': round(drawdown, 8),
            'sample_sufficient': n >= MINIMUM_GROUP_SAMPLES,
            'minimum_samples': MINIMUM_GROUP_SAMPLES}


def _features(raw, decision):
    features = raw.get('features')
    if (raw.get('feature_timing_verified') is not True or not isinstance(features, dict)
            or (_stamp(raw.get('features_observed_at')) or decision) > decision):
        return {}
    return {key: value for key, raw_value in features.items()
            if (value := _number(raw_value)) is not None}


def _groups(candidate, tracking, features, decision, seconds, now):
    groups = {name: 'UNKNOWN' for name in DIMENSIONS}
    side = candidate.get('side')
    groups['side'] = side if side in {'LONG', 'SHORT'} else 'UNKNOWN'
    regime = candidate.get('regime')
    groups['regime'] = regime if regime in {'RANGE', 'TREND'} else 'UNKNOWN'
    mode = candidate.get('entry_mode')
    groups['entry_mode'] = mode if mode in {'EARLY', 'FULL', 'CONTINUATION', 'HYBRID_V4'} else 'UNKNOWN'
    news=candidate.get('news_state')
    groups['news_gate']=news.upper() if news in {'clear','risk','event_pause','unavailable'} else 'UNKNOWN'
    basis=candidate.get('execution_cost_basis')
    groups['cost_evidence']={'configured_fallback':'ASSUMED_FALLBACK','declared_execution_profile':'DECLARED',
        'measured_spread_plus_declared':'OBSERVED_SPREAD_AND_DECLARED'}.get(basis,'UNKNOWN')
    stop_atr = features.get('stop_atr')
    if stop_atr is not None and stop_atr > 0:
        groups['stop_distance_atr'] = 'UNDER_1_ATR' if stop_atr < 1 else '1_TO_2_ATR' if stop_atr <= 2 else 'OVER_2_ATR'
    fill_at = _stamp(tracking.get('entry_hit_at'))
    fill = _number(tracking.get('entry_fill'))
    entry, stop = _number(candidate.get('entry')), _number(candidate.get('stop'))
    if fill_at is not None and fill_at >= decision:
        delay = (fill_at-decision)/seconds
        groups['fill_delay'] = 'NEXT_OPEN' if delay < 1 else 'ONE_BAR_LATER' if delay < 2 else 'TWO_OR_MORE_BARS'
    if fill is not None and fill > 0 and entry and stop and entry != stop and side in {'LONG', 'SHORT'}:
        displacement = (1 if side == 'LONG' else -1)*(fill-entry)/abs(entry-stop)
        groups['fill_displacement_r'] = 'FAVORABLE_OR_EQUAL' if displacement <= 0 else 'ADVERSE_UNDER_025R' if displacement < .25 else 'ADVERSE_AT_LEAST_025R'
        costs = _number(candidate.get('round_trip_cost_bps'))
        if costs is not None and costs >= 0 and fill != stop:
            cost_r = fill*costs/10000/abs(fill-stop)
            groups['cost_r'] = 'AT_MOST_005R' if cost_r <= .05 else '005_TO_015R' if cost_r <= .15 else 'OVER_015R'
    stage = tracking.get('target_stage')
    if type(stage) is int and 0 <= stage <= 3:
        hits = [_stamp(tracking.get('tp'+str(index)+'_hit_at')) for index in range(1, stage+1)]
        upper = min(now, _stamp(tracking.get('closed_at')) or now)
        if stage == 0 and not any(tracking.get('tp'+str(index)+'_hit_at') for index in (1, 2, 3)):
            groups['target_stage'] = 'NO_TP_RECORDED'
        elif (stage > 0 and fill_at is not None and tracking.get('exact_source') in (True, 1)
              and all(stamp is not None and fill_at <= stamp <= upper for stamp in hits)
              and all(b >= a for a, b in zip(hits, hits[1:]))):
            groups['target_stage'] = 'TP'+str(stage)
    return groups


def _lifecycle(row, qualification, now):
    """One observed state per origin; no-fill and unknown are never losses.

    Terminal net eligibility remains owned by qualify_closed_outcome. These
    descriptive statuses cannot change an entry, label, training feature or
    the set of qualified net results in the existing report.
    """
    tracking, raw = row['tracking'], row['raw']
    state = tracking.get('tracking_status', tracking.get('status'))
    if qualification['closed']:
        return 'QUALIFIED_CLOSED' if row['net_r'] is not None else 'EXCLUDED_CLOSED'
    if (raw.get('plan_exclusion') or raw.get('tracking_exclusion')
            or tracking.get('exact_source') not in (True, 1)
            or tracking.get('tracking_protocol', raw.get('tracking_protocol')) != 'observed_closed_bars_v1'):
        return 'UNKNOWN_OR_EXCLUDED'
    fill_at, fill = _stamp(tracking.get('entry_hit_at')), _number(tracking.get('entry_fill'))
    if state in ('INVALIDATED','EXPIRED'):
        closed = _stamp(tracking.get('closed_at'))
        if fill_at is not None or (fill is not None and fill > 0) or closed is None or not row['decision'] <= closed <= now:
            return 'UNKNOWN_OR_EXCLUDED'
        return 'NO_FILL_INVALIDATED' if state == 'INVALIDATED' else 'NO_FILL_EXPIRED'
    if state == 'PENDING_ENTRY':
        return 'PENDING_ENTRY' if fill_at is None and (fill is None or fill == 0) else 'UNKNOWN_OR_EXCLUDED'
    if state in ('OPEN','PARTIAL'):
        if (fill_at is None or not row['decision'] <= fill_at <= now
                or qualification['assessments']['fill_geometry'] != 'valid'):
            return 'UNKNOWN_OR_EXCLUDED'
        return 'OPEN' if state == 'OPEN' else 'PARTIAL_OPEN'
    return 'UNKNOWN_OR_EXCLUDED'


def _trade_path(row, lifecycle):
    """Observed path only; a Stop is not proof of a wrong direction forecast."""
    if lifecycle != 'QUALIFIED_CLOSED':
        return lifecycle
    tracking = row['tracking']
    state = tracking.get('tracking_status', tracking.get('status'))
    stage = {'NO_TP_RECORDED':0,'TP1':1,'TP2':2,'TP3':3}.get(row['groups']['target_stage'])
    if stage is None:
        return 'CLOSED_PATH_UNKNOWN'
    if state == 'STOPPED' and stage < 3:
        return ('SL_BEFORE_TP','SL_AFTER_TP1','SL_AFTER_TP2')[stage]
    if state == 'TARGET_COMPLETE' and stage == 3:
        return 'TP3_COMPLETE'
    if state == 'TIME_EXIT' and stage < 3:
        return ('TIME_EXIT_NO_TP','TIME_EXIT_AFTER_TP1','TIME_EXIT_AFTER_TP2')[stage]
    return 'CLOSED_PATH_UNKNOWN'


def _net_outcome(row, qualification):
    value = row['net_r']
    if value is None:
        return 'UNAVAILABLE'
    gross = _number(row['tracking'].get('gross_r'))
    if (qualification.get('net_r_basis') == 'recorded_cost_bps' and gross is not None
            and gross > 1e-9 and value <= 1e-9):
        return 'COST_ERASED_GROSS_PROFIT'
    return 'NET_POSITIVE' if value > 1e-9 else 'NET_NEGATIVE' if value < -1e-9 else 'NET_BREAKEVEN'


def _calibration(rows):
    bins = [dict(lower=i/5, upper=(i+1)/5, samples=0, sum_probability=0., wins=0) for i in range(5)]
    reasons = Counter()
    brier = log_loss = 0.
    for row in rows:
        if not row['independent'] or row['net_r'] is None:
            continue
        raw = row['raw']
        prediction = raw.get('prediction') if isinstance(raw.get('prediction'), dict) else {}
        probability = _number(prediction.get('probability_profit'))
        predicted_at = _stamp(prediction.get('observed_at'))
        first_fill = _stamp(row['tracking'].get('entry_hit_at'))
        if prediction.get('target') != 'terminal_net_positive':
            reasons['profit_target_not_verified'] += 1
            continue
        if probability is None or not 0 <= probability <= 1:
            reasons['profit_probability_missing_or_invalid'] += 1
            continue
        if predicted_at is None or first_fill is None or predicted_at > first_fill or predicted_at > row['decision']:
            reasons['profit_probability_timing_unverified'] += 1
            continue
        observed = int(row['net_r'] > 1e-9)
        bucket = bins[min(4, int(probability*5))]
        bucket['samples'] += 1
        bucket['sum_probability'] += probability
        bucket['wins'] += observed
        brier += (probability-observed)**2
        clipped = min(1-1e-9, max(1e-9, probability))
        log_loss -= observed*math.log(clipped)+(1-observed)*math.log(1-clipped)
    count = sum(row['samples'] for row in bins)
    for row in bins:
        n = row['samples']
        row['mean_probability'] = row.pop('sum_probability')/n if n else None
        row['observed_profit_rate'] = row['wins']/n if n else None
    return {'target': 'terminal_net_positive', 'samples': count,
            'available': bool(count), 'brier': brier/count if count else None,
            'log_loss': log_loss/count if count else None, 'bins': bins,
            'exclusions': dict(reasons), 'minimum_samples': 100,
            'sample_sufficient': count >= 100,
            'raw_direction_or_llm_confidence_used': False,
            'entry_authority': False}


def _example(row):
    """Public measured facts only; never expose arbitrary ledger/provider text."""
    identity = row['id'] if re.fullmatch('[a-f0-9]{64}', row['id']) else hashlib.sha256(row['id'].encode()).hexdigest()
    return {'observation_id': identity, 'decision_at': row['decision'],
            'closed_at': _stamp(row['tracking'].get('closed_at')), 'net_r': row['net_r'],
            'plan': {key: row['candidate'].get(key) for key in
                     ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')},
            'decision_conditions': {key: row['groups'][key] for key in
                                   ('side', 'regime', 'entry_mode', 'stop_distance_atr', 'news_gate', 'cost_evidence')},
            'observed_trade_path': row['groups']['trade_path'],
            'observed_net_outcome': row['groups']['net_outcome']}


def report(rows, *, maximum_rows=MAXIMUM_ROWS, now=None, example_limit=0):
    """Report exact-context observational groups from frozen rows, without writes.

    Input may be flat signals/tracking rows or normalized dictionaries with
    context/candidate/tracking. Feature timing and accepted/rejected decisions
    require explicit server receipts. A context lacking original source identity
    is counted as unavailable, never merged into a guessed source cohort.
    """
    if not isinstance(rows, (list, tuple)) or len(rows) > 100000:
        raise ValueError('invalid_or_oversized_diagnostic_rows')
    if type(maximum_rows) is not int or not 1 <= maximum_rows <= MAXIMUM_ROWS:
        raise ValueError('invalid_diagnostic_row_limit')
    if type(example_limit) is not int or not 0 <= example_limit <= 6:
        raise ValueError('invalid_diagnostic_example_limit')
    now = time.time() if now is None else _number(now)
    if now is None or now <= 0:
        raise ValueError('invalid_diagnostic_clock')
    invalid = Counter()
    normalized = []
    for raw in rows:
        try:
            if not isinstance(raw, dict):
                raise ValueError('invalid_row')
            candidate = raw.get('candidate') if isinstance(raw.get('candidate'), dict) else raw
            tracking = raw.get('tracking') if isinstance(raw.get('tracking'), dict) else raw
            context = _context(raw, candidate)
            decision = _stamp(candidate.get('signal_time', raw.get('decision_time')))
            identifier = raw.get('id', candidate.get('id'))
            if decision is None or not isinstance(identifier, (str, int)) or isinstance(identifier, bool):
                raise ValueError('decision_or_identity_unavailable')
            seconds = TIMEFRAME_SECONDS[context['timeframe']]
            observed = _stamp(raw.get('observed_at')) or decision
            if observed > now or decision > now+seconds or (decision > now and tracking.get('status', tracking.get('tracking_status')) in CLOSED):
                raise ValueError('decision_or_identity_unavailable')
            hold = _number(candidate.get('max_hold_bars'))
            if hold is None or not 1 <= hold <= 1200 or int(hold) != hold:
                hold = default_max_hold_bars(context['timeframe'], TIMEFRAME_SECONDS)
            normalized.append(dict(raw=raw, candidate=candidate, tracking=tracking, context=context,
                                   decision=decision, id=str(identifier), seconds=seconds,
                                   occupied_until=decision+(int(hold)+3)*seconds))
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            invalid[str(error)[:80]] += 1
    normalized.sort(key=lambda row: (row['decision'], row['id']))
    omitted = max(0, len(normalized)-maximum_rows)
    normalized = normalized[-maximum_rows:]
    cohorts = defaultdict(list)
    for row in normalized:
        cohorts[_json(row['context'])].append(row)
    output = []
    for context_key, cohort in sorted(cohorts.items()):
        context = json.loads(context_key)
        counts = Counter()
        lifecycle_counts = Counter({key:0 for key in LIFECYCLE_STATES})
        independent_lifecycle_counts = Counter({key:0 for key in LIFECYCLE_STATES})
        exclusions = Counter()
        seen, busy = set(), 0.
        identity_facts = defaultdict(set)
        for item in cohort:
            candidate, tracking = item['candidate'], item['tracking']
            identity_facts[item['id']].add(_json({
                'plan': {k: candidate.get(k) for k in ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3', 'signal_time', 'round_trip_cost_bps')},
                'tracking': {k: tracking.get(k) for k in ('status', 'tracking_status', 'entry_fill', 'entry_hit_at', 'gross_r', 'closed_at', 'exact_source')},
            }))
        retained = []
        for row in cohort:
            identity = row['id']
            if identity in seen:
                counts['duplicate_rows_ignored'] += 1
                continue
            seen.add(identity)
            counts['unique_observations'] += 1
            row['independent'] = row['decision'] >= busy
            if row['independent']:
                busy = row['occupied_until']
                counts['independent_origins'] += 1
            candidate, tracking, raw = row['candidate'], row['tracking'], row['raw']
            merged = {**candidate, **tracking}
            merged['exact_source'] = tracking.get('exact_source') in (True, 1)
            merged['tracking_protocol'] = tracking.get('tracking_protocol', raw.get('tracking_protocol'))
            qualification = qualify_closed_outcome(merged)
            closed_at = _stamp(tracking.get('closed_at'))
            fill_at = _stamp(tracking.get('entry_hit_at'))
            if qualification['closed'] and (closed_at is None or fill_at is None
                    or fill_at < row['decision'] or closed_at < fill_at or closed_at+row['seconds'] > now):
                qualification = {**qualification, 'eligible': False, 'net_r': None,
                                 'exclusion_reason': 'closing_time_unverified'}
            if raw.get('plan_exclusion') or raw.get('tracking_exclusion') or len(identity_facts[identity]) != 1:
                qualification = {**qualification, 'eligible': False, 'net_r': None,
                    'exclusion_reason': 'conflicting_observation_identity' if len(identity_facts[identity]) != 1 else 'frozen_plan_or_tracking_excluded'}
            declared_cost = _number(candidate.get('round_trip_cost_bps'))
            if row['context']['cost_bps'] is not None and declared_cost is not None and not math.isclose(row['context']['cost_bps'], declared_cost, rel_tol=0, abs_tol=1e-10):
                qualification = {**qualification, 'eligible': False, 'net_r': None,
                                 'exclusion_reason': 'cost_context_mismatch'}
            row['net_r'] = qualification['net_r'] if qualification['eligible'] else None
            row['groups'] = _groups(candidate, tracking, _features(raw, row['decision']), row['decision'], row['seconds'], now)
            lifecycle = _lifecycle(row,qualification,now)
            lifecycle_counts[lifecycle] += 1
            if row['independent']:
                independent_lifecycle_counts[lifecycle] += 1
            row['groups']['trade_path'] = _trade_path(row,lifecycle)
            row['groups']['net_outcome'] = _net_outcome(row,qualification)
            if qualification['closed']:
                counts['closed'] += 1
                if row['net_r'] is not None:
                    counts['qualified_closed_all'] += 1
                    counts['qualified_closed_independent'] += int(row['independent'])
                else:
                    counts['excluded_closed'] += 1
                    exclusions[qualification['exclusion_reason'] or 'net_r_unavailable'] += 1
            else:
                counts['open_or_without_terminal_result'] += 1
            # Acceptance belongs to a receipt at the original decision, never a
            # later AI review or the fact that a displayed plan later profited.
            acceptance_at = _stamp(raw.get('acceptance_observed_at'))
            if acceptance_at is None and raw.get('ledger_integrity_verified') is True and raw.get('timing_verified') is True:
                acceptance_at = _stamp(raw.get('observed_at'))
            row['accepted'] = raw.get('accepted') if type(raw.get('accepted')) is bool and acceptance_at is not None and acceptance_at <= row['decision'] else None
            retained.append(row)
        independent = [row for row in retained if row['independent'] and row['net_r'] is not None]
        groups = {}
        for dimension in DIMENSIONS:
            by_group = defaultdict(list)
            observed = Counter()
            for row in retained:
                key = row['groups'][dimension]
                observed[key] += 1
                if row['independent'] and row['net_r'] is not None:
                    by_group[key].append(row['net_r'])
            groups[dimension] = {key: {'observations': count, 'metrics': _metrics(by_group[key])}
                                 for key, count in sorted(observed.items())}
        acceptance = {}
        for label, value in (('accepted', True), ('rejected', False), ('unknown', None)):
            chosen = [row for row in independent if row['accepted'] is value]
            acceptance[label] = _metrics(row['net_r'] for row in chosen)
        public_examples = {}
        if example_limit:
            losses = [item for item in independent if item['net_r'] < -1e-9][-example_limit:]
            positives = [item for item in independent if item['net_r'] > 1e-9]
            patterns = []
            for loss in reversed(losses):
                failure = _example(loss)
                matches = [item for item in positives
                           if _example(item)['decision_conditions'] == failure['decision_conditions']]
                patterns.append({'observed_loss': failure,
                    'matched_successes': [_example(item) for item in matches[-2:]],
                    'matching_success_count': len(matches), 'matching_rule': 'same_recorded_decision_conditions',
                    'causal_explanation_verified': False})
            public_examples = {'loss_examples_with_counterexamples': patterns,
                'recent_success_examples': [_example(item) for item in positives[-min(3, example_limit):]]}
        output.append({'context': context, 'cohort_id': hashlib.sha256(context_key.encode()).hexdigest(),
                       'first_observed_at':min(item['decision'] for item in retained),
                       'last_observed_at':max(item['decision'] for item in retained),
                       'counts': dict(counts), 'lifecycle_counts':dict(lifecycle_counts),
                       'independent_lifecycle_counts':dict(independent_lifecycle_counts),
                       'exclusions': dict(exclusions),
                       'independent_metrics': _metrics(row['net_r'] for row in independent),
                       'groups': groups, 'acceptance_groups': acceptance,
                       'rejected_profitable_observations': acceptance['rejected']['wins'],
                       'profit_calibration': _calibration(retained), **public_examples})
    return {'revision': REVISION, 'available': bool(output), 'cohorts': output,
            'input_rows': len(rows), 'processed_rows': len(normalized), 'omitted_older_rows': omitted,
            'invalid_row_reasons': dict(invalid), 'entry_authority': False,
            'live_promotion': False, 'paid_ai_calls': 0,
            'independence': 'first_origin_per_declared_max_hold_plus_expiry_before_outcome_selection',
            'interpretation': 'observational_associations_not_causes_or_recoverable_account_profit',
            'post_entry_dimensions': ['fill_delay', 'fill_displacement_r', 'target_stage', 'cost_r','trade_path','net_outcome'],
            'limitations': ['Open and excluded observations reserve occupancy but are not failed predictions.',
                           'Unknown source/timing/decision-time features remain unknown.',
                           'Target hits are milestones of the same trade, not separate winning trades.',
                           'Trade-path and net-outcome groups are observed after entry, never training features or causal error diagnoses.',
                           'Group differences do not prove that changing a gate would recover missed profit.']}


def load_rows(db_factory, symbol, timeframe, *, provider=None, source_id=None, limit=MAXIMUM_ROWS):
    """Read only whitelisted frozen observer facts, checking original hashes.

    This adapter reads no user table, account configuration, private AI payload,
    or arbitrary analysis JSON. It performs no fitting and no database writes.
    Exact scopes remain separate in report(); the caller can narrow one source.
    """
    if type(limit) is not int or not 1 <= limit <= MAXIMUM_ROWS:
        raise ValueError('invalid_diagnostic_row_limit')
    with db_factory() as con:
        tables = {row[0] for row in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'performance_supervisor_observations', 'performance_supervisor_cohorts', 'performance_supervisor_tracking'} <= tables:
            return []
        cursor = con.execute('''SELECT o.id,o.observed_at,o.admitted,o.reason,o.snapshot_json,o.snapshot_digest,
            o.plan_json,o.plan_digest,o.plan_exclusion,c.context_json,t.state_json,t.exclusion_reason
            FROM performance_supervisor_observations o
            JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id
            LEFT JOIN performance_supervisor_tracking t ON t.observation_id=o.id
            WHERE c.symbol=? AND c.timeframe=? ORDER BY o.observed_at DESC,o.id DESC LIMIT ?''',
            (str(symbol).upper(), str(timeframe), limit))
        names = [column[0] for column in cursor.description]
        source_rows = [dict(zip(names, row)) for row in cursor.fetchall()]
        receipts = {}
        if 'outcome_diagnostic_receipts' in tables:
            for receipt in con.execute('''SELECT r.observation_id,r.receipt_json,r.receipt_digest
                FROM outcome_diagnostic_receipts r
                JOIN performance_supervisor_observations o ON o.id=r.observation_id
                JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id
                WHERE c.symbol=? AND c.timeframe=? ORDER BY o.observed_at DESC,o.id DESC LIMIT ?''',
                (str(symbol).upper(), str(timeframe), limit)):
                try:
                    value = json.loads(receipt[1])
                    if hashlib.sha256(_json(value).encode()).hexdigest() == receipt[2]:
                        receipts[receipt[0]] = value
                except (ValueError, TypeError):
                    continue
    output = []
    for row in source_rows:
        try:
            context = json.loads(row['context_json'])
            if source_id is not None and context.get('source_id') != source_id:
                continue
            if provider is not None and str(context.get('provider')).upper() != str(provider).upper():
                continue
            snapshot = json.loads(row['snapshot_json'])
            plan = json.loads(row['plan_json'])
            tracking = json.loads(row['state_json'] or '{}')
            digest = lambda value: hashlib.sha256(_json(value).encode()).hexdigest()
            verified = bool(digest(snapshot) == row['snapshot_digest'] and digest(plan) == row['plan_digest']
                and snapshot.get('exact') is True and not row['plan_exclusion'] and not row['exclusion_reason']
                and plan.get('entry_policy') == 'first_bar_open_strictly_after_observation')
            # The original ledger's observed next-open protocol is checked above;
            # no equivalent label is assigned to unverified legacy signal rows.
            tracking = {key: tracking.get(key) for key in ('status', 'entry_fill', 'entry_hit_at', 'closed_at',
                'gross_r', 'exact_source', 'ambiguous', 'target_stage', 'tp1_hit_at', 'tp2_hit_at', 'tp3_hit_at')}
            tracking['tracking_protocol'] = 'observed_closed_bars_v1' if verified else None
            public_plan = {key: plan.get(key) for key in ('symbol', 'timeframe', 'side', 'entry', 'stop',
                'tp1', 'tp2', 'tp3', 'signal_time', 'max_hold_bars', 'round_trip_cost_bps')}
            public_context = {key: context.get(key) for key in CONTEXT_KEYS if key != 'population'}
            receipt = receipts.get(row['id']) or {}
            receipt_bound = bool(verified and receipt.get('plan_digest') == row['plan_digest']
                and receipt.get('snapshot_digest') == row['snapshot_digest']
                and receipt.get('observed_at') == row['observed_at'])
            if receipt_bound:
                public_plan.update({k: receipt.get(k) for k in ('regime', 'entry_mode','news_state','news_allow_entry','execution_cost_basis','execution_profile_digest')})
            output.append({'id': row['id'], 'kind': 'frozen_observation', 'observed_at': row['observed_at'],
                'context': public_context, 'candidate': public_plan, 'tracking': tracking,
                'accepted': bool(row['admitted']) if verified else None, 'acceptance_observed_at': row['observed_at'] if verified else None,
                'features': receipt.get('features', {}) if receipt_bound else {},
                'feature_timing_verified': receipt_bound, 'features_observed_at': row['observed_at'] if receipt_bound else None,
                'prediction': receipt.get('prediction', {}) if receipt_bound else {},
                'plan_exclusion': row['plan_exclusion'], 'tracking_exclusion': row['exclusion_reason'],
                'timing_verified': verified, 'ledger_integrity_verified': verified})
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
    return output


def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS outcome_diagnostic_receipts(
        observation_id TEXT PRIMARY KEY, observed_at REAL NOT NULL,
        receipt_json TEXT NOT NULL, receipt_digest TEXT NOT NULL)''')


def capture(con, observation_id, status, candles, observed_at):
    """Append a first-observation feature receipt; never backfill a past row.

    Parent calls this immediately after a newly recorded PerformanceSupervisor
    observation. Later polls, altered geometry and candle inputs cannot replace
    the original receipt or supply outcome-dependent explanatory features.
    """
    try:
        init_tables(con)
        row = con.execute('''SELECT o.observed_at,o.closed_bar,o.snapshot_json,o.snapshot_digest,
            o.plan_json,o.plan_digest,o.plan_exclusion,c.context_json
            FROM performance_supervisor_observations o
            JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id WHERE o.id=?''', (observation_id,)).fetchone()
        if not row or con.execute('SELECT 1 FROM outcome_diagnostic_receipts WHERE observation_id=?', (observation_id,)).fetchone():
            return False
        stamp, closed, snapshot_json, snapshot_digest, plan_json, plan_digest, exclusion, context_json = row
        now = _number(observed_at)
        if now is None or now != stamp or exclusion or status.get('exact') is not True:
            return False
        snapshot, plan, context = json.loads(snapshot_json), json.loads(plan_json), json.loads(context_json)
        if (hashlib.sha256(_json(snapshot).encode()).hexdigest() != snapshot_digest
                or hashlib.sha256(_json(plan).encode()).hexdigest() != plan_digest
                or hashlib.sha256(str(status.get('input_digest') or '').encode()).hexdigest() != snapshot.get('input_digest')):
            return False
        candidate = dict(status.get('candidate') or {})
        if 'agent_original_plan' in status:
            candidate.update(status.get('agent_original_plan') or {})
        if (candidate.get('side') != plan.get('side') or any(_number(candidate.get(k)) != _number(plan.get(k)) for k in ('entry', 'stop', 'tp1', 'tp2', 'tp3'))
                or status.get('source_id') != context.get('source_id') or plan.get('entry_policy') != 'first_bar_open_strictly_after_observation'):
            return False
        seconds = TIMEFRAME_SECONDS[context['timeframe']]
        if not (closed+seconds <= now < plan['signal_time']) or not candles or int(candles[-1]['time']) != closed:
            return False
        from trade_outcome_model import candidate_features
        bound = {**candidate, **{k: plan[k] for k in ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3', 'max_hold_bars', 'round_trip_cost_bps')},
                 'timeframe': context['timeframe'], 'signal_time': closed+seconds}
        features = candidate_features(bound, candles, context['timeframe'])
        receipt = {'revision': REVISION, 'plan_digest': plan_digest, 'snapshot_digest': snapshot_digest,
            'observed_at': now, 'features': features,
            'feature_cutoff_time': closed+seconds, 'observer_entry_time': plan['signal_time'],
            'observer_entry_policy': plan['entry_policy'],
            'feature_timing_definition': 'closed_analysis_prefix_with_frozen_observer_plan_geometry',
            'regime': candidate.get('regime') if candidate.get('regime') in {'RANGE', 'TREND'} else None,
            'entry_mode': candidate.get('entry_mode') if candidate.get('entry_mode') in {'EARLY', 'FULL', 'CONTINUATION', 'HYBRID_V4'} else None,
            'news_state':(status.get('news') or {}).get('state') if (status.get('news') or {}).get('state') in {'clear','risk','event_pause','unavailable'} else None,
            'news_allow_entry':(status.get('news') or {}).get('allow_entry') if type((status.get('news') or {}).get('allow_entry')) is bool else None,
            'execution_cost_basis':(status.get('execution_costs') or {}).get('cost_basis') if (status.get('execution_costs') or {}).get('cost_basis') in {'configured_fallback','declared_execution_profile','measured_spread_plus_declared'} else None,
            'execution_profile_digest':(status.get('execution_costs') or {}).get('profile_digest'),
            'prediction': {}}
        # No legacy model probability is assigned to a different observer fill
        # protocol. Only a separately bound future profit receipt may add one.
        return bool(con.execute('INSERT OR IGNORE INTO outcome_diagnostic_receipts VALUES(?,?,?,?)',
            (observation_id, now, _json(receipt), hashlib.sha256(_json(receipt).encode()).hexdigest())).rowcount)
    except (ValueError, TypeError, KeyError, OverflowError, sqlite3.Error):
        return False
