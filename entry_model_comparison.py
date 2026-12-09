"""Past-only outer comparison of frozen entry models and execution quality.

This is price-only historical exploration. It does not replay historical LLM
opinions/news, authorize an entry or promote any fitted model. Each selection
arm has its own single-position occupancy; probability metrics use a separate
common full-horizon opportunity schedule fixed before outcomes are inspected.
"""
from bisect import bisect_right
from collections import Counter
import copy
import math
import time

from lifecycle_backtest import _schedule, _metric
from timeframes import TIMEFRAME_SECONDS
from trade_archive import validate_closed_bars, source_context
from trade_outcome_model import ADMISSION, _context, _log_loss, _number
from entry_research_data import delayed_entry_records, EXECUTION_DELAY_BARS

REVISION = 'past_only_entry_path_comparison_v51'
MAX_SECONDS = 75.
MAX_RECORDS = 64000
MAX_TRAINING_RECORDS = 5000
MAX_TRACE = 256
ARMS = ('technical', 'technical_execution', 'baseline', 'challenger', 'baseline_execution', 'challenger_execution')


def _models():
    from trade_entry_model import train_trade_entry_model, score_trade_entry_candidate
    from entry_path_model import train_entry_path_model, score_entry_path_candidate
    return {'baseline': (train_trade_entry_model, score_trade_entry_candidate),
            'challenger': (train_entry_path_model, score_entry_path_candidate)}


def _prefix(records, cutoff, seconds):
    """Do not expose a partially observed trade's eventual close to a past fit."""
    output = []
    for raw in records:
        if raw['decision_time'] >= cutoff:
            continue
        row = copy.deepcopy(raw)
        end = row.get('label_end_time')
        if not isinstance(end, (int, float)) or isinstance(end, bool) or end >= cutoff:
            row.update(eligible=False, exclusion_reason='label_not_mature', net_r=None,
                       label_end_time=None, tracking={}, target_path={})
        output.append(row)
    return output[-MAX_TRAINING_RECORDS:]


def _selected(value, name):
    if value.get('available') is not True:
        return False
    try:
        accepted = (_number(value['probability_profit']) >= ADMISSION['probability_min']
                    and _number(value['expected_net_r']) >= ADMISSION['expected_net_r_min'])
        if name == 'challenger':
            from entry_path_model import ADMISSION as PATH_ADMISSION
            accepted = accepted and _number(value['probability_tp1_before_sl']) >= PATH_ADMISSION['tp1_probability_min']
        return bool(accepted)
    except (ValueError, TypeError, KeyError, OverflowError):
        return False


def _prediction_metrics(rows):
    """Only independent, qualified, simultaneously covered opportunities."""
    result = {'paired_independent_samples': len(rows), 'arms': {}}
    for name in ('baseline', 'challenger'):
        if not rows:
            result['arms'][name] = {'samples': 0, 'log_loss': None, 'brier': None,
                                    'expected_net_r_mae': None, 'tp1_brier': None}
            continue
        import numpy as np
        y = np.asarray([float(r['net_r'] > 1e-9) for r in rows])
        p = np.asarray([r[name]['probability_profit'] for r in rows])
        true_r = np.asarray([r['net_r'] for r in rows])
        pred_r = np.asarray([r[name]['expected_net_r'] for r in rows])
        tp = [r for r in rows if isinstance(r[name].get('probability_tp1_before_sl'), (int, float))]
        result['arms'][name] = {'samples': len(rows), 'log_loss': _log_loss(y, p),
            'brier': float(np.mean((p-y)**2)), 'expected_net_r_mae': float(np.mean(abs(pred_r-true_r))),
            'tp1_samples': len(tp),
            'tp1_brier': float(np.mean([(r[name]['probability_tp1_before_sl']-float(r['tp1_hit']))**2 for r in tp])) if tp else None}
    return result


