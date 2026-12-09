"""Known OANDA candle gaps for the site's standard currency and metal pairs."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from market_feeds import interval_for


_NEW_YORK = ZoneInfo('America/New_York')
_CURRENCIES = frozenset({'AUD', 'CAD', 'CHF', 'EUR', 'GBP', 'JPY', 'NZD', 'USD'})
_CLOSE = time(16, 59)
_FX_REOPEN = time(17, 5)
_METAL_REOPEN = time(18, 5)


def _reopen_time(provider, symbol):
    # Twelve Data Forex v2 publishes through weekends. OANDA's division and
    # instrument matter, so never apply its FX hours to an unknown ticker.
    if provider != 'OANDA':
        return None
    ticker = str(symbol or '').upper().split(':')[-1]
    if ticker in {'XAUUSD', 'XAGUSD'}:
        return _METAL_REOPEN
    if len(ticker) == 6 and ticker[:3] in _CURRENCIES and ticker[3:] in _CURRENCIES:
        return _FX_REOPEN
    return None


def _closed_until(timestamp, reopen):
    # OANDA standard hours in local New York time, including its weekly and
    # daily scheduled pauses. Unexpected closures still require source data.
    local = datetime.fromtimestamp(timestamp, _NEW_YORK)
    day, hour = local.weekday(), local.time()
    if day == 5 or (day == 4 and hour >= _CLOSE):
        target = local.date() + timedelta(days=6 - day)
    elif (day == 6 and hour < reopen) or (day <= 3 and _CLOSE <= hour < reopen):
        target = local.date()
    else:
        return timestamp
    return int(datetime.combine(target, reopen, _NEW_YORK).timestamp())


def next_scheduled_open(provider, symbol, start, seconds):
    """First bucket whose required child bars can exist on the same feed."""
    reopen = _reopen_time(provider, symbol)
    if reopen is None or not 60 <= seconds <= 86_400 or seconds % 60:
        return start
    source, _ = interval_for('OANDA', seconds)
    expected = start
    while True:
        closed_until = _closed_until(expected, reopen)
        if expected + seconds <= closed_until:
            expected += (closed_until - expected) // seconds * seconds
        elif source < seconds and any(
                part + source <= _closed_until(part, reopen)
                for part in range(expected, expected + seconds, source)):
            # Chart aggregation drops the whole bucket if any constituent is
            # absent. Prove that constituent falls wholly inside the session gap.
            expected += seconds
        else:
            return expected
