"""Publication tracking requires uninterrupted bars; frozen research stays intact.

The original evaluator remains byte-for-byte compatible with its v51 research
receipt. This production wrapper feeds only a contiguous observed prefix, then
pauses an unresolved active position rather than inferring an unseen outcome.
"""
import json
import re

from entry_execution_quality import REVISION as ENTRY_QUALITY_REVISION, assess_entry_quality
from market_feeds import CRYPTO_VENUES, NAMES, instrument
from market_sessions import next_scheduled_open
from trade_tracker import (
    ACTIVE_STATES, _event, _finite_price, evaluate_tracking, parse_utc_timestamp, sql_time, timeframe_seconds,
)

UNVERIFIED_ENTRY = 'ENTRY_UNVERIFIED'


def _mapping(value):
    if isinstance(value, dict):
        return value
    try:
        result = json.loads(value)
    except (ValueError, TypeError):
        return {}
    return result if isinstance(result, dict) else {}


def bind_tracking_source(signal, source):
    """Canonical identity of an existing direct feed; never infer a source revision."""
    source = _mapping(source)
    symbol = str(signal.get('source_symbol') or signal.get('symbol') or '').upper()
    frame = str(signal.get('timeframe') or '')
    venue = str(signal.get('data_provider') or '')
    source_id = source.get('source_id')
    if (source.get('symbol') != symbol or source.get('timeframe') != frame
            or source.get('provider') != venue or venue not in NAMES or not isinstance(source_id, str)
            or not re.fullmatch(r'[a-f0-9]{64}', source_id)
            or signal.get('source_id') and signal['source_id'] != source_id):
        return None
    try:
        _, ticker, _, _, crypto = instrument(symbol)
    except ValueError:
        return None
    if crypto != (venue in CRYPTO_VENUES):
        return None
    market = 'spot' if crypto else 'provider_reference'
    contract = 'spot' if crypto else 'provider_instrument'
    for key, value in (('market_type', market), ('contract_type', contract), ('instrument', ticker)):
        if key in source and source[key] != value:
            return None
    return {'symbol': symbol, 'timeframe': frame, 'provider': venue, 'source_id': source_id,
            'market_type': market, 'contract_type': contract, 'instrument': ticker}


def recorded_tracking_source(signal):
    """Read an immutable source receipt, including source-bound pre-upgrade plans."""
    payload = _mapping(signal.get('ai_payload'))
    if 'tracking_source' in payload:
        return bind_tracking_source(signal, payload['tracking_source'])
    legacy = _mapping(_mapping(payload.get('setup_trigger')).get('binding'))
    if legacy.get('data_exact') is True:
        return bind_tracking_source(signal, legacy)
    return None


def tracking_source_matches(source, snapshot):
    return bool(source and snapshot.get('usable_for_signal') is True
                and snapshot.get('history_source_id') == source['source_id']
                and snapshot.get('provider_key') == source['provider']
                and snapshot.get('symbol') == source['symbol']
                and snapshot.get('timeframe') == source['timeframe']
                and snapshot.get('instrument') == source['instrument'])


def observed_entry_window(signal, old_state, result, now_timestamp):
    """Record an elapsed entry window without mistaking missing data for no fill."""
    expiry = parse_utc_timestamp(signal.get('expires_at'))
    old_status = (old_state or {}).get('status', 'PENDING_ENTRY')
    if (old_status in {'PENDING_ENTRY', UNVERIFIED_ENTRY} and result.get('status') == 'PENDING_ENTRY'
            and not result.get('entry_fill') and expiry and now_timestamp >= expiry):
        return {**result, 'status': UNVERIFIED_ENTRY,
                'last_error': result.get('last_error') or 'entry_history_unavailable',
                'close_reason': 'entry_window_elapsed_data_unverified'}
    return result


def _validate_bound_entry(signal, state, prefix, now_timestamp, timeframe_map):
    if (_mapping(signal.get('ai_payload')).get('tracking_entry_policy') != ENTRY_QUALITY_REVISION
            or state.get('status', 'PENDING_ENTRY') != 'PENDING_ENTRY'):
        return None
    first = int(signal['tracking_expected_first_open'])
    expiry = parse_utc_timestamp(signal.get('expires_at'))
    if expiry and first >= expiry and now_timestamp >= expiry:
        initial, _ = evaluate_tracking(signal, state, [], now_timestamp, timeframe_map)
        initial.update(status='EXPIRED', closed_at=sql_time(expiry), result='NO_TRADE',
                       close_reason='entry_window_expired', last_error='')
        return initial, [_event('EXPIRED', expiry, _finite_price(signal['entry']), 'The entry window expired.')]
    if not prefix or int(prefix[0]['time']) != first:
        return None
    opening = _finite_price(prefix[0]['open'])
    quality = assess_entry_quality(signal, opening, signal.get('round_trip_cost_bps'))
    if quality['passed']:
        return None
    initial, _ = evaluate_tracking(signal, state, [], now_timestamp, timeframe_map)
    initial.update(status='INVALIDATED', closed_at=sql_time(first), result='NO_TRADE',
                   close_reason=quality['reason'], last_candle_time=first, last_error='')
    return initial, [_event('INVALIDATED', first, opening, quality['reason'])]


