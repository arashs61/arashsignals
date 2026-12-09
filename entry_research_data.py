"""Publication-latency-aware labels for the entry-model comparison only.

The original candidate's closed-prefix features and immutable prices remain
fixed. Its label enters one bar later, matching the first executable Open after
a normal server receipt. This creates new research records, never edits old
tracking results or the existing active model's training contract.
"""
from bisect import bisect_left
import copy
import math

from timeframes import TIMEFRAME_SECONDS
from trade_archive import validate_closed_bars
from trade_outcome_model import _context, _number

REVISION='entry_labels_one_bar_publication_delay_v51'
EXECUTION_DELAY_BARS=1
MAX_RECORDS=64000


def delayed_entry_records(records,candles,*,context,round_trip_cost_bps,as_of):
    from trade_research import label_candidate
    context=_context(context)
    cost=_number(round_trip_cost_bps)
    if not 0<=cost<=600:raise ValueError('entry_delayed_cost_invalid')
    if not isinstance(records,(list,tuple)) or len(records)>MAX_RECORDS:raise ValueError('entry_delayed_record_limit')
    if not isinstance(candles,(list,tuple)) or len(candles)>MAX_RECORDS:raise ValueError('entry_delayed_bar_limit')
    bars=validate_closed_bars(candles,context,now=as_of)
    stamps=[b['time'] for b in bars]
    if stamps!=sorted(set(stamps)):raise ValueError('entry_delayed_history_unordered')
    seconds=TIMEFRAME_SECONDS[context['timeframe']];output=[];seen=set()
    for raw in records:
        if raw.get('label_revision')==REVISION or 'publication_delay_bars' in raw:
            raise ValueError('entry_delayed_already_applied')
        if _context(raw.get('context'))!=context:raise ValueError('entry_delayed_context_mismatch')
        if raw.get('id') in seen:raise ValueError('entry_delayed_duplicate_record')
        seen.add(raw.get('id'))
        feature_cutoff=raw.get('decision_time');candidate=copy.deepcopy(raw.get('candidate') or {})
        if (type(feature_cutoff) is not int or feature_cutoff<=0
                or candidate.get('signal_time')!=feature_cutoff
                or candidate.get('symbol')!=context['symbol'] or candidate.get('timeframe')!=context['timeframe']
                or not math.isclose(_number(candidate.get('round_trip_cost_bps')),cost,rel_tol=0,abs_tol=1e-10)
                or type(candidate.get('max_hold_bars')) is not int or not 1<=candidate['max_hold_bars']<=1200):
            raise ValueError('entry_delayed_original_binding_invalid')
        execution=feature_cutoff+seconds*EXECUTION_DELAY_BARS
        candidate['signal_time']=execution
        start=bisect_left(stamps,execution)
        row=label_candidate(candidate,bars[start:start+candidate['max_hold_bars']],context=context,
            round_trip_cost_bps=cost,as_of=as_of,features=copy.deepcopy(raw.get('features')),
            history_gap=raw.get('exclusion_reason')=='decision_history_gap')
        row.update(feature_cutoff=feature_cutoff,publication_delay_bars=EXECUTION_DELAY_BARS,
                   original_candidate_id=raw['id'],label_revision=REVISION)
        output.append(row)
    return output
