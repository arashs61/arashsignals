"""Causal price-only holding-policy replay, including changed re-entry paths.

All model fits use closed history preceding a declared calendar block. Each
arm owns its occupancy and freezes the selected cap at entry. This is unit-risk
research, not broker execution, account equity or the full live news/AI policy.
"""
from bisect import bisect_left, bisect_right
from collections import Counter
import copy
import math
import time

from holding_policy import fit_policy, horizons, replay_samples, score_policy
from timeframes import TIMEFRAME_SECONDS
from trade_archive import validate_closed_bars
from trade_tracker import parse_utc_timestamp

REVISION='causal_holding_lifecycle_v50'
MAX_BARS=64000
MAX_RECORDS=64000
MAX_FITS=4
MAX_SECONDS=45.
MAX_TRACE=256
MODEL_BLOCK_SECONDS=14*86400
CLOSED={'STOPPED','TARGET_COMPLETE','TIME_EXIT'}
NO_FILL={'INVALIDATED','EXPIRED'}


class _Interrupted(Exception):
    pass


class _Budget:
    def __init__(self,callback):
        self.callback=callback;self.deadline=time.monotonic()+MAX_SECONDS;self.reason=None
    def cancelled(self):
        if self.callback and self.callback():self.reason='research_cancelled'
        elif time.monotonic()>=self.deadline:self.reason='lifecycle_time_budget'
        return bool(self.reason)
    def check(self):
        if self.cancelled():raise _Interrupted(self.reason)


def _number(value):
    if isinstance(value,bool):raise ValueError('lifecycle_invalid_number')
    value=float(value)
    if not math.isfinite(value):raise ValueError('lifecycle_invalid_number')
    return value


def _integer(value):
    number=_number(value)
    if number<=0 or number!=int(number):raise ValueError('lifecycle_invalid_timestamp')
    return int(number)


