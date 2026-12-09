"""Bind costed-plan model approval to one original technical plan.

Direction forecasts remain unchanged. Only an active, independently validated
trade model can supply the alternative approval; research estimates cannot.
"""
import math

REVISION='active_costed_plan_or_legacy_direction_v45'
PRICES=('entry','stop','tp1','tp2','tp3')
PLAN_FIELDS=('symbol','timeframe','side','signal_time',*PRICES)

def _number(value):
    if isinstance(value,bool):raise ValueError('boolean_number')
    result=float(value)
    if not math.isfinite(result):raise ValueError('nonfinite_number')
    return result

def plan_binding(candidate,context,cost):
    result={key:candidate[key] for key in PLAN_FIELDS}
    result.update(data_provider=context['provider'],source_id=context['source_id'],round_trip_cost_bps=_number(cost))
    return result

def same_plan(candidate,binding):
    try:
        if not isinstance(candidate,dict) or not isinstance(binding,dict):return False
        if str(candidate.get('source_symbol') or candidate.get('symbol'))!=str(binding.get('source_symbol') or binding.get('symbol')):return False
        if any(str(candidate[key])!=str(binding[key]) for key in ('timeframe','side')):return False
        if _number(candidate['signal_time'])<=0 or _number(candidate['signal_time'])!=_number(binding['signal_time']):return False
        values={key:_number(candidate[key]) for key in PRICES}
        if any(v<=0 or not math.isclose(v,_number(binding[key]),rel_tol=1e-10,abs_tol=1e-10) for key,v in values.items()):return False
        e,s,a,b,c=(values[key] for key in PRICES)
        return s<e<a<=b<=c if candidate['side']=='LONG' else s>e>a>=b>=c if candidate['side']=='SHORT' else False
    except (KeyError,ValueError,TypeError,OverflowError):return False

def trade_entry_evidence(candidate,evidence,context,cost):
    """Validate service-origin evidence; never interpret a raw forecast as entry."""
    result={'revision':REVISION,'basis':'trade_outcome','approved':False,'side':candidate.get('side'),
            'signal_time':candidate.get('signal_time'),'reason':'trade_entry_model_unavailable'}
    try:
        result.update(context=dict(context),plan_binding=plan_binding(candidate,context,cost))
        if not evidence.get('active_model_present') or evidence.get('mode')!='validated':return result
        if evidence.get('context')!=context or not same_plan(candidate,evidence.get('plan_binding')):
            result['reason']='trade_entry_binding_mismatch';return result
        bound=evidence['plan_binding']
        if (bound.get('data_provider')!=context['provider'] or bound.get('source_id')!=context['source_id']
            or candidate.get('data_provider')!=context['provider']
            or not math.isclose(_number(candidate['round_trip_cost_bps']),_number(cost),rel_tol=0,abs_tol=1e-10)
            or not math.isclose(_number(bound['round_trip_cost_bps']),_number(cost),rel_tol=0,abs_tol=1e-10)):
            result['reason']='trade_entry_binding_mismatch';return result
        result.update(run_id=evidence.get('run_id'),model_version=evidence.get('model_version'),
                      artifact_digest=(evidence.get('evidence') or {}).get('artifact_digest'))
        approval=(evidence.get('evidence') or {}).get('approval') or {}
        if evidence.get('available') is not True or approval.get('passed') is not True:
            result['reason']='trade_entry_model_unproven';return result
        if not all(isinstance(result.get(key),str) and result[key] for key in ('run_id','model_version','artifact_digest')):
            result['reason']='trade_entry_binding_mismatch';return result
        if evidence.get('approved') is not True or evidence.get('entry_authority') is not True:
            result['reason']='trade_entry_candidate_rejected';return result
        # Thresholds are inherited from the artifact's independently checked policy.
        from trade_outcome_model import ADMISSION
        if (_number(evidence['probability_profit'])<ADMISSION['probability_min']
            or _number(evidence['expected_net_r'])<ADMISSION['expected_net_r_min']):
            result['reason']='trade_entry_candidate_rejected';return result
        result.update(approved=True,reason='validated_costed_trade_plan',
                      probability_profit=_number(evidence['probability_profit']),expected_net_r=_number(evidence['expected_net_r']))
    except (KeyError,ValueError,TypeError,OverflowError):result['reason']='trade_entry_binding_mismatch'
    return result

def approved_entry_model(engine,signal=None):
    """Server/UI counterpart: both fresh candidate and saved plan must match."""
    model=engine.get('entry_model') or {}
    if model.get('basis')!='trade_outcome' or model.get('approved') is not True:return False
    candidate=engine.get('candidate') or {};binding=model.get('plan_binding');context=model.get('context') or {}
    if not same_plan(candidate,binding) or (signal is not None and not same_plan(signal,binding)):return False
    if model.get('side')!=binding.get('side') or model.get('signal_time')!=binding.get('signal_time'):return False
    try:
        cost=_number(binding['round_trip_cost_bps'])
        return (context.get('symbol')==binding.get('symbol') and str(context.get('timeframe'))==str(binding.get('timeframe'))
            and candidate.get('data_provider')==context.get('provider')==binding.get('data_provider')
            and bool(context.get('source_id')) and engine.get('source_id')==context['source_id']==binding.get('source_id')
            and cost>=0 and cost==_number(candidate['round_trip_cost_bps'])
            and (signal is None or (signal.get('data_provider')==binding['data_provider'] and cost==_number(signal['round_trip_cost_bps']))))
    except (KeyError,ValueError,TypeError,OverflowError):return False

def lock_trade_plan(result):
    """Final AI may veto this route; it cannot silently change tested geometry."""
    candidate=result.get('candidate') or {};model=(candidate.get('ai_payload') or {}).get('entry_model') or {}
    if model.get('basis')=='trade_outcome' and model.get('approved') is True and not same_plan(candidate,model.get('plan_binding')):
        result.update(ready=False,reason='trade_entry_plan_changed')
        candidate['setup_reason']='trade_entry_plan_changed'
    return result