def _evaluate_observed_open_order(signal, tracking, candles, now_timestamp, timeframe_map):
    """Apply known opening-price ordering while keeping the frozen evaluator intact."""
    if not candles:
        return evaluate_tracking(signal, tracking, candles, now_timestamp, timeframe_map)
    direction = 1 if str(signal['side']).upper() == 'LONG' else -1
    stop = _finite_price(signal['stop'])
    targets = tuple(_finite_price(signal[key]) for key in ('tp1', 'tp2', 'tp3'))
    state, events, block_start = tracking, [], 0

    def advance(block):
        nonlocal state
        state, emitted = evaluate_tracking(signal, state, block, now_timestamp, timeframe_map)
        events.extend(emitted)

    for index, bar in enumerate(candles):
        opening = _finite_price(bar['open'])
        favorable = _finite_price(bar['high' if direction == 1 else 'low'])
        adverse = _finite_price(bar['low' if direction == 1 else 'high'])
        # Bars that cannot contain both a stop and a target already have a
        # unique legacy outcome. Evaluate contiguous runs of them together.
        inside_zone = direction * (opening - stop) > 0 and direction * (opening - targets[0]) < 0
        if direction * (adverse - stop) > 0 or direction * (favorable - targets[0]) < 0 or inside_zone:
            continue
        if block_start < index:
            advance(candles[block_start:index])
        if state.get('status') in {'OPEN', 'PARTIAL'}:
            if direction * (opening - stop) <= 0 or direction * (opening - targets[-1]) >= 0:
                # Open alone proves the trade ended before later intrabar prices.
                advance([{**bar, 'high': opening, 'low': opening, 'close': opening}])
            else:
                stage = int(state.get('target_stage') or 0)
                while stage < len(targets) and direction * (opening - targets[stage]) >= 0:
                    stamp = int(bar['time'])
                    stage += 1
                    state = {**state, 'target_stage': stage, f'tp{stage}_hit_at': sql_time(stamp)}
                    events.append(_event(f'TP{stage}', stamp, targets[stage - 1],
                                         f'هدف {stage} در قیمت بازشدن کندل محقق شد.'))
                advance([bar])
        elif state.get('status', 'PENDING_ENTRY') == 'PENDING_ENTRY':
            advance([bar])
        if state['status'] not in ACTIVE_STATES:
            return state, events
        block_start = index + 1
    if block_start < len(candles):
        advance(candles[block_start:])
    return state, events


def evaluate_observed_tracking(signal, tracking, candles, now_timestamp, timeframe_map):
    first=int(signal.get('tracking_expected_first_open') or 0)
    if first<=0:
        return evaluate_tracking(signal,tracking,candles,now_timestamp,timeframe_map)
    state=dict(tracking or {})
    status=state.get('status','PENDING_ENTRY')
    if status not in {'PENDING_ENTRY','OPEN','PARTIAL'}:
        return evaluate_tracking(signal,tracking,candles,now_timestamp,timeframe_map)
    seconds=timeframe_seconds(signal.get('timeframe','5'),timeframe_map)
    last=int(state.get('last_candle_time') or 0)
    expected=last+seconds if status in {'OPEN','PARTIAL'} and last else first
    provider=signal.get('data_provider') or state.get('provider')
    symbol=signal.get('source_symbol') or signal.get('symbol')

    def scheduled(stamp):
        return next_scheduled_open(str(provider or '').upper(),symbol,stamp,seconds)

    bars=sorted((dict(bar) for bar in candles if int(bar.get('time',0))>=int(signal.get('signal_time')or 0)
                 and int(bar.get('time',0))>=last),key=lambda bar:int(bar['time']))
    if status=='PENDING_ENTRY':
        next_bar=scheduled(first)
        if bars:
            observed=int(bars[0]['time'])
            if observed>=first and (observed-first)%seconds==0:
                next_bar=min(next_bar,observed)
        if first<next_bar:
            signal={**signal,'signal_time':next_bar,'tracking_expected_first_open':next_bar}
            expected=next_bar
    prefix=[];gap=False
    for bar in bars:
        stamp=int(bar['time'])
        if stamp==last and last:
            prefix.append(bar);continue
        if stamp<expected:
            continue
        if stamp!=expected and ((stamp-expected)%seconds or stamp>scheduled(expected)):
            gap=True;break
        prefix.append(bar);expected=stamp+seconds
    if state.get('last_error')=='tracking_history_unavailable' and any(int(b['time'])>last for b in prefix):
        state['last_error']=''
    blocked = _validate_bound_entry(signal, state, prefix, now_timestamp, timeframe_map)
    if blocked is not None:
        return blocked
    result,events=_evaluate_observed_open_order(signal,state,prefix,now_timestamp,timeframe_map)
    if result['status'] in {'OPEN','PARTIAL'}:
        latest=int(result.get('last_candle_time')or 0)
        # A feed may return only the previously seen candle, or stop after a
        # contiguous but stale prefix. Neither proves the later closed bars.
        missing_closed=latest and int(now_timestamp)>=scheduled(latest+seconds)+seconds
        if (gap or missing_closed) and not result.get('last_error'):
            result['last_error']='tracking_history_unavailable'
    return result,events
