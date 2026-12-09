"""Explicit local trade-outcome research, never an inline request or order path.

Technical decisions use closed prefixes; labels use the production tracker.
Benchmarks replay one frozen candidate pool with one active plan per variant.
Historical news and external AI review are outside this price-only experiment.
"""
from bisect import bisect_right
from collections import Counter
import copy
from datetime import datetime, timezone
import hashlib
import math
import re
import time

from signal_engine import PIVOT_BREAK_IDENTITY, analyze, confirmation_history_requirement
from signal_policy import apply_ml_policy
from timeframes import TIMEFRAME_SECONDS, confirmation_frames, normalize_timeframe
from trade_archive import canonical_json, coverage, data_fingerprint, source_context, validate_closed_bars
from trade_tracker import evaluate_tracking, parse_utc_timestamp, TARGET_WEIGHTS, TERMINAL_STATES
from stop_policy import STOP_POLICY_VERSION
from decision_policy import technical_window_bars

RESEARCH_VERSION = 'trade_research_v1'
# Preferred archives contain the exact target frame. Fallbacks consist only
# of equal-venue, whole finer candles and can never split a larger OHLC bar.
RESEARCH_CONFIRMATION_SOURCES = {
    '45': {'240': ('240', '60', '15'), '960': ('960', '480', '60', '15')},
    '960': {'3D': ('3D', 'D', '480'), '12D': ('12D', 'D', '480')},
}
CLOSED_TRADES = {'TARGET_COMPLETE', 'STOPPED', 'TIME_EXIT'}
DISCLAIMER = ('Historical OHLC simulation with declared constant costs; not realized account profit. '
              'External AI, historical news, funding and venue-specific execution are not replayed. '
              'Audit inference is research evidence and does not authorize retrospective entries.')