def _schedule(rows,seconds,end):
    """Reserve time, not winning/available candidates, before observing labels."""
    first=rows[0]['time'];span=end-first
    start=max(first+int(math.ceil(.8*span/seconds))*seconds,end-MAX_FITS*MODEL_BLOCK_SECONDS)
    start=int(math.ceil(start/seconds))*seconds
    count=(end-start)//seconds
    if count<=0:return []
    fits=min(MAX_FITS,count)
    edges=[start+(count*i//fits)*seconds for i in range(fits)]+[end]
    return [{'start':edges[i],'end':edges[i+1],'fit_as_of':edges[i]-1} for i in range(fits)]


def _metric(values):
    equity=peak=drawdown=positive=negative=0.
    for value in values:
        equity+=value;peak=max(peak,equity);drawdown=max(drawdown,peak-equity)
        positive+=max(value,0.);negative+=max(-value,0.)
    n=len(values)
    return {'closed_costed_trades':n,'net_r':equity,'expectancy_net_r':equity/n if n else None,
        'wins':sum(v>1e-9 for v in values),'losses':sum(v< -1e-9 for v in values),
        'breakeven':sum(abs(v)<=1e-9 for v in values),
        'win_rate':sum(v>1e-9 for v in values)/n if n else None,
        'profit_factor':positive/negative if negative else None,
        'realized_max_drawdown_r':drawdown,'drawdown_basis':'closed_trade_realized_only_not_mark_to_market'}


def _empty_arm(blocks):
    return {'selected_count':0,'overlap_skips':0,'no_fill':0,'open':0,'excluded':0,
        'learned_model_selections':0,'fixed_fallback_selections':0,'shorter_cap_selections':0,
        'fallback_reasons':{},'exclusion_reasons':{},'selected_trades':[],
        'trace_limit':MAX_TRACE,'calendar_blocks':[{'start':b['start'],'end':b['end'],
            'closed_trades':0,'net_r':0.,'double_cost_net_r':0.} for b in blocks]}


def _simulate(pool,rows,blocks,artifacts,*,context,costs,end,learned,budget):
    from trade_research import label_candidate
    seconds=TIMEFRAME_SECONDS[context['timeframe']]
    stamps=[r['time'] for r in rows];starts=[b['start'] for b in blocks];ends=[b['end'] for b in blocks]
    arm=_empty_arm(blocks);returns=[];stress=[];fallback=Counter();excluded=Counter();busy_until=0
    for record in pool:
        budget.check();decision=record['decision_time']
        if decision<busy_until:arm['overlap_skips']+=1;continue
        original=record['candidate'];cap=original['max_hold_bars'];basis='fixed_original_cap';model_digest=None
        model_reason=None
        if learned:
            fold=bisect_right(starts,decision)-1;artifact=artifacts[fold]
            scored=score_policy(artifact,record.get('features'),context={**context,'cost_bps':costs},
                                as_of=decision,max_hold_bars=cap)
            if scored.get('available') is True:
                proposed=scored.get('proposed_max_hold_bars')
                if proposed not in horizons(cap):raise ValueError('lifecycle_cap_outside_hard_limit')
                cap=proposed;basis='learned_shadow';model_digest=scored['artifact_digest']
                arm['learned_model_selections']+=1
                arm['shorter_cap_selections']+=int(cap<original['max_hold_bars'])
            else:
                basis='fixed_fallback';model_reason=scored.get('reason') or 'holding_model_unavailable'
                fallback[model_reason]+=1;arm['fixed_fallback_selections']+=1
        start=bisect_left(stamps,decision)
        future=rows[start:start+cap]
        labeled=label_candidate({**copy.deepcopy(original),'max_hold_bars':cap},future,
            context=context,round_trip_cost_bps=costs,as_of=end,features=record.get('features'),
            history_gap=record.get('exclusion_reason')=='decision_history_gap')
        budget.check();arm['selected_count']+=1
        tracking=labeled.get('tracking') or {};status=tracking.get('status','UNAVAILABLE')
        label_end=labeled.get('label_end_time')
        # Incomplete execution history must not make another entry appear free.
        reason=labeled.get('exclusion_reason') or ''
        if reason in {'outcome_history_gap','decision_history_gap','invalid_future_data'}:
            busy_until=decision+original['max_hold_bars']*seconds
        else:busy_until=max(decision+seconds,int(label_end) if label_end else end)
        net=None;double=None
        if labeled.get('eligible') is True and status in CLOSED:
            net=float(labeled['net_r']);double=net-float(labeled['cost_r'])
            returns.append(net);stress.append(double)
            bucket=min(len(ends)-1,bisect_left(ends,label_end))
            target=arm['calendar_blocks'][bucket];target['closed_trades']+=1
            target['net_r']+=net;target['double_cost_net_r']+=double
        elif status in NO_FILL and reason in ('invalid_next_bar_entry','entry_expired'):
            arm['no_fill']+=1
        elif status in ('PENDING_ENTRY','OPEN','PARTIAL') and reason=='unmatured_outcome':
            arm['open']+=1
        else:
            arm['excluded']+=1;excluded[reason or 'unqualified_lifecycle_outcome']+=1
        arm['selected_trades'].append({'id':str(record['id']),'decision_time':decision,
            'max_hold_bars':cap,'original_max_hold_bars':original['max_hold_bars'],
            'policy_basis':basis,'artifact_digest':model_digest,'model_reason':model_reason,
            'status':status,'label_end_time':label_end,'eligible':labeled.get('eligible') is True,
            'exclusion_reason':reason,'net_r':net,'double_cost_net_r':double})
        if len(arm['selected_trades'])>MAX_TRACE:arm['selected_trades'].pop(0)
    arm.update(summary=_metric(returns),double_cost_summary=_metric(stress),
        fallback_reasons=dict(fallback),exclusion_reasons=dict(excluded),
        complete_outcomes=not arm['open'] and not arm['excluded'],
        trace_truncated=arm['selected_count']>MAX_TRACE,
        learned_selection_coverage=arm['learned_model_selections']/arm['selected_count'] if arm['selected_count'] and learned else None)
    return arm


def replay_holding_lifecycle(records,candles,*,context,round_trip_cost_bps,as_of,cancelled=None):
    """Evaluate separate re-entry paths using at most four past-only model fits."""
    from trade_research import research_context
    cohort=research_context(context);now=_integer(as_of);costs=_number(round_trip_cost_bps)
    if not 0<=costs<=600:raise ValueError('lifecycle_invalid_cost')
    if not isinstance(candles,(list,tuple)) or len(candles)>MAX_BARS:raise ValueError('lifecycle_bar_limit')
    if not isinstance(records,(list,tuple)) or len(records)>MAX_RECORDS:raise ValueError('lifecycle_record_limit')
    rows=sorted(validate_closed_bars(candles,cohort,now=now),key=lambda b:b['time'])
    stamps=[b['time'] for b in rows]
    if len(stamps)!=len(set(stamps)):raise ValueError('lifecycle_duplicate_bars')
    result={'revision':REVISION,'status':'not_run','reason':'insufficient_lifecycle_history',
        'entry_authority':False,'automatic_promotion':False,'profitability_verified':False,
        'full_live_policy_replayed':False,'historical_exploration':True,
        'scope':'technical_candidate_holding_lifecycle_with_reentry_price_only',
        'unit':'fixed_risk_unit_R_not_user_account_money','account_equity_simulated':False,
        'one_active_plan_per_arm':True,'partial_weights':[.4,.35,.25],
        'entry_policy':'next_bar_open','same_bar_policy':'stop_first_ambiguous_excluded',
        'cost_basis':'declared_constant_round_trip_bps_not_broker_fills',
        'cost_stress_scope':'same_frozen_decisions_extra_declared_cost_not_new_policy_selection',
        'round_trip_cost_bps':costs,'context':cohort,'comparative_summary_available':False,
        'improvement_proven':False,'maximum_fits':MAX_FITS,'maximum_seconds':MAX_SECONDS,
        'maximum_training_origins':2000,'candidate_count':0,'predeclared_blocks':[],'arms':{},
        'limitations':['Historical news and AI decisions are not reconstructed.',
          'Realized trade-close Drawdown excludes open-position mark-to-market risk.',
          'A different re-entry path means trade identities/counts need not match.',
          'Previously inspected history is not fresh independent validation.']}
    if not rows:return result
    seconds=TIMEFRAME_SECONDS[cohort['timeframe']];end=min(now,rows[-1]['time']+seconds)
    blocks=_schedule(rows,seconds,end)
    if not blocks:return result
    known_closes={t+seconds for t in stamps};seen=set();ordered=[]
    for raw in records:
        if not isinstance(raw,dict) or raw.get('context')!=cohort:raise ValueError('lifecycle_context_mismatch')
        identifier=str(raw.get('id',''));decision=_integer(raw.get('decision_time'))
        if not identifier or identifier in seen:raise ValueError('lifecycle_duplicate_or_missing_record')
        seen.add(identifier)
        plan=raw.get('candidate') or {}
        if (plan.get('symbol')!=cohort['symbol'] or plan.get('timeframe')!=cohort['timeframe']
                or _integer(plan.get('signal_time'))!=decision or decision not in known_closes
                or not math.isclose(_number(plan.get('round_trip_cost_bps')),costs,abs_tol=1e-10)):
            raise ValueError('lifecycle_candidate_context_mismatch')
        horizons(plan.get('max_hold_bars'))
        ordered.append(raw)
    ordered.sort(key=lambda r:(r['decision_time'],str(r['id'])))
    pool=[r for r in ordered if blocks[0]['start']<=r['decision_time']<end]
    result.update(evaluation_period={'start':blocks[0]['start'],'end':end,'settlement_end':end,
        'schedule_basis':'last_20_percent_archive_time_capped_56_days_before_outcome_selection'},
        candidate_count=len(pool),input_records=len(records))
    budget=_Budget(cancelled);artifacts=[]
    try:
        for block in blocks:
            budget.check();cutoff=block['fit_as_of'];started=time.monotonic()
            prefix=[b for b in rows if b['time']+seconds<=cutoff]
            past=[r for r in ordered if r['decision_time']<block['start']]
            samples=replay_samples(past,prefix,context=cohort,round_trip_cost_bps=costs,
                as_of=cutoff,cancelled=budget.cancelled)
            # Retain candidate occupancy even when outcomes are not mature, but
            # the model never receives future labels, bars or feature values.
            artifact=fit_policy(samples,context={**cohort,'cost_bps':costs},as_of=cutoff,cancelled=budget.cancelled)
            artifacts.append(artifact)
            result['predeclared_blocks'].append({**block,'artifact_digest':artifact['artifact_digest'],
                'available':artifact['available'],'reason':artifact['reason'],
                'training_origins':len(samples),'mature_training_origins':sum(s['eligible'] for s in samples),
                'last_training_bar_close':prefix[-1]['time']+seconds if prefix else None,
                'artifact_known_as_of':artifact['trained_as_of'],'elapsed_seconds':time.monotonic()-started,
                'evaluation_end_time':artifact.get('evaluation_end_time')})
        for name,learned in (('fixed_holding',False),('learned_holding',True)):
            result['arms'][name]=_simulate(pool,rows,blocks,artifacts,context=cohort,
                costs=costs,end=end,learned=learned,budget=budget)
        fixed=result['arms']['fixed_holding'];learned=result['arms']['learned_holding']
        complete=bool(pool) and fixed['complete_outcomes'] and learned['complete_outcomes']
        result.update(status='completed',reason='lifecycle_replay_completed' if pool else 'no_evaluation_candidates',
                      comparative_summary_available=complete)
        if complete:
            deltas=[{'start':a['start'],'end':a['end'],'net_r_delta':b['net_r']-a['net_r'],
                'double_cost_net_r_delta':b['double_cost_net_r']-a['double_cost_net_r']}
                for a,b in zip(fixed['calendar_blocks'],learned['calendar_blocks'])]
            result['comparison']={'basis':'common_calendar_blocks_not_paired_trades','blocks':deltas,
                'total_net_r_delta':sum(d['net_r_delta'] for d in deltas),
                'total_double_cost_net_r_delta':sum(d['double_cost_net_r_delta'] for d in deltas),
                'calendar_blocks':len(deltas),'statistical_superiority_established':False}
        else:result['comparative_summary_reason']='no_candidates_or_unresolved_or_excluded_outcomes'
    except (_Interrupted,ValueError) as exc:
        if not isinstance(exc,_Interrupted) and not budget.reason:raise
        result.update(status='cancelled' if budget.reason=='research_cancelled' else 'partial',
            reason=budget.reason or str(exc),comparative_summary_available=False,
            comparative_summary_reason='bounded_replay_incomplete')
        result.pop('comparison',None)
    return result
