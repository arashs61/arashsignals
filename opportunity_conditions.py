"""Read the market evidence of an opportunity without requesting another feed."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import time
from urllib.parse import parse_qs

from market_feeds import NAMES, history_source_id
from opportunity_watch import SYMBOL, reason_code
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS
from trade_archive import validate_closed_bars


PATH = "/api/opportunities/conditions"
PERIOD = 14
MAX_BARS = 150


@contextmanager
def _read_only(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as connection:
        yield connection


def _timestamp(value):
    return value if type(value) in (int, float) and 0 < value <= 1e15 else None


def _wilder(values):
    average = sum(values[:PERIOD]) / PERIOD
    yield average
    for value in values[PERIOD:]:
        average += (value - average) / PERIOD
        yield average


def _metrics(candles):
    gains, losses, plus_dm, minus_dm, ranges = [], [], [], [], []
    for previous, bar in zip(candles, candles[1:]):
        change = bar["close"] - previous["close"]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))
        up = bar["high"] - previous["high"]
        down = previous["low"] - bar["low"]
        plus_dm.append(up if up > down and up > 0 else 0)
        minus_dm.append(down if down > up and down > 0 else 0)
        ranges.append(max(bar["high"] - bar["low"], abs(bar["high"] - previous["close"]),
                          abs(bar["low"] - previous["close"])))

    gain = list(_wilder(gains))[-1]
    loss = list(_wilder(losses))[-1]
    rsi = 100 * gain / (gain + loss) if gain + loss else 50.0
    dx = []
    for tr, plus, minus in zip(_wilder(ranges), _wilder(plus_dm), _wilder(minus_dm)):
        plus_di = 100 * plus / tr if tr else 0.0
        minus_di = 100 * minus / tr if tr else 0.0
        total = plus_di + minus_di
        dx.append(100 * abs(plus_di - minus_di) / total if total else 0.0)
    adx = list(_wilder(dx))[-1]
    # ADX measures strength. The directional indices supply the direction.
    trend = "neutral"
    if adx >= 20 and plus_di != minus_di:
        trend = "bullish" if plus_di > minus_di else "bearish"
    return {"rsi14": round(rsi, 2), "adx14": round(adx, 2), "trend": trend}


def _archived_candles(archive, context, anchor, seconds, now):
    if not Path(archive.path).is_file():
        return []
    identity, context = archive._identity(context)
    with _read_only(archive.path) as con:
        records = con.execute(
            """SELECT payload FROM bars WHERE dataset_id=? AND time BETWEEN ? AND ?
               ORDER BY time DESC LIMIT ?""",
            (identity, anchor - (MAX_BARS - 1) * seconds, anchor, MAX_BARS),
        ).fetchall()

    # Start with exactly the candle the engine checked. Older isolated candles
    # cannot bridge a gap or substitute for the anchor.
    tail = []
    for index, (encoded,) in enumerate(records):
        try:
            bar = json.loads(encoded)
            if bar["time"] != anchor - index * seconds:
                break
            tail.append(bar)
        except (ValueError, KeyError, TypeError):
            break
    if len(tail) < 2 * PERIOD:
        return []
    try:
        return validate_closed_bars(tail[::-1], context, now=now)
    except ValueError:
        return []


def payload(core, symbol, timeframe, *, now=None):
    """Project a single stored market snapshot and its exact candle prefix."""
    now = time.time() if now is None else now
    result = {
        "symbol": symbol, "timeframe": timeframe, "state": "no_data",
        "provider_key": None, "trend": None, "rsi14": None, "adx14": None,
        "closed_at": None, "checked_at": None, "reason": None,
    }
    context_key = core.recommendation_context()
    with _read_only(core.DB_PATH) as con:
        snap = con.execute(
            """SELECT checked_at,status_json FROM analysis_snapshots
               WHERE symbol=? AND timeframe=? AND context_key=?""",
            (symbol, timeframe, context_key),
        ).fetchone()
    if snap is None:
        return result

    checked = _timestamp(snap[0])
    try:
        status = json.loads(snap[1])
    except (ValueError, TypeError):
        return result
    if not isinstance(status, dict) or checked is None or checked > now:
        return result
    result.update(checked_at=checked, reason=reason_code(status.get("reason")))
    provider = status.get("provider_key")
    anchor = _timestamp(status.get("last_closed_time"))
    if (status.get("exact") is not True or status.get("sources_consistent") is not True
            or not isinstance(provider, str) or provider not in NAMES or anchor is None
            or anchor != int(anchor)):
        return result

    seconds = TIMEFRAME_SECONDS[timeframe]
    closed_at = int(anchor) + seconds
    if closed_at > checked:
        return result
    result.update(closed_at=closed_at, provider_key=provider)
    if now - closed_at > max(900, 3 * seconds):
        return result
    expected_source = history_source_id(symbol, timeframe, provider, core.get_market_data_config())
    source_id = status.get("source_id")
    # Technical preflight has no saved source ID. Its matching configuration
    # key and trusted provider still identify the exact archive dataset.
    if source_id is None and status.get("analysis_scope") == "technical_preflight":
        if core.recommendation_context() != context_key:
            return result
    elif source_id != expected_source:
        return result
    context = {"symbol": symbol, "timeframe": timeframe, "provider": provider,
               "source_id": expected_source}
    candles = _archived_candles(core.TRADE_MODELS.archive, context, int(anchor), seconds, now)
    if not candles:
        return result
    current = now < closed_at + seconds and now - checked <= min(150, 3 * seconds)
    result.update(state="ready" if current else "stale", **_metrics(candles))
    return result


class OpportunityConditionsApplication:
    def __init__(self, application, core):
        self.application = application
        self.core = core

    def __call__(self, environ, start_response):
        if environ.get("PATH_INFO") != PATH or environ.get("REQUEST_METHOD", "GET") != "GET":
            return self.application(environ, start_response)

        def respond(body, status=200):
            return self.core.json_response(
                start_response, body, status, headers=[("Cache-Control", "no-store")])

        try:
            if not self.core.current_user(environ):
                return respond({"error": "unauthorized"}, 401)
            raw_query = environ.get("QUERY_STRING", "")
            if len(raw_query) > 250:
                return respond({"error": "invalid_market_context"}, 400)
            query = parse_qs(raw_query, keep_blank_values=True, max_num_fields=2)
            if set(query) != {"symbol", "timeframe"} or any(len(values) != 1 for values in query.values()):
                return respond({"error": "invalid_market_context"}, 400)
            symbol, timeframe = query["symbol"][0], query["timeframe"][0]
            if not SYMBOL.fullmatch(symbol) or timeframe not in SIGNAL_TIMEFRAMES:
                return respond({"error": "invalid_market_context"}, 400)
        except ValueError:
            return respond({"error": "invalid_market_context"}, 400)
        except sqlite3.Error:
            return respond({"error": "conditions_unavailable"}, 503)

        try:
            return respond(payload(self.core, symbol, timeframe))
        except (sqlite3.Error, OSError):
            return respond({"error": "conditions_unavailable"}, 503)

