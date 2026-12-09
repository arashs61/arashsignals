"""Eligibility for new PAPER sampling, never authority to open a real entry."""
import math
from signal_engine import _profile
from stop_policy import STOP_POLICY_VERSION
from timeframes import TIMEFRAME_SECONDS

REVISION='current_structure_guard_v40'
PAPER_TECHNICAL_GATE = 'closed_technical_score_v80'


def passes_score(technical_score, minimum_score):
    """Evaluate the closed-candle technical score before ML or meta scoring."""
    return type(technical_score) is int and minimum_score <= technical_score <= 100

def number(value):
    if value is None or isinstance(value,bool):raise ValueError('invalid_number')
    result=float(value)
    if not math.isfinite(result):raise ValueError('invalid_number')
    return result

def assess(candidate):
    result={'allowed':False,'reason':'paper_geometry_unverified','revision':REVISION,
            'entry_authority':False,'distance_atr':None,'max_distance_atr':None,
            'risk_distance':None,'stop_distance_pct':None,'target_distance_pct':[]}
    if not isinstance(candidate,dict):return result
    try:
        e,s,a,b,c=[number(candidate.get(k)) for k in ('entry','stop','tp1','tp2','tp3')]
        side=candidate.get('side');seconds=TIMEFRAME_SECONDS[candidate['timeframe']]
        if min(e,s,a,b,c)<=0 or not (s<e<a<=b<=c if side=='LONG' else s>e>a>=b>=c if side=='SHORT' else False):
            raise ValueError('invalid_geometry')
        risk=abs(e-s)
        result.update(side=side,risk_distance=risk,stop_distance_pct=100*risk/e,
                      target_distance_pct=[100*abs(x-e)/e for x in (a,b,c)])
        # Reuse the target profile; this does not shorten or move any prices.
        if any(abs(target-e)>risk*rr+max(e,risk)*1e-9 for target,rr in zip((a,b,c),_profile(seconds)['rr'])):
            result['reason']='paper_targets_outside_profile';return result
        detail=(candidate.get('entry_diagnostics') or {}).get('stop_policy')
        if not isinstance(detail,dict):return result
        cap=3.2 if seconds<=60 else 3.0 if seconds<=300 else 2.8 if seconds<=900 else 2.7 if seconds<=3600 else 2.8 if seconds<86400 else 3.0
        distance=number(detail.get('distance_atr'));claimed_cap=number(detail.get('max_distance_atr'))
        if (detail.get('policy')!=STOP_POLICY_VERSION or detail.get('uses_closed_bars') is not True
            or detail.get('side')!=side or not math.isclose(number(detail.get('stop')),s,rel_tol=1e-10,abs_tol=1e-10)
            or not math.isclose(claimed_cap,cap,abs_tol=1e-10) or distance<=0):return result
        result.update(distance_atr=distance,max_distance_atr=cap,policy=STOP_POLICY_VERSION)
        if distance>cap+1e-9:result['reason']='structural_stop_too_wide';return result
        if detail.get('within_limit') is not True:return result
        result.update(allowed=True,reason='paper_geometry_eligible')
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError):pass
    return result
