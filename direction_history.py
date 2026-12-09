"""Bounded, exact-source archive extension for the direction model only."""
from trade_archive import source_context, validate_closed_bars, data_fingerprint
from timeframes import TIMEFRAME_SECONDS


def model_history(confirmed, context, archive, *, maximum_bars=5000, now=None):
    if type(maximum_bars) is not int or not 350<=maximum_bars<=5000:
        raise ValueError('invalid_direction_history_limit')
    base=list(confirmed[-maximum_bars:])
    meta={'revision':'exact_archive_direction_history_v36','archive_used':False,
          'maximum_bars':maximum_bars,'received_bars':len(base),'entry_authority':False}
    if not base:return base,{**meta,'reason':'no_confirmed_history'}
    try:
        canonical=source_context(context)
        base=validate_closed_bars(base,canonical,now=now)
        if any(b['time']-a['time']<=0 for a,b in zip(base,base[1:])):
            raise ValueError('nonchronological_direction_history')
        end=base[-1]['time']+TIMEFRAME_SECONDS[canonical['timeframe']]
        start=end-maximum_bars*TIMEFRAME_SECONDS[canonical['timeframe']]
        older=archive.read(canonical,start=start,end=end)
        older=validate_closed_bars(older,canonical,now=end)
        if any(b['time']-a['time']<=0 for a,b in zip(older,older[1:])):
            raise ValueError('nonchronological_direction_archive')
        # Exact newly fetched observations win over archived revisions. Do not
        # extend the authoritative endpoint or replace its current closed bar.
        merged={b['time']:b for b in older if start<=b['time']<end}
        merged.update({b['time']:b for b in base})
        output=sorted(merged.values(),key=lambda b:b['time'])[-maximum_bars:]
        if output[-1]!=base[-1]:raise ValueError('direction_endpoint_changed')
        return output,{**meta,'archive_used':len(output)>len(base),'received_bars':len(output),
            'reason':'exact_archive_extended' if len(output)>len(base) else 'confirmed_history_only',
            'source_id':canonical['source_id'],'last_closed_time':output[-1]['time'],
            'input_fingerprint':data_fingerprint(output)}
    except Exception:
        # An unavailable archive cannot disable an otherwise usable live feed.
        # Never convert an archive error into trust or an alternative provider.
        return list(confirmed[-maximum_bars:]),{**meta,'reason':'exact_archive_unavailable'}
