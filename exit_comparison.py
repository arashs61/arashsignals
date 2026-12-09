"""Paired exits only: no entry authority, model selection, or new-entry timing."""
import copy
import math
import statistics

from paper_tracking import PROTOCOL, tracking_inputs
from performance import qualify_closed_outcome
from timeframes import TIMEFRAME_SECONDS
from trade_archive import source_context, validate_closed_bars
from trade_tracker import TERMINAL_STATES, evaluate_tracking, parse_utc_timestamp

REVISION='paired_exits_v1'
TWO='tp2_40_60'
THREE='tp3_40_35_25'
VARIANTS=(TWO,THREE)
MIN_PAIRS=30


def _number(value):
    if isinstance(value,bool) or value is None:
        raise ValueError('invalid_number')
    number=float(value)
    if not math.isfinite(number):
        raise ValueError('invalid_number')
    return number


def validate_plan(plan):
    prices=[_number(plan[k]) for k in ('entry','stop','tp1','tp2','tp3')]
    e,s,a,b,c=prices
    if min(prices)<=0 or not (s<e<a<=b<=c if plan['side']=='LONG' else s>e>a>=b>=c if plan['side']=='SHORT' else False):
        raise ValueError('invalid_geometry')
    if plan['timeframe'] not in TIMEFRAME_SECONDS:
        raise ValueError('invalid_timeframe')
    cost=_number(plan['round_trip_cost_bps'])
    if not 0<=cost<=600:
        raise ValueError('invalid_cost')
    hold=_number(plan['max_hold_bars'])
    if hold!=int(hold) or not 1<=hold<=5000:
        raise ValueError('invalid_holding_limit')


def advance_pair(plan, states, candles, *, now, expected_source, actual_source, exact_source=True):
    """Return states and events; input mappings and old closes are never changed.

    The existing tracker encodes a 40/60 exit exactly by making its final two
    targets equal to TP2. Only the experiment copy is changed; the original
    TP3/weights remain untouched. Public events expose two targets in that arm.
    """
    validate_plan(plan)
    result=copy.deepcopy(states or {})
    events={key:[] for key in VARIANTS}
    if not exact_source or source_context(expected_source)!=source_context(actual_source):
        return result,events,'source_unverified'
    seconds=TIMEFRAME_SECONDS[plan['timeframe']]
    raw=[b for b in candles if _number(b['time'])+seconds<=now]
    bars=validate_closed_bars(raw,expected_source,now=now)
    by_time={}
    for bar in bars:
        if bar['time'] in by_time and by_time[bar['time']]!=bar:
            return result,events,'conflicting_candles'
        by_time[bar['time']]=bar
    error=''
    for variant in VARIANTS:
        old=result.get(variant) or {}
        if old.get('status') in TERMINAL_STATES:
            continue
        signal=dict(plan)
        if variant==TWO:
            signal['tp3']=signal['tp2']
        signal,closed=tracking_inputs(signal,list(by_time.values()),now,TIMEFRAME_SECONDS)
        expected=int(old.get('last_candle_time') or 0)+seconds if old.get('status') in {'OPEN','PARTIAL'} else signal['tracking_expected_first_open']
        available={bar['time']:bar for bar in closed if bar['time']>=expected}
        contiguous=[]
        cursor=expected
        while cursor in available:
            contiguous.append(available[cursor]);cursor+=seconds
        gap=cursor+seconds<=now
        # Advance only a contiguous known prefix, even when a later bar touches
        # an attractive target. A missing first open cannot choose a later fill.
        if not contiguous and old.get('status') in {'OPEN','PARTIAL'}:
            result[variant]={**old,'last_error':'history_gap' if gap else ''}
            if gap:error='history_gap'
            continue
        state,new_events=evaluate_tracking(signal,old,contiguous,int(now),TIMEFRAME_SECONDS)
        if state['status'] not in TERMINAL_STATES:
            state['last_error']='history_gap' if gap else ''
            if gap:error='history_gap'
        state['exact_source']=1
        state['provider']=expected_source['provider']
        if variant==TWO:
            new_events=[e for e in new_events if e['event_type']!='TP3']
        result[variant]=state;events[variant]=new_events
    return result,events,error


def qualify_pair(plan,states):
    qualified={}
    for key in VARIANTS:
        state=states.get(key) or {}
        row={**plan,**state,'tracking_status':state.get('status'),'tracking_protocol':plan.get('tracking_protocol')}
        qualified[key]=qualify_closed_outcome(row)
    reasons=sorted({reason for q in qualified.values() for reason in q['exclusion_reasons']})
    return {'eligible':all(q['eligible'] for q in qualified.values()),'reasons':reasons,
            'net_r':{key:q['net_r'] for key,q in qualified.items()}}


