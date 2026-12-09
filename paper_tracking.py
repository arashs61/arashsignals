"""Prospective publication timing for the site's original PAPER tracker.

Old tracking rows remain intact. Only a newly inserted signal gets a timing
contract; upgrading or reading an old plan never invents historical proof.
"""
import math

from signal_engine import closed_candles
from trade_tracker import parse_utc_timestamp

PROTOCOL = 'observed_closed_bars_v1'


def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS signal_tracking_protocols(
      signal_id INTEGER PRIMARY KEY,protocol TEXT NOT NULL,
      observed_at REAL NOT NULL,first_eligible_open INTEGER NOT NULL)''')


def register(con, signal_id, seconds, observed_at):
    observed_at = float(observed_at)
    if seconds <= 0 or not math.isfinite(observed_at) or observed_at <= 0:
        raise ValueError('invalid_observation_time')
    first = (int(observed_at) // seconds + 1) * seconds
    con.execute('INSERT OR IGNORE INTO signal_tracking_protocols VALUES(?,?,?,?)',
                (signal_id, PROTOCOL, observed_at, first))


def tracking_inputs(signal, candles, now, timeframe_map):
    """Never fill at an open preceding publication or settle a forming bar."""
    adjusted = dict(signal)
    seconds = timeframe_map[signal['timeframe']]
    observed = max(float(signal.get('tracking_observed_at') or 0),
                   parse_utc_timestamp(signal.get('created_at')),
                   float(signal.get('signal_time') or 0))
    if observed <= 0:
        return adjusted, []
    first = max(int(signal.get('first_eligible_open') or 0),
                (int(observed) // seconds + 1) * seconds)
    # Existing OPEN/PARTIAL legacy fills are not rewritten. They remain
    # explicitly outside verified metrics; only future closed bars advance them.
    adjusted['signal_time'] = first
    # This is an execution-history requirement, not a replacement entry price.
    # A truncated or failed feed must not silently choose a later opening bar.
    adjusted['tracking_expected_first_open'] = first
    return adjusted, closed_candles(candles, signal['timeframe'], now)
