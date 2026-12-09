"""Closed-bar structural stops. Never pull a stop inside structure to fit a cap."""
import math
from statistics import median
STOP_POLICY_VERSION='structure_buffer_v3'


def structural_stops(entry,atr,candles,long_ref,short_ref,min_atr,max_atr,cost_bps,
                     *,lookback_bars=8,long_reference_info=None,short_reference_info=None):
    values=(entry,atr,min_atr,max_atr,cost_bps)
    if not all(math.isfinite(float(v)) for v in values) or entry<=0 or atr<=0 or not 0<min_atr<=max_atr or cost_bps<0:
        raise ValueError('invalid_stop_inputs')
    if isinstance(lookback_bars,bool) or not isinstance(lookback_bars,int) or lookback_bars<1:
        raise ValueError('invalid_stop_lookback')
    recent=candles[-lookback_bars:]
    if not recent:raise ValueError('missing_stop_candles')
    lows=[float(c['low']) for c in recent];highs=[float(c['high']) for c in recent]
    wicks=[max(min(float(c['open']),float(c['close']))-float(c['low']),float(c['high'])-max(float(c['open']),float(c['close'])),0) for c in recent]
    # Cost is a conservative proxy, not a measured broker spread.
    buffer=max(.35*atr,min(.7*atr,.75*median(wicks)),entry*cost_bps/10000)
    long_refs=[x for x in [long_ref,min(lows)] if x is not None and math.isfinite(x) and 0<x<entry]
    short_refs=[x for x in [short_ref,max(highs)] if x is not None and math.isfinite(x) and x>entry]
    long_anchor=min(long_refs) if long_refs else entry
    short_anchor=max(short_refs) if short_refs else entry
    long_stop=min(entry-min_atr*atr,long_anchor-buffer)
    short_stop=max(entry+min_atr*atr,short_anchor+buffer)
    def detail(side,anchor,stop,external,reference_info):
        distance=abs(entry-stop)
        key='low' if side=='LONG' else 'high'
        # Prefer the most recent equal extreme so its recorded age is exact.
        extreme_index=(min if side=='LONG' else max)(range(len(recent)),
            key=lambda index:(float(recent[index][key]),-index) if side=='LONG' else (float(recent[index][key]),index))
        extreme=recent[extreme_index]
        info=dict(reference_info or {})
        external_selected=external is not None and anchor==external
        kind=info.get('kind','structural_reference') if external_selected else 'local_extreme'
        reference_open=info.get('pivot_open_time') if external_selected else extreme.get('time')
        reference_age=info.get('pivot_age_bars') if external_selected else len(recent)-1-extreme_index
        return {'policy':STOP_POLICY_VERSION,'side':side,'reference':anchor,'buffer':buffer,
                'stop':stop,'distance_atr':distance/atr,'max_distance_atr':max_atr,
                'within_limit':stop>0 and distance<=max_atr*atr+atr*1e-9,
                'cost_proxy_bps':cost_bps,'uses_closed_bars':True,
                'entry_atr':atr,'local_window_bars':lookback_bars,
                'local_window_observed_bars':len(recent),
                'local_window_start_open_time':recent[0].get('time'),
                'local_window_end_open_time':recent[-1].get('time'),
                'reference_kind':kind,'reference_open_time':reference_open,
                'reference_age_bars':reference_age,
                'reference_event_open_time':info.get('event_open_time') if external_selected else extreme.get('time'),
                'reference_event_age_bars':info.get('event_age_bars') if external_selected else len(recent)-1-extreme_index,
                'external_reference':info if external is not None else None,
                'rejected_references':info.get('rejected_references',[]),
                'local_extreme':{'price':float(extreme[key]),'open_time':extreme.get('time'),
                                 'age_bars':len(recent)-1-extreme_index}}
    return (detail('LONG',long_anchor,long_stop,long_ref,long_reference_info),
            detail('SHORT',short_anchor,short_stop,short_ref,short_reference_info))