def research_context(context):
    result = source_context(context)
    policy = str(context.get('policy_id', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', policy):
        raise ValueError('missing_research_policy')
    result['policy_id'] = policy
    return result


def research_policy_id(timeframe, round_trip_cost_bps):
    frame = normalize_timeframe(timeframe)
    policy = {'version': RESEARCH_VERSION, 'timeframe': timeframe,
        'round_trip_cost_bps': round_trip_cost_bps, 'entry': 'next_bar_open',
        'partial_weights': list(TARGET_WEIGHTS), 'same_bar': 'stop_first',
        'technical_window': technical_window_bars(timeframe), 'stop_policy': STOP_POLICY_VERSION,
        'technical_window_revision': 'complete_slow_ema_window_v42',
        'stop_reference_window': 'current_pivot_right_plus_two_v1',
        'pivot_break_identity': PIVOT_BREAK_IDENTITY,
        'target_path_revision': 'target_path_v41', 'economic_evaluation_revision': 'economic_shadow_v41',
        'external_ai': False, 'news': False}
    if frame in RESEARCH_CONFIRMATION_SOURCES:
        policy['confirmation_history_revision'] = 'bound_same_feed_archive_v1'
    return hashlib.sha256(canonical_json(policy).encode()).hexdigest()


def research_confirmation_frames(timeframe):
    """Return the same canonical confirmation pair used in live analysis."""
    return confirmation_frames(timeframe)


def confirmation_input_rows(base_context, target, source, candles, *, as_of):
    """Validate an archive's identity and never approximate a confirmation bar."""
    source = source_context(source)
    choices = RESEARCH_CONFIRMATION_SOURCES[base_context['timeframe']][target]
    if (source['timeframe'] not in choices or source['provider'] != base_context['provider']
            or source['symbol'] != base_context['symbol'] or source['source_id'] == base_context['source_id']):
        raise ValueError('research_confirmation_source_mismatch')
    rows = sorted(validate_closed_bars(candles, source, now=as_of), key=lambda row: row['time'])
    if len({row['time'] for row in rows}) != len(rows):
        raise ValueError('duplicate_research_confirmation_bars')
    if source['timeframe'] == target:
        return rows
    return aggregate_closed(rows, source['timeframe'], target, as_of=as_of)


def _confirmation_series(rows, context, frames, inputs, as_of):
    if context['timeframe'] not in RESEARCH_CONFIRMATION_SOURCES:
        return (tuple(aggregate_closed(rows, context['timeframe'], frame, as_of=as_of) for frame in frames),
                {'mid': frames[0], 'high': frames[1], 'derivation': 'complete_utc_aligned_groups_only'})
    if not isinstance(inputs, dict) or set(inputs) != set(frames):
        raise ValueError('research_native_confirmation_history_required')
    series, evidence = [], []
    for frame in frames:
        source, candles = inputs[frame]
        confirmed = confirmation_input_rows(context, frame, source, candles, as_of=as_of)
        if len(confirmed) < confirmation_history_requirement(context['timeframe']):
            raise ValueError('research_native_confirmation_history_required')
        series.append(confirmed)
        evidence.append({'frame': frame, 'context': source_context(source),
                         'coverage': coverage(candles, source['timeframe']),
                         'confirmed_bars': len(confirmed)})
    return series, {'mid': frames[0], 'high': frames[1],
                    'derivation': 'bound_same_feed_archive_v1', 'sources': evidence}


def aggregate_closed(candles, source_frame, target_frame, *, as_of):
    source_seconds, target_seconds = TIMEFRAME_SECONDS[source_frame], TIMEFRAME_SECONDS[target_frame]
    if target_seconds < source_seconds or target_seconds % source_seconds:
        raise ValueError('incompatible_aggregation')
    groups = {}
    for row in candles:
        if row['time']+source_seconds <= as_of:
            groups.setdefault(row['time']//target_seconds*target_seconds, []).append(row)
    output = []
    for start, rows in sorted(groups.items()):
        ordered = sorted(rows, key=lambda row: row['time'])
        if (start+target_seconds > as_of or len(ordered) != target_seconds//source_seconds
                or any(row['time'] != start+i*source_seconds for i, row in enumerate(ordered))):
            continue
        output.append({'time': start, 'open': ordered[0]['open'], 'close': ordered[-1]['close'],
                       'high': max(row['high'] for row in ordered),
                       'low': min(row['low'] for row in ordered),
                       'volume': sum(row['volume'] for row in ordered)})
    return output


def _contiguous(candles, seconds, *, expected_start=None):
    return (bool(candles) and (expected_start is None or candles[0]['time'] == expected_start)
            and all(right['time']-left['time'] == seconds for left, right in zip(candles, candles[1:])))


def label_candidate(candidate, future_candles, *, context, round_trip_cost_bps,
                    as_of, features=None, history_gap=False):
    """Freeze an entry plan and derive its terminal label using exact tracker rules."""
    context = research_context(context)
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    candidate = copy.deepcopy(candidate)
    candidate['symbol'], candidate['timeframe'] = context['symbol'], context['timeframe']
    decision_time = int(candidate.get('signal_time') or 0)
    if decision_time <= 0:
        raise ValueError('missing_candidate_decision_time')
    candidate['expires_at'] = datetime.fromtimestamp(decision_time+3*seconds, timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    identity = hashlib.sha256(canonical_json({'context': context, 'time': decision_time,
        'geometry': {key: candidate.get(key) for key in ('side', 'entry', 'stop', 'tp1', 'tp2', 'tp3')}}).encode()).hexdigest()
    record = {'id': identity, 'decision_time': decision_time, 'label_end_time': None,
              'features': dict(features or {}), 'net_r': None, 'eligible': False,
              'exclusion_reason': '', 'context': context, 'candidate': candidate,
              'tracking': {}, 'cost_r': None}
    try:
        future = validate_closed_bars(future_candles, context, now=as_of)
        future = sorted((row for row in future if row['time'] >= decision_time), key=lambda row: row['time'])
        if len({row['time'] for row in future}) != len(future):
            raise ValueError('duplicate_research_bars')
        state, _ = evaluate_tracking(candidate, None, future, int(as_of), TIMEFRAME_SECONDS)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        record['exclusion_reason'] = 'invalid_geometry' if str(exc) in {'invalid_geometry', 'invalid_price', 'invalid_side'} else 'invalid_future_data'
        from target_path_model import label_path
        record['target_path'] = label_path(record)
        return record
    record['tracking'] = state
    closed_at = parse_utc_timestamp(state.get('closed_at'))
    if closed_at:
        record['label_end_time'] = closed_at+seconds
    consumed = [row for row in future if row['time'] <= int(state.get('last_candle_time') or 0)]
    if history_gap:
        reason = 'decision_history_gap'
    elif consumed and not _contiguous(consumed, seconds, expected_start=decision_time):
        reason = 'outcome_history_gap'
    elif not future:
        reason = 'unmatured_outcome'
    elif state.get('status') == 'INVALIDATED':
        reason = 'invalid_next_bar_entry'
    elif state.get('status') == 'EXPIRED':
        reason = 'entry_expired'
    elif state.get('status') not in CLOSED_TRADES or not record['label_end_time'] or record['label_end_time'] > as_of:
        reason = 'unmatured_outcome'
    elif state.get('ambiguous'):
        reason = 'ambiguous_outcome'
    else:
        try:
            costs = float(round_trip_cost_bps)
            entry_fill = float(state.get('entry_fill') or 0)
            risk = abs(entry_fill-float(candidate['stop']))
            if not math.isfinite(costs) or costs < 0 or entry_fill <= 0 or risk <= 0:
                raise ValueError('invalid_cost_or_risk')
            cost_r = entry_fill*costs/10000/risk
            record.update(net_r=float(state['gross_r'])-cost_r, cost_r=cost_r, eligible=True)
            reason = ''
        except (TypeError, ValueError, KeyError):
            reason = 'missing_or_invalid_cost'
    record['exclusion_reason'] = reason
    from target_path_model import label_path
    record['target_path'] = label_path(record)
    return record


def build_trade_records(candles, *, context, round_trip_cost_bps, as_of=None,
                        technical_analyzer=analyze, feature_builder=None,
                        window_bars=None, progress=None, cancelled=None,
                        confirmation_inputs=None):
    context = research_context(context)
    frame = context['timeframe']; seconds = TIMEFRAME_SECONDS[frame]
    mid_frame, high_frame = research_confirmation_frames(frame)
    window_bars = technical_window_bars(frame) if window_bars is None else int(window_bars)
    as_of = int(time.time() if as_of is None else float(as_of))
    rows = validate_closed_bars(candles, context, now=as_of)
    rows = sorted(rows, key=lambda row: row['time'])
    if len({row['time'] for row in rows}) != len(rows):
        raise ValueError('duplicate_research_bars')
    try:
        costs = float(round_trip_cost_bps)
        if not math.isfinite(costs) or costs < 0:
            raise ValueError('invalid_cost')
    except (ValueError, TypeError) as exc:
        raise ValueError('missing_or_invalid_cost') from exc
    if feature_builder is None:
        from trade_outcome_model import candidate_features
        feature_builder = candidate_features
    (mid, high), confirmation_proof = _confirmation_series(
        rows, context, (mid_frame, high_frame), confirmation_inputs, as_of)
    mid_close = [row['time']+TIMEFRAME_SECONDS[mid_frame] for row in mid]
    high_close = [row['time']+TIMEFRAME_SECONDS[high_frame] for row in high]
    requirement = confirmation_history_requirement(frame)
    diagnostics = Counter(); records = []
    for index in range(59, len(rows)):
        if cancelled and cancelled():
            raise ValueError('research_cancelled')
        if progress and index % 100 == 0:
            progress(round(100*index/max(len(rows), 1)))
        decision_time = rows[index]['time']+seconds
        mid_count = bisect_right(mid_close, decision_time)
        high_count = bisect_right(high_close, decision_time)
        if mid_count < requirement or high_count < requirement:
            diagnostics['higher_timeframe_warmup'] += 1
            continue
        if frame in RESEARCH_CONFIRMATION_SOURCES and any(
                decision_time - timestamps[count-1] >= TIMEFRAME_SECONDS[confirmation_frame]
                for timestamps, count, confirmation_frame in ((mid_close, mid_count, mid_frame),
                                                                (high_close, high_count, high_frame))):
            diagnostics['higher_timeframe_stale'] += 1
            continue
        closed_window = rows[max(0, index+1-int(window_bars)):index+1]
        technical = technical_analyzer(closed_window, mid[max(0, mid_count-1000):mid_count],
            high[max(0, high_count-1000):high_count], frame, context['symbol'], data_exact=True,
            providers=(context['provider'],)*3, mid_frame=mid_frame, high_frame=high_frame,
            model_version=RESEARCH_VERSION, round_trip_cost_bps=costs)
        if not technical.get('ready') or not technical.get('candidate'):
            diagnostics['technical:'+str(technical.get('reason') or 'no_candidate')] += 1
            continue
        candidate = copy.deepcopy(technical['candidate'])
        candidate.update(signal_time=decision_time, policy_id=context['policy_id'], round_trip_cost_bps=costs)
        try:
            features = feature_builder(candidate, closed_window, frame)
        except (ValueError, TypeError, KeyError, OverflowError):
            diagnostics['invalid_candidate_features'] += 1
            continue
        # Preserve tracker occupancy even if the resulting label is excluded.
        max_hold = max(1, int(candidate.get('max_hold_bars') or 1200))
        label_as_of = min(as_of, rows[-1]['time']+seconds)
        history_gap = (not _contiguous(closed_window, seconds)
                       or not _contiguous(mid[max(0, mid_count-requirement):mid_count], TIMEFRAME_SECONDS[mid_frame])
                       or not _contiguous(high[max(0, high_count-requirement):high_count], TIMEFRAME_SECONDS[high_frame]))
        record = label_candidate(candidate, rows[index+1:index+max_hold+5], context=context,
            round_trip_cost_bps=costs, as_of=label_as_of, features=features,
            history_gap=history_gap)
        records.append(record)
        diagnostics['eligible' if record['eligible'] else record['exclusion_reason']] += 1
    return {'records': records, 'diagnostics': dict(diagnostics), 'context': context,
            'coverage': coverage(rows, frame), 'as_of': as_of,
            'costs': {'round_trip_cost_bps': costs, 'model': 'declared_constant_bps',
                      'historical_cost_observations': False},
            'higher_timeframes': confirmation_proof}


def _summary(selected, counters):
    outcomes = [row for row in selected if row.get('eligible') and row.get('net_r') is not None]
    wins = sum(row['net_r'] > 1e-9 for row in outcomes)
    losses = sum(row['net_r'] < -1e-9 for row in outcomes)
    equity = peak = drawdown = 0.0
    for row in outcomes:
        equity += row['net_r']; peak = max(peak, equity); drawdown = max(drawdown, peak-equity)
    return {**dict(counters), 'admitted_candidates': len(selected), 'independent_costed_trades': len(outcomes),
            'wins': wins, 'losses': losses, 'breakeven': len(outcomes)-wins-losses,
            'win_rate': round(100*wins/len(outcomes), 3) if outcomes else None,
            'expectancy_net_r': equity/len(outcomes) if outcomes else None,
            'total_net_r': equity, 'max_drawdown_r': drawdown,
            'excluded_selected': dict(Counter(row.get('exclusion_reason') or 'unknown'
                                              for row in selected if not row.get('eligible'))),
            'sample_state': 'insufficient' if len(outcomes) < 30 else 'initial' if len(outcomes) < 100 else 'research_sample'}


def _replay_pool(pool, admission, dataset_end):
    selected = []; diagnostics = Counter(); busy_until = 0
    for record in pool:
        if record['decision_time'] < busy_until:
            diagnostics['overlap_skips'] += 1
            continue
        accepted, reason = admission(record)
        if not accepted:
            diagnostics['rejected:'+reason] += 1
            continue
        selected.append(record)
        label_end = record.get('label_end_time')
        busy_until = int(label_end) if label_end else int(dataset_end)
        busy_until = max(record['decision_time']+TIMEFRAME_SECONDS[record['context']['timeframe']], busy_until)
    return {'status': 'completed', 'summary': _summary(selected, diagnostics),
            'selected_record_ids': [record['id'] for record in selected]}


def benchmark_variants(records, artifact, *, context, dataset_end,
                       direction_scores=None, direction_status=None, scorer=None,
                       period=None, as_of=None):
    context = research_context(context)
    if any(research_context(row.get('context') or {}) != context for row in records):
        raise ValueError('mixed_research_context')
    if len({row['id'] for row in records}) != len(records):
        raise ValueError('duplicate_research_record')
    ordered = sorted(records, key=lambda row: (row['decision_time'], row['id']))
    if period is None:
        audit = ((artifact or {}).get('evidence') or {}).get('partitions', {}).get('audit', {})
        if audit.get('start_decision_time') and audit.get('end_decision_time'):
            period = (audit['start_decision_time'], audit['end_decision_time'])
        elif ordered:
            period = (ordered[min(len(ordered)-1, int(len(ordered)*.8))]['decision_time'], ordered[-1]['decision_time'])
        else:
            period = (0, 0)
    pool = [row for row in ordered if period[0] <= row['decision_time'] <= period[1]]
    variants = {'technical_only': _replay_pool(pool, lambda row: (True, ''), dataset_end)}
    if direction_scores is None:
        variants['current_direction_ml'] = {'status': 'not_run', 'reason': direction_status or 'not_requested',
                                             'summary': None}
    else:
        def direction_admission(row):
            prediction = direction_scores.get(row['id'])
            if prediction is None:
                return False, 'fixed_schedule_abstention'
            result = apply_ml_policy({'ready': True, 'candidate': row['candidate']}, prediction, mode='strict')
            return bool(result['ready']), str(result.get('reason') or 'direction_gate')
        variants['current_direction_ml'] = _replay_pool(pool, direction_admission, dataset_end)
    if artifact and artifact.get('available'):
        if scorer is None:
            from trade_entry_model import score_any_trade_candidate
            scorer = score_any_trade_candidate
        admission = artifact.get('admission') or {}
        score_diagnostics = Counter()
        def outcome_admission(row):
            prediction = scorer(artifact, row['features'], context={**context, 'as_of': int(as_of or dataset_end)})
            if not prediction.get('available'):
                score_diagnostics[str(prediction.get('reason') or 'outcome_model_unavailable')] += 1
                return False, str(prediction.get('reason') or 'outcome_model_unavailable')
            score_diagnostics['available_scores'] += 1
            # Fixed audit thresholds evaluate the model even when it has not
            # earned live approval. This cannot promote the runtime artifact.
            accepted = (float(prediction['probability_profit']) >= float(admission.get('probability_min', .60))
                        and float(prediction['expected_net_r']) >= float(admission.get('expected_net_r_min', .05)))
            return accepted, 'outcome_thresholds'
        variants['trade_outcome_ml'] = _replay_pool(pool, outcome_admission, dataset_end)
        variants['trade_outcome_ml']['score_diagnostics'] = dict(score_diagnostics)
        if not score_diagnostics['available_scores']:
            variants['trade_outcome_ml'].update(status='not_run', summary=None,
                reason=next(iter(score_diagnostics), 'no_audit_candidates'))
    else:
        variants['trade_outcome_ml'] = {'status': 'not_run', 'reason': (artifact or {}).get('reason') or 'model_not_trained',
                                        'summary': None}
    return {'evaluation_period': {'start_decision_time': period[0], 'end_decision_time': period[1],
                                 'settlement_end': dataset_end},
            'same_candidate_pool': True, 'candidate_pool_count': len(pool),
            'pool_label_exclusions': dict(Counter(row.get('exclusion_reason') or 'unknown'
                                                 for row in pool if not row.get('eligible'))),
            'one_active_plan_per_variant': True, 'candidate_geometry_frozen': True,
            'entry_policy': 'next_bar_open', 'same_bar_policy': 'stop_first',
            'partial_weights': list(TARGET_WEIGHTS), 'variants': variants,
            'artifact_live_approved': bool((artifact or {}).get('approved')),
            'full_live_policy_replayed': False, 'disclaimer': DISCLAIMER}


def _direction_predictions(records, candles, context, costs, *, stride=384, analyzer=None,
                           cancelled=None,max_predictions=32,total_timeout=90,per_fit_timeout=8):
    from direction_replay import isolated_prediction,ReplayFitError
    if type(max_predictions) is not int or not 1<=max_predictions<=32:
        raise ValueError('invalid_direction_fit_limit')
    if not 0<total_timeout<=90 or not 0<per_fit_timeout<=8:
        raise ValueError('invalid_direction_fit_timeout')
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    schedule=[];scheduled=set()
    # Freeze the diagnostic schedule before any fit/outcome, never choose rows
    # based on their returns. Non-scheduled candidates always abstain.
    for row in sorted(records,key=lambda r:(r['decision_time'],str(r['id']))):
        bucket=int(row['decision_time'])//(seconds*max(1,int(stride)))
        if bucket not in scheduled:scheduled.add(bucket);schedule.append(row)
    metadata={'status':'completed','prediction_count':0,'declared_schedule_count':len(schedule),
        'training_schedule_bars':max(1,int(stride)),'maximum_predictions':max_predictions,
        'maximum_seconds':total_timeout,'per_fit_timeout_seconds':per_fit_timeout,
        'schedule':'first_technical_candidate_per_fixed_utc_bucket',
        'non_scheduled_candidates':'abstain_without_reusing_old_prediction',
        'comparison_mode':'sparse_current_direction_gate_diagnostic_not_full_live_policy',
        'scope_selected_from_outcomes':False}
    if analyzer is None:
        analyzer=lambda prefix,frame,symbol,**options:isolated_prediction(prefix,frame,symbol,options['round_trip_cost_bps'],
            timeout=min(per_fit_timeout,max(.001,deadline-time.monotonic())))
    closes = [row['time']+seconds for row in candles]
    predictions={};deadline=time.monotonic()+total_timeout
    for row in schedule:
        reason=('research_cancelled' if cancelled and cancelled() else
                'direction_fit_limit' if len(predictions)>=max_predictions else
                'direction_time_budget' if time.monotonic()>=deadline else '')
        if reason:
            metadata.update(status='partial' if predictions else 'not_run',reason=reason);break
        stop = bisect_right(closes, row['decision_time'])
        prefix = candles[max(0, stop-5000):stop]
        try:predictions[row['id']]=analyzer(prefix,context['timeframe'],context['symbol'],round_trip_cost_bps=costs)
        except ReplayFitError as exc:
            metadata.update(status='partial' if predictions else 'not_run',reason=str(exc));break
        if time.monotonic()>deadline:
            metadata.update(status='partial',reason='direction_time_budget');break
    metadata.update(prediction_count=len(predictions),coverage_fraction=len(predictions)/len(schedule) if schedule else 1.)
    # A truncated experiment never acquires a comparative profitability summary.
    return (predictions if metadata['status']=='completed' else None),metadata


def run_trade_research(candles, *, context, round_trip_cost_bps, as_of=None,
                       direction_ml=False, direction_stride=384, progress=None, cancelled=None,
                       confirmation_inputs=None):
    built = build_trade_records(candles, context=context, round_trip_cost_bps=round_trip_cost_bps,
                                as_of=as_of, progress=progress, cancelled=cancelled,
                                confirmation_inputs=confirmation_inputs)
    from trade_entry_model import train_trade_entry_model as train_trade_model
    artifact = train_trade_model(built['records'], context={**built['context'], 'as_of': built['as_of']})
    from outcome_challenger import compare_outcomes
    from trade_outcome_model import train_trade_model as train_legacy_model
    legacy_artifact=train_legacy_model(built['records'],context={**built['context'],'as_of':built['as_of']})
    challenger=compare_outcomes(built['records'],legacy_artifact,context=built['context'])
    predictions = None; direction = {'status': 'not_run', 'reason': 'not_requested'}
    if direction_ml:
        audit = ((artifact.get('evidence') or {}).get('partitions') or {}).get('audit') or {}
        direction_records = [row for row in built['records']
            if int(audit.get('start_decision_time') or 0) <= row['decision_time'] <= int(audit.get('end_decision_time') or built['as_of'])]
        direction_candles = sorted(validate_closed_bars(candles, built['context'], now=built['as_of']), key=lambda row: row['time'])
        predictions, direction = _direction_predictions(direction_records, direction_candles, built['context'],
            built['costs']['round_trip_cost_bps'], stride=direction_stride,cancelled=cancelled)
    benchmark = benchmark_variants(built['records'], artifact, context=built['context'],
        dataset_end=built['coverage']['end_exclusive'] or int(built['as_of']),
        direction_scores=predictions, direction_status=direction.get('reason'), as_of=built['as_of'])
    from economic_evaluation import review as economic_review
    economic = economic_review(built['records'], benchmark, artifact,
        context=built['context'], direction_replay=direction,
        round_trip_cost_bps=built['costs']['round_trip_cost_bps'])
    from holding_policy import build_report as holding_report
    holding = holding_report(built['records'], candles, context=built['context'],
        round_trip_cost_bps=built['costs']['round_trip_cost_bps'], as_of=built['as_of'],
        cancelled=cancelled)
    from lifecycle_backtest import replay_holding_lifecycle
    lifecycle = replay_holding_lifecycle(built['records'], candles, context=built['context'],
        round_trip_cost_bps=built['costs']['round_trip_cost_bps'], as_of=built['as_of'],
        cancelled=cancelled)
    from entry_path_model import train_entry_path_model
    from entry_model_comparison import compare_entry_models
    from entry_research_data import delayed_entry_records, EXECUTION_DELAY_BARS
    delayed_records = delayed_entry_records(built['records'],candles,context=built['context'],
        round_trip_cost_bps=built['costs']['round_trip_cost_bps'],as_of=built['as_of'])
    path_artifact = train_entry_path_model(delayed_records,
        context={**built['context'], 'as_of': built['as_of'],'execution_delay_bars':EXECUTION_DELAY_BARS})
    pair_baseline = train_trade_model(delayed_records,
        context={**built['context'], 'as_of': built['as_of']})
    path_comparison = compare_entry_models(built['records'], candles,
        context=built['context'], round_trip_cost_bps=built['costs']['round_trip_cost_bps'],
        as_of=built['as_of'], cancelled=cancelled)
    return {'schema_version': 1, 'research_version': RESEARCH_VERSION, 'context': built['context'],
            'coverage': built['coverage'], 'costs': built['costs'], 'diagnostics': built['diagnostics'],
            'candidate_count': len(built['records']),
            'eligible_labels': sum(row['eligible'] for row in built['records']),
            'excluded_labels': dict(Counter(row['exclusion_reason'] for row in built['records'] if not row['eligible'])),
            'higher_timeframes': built['higher_timeframes'], 'direction_replay': direction,
            'artifact': artifact, 'benchmark': benchmark, 'outcome_challenger':challenger,
            'economic_evaluation': economic, 'holding_policy': holding,
            'lifecycle_backtest':lifecycle, 'entry_path_artifact':path_artifact,
            'entry_pair_baseline_artifact':pair_baseline,'entry_pair_execution_delay_bars':EXECUTION_DELAY_BARS,
            'entry_path_comparison':path_comparison, 'disclaimer': DISCLAIMER}
