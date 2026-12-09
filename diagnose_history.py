"""Read-only history probe using the same saved feeds and loader as backtests.

Does not train models, place orders, change settings, or print keys/URLs.
The probe requests market history and consumes the provider's normal quota.
"""
import argparse
import json

from market_feeds import TIMEFRAMES, instrument
from market_history import HistoryError, history_error_code, load_history_bundle


def collect_report(symbol, timeframe, bars, config, *, build, frames, loader=load_history_bundle):
    result = {'build': build, 'symbol': symbol, 'timeframe': timeframe,
              'requested_test_bars': bars, 'required_frames': [timeframe, *frames]}
    try:
        bundle = loader(symbol, timeframe, bars, *frames, config, use_ml=True)
    except HistoryError as exc:
        # HistoryError details are bounded, allowlisted metadata from our loader;
        # no exception body, network URL, provider config or candle list is added.
        result.update(status='history_failed', error=str(exc), details=exc.details)
    except Exception as exc:
        result.update(status='history_failed', error=history_error_code(exc))
    else:
        result.update(status='history_ready', details=bundle['details'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--symbol', default='OANDA:XAUUSD')
    parser.add_argument('--timeframe', choices=tuple(TIMEFRAMES), default='30')
    parser.add_argument('--bars', type=int, choices=(500, 1000, 2000, 3000), default=1000)
    args = parser.parse_args()
    symbol = args.symbol.strip().upper()
    try:
        instrument(symbol)
        from app import APP_BUILD, confirmation_frames, get_market_data_config
        report = collect_report(symbol, args.timeframe, args.bars, get_market_data_config(),
                                build=APP_BUILD, frames=confirmation_frames(args.timeframe))
    except Exception as exc:
        report = {'status': 'diagnostic_failed', 'error': history_error_code(exc)}
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report['status'] == 'history_ready' else 2


if __name__ == '__main__':
    raise SystemExit(main())