def historical_pair(row):
    """Counterfactual from qualified recorded events, not a fresh OHLC Backtest."""
    validate_plan(row)
    qualified=qualify_closed_outcome(row)
    if not qualified['eligible']:
        raise ValueError(qualified['exclusion_reason'] or 'ineligible_history')
    observed=_number(row.get('observed_at',row.get('tracking_observed_at')))
    seconds=TIMEFRAME_SECONDS[row['timeframe']]
    first=_number(row.get('first_eligible_open'))
    entry_time=parse_utc_timestamp(row.get('entry_hit_at'))
    closed_time=parse_utc_timestamp(row.get('closed_at'))
    if observed<=0 or first!=(int(observed)//seconds+1)*seconds or entry_time!=first or closed_time<entry_time:
        raise ValueError('unverified_entry_timing')
    previous=entry_time
    for n in range(1,int(row['target_stage'])+1):
        hit=parse_utc_timestamp(row.get(f'tp{n}_hit_at'))
        if not previous<=hit<=closed_time:
            raise ValueError('unverified_target_timing')
        previous=hit
    policy=row.get('policy_snapshot') or {}
    if policy.get('partial_exit_weights')!=[.4,.35,.25]:
        raise ValueError('unknown_exit_weights')
    original={key:row.get(key) for key in ('status','target_stage','entry_fill','entry_hit_at','tp1_hit_at',
        'tp2_hit_at','tp3_hit_at','closed_at','exit_price','gross_r','result','bars_held','last_candle_time',
        'max_hold_bars','provider','exact_source','ambiguous','close_reason')}
    original['status']=row['tracking_status']
    two=dict(original)
    if int(row['target_stage'])>=2:
        if not row.get('tp2_hit_at'):
            raise ValueError('missing_tp2_event')
        fill=float(row['entry_fill']);risk=abs(fill-float(row['stop']));direction=1 if row['side']=='LONG' else -1
        gross=direction*(.4*(float(row['tp1'])-fill)+.6*(float(row['tp2'])-fill))/risk
        two.update(status='TARGET_COMPLETE',target_stage=3,gross_r=gross,exit_price=row['tp2'],
                   closed_at=row['tp2_hit_at'],close_reason='tp2_hit',result='WIN' if gross>0 else 'LOSS')
    return {TWO:two,THREE:original}


def _metrics(rows):
    rows=sorted(rows,key=lambda row:(parse_utc_timestamp(row[0]),row[1]))
    returns=[row[2] for row in rows]
    equity=peak=drawdown=0.
    for value in returns:
        equity+=value;peak=max(peak,equity);drawdown=max(drawdown,peak-equity)
    positive=sum(max(v,0) for v in returns);negative=sum(max(-v,0) for v in returns)
    return {'n':len(returns),'wins':sum(v>1e-9 for v in returns),'losses':sum(v<-1e-9 for v in returns),
            'net_r':round(sum(returns),6),'expectancy_r':round(statistics.mean(returns),6) if returns else None,
            'max_drawdown_r':round(drawdown,6) if returns else None,
            'win_rate':round(100*sum(v>1e-9 for v in returns)/len(returns),3) if returns else None,
            'profit_factor':round(positive/negative,6) if negative>1e-12 else None}


def paired_metrics(records):
    values={key:[] for key in VARIANTS};deltas=[];exclusions={};reversals=0
    for record in records:
        plan,states=record['plan'],record['states'];quality=qualify_pair(plan,states)
        if not quality['eligible']:
            reason=quality['reasons'][0] if quality['reasons'] else 'unqualified_pair'
            exclusions[reason]=exclusions.get(reason,0)+1
            continue
        delta=quality['net_r'][TWO]-quality['net_r'][THREE];deltas.append(delta)
        reversals+=int(int(states[THREE].get('target_stage') or 0)>=2 and delta>1e-9)
        for key in VARIANTS:
            values[key].append((states[key].get('closed_at'),record['id'],quality['net_r'][key]))
    variants={key:{**_metrics(rows),'tp2_then_reversal_n':reversals} for key,rows in values.items()}
    return {'paired_eligible_n':len(deltas),'sample_sufficient':len(deltas)>=MIN_PAIRS,
            'exclusions':exclusions,'variants':variants,'tp2_then_reversal_n':reversals,
            'paired_mean_delta_r':round(statistics.mean(deltas),6) if deltas else None,
            'paired_delta_ci95':None,'preferred_variant':None,
            'automatic_promotion':False,'statistical_superiority_established':False}
