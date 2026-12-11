"""Summarize a cTrader quote CSV without loading an account or changing site settings."""
import argparse
import csv
from datetime import datetime, timedelta
import io
import json
import math
from pathlib import Path
from statistics import median


COLUMNS = ('time_utc', 'broker', 'symbol', 'environment', 'bid', 'ask')


def read_capture(payload, *, max_bytes, max_samples=None):
    if not isinstance(payload, bytes) or len(payload) > max_bytes:
        raise ValueError('quote CSV is too large')
    samples = []
    identity = last = None
    with io.StringIO(payload.decode('utf-8-sig'), newline='') as source:
        rows = csv.DictReader(source, strict=True)
        if tuple(rows.fieldnames or ()) != COLUMNS:
            raise ValueError('invalid quote CSV columns')
        for line, row in enumerate(rows, 2):
            try:
                broker, symbol, environment = (row[key] for key in COLUMNS[1:4])
                current = (broker, symbol, environment)
                stamp = datetime.fromisoformat(row['time_utc'])
                bid, ask = float(row['bid']), float(row['ask'])
                if (None in row or not broker or not symbol or environment not in {'demo', 'live'}
                        or stamp.utcoffset() != timedelta(0)
                        or not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask)):
                    raise ValueError()
                if identity is not None and (current != identity or stamp <= last):
                    raise ValueError()
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f'invalid or mixed quote at CSV line {line}') from exc
            if max_samples is not None and len(samples) >= max_samples:
                raise ValueError('quote CSV has too many samples')
            identity = current
            last = stamp
            samples.append((stamp, bid, ask))
    if not samples:
        raise ValueError('CSV contains no captured quotes')
    return identity, samples


def spread_bps(bid, ask):
    distance = ask - bid
    return distance / (bid + distance / 2) * 10000


def summarize(path):
    limit = 16 * 1024 * 1024
    with Path(path).open('rb') as source:
        identity, quotes = read_capture(source.read(limit + 1), max_bytes=limit)
    samples = [spread_bps(bid, ask) for _, bid, ask in quotes]
    samples.sort()
    broker, symbol, environment = identity
    return {
        'broker': broker, 'symbol': symbol, 'environment': environment,
        'first_utc': quotes[0][0].isoformat(), 'last_utc': quotes[-1][0].isoformat(),
        'samples': len(samples), 'quote_spread_median_bps': round(median(samples), 4),
        'quote_spread_p90_bps': round(samples[math.ceil(len(samples) * .90) - 1], 4),
        'quote_spread_max_bps': round(samples[-1], 4), 'actual_execution_observed': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path, help='CSV written by ArashQuoteCapture')
    args = parser.parse_args()
    try:
        print(json.dumps(summarize(args.csv), ensure_ascii=False, indent=2))
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
