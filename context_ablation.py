"""Prospective, complete-case context ablation on the same frozen original plans.

No historical Funding/OI reconstruction and no model/entry promotion. Selection
of independent origins precedes checking availability or realized outcomes.
"""
import math
import numpy as np
import trade_outcome_model as model
from timeframes import TIMEFRAME_SECONDS

REVISION='receipt_context_ablation_v43'
BASE=('technical_score','confidence','direction_margin','risk_pct','tp1_r')
EXTRA=('funding_estimate_bps','open_interest_change_1h_pct')

def number(value):
    if isinstance(value,bool):return None
    try:v=float(value);return v if math.isfinite(v) else None
    except (TypeError,ValueError):return None

def capture(status,plan,observed):
    ml=status.get('ml') or {};candidate=status.get('agent_original_plan') or status.get('candidate') or {}
    derivative=(status.get('derivatives_shadow') or {}).get('features') or {}
    spot=derivative.get('spot_context') or {};received=number(derivative.get('received_at'))
    valid=(derivative.get('available') is True and received is not None and 0<received<=observed
      and spot.get('symbol')==plan['symbol'] and str(spot.get('timeframe'))==str(plan['timeframe'])
      and spot.get('source_id')==status.get('source_id') and bool(derivative.get('observation_id')))
    risk=abs(plan['entry']-plan['stop']);long=number(ml.get('probability_long'));short=number(ml.get('probability_short'))
    features={'technical_score':number(candidate.get('score')),'confidence':number(ml.get('confidence')),
      'direction_margin':abs(long-short) if long is not None and short is not None else None,
      'risk_pct':risk/plan['entry'] if plan['entry']>0 else None,
      'tp1_r':abs(plan['tp1']-plan['entry'])/risk if risk else None}
    features.update({k:number((derivative.get('features') or {}).get(k)) if valid else None for k in EXTRA})
    # BTC/spread require independently receipt-timed observations. Absence is never zero.
    return {'revision':REVISION,'features':features,'received_at':received if valid else None,
      'observation_id':derivative.get('observation_id') if valid else None,
      'context_available':valid,'btc_return':None,'spread_bps':None,
      'btc_spread_reason':'no_bound_receipt_timed_observation','backfilled':False}

def evaluate(rows,*,fit=True):
    """Rows ordered before labels/availability, fixed 60/20/20 chronological split."""
    result={'revision':REVISION,'entry_authority':False,'live_promotion':False,'available':False,
      'reason':'awaiting_mature_receipt_timed_forward_labels','input_features':list(EXTRA),
      'btc_spread_included':False,'missing_is_zero':False,'historical_backfill':False,
      'protocol':'fixed_logistic_penalty_0.1_train60_cal20_audit20_purge_fixed_threshold_0.60',
      'independence':'first_origin_per_nonoverlapping_declared_max_hold_window_before_label_and_availability_filter',
      'minimum_train':60,'minimum_calibration':20,'minimum_audit':30}
    ordered=sorted(rows,key=lambda r:(r['observed_at'],r['id']));origins=[];busy=0
    for row in ordered:
        if row['observed_at']<busy:continue
        plan=row['plan'];seconds=TIMEFRAME_SECONDS[plan['timeframe']]
        busy=max(row['observed_at']+seconds,int(plan['signal_time'])+int(plan['max_hold_bars'])*seconds)
        origins.append(row)
    coverage={k:sum(number((r.get('capture') or {}).get('features',{}).get(k)) is not None for r in origins) for k in BASE+EXTRA}
    complete=[r for r in origins if all(number((r.get('capture') or {}).get('features',{}).get(k)) is not None for k in BASE+EXTRA)]
    mature=[r for r in complete if number(r.get('net_r')) is not None and number(r.get('cost_r')) is not None and r.get('label_end_time')]
    result.update(frozen_observations=len(rows),independent_origins=len(origins),feature_coverage=coverage,
      complete_case_origins=len(complete),mature_complete_cases=len(mature),pending_or_excluded=len(complete)-len(mature))
    # Split by origins, not only successful/mature cases. Open/censored cases do not shift boundaries.
    if len(origins)<150:return result
    b1=origins[int(len(origins)*.6)]['observed_at'];b2=origins[int(len(origins)*.8)]['observed_at']
    train=[r for r in mature if r['observed_at']<b1 and r['label_end_time']<b1]
    cal=[r for r in mature if b1<=r['observed_at']<b2 and r['label_end_time']<b2]
    audit=[r for r in mature if r['observed_at']>=b2]
    result['partition_counts']={'train':len(train),'calibration':len(cal),'audit':len(audit)}
    if len(train)<60 or len(cal)<20 or len(audit)<30:return result
    if not fit:
        result['reason']='awaiting_scheduled_temporal_ablation';return result
    y=[np.asarray([r['net_r']>0 for r in part],dtype=float) for part in (train,cal,audit)]
    if any(min(np.bincount(v.astype(int),minlength=2))<5 for v in y):result['reason']='insufficient_temporal_partition_classes';return result
    returns=np.asarray([r['net_r'] for r in audit]);cost=np.asarray([r['cost_r'] for r in audit]);masks=[];arms={}
    for name,keys in (('baseline',BASE),('with_context',BASE+EXTRA)):
        x=[np.asarray([[r['capture']['features'][k] for k in keys] for r in part],dtype=float) for part in (train,cal,audit)]
        mean=x[0].mean(axis=0);scale=x[0].std(axis=0);scale=np.where(scale<1e-8,1.,scale)
        x=[np.column_stack((np.ones(len(v)),np.clip((v-mean)/scale,-12,12))) for v in x]
        w=model._fit_logistic(x[0],y[0],.1)
        t=min(model.TEMPERATURES,key=lambda t:(model._log_loss(y[1],model._sigmoid(x[1]@w/t)),t))
        p=model._sigmoid(x[2]@w/t);mask=p>=.60;masks.append(mask)
        arms[name]={'log_loss':model._log_loss(y[2],p),'brier':float(np.mean((p-y[2])**2)),
          'selected':model._trade_metrics(returns[mask]),'double_cost':model._trade_metrics((returns-cost)[mask]),
          'coverage':float(mask.mean()),'temperature':t}
    delta=np.where(masks[1],returns,0)-np.where(masks[0],returns,0);lower,_=model._lower_bound(delta)
    result.update(available=True,reason='prospective_temporal_ablation_completed',arms=arms,
      paired_opportunity_net_r_delta=float(delta.sum()),lower_95_mean_delta_r=lower,
      improvement_proven=False,interpretation='complete_case_association_no_causal_or_execution_profit_claim')
    return result