def compact_comparison(report):
    """A separate public projection; never mutate the full reproducibility log."""
    if not isinstance(report,dict):
        return {'available':False,'reason':'entry_comparison_unavailable'}
    result = copy.deepcopy({key:value for key,value in report.items() if key != 'blocks'})
    result['available'] = True
    for arm in (result.get('arms') or {}).values():
        arm.pop('selected_trace',None)
    return result


def compare_entry_models(records, candles, *, context, round_trip_cost_bps, as_of,
                         cancelled=None, models=None):
    """Fit before each of <=4 outer blocks; score at the actual decision time."""
    from trade_research import label_candidate
    from entry_execution_quality import assess_entry_quality
    context = _context(context)
    costs = _number(round_trip_cost_bps)
    if not 0 <= costs <= 600:
        raise ValueError('invalid_entry_comparison_cost')
    if not isinstance(records, (list, tuple)) or len(records) > MAX_RECORDS:
        raise ValueError('entry_comparison_record_limit')
    if not isinstance(candles, (list, tuple)) or len(candles) > MAX_RECORDS:
        raise ValueError('entry_comparison_bar_limit')
    if isinstance(as_of, bool) or not math.isfinite(float(as_of)) or int(as_of) != as_of or as_of <= 0:
        raise ValueError('invalid_entry_comparison_as_of')
    seconds = TIMEFRAME_SECONDS[context['timeframe']]
    bars = validate_closed_bars(candles, source_context(context), now=as_of)
    stamps = [r['time'] for r in bars]
    if stamps != sorted(set(stamps)):
        raise ValueError('entry_comparison_unordered_bars')
    delayed = delayed_entry_records(records,bars,context=context,round_trip_cost_bps=costs,as_of=as_of)
    ordered = sorted(delayed, key=lambda r: (r['decision_time'], r['id']))
    if len({r['id'] for r in ordered}) != len(ordered):
        raise ValueError('entry_comparison_duplicate_record')
    if any(_context(r.get('context')) != context for r in ordered):
        raise ValueError('entry_comparison_mixed_context')
    if any(type(r['decision_time']) is not int or r['decision_time'] <= 0 for r in ordered):
        raise ValueError('entry_comparison_invalid_decision')
    for row in ordered:
        candidate = row.get('candidate') or {}
        if (candidate.get('symbol') != context['symbol'] or candidate.get('timeframe') != context['timeframe']
                or type(candidate.get('max_hold_bars')) is not int or not 1 <= candidate['max_hold_bars'] <= 1200
                or candidate.get('signal_time') != row['decision_time']
                or not math.isclose(_number(candidate.get('round_trip_cost_bps')), costs, rel_tol=0, abs_tol=1e-10)):
            raise ValueError('entry_comparison_candidate_binding_mismatch')
    end = min(int(as_of), bars[-1]['time']+seconds) if bars else int(as_of)
    blocks = _schedule(bars, seconds, end) if bars else []
    for block in blocks:
        block['fit_as_of']-=seconds*EXECUTION_DELAY_BARS
    pool = [r for r in ordered if blocks and blocks[0]['start'] <= r['decision_time'] < end]
    report = {'revision': REVISION, 'context': context, 'round_trip_cost_bps': costs,
        'status': 'completed', 'reason': 'past_only_outer_comparison',
        'historical_exploration': True, 'fresh_independent_validation': False,
        'automatic_promotion': False, 'entry_authority': False, 'profitability_verified': False,
        'full_live_policy_replayed': False, 'fixed_geometry': True, 'partial_weights': [.4,.35,.25],
        'window_rule': 'last_20_percent_archive_time_capped_56_days_four_blocks',
        'initial_position': 'flat', 'one_active_trade_per_arm': True,
        'same_candidate_pool': True, 'candidate_pool_count': len(pool),
        'feature_cutoff': 'closed_prefix_at_decision_never_next_open',
        'entry_execution_delay_bars':EXECUTION_DELAY_BARS,
        'historical_entry_contract':'fixed_one_bar_publication_latency_then_next_open',
        'execution_quality_timing': 'actual_next_open_only_after_model_selection',
        'comparison_basis': 'common_calendar_blocks_not_paired_selected_trades',
        'calendar_profit_grouping': 'whole_trade_result_grouped_by_entry_block_not_realized_accounting_period',
        'probability_metric_basis': 'common_full_horizon_independent_qualified_opportunities',
        'maximum_seconds': MAX_SECONDS, 'blocks': [], 'arms': {},
        'probability_metrics': _prediction_metrics([]), 'comparative_summary_available': False,
        'improvement_proven': False, 'trace_limit': MAX_TRACE,
        'limitations': ['Price-only technical candidates; historical news/AI/broker execution are not replayed.',
            'Already-inspected historical archive; this is not fresh validation or Forward.',
            'Closed-trade unit-R drawdown is not account or mark-to-market drawdown.',
            'Execution-quality thresholds are predeclared hypotheses, not proven optimal settings.']}
    if not pool:
        report['reason'] = 'no_outer_candidates'
        return report
    started = time.monotonic()
    def check():
        if cancelled and cancelled():
            raise InterruptedError('research_cancelled')
        if time.monotonic()-started >= MAX_SECONDS:
            raise InterruptedError('entry_comparison_time_budget')
    models = _models() if models is None else models
    arms = {name: {'selected_count': 0, 'overlap_skips': 0, 'no_fill': 0, 'open': 0,
        'excluded': 0, 'available_scores': 0, 'rejections': Counter(), 'returns': [],
        'stress_returns': [], 'busy_until': 0, 'selected_trace': [],
        'calendar_blocks': [{'start': b['start'], 'end': b['end'], 'closed_trades': 0,
                             'net_r': 0., 'double_cost_net_r': 0.} for b in blocks]} for name in ARMS}
    paired = []; independent_until = 0
    all_scores = Counter(); availability = Counter()
    try:
        for fold, block in enumerate(blocks):
            check()
            prefix = _prefix(ordered, block['fit_as_of'], seconds)
            artifacts = {}
            for name, (train, score) in models.items():
                check()
                artifacts[name] = train(prefix, context={**context, 'as_of': block['fit_as_of'],
                                                        'execution_delay_bars':EXECUTION_DELAY_BARS})
            detail = {**block, 'prefix_candidates': len(prefix), 'models': {name: {
                k: a.get(k) for k in ('available','reason','model_version','trained_as_of',
                                      'evaluation_end_time','expires_at','artifact_digest')}
                for name,a in artifacts.items()}}
            report['blocks'].append(detail)
            for row in pool:
                decision = row['decision_time']
                if not block['start'] <= decision < block['end']:
                    continue
                check()
                predictions = {}
                for name, (_, score) in models.items():
                    prediction = score(artifacts[name], row.get('features'),
                        context={**context, 'as_of':row['feature_cutoff'], 'execution_delay_bars':EXECUTION_DELAY_BARS})
                    predictions[name] = prediction
                    all_scores[name] += 1
                    availability[name] += prediction.get('available') is True
                cap = row['candidate']['max_hold_bars']
                index = bisect_right(stamps, decision-1)
                future = bars[index:index+cap]
                labeled = label_candidate(row['candidate'], future, context=context,
                    round_trip_cost_bps=costs, as_of=end, features=row.get('features'),
                    history_gap=row.get('exclusion_reason') == 'decision_history_gap')
                tracking = labeled.get('tracking') or {}
                independent = decision >= independent_until
                if independent:
                    independent_until = decision + cap*seconds
                    if labeled.get('eligible') and all(p.get('available') is True for p in predictions.values()):
                        paired.append({'net_r': labeled['net_r'],
                            'tp1_hit': bool(tracking.get('tp1_hit_at')), **predictions})
                quality = (assess_entry_quality(row['candidate'], future[0]['open'], costs)
                           if future and future[0]['time'] == decision else
                           {'available':False, 'passed':False, 'reason':'entry_history_unavailable'})
                for name, arm in arms.items():
                    if decision < arm['busy_until']:
                        arm['overlap_skips'] += 1
                        continue
                    key = name.removesuffix('_execution')
                    if key != 'technical':
                        prediction = predictions[key]
                        arm['available_scores'] += prediction.get('available') is True
                        if not _selected(prediction, key):
                            arm['rejections'][prediction.get('reason') if prediction.get('available') is not True else 'model_thresholds'] += 1
                            continue
                    if name.endswith('_execution') and not (quality.get('available') is True and quality.get('passed') is True):
                        arm['rejections']['execution:'+str(quality.get('reason') or 'quality_thresholds')] += 1
                        continue
                    arm['selected_count'] += 1
                    status = tracking.get('status')
                    terminal_end = labeled.get('label_end_time')
                    arm['busy_until'] = max(decision+seconds, int(terminal_end or end))
                    if labeled.get('exclusion_reason') in ('outcome_history_gap','decision_history_gap','invalid_future_data'):
                        arm['busy_until'] = max(arm['busy_until'],decision+cap*seconds)
                    if status in ('INVALIDATED','EXPIRED') and labeled.get('exclusion_reason') in ('invalid_next_bar_entry','entry_expired'):
                        arm['no_fill'] += 1
                    elif status in ('OPEN','PARTIAL','PENDING_ENTRY'):
                        arm['open'] += 1
                    elif labeled.get('eligible') is not True:
                        arm['excluded'] += 1
                        arm['rejections']['excluded:'+str(labeled.get('exclusion_reason') or 'unknown')] += 1
                    else:
                        net = labeled['net_r']; stress = net-labeled['cost_r']
                        arm['returns'].append(net); arm['stress_returns'].append(stress)
                        arm['calendar_blocks'][fold]['closed_trades'] += 1
                        arm['calendar_blocks'][fold]['net_r'] += net
                        arm['calendar_blocks'][fold]['double_cost_net_r'] += stress
                    trace = {'id':row['id'], 'decision_time':decision, 'status':status,
                             'net_r':labeled.get('net_r'), 'quality_passed':quality.get('passed')}
                    arm['selected_trace'].append(trace)
                    if len(arm['selected_trace']) > MAX_TRACE:
                        arm['selected_trace'].pop(0)
    except InterruptedError as exc:
        report.update(status='cancelled' if str(exc)=='research_cancelled' else 'partial', reason=str(exc))
    for name,arm in arms.items():
        values = arm.pop('returns'); stress = arm.pop('stress_returns'); arm.pop('busy_until')
        arm.update(summary=_metric(values), double_cost_summary=_metric(stress),
                   rejections=dict(sorted((str(k),v) for k,v in arm['rejections'].items())),
                   trace_truncated=arm['selected_count']>MAX_TRACE)
        report['arms'][name] = arm
    report['probability_metrics'] = _prediction_metrics(paired)
    report['prediction_coverage'] = {name:{'attempted':all_scores[name], 'available':availability[name]}
                                     for name in ('baseline','challenger')}
    complete = report['status']=='completed' and all(not a['open'] and not a['excluded'] for a in arms.values())
    baseline, challenger = arms['baseline'], arms['challenger']
    if complete and all(a['summary']['closed_costed_trades'] for a in (baseline,challenger)):
        report['comparative_summary_available'] = True
        report['comparison'] = {'net_r_delta':challenger['summary']['net_r']-baseline['summary']['net_r'],
            'double_cost_net_r_delta':challenger['double_cost_summary']['net_r']-baseline['double_cost_summary']['net_r'],
            'statistical_superiority_established':False}
    report['elapsed_seconds'] = time.monotonic()-started
    return report
