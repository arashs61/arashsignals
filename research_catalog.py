"""List stored market data without loading and hashing its candle payloads."""
from copy import copy
import json

from market_feeds import candle_alignment
from timeframes import TIMEFRAME_SECONDS
from trade_archive import TradeArchive


class _CatalogArchive(TradeArchive):
    def datasets(self, *, symbol=None, timeframe=None):
        catalog = []
        with self.connection() as con:
            con.execute('BEGIN')
            datasets = con.execute('SELECT id,context,revision,updated_at FROM datasets ORDER BY context')
            for identity, encoded, revision, updated_at in datasets:
                context = json.loads(encoded)
                if (symbol is not None and context['symbol'] != symbol
                        or timeframe is not None and context['timeframe'] != timeframe):
                    continue
                seconds = TIMEFRAME_SECONDS[context['timeframe']]
                bars, start, end = con.execute(
                    'SELECT count(*),min(time),max(time) FROM bars WHERE dataset_id=?',
                    (identity,)).fetchone()
                gaps = missing = 0
                if bars > 1:
                    alignment = candle_alignment(context['provider'], context['symbol'], seconds)
                    contiguous = alignment == seconds and end-start == (bars-1)*seconds
                    if not contiguous:
                        # Only sparse histories or session-offset data need the
                        # adjacent-pair scan to distinguish gaps and missing bars.
                        gaps, missing = con.execute('''
                            WITH neighbors AS (
                                SELECT time-lag(time) OVER (ORDER BY time) AS delta
                                FROM bars WHERE dataset_id=?
                            )
                            SELECT sum(delta!=?), sum(max(0,(delta+?-1)/?-1))
                            FROM neighbors
                            ''', (identity, seconds, seconds, seconds)).fetchone()
                catalog.append({
                    'context': context, 'revision': revision, 'updated_at': updated_at,
                    'bars': bars, 'start': start, 'end_exclusive': end+seconds if end is not None else None,
                    'gap_count': gaps, 'missing_bars': missing,
                })
        return catalog


def compact_research_summary(service, *, symbol=None, timeframe=None):
    """Reuse the service's run/job reporting with an indexed archive listing."""
    catalog_service = copy(service)
    catalog_service.archive = _CatalogArchive(service.archive.path)
    return catalog_service.summary(symbol=symbol, timeframe=timeframe)
