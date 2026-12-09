"""Receipt-timed public derivatives context for a bounded shadow experiment.

Spot candles and OKX USDT perpetual swaps remain distinct sources. Current
fundingRate is an announced estimate, never relabelled as realized funding.
Observations are append-only; a historical as-of join cannot use data first
received later. This module has no model promotion, entry, or order authority.
"""
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import sqlite3
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from timeframes import TIMEFRAME_SECONDS

REVISION = 'okx_receipt_timed_shadow_v41'
VENUE = 'OKX'
ORIGIN = 'https://www.okx.com'
ENDPOINTS = {'funding': '/api/v5/public/funding-rate',
             'open_interest': '/api/v5/public/open-interest'}
SOURCE_DOCUMENTATION = 'https://www.okx.com/docs-v5/en/#public-data-rest-api'
MAX_CONTEXTS_PER_TICK = 2
HTTP_CALLS_PER_INSTRUMENT = 2
DEFAULT_DAILY_HTTP_CALLS = 192
DEFAULT_INTERVAL_SECONDS = 900
MAX_AGE_SECONDS = 1800
MAX_CLOCK_SKEW_SECONDS = 30
MAX_RESPONSE_BYTES = 131072


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    result = float(value)
    if not math.isfinite(result):
        raise ValueError('invalid_number')
    return result


def _stamp_ms(value):
    value = _number(value)
    if value <= 0 or value != int(value):
        raise ValueError('invalid_source_time')
    return value / 1000.


def _as_of(value):
    value = _number(value)
    if value <= 0:
        raise ValueError('invalid_as_of')
    return value


def binding(context):
    """Bind an exact spot context to one explicitly different derivative source."""
    if not isinstance(context, dict):
        raise ValueError('invalid_spot_context')
    keys = ('symbol', 'timeframe', 'provider', 'source_id')
    if any(not isinstance(context.get(k), str) or not context[k] or len(context[k]) > 160 for k in keys):
        raise ValueError('invalid_spot_context')
    spot = {k: context[k] for k in keys}
    if spot['timeframe'] not in TIMEFRAME_SECONDS:
        raise ValueError('invalid_spot_context')
    symbol = spot['symbol']
    match = re.fullmatch(r'(?:[A-Z][A-Z0-9_]{1,23}:)?([A-Z0-9]{2,12})USDT', symbol)
    if not match or not re.fullmatch(r'[A-Z][A-Z0-9_]{1,31}', spot['provider']):
        raise ValueError('unsupported_derivative_market')
    if not re.fullmatch(r'[A-Za-z0-9_.:-]{1,160}', spot['source_id']):
        raise ValueError('invalid_spot_context')
    base = match[1]
    instrument = base + '-USDT-SWAP'
    derivative = {'venue': VENUE, 'instrument': instrument, 'instrument_type': 'SWAP',
                  'base': base, 'quote': 'USDT', 'origin': ORIGIN,
                  'source_id': _hash([REVISION, ORIGIN, instrument, ENDPOINTS])}
    return {'spot_context': spot, 'context_id': _hash(spot), 'derivative_source': derivative}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        raise HTTPError(request.full_url, code, 'redirect_refused', headers, fp)


def public_request(kind, instrument):
    """Only fixed public GET endpoints; no key, arbitrary URL, or retry."""
    if kind not in ENDPOINTS or not re.fullmatch(r'[A-Z0-9]{2,12}-USDT-SWAP', instrument):
        raise ValueError('invalid_derivative_request')
    params = {'instId': instrument}
    if kind == 'open_interest':
        params['instType'] = 'SWAP'
    request = Request(ORIGIN + ENDPOINTS[kind] + '?' + urlencode(params),
                      headers={'Accept': 'application/json', 'User-Agent': 'ArashAI/41-shadow'})
    with build_opener(NoRedirect()).open(request, timeout=4) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError('derivative_response_too_large')
    return json.loads(raw)


def _payload(response, instrument):
    if not isinstance(response, dict) or str(response.get('code')) != '0':
        raise ValueError('derivative_provider_rejected')
    rows = response.get('data')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError('invalid_derivative_response')
    row = rows[0]
    if row.get('instId') != instrument or row.get('instType', 'SWAP') != 'SWAP':
        raise ValueError('derivative_instrument_mismatch')
    return row


def normalize(funding, open_interest, instrument, received_at):
    """Keep response timestamps, contract units, and funding semantics explicit."""
    received_at = _as_of(received_at)
    f, oi = _payload(funding, instrument), _payload(open_interest, instrument)
    f_time, oi_time = _stamp_ms(f.get('ts')), _stamp_ms(oi.get('ts'))
    if max(f_time, oi_time) > received_at + MAX_CLOCK_SKEW_SECONDS:
        raise ValueError('derivative_source_time_in_future')
    rate = _number(f.get('fundingRate'))
    if abs(rate) > 1:
        raise ValueError('invalid_funding_rate')
    event_time = _stamp_ms(f.get('fundingTime'))
    next_time = _stamp_ms(f['nextFundingTime']) if f.get('nextFundingTime') else None
    counts = {name: _number(oi.get(key)) for name, key in (
        ('open_interest_contracts', 'oi'), ('open_interest_base', 'oiCcy'),
        ('open_interest_usd', 'oiUsd'))}
    if min(counts.values()) < 0:
        raise ValueError('invalid_open_interest')
    if f.get('method') not in (None, '', 'current_period', 'next_period'):
        raise ValueError('unknown_funding_method')
    return {'instrument': instrument, 'venue': VENUE,
            'funding_estimate': rate, 'funding_estimate_unit': 'decimal_rate',
            'funding_kind': 'announced_estimate_not_realized',
            'funding_event_time': event_time, 'next_funding_event_time': next_time,
            'funding_method': f.get('method') or 'unspecified',
            'funding_source_time': f_time, 'open_interest_source_time': oi_time,
            'received_at': received_at, **counts,
            'open_interest_base_currency': instrument.split('-')[0],
            'open_interest_quote_currency': 'USD', 'revision': REVISION}


def _reason(exc):
    if isinstance(exc, HTTPError):
        return {403: 'derivative_access_denied', 404: 'derivative_instrument_unavailable',
                429: 'derivative_rate_limit', 451: 'derivative_region_restricted'}.get(
                    exc.code, 'derivative_http_error')
    if isinstance(exc, (TimeoutError, URLError, OSError)):
        return 'derivative_connection_failed'
    value = str(exc)
    allowed = {'invalid_derivative_response', 'derivative_provider_rejected',
               'derivative_response_too_large', 'derivative_instrument_mismatch',
               'derivative_source_time_in_future', 'invalid_source_time',
               'invalid_number', 'invalid_funding_rate', 'invalid_open_interest',
               'unknown_funding_method'}
    return value if value in allowed else 'invalid_derivative_response'


class DerivativeContext:
    def __init__(self, path, *, enabled=False, clock=time.time, requester=public_request,
                 daily_http_calls=DEFAULT_DAILY_HTTP_CALLS,
                 interval_seconds=DEFAULT_INTERVAL_SECONDS):
        if type(enabled) is not bool or type(daily_http_calls) is not int or not 0 <= daily_http_calls <= 512:
            raise ValueError('invalid_derivative_configuration')
        if type(interval_seconds) is not int or not 300 <= interval_seconds <= 86400:
            raise ValueError('invalid_derivative_configuration')
        self.path, self.enabled, self.clock, self.requester = Path(path), enabled, clock, requester
        self.daily_http_calls, self.interval_seconds = daily_http_calls, interval_seconds
        with self.connection() as con:
            con.executescript('''CREATE TABLE IF NOT EXISTS derivative_observations(
                id TEXT PRIMARY KEY, context_id TEXT NOT NULL, context_json TEXT NOT NULL,
                derivative_source_id TEXT NOT NULL, instrument TEXT NOT NULL,
                received_at REAL NOT NULL, funding_source_time REAL NOT NULL,
                open_interest_source_time REAL NOT NULL, content_digest TEXT NOT NULL,
                payload_json TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS derivative_observations_asof ON derivative_observations(context_id,received_at);
                CREATE TABLE IF NOT EXISTS derivative_poll_state(
                instrument TEXT PRIMARY KEY, last_attempt_at REAL NOT NULL, lease_until REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS derivative_http_attempts(
                id TEXT PRIMARY KEY, instrument TEXT NOT NULL, kind TEXT NOT NULL,
                started_at REAL NOT NULL, completed_at REAL NOT NULL DEFAULT 0,
                state TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '');
                CREATE INDEX IF NOT EXISTS derivative_http_budget ON derivative_http_attempts(started_at,state);''')

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.path, timeout=5)
        con.row_factory = sqlite3.Row
        try:
            yield con
            con.commit()
        finally:
            con.close()

    def _claim(self, instrument, now):
        with self.connection() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT * FROM derivative_poll_state WHERE instrument=?', (instrument,)).fetchone()
            if row and (row['lease_until'] > now or now-row['last_attempt_at'] < self.interval_seconds):
                return None, 'derivative_poll_paced'
            start = now - now % 86400
            used = con.execute("SELECT COUNT(*) FROM derivative_http_attempts WHERE started_at>=? AND state!='cancelled'", (start,)).fetchone()[0]
            if used + HTTP_CALLS_PER_INSTRUMENT > self.daily_http_calls:
                return None, 'derivative_daily_http_budget'
            con.execute('INSERT INTO derivative_poll_state VALUES(?,?,?) ON CONFLICT(instrument) '
                        'DO UPDATE SET last_attempt_at=excluded.last_attempt_at,lease_until=excluded.lease_until',
                        (instrument, now, now+120))
            claims = {kind: secrets.token_hex(16) for kind in ENDPOINTS}
            con.executemany('INSERT INTO derivative_http_attempts(id,instrument,kind,started_at,state) VALUES(?,?,?,?,?)',
                            [(token, instrument, kind, now, 'pending') for kind, token in claims.items()])
            return claims, ''

    def _finish_attempt(self, token, *, state, reason=''):
        with self.connection() as con:
            con.execute('UPDATE derivative_http_attempts SET state=?,reason=?,completed_at=? WHERE id=? AND state=\'pending\'',
                        (state, reason, self.clock(), token))

    def _append(self, bound, payload):
        identifier = _hash([bound['context_id'], bound['derivative_source']['source_id'], payload])
        with self.connection() as con:
            cursor = con.execute('INSERT OR IGNORE INTO derivative_observations VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (identifier, bound['context_id'], _json(bound['spot_context']),
                         bound['derivative_source']['source_id'], bound['derivative_source']['instrument'],
                         payload['received_at'], payload['funding_source_time'], payload['open_interest_source_time'],
                         _hash(payload), _json(payload)))
            return bool(cursor.rowcount)

    def collect(self, contexts):
        """A caller-owned worker tick; at most two contexts and four HTTP attempts."""
        result = {'revision': REVISION, 'enabled': self.enabled, 'mode': 'shadow',
                  'entry_authority': False, 'model_input_enabled': False,
                  'http_attempts': 0, 'observations_added': 0, 'markets': []}
        if not self.enabled:
            return {**result, 'reason': 'derivative_collection_disabled'}
        if not isinstance(contexts, (list, tuple)):
            raise ValueError('invalid_derivative_contexts')
        result['contexts_deferred'] = max(0, len(contexts)-MAX_CONTEXTS_PER_TICK)
        groups = {}
        for context in contexts[:MAX_CONTEXTS_PER_TICK]:
            try:
                bound = binding(context)
            except ValueError as exc:
                result['markets'].append({'state': 'unavailable', 'reason': str(exc)})
                continue
            groups.setdefault(bound['derivative_source']['instrument'], {})[bound['context_id']] = bound
        for instrument, by_context in groups.items():
            now = _as_of(self.clock())
            claims, reason = self._claim(instrument, now)
            if claims is None:
                result['markets'].append({'instrument': instrument, 'state': 'holding', 'reason': reason})
                continue
            responses, failure = {}, ''
            for kind, token in claims.items():
                if failure:
                    self._finish_attempt(token, state='cancelled', reason='prior_request_failed')
                    continue
                result['http_attempts'] += 1  # Already charged durably by _claim.
                try:
                    responses[kind] = self.requester(kind, instrument)
                    self._finish_attempt(token, state='complete')
                except (ValueError, TypeError, KeyError, HTTPError, URLError, OSError) as exc:
                    failure = _reason(exc)
                    self._finish_attempt(token, state='error', reason=failure)
            if not failure:
                try:
                    payload = normalize(responses['funding'], responses['open_interest'], instrument, self.clock())
                    for bound in by_context.values():
                        result['observations_added'] += int(self._append(bound, payload))
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    failure = _reason(exc)
            with self.connection() as con:
                con.execute('UPDATE derivative_poll_state SET lease_until=0 WHERE instrument=?', (instrument,))
            result['markets'].append({'instrument': instrument, 'state': 'unavailable' if failure else 'collected',
                                      'reason': failure or 'derivative_observed', 'context_count': len(by_context)})
        return result

    def features_from_observations(self, context, *, as_of):
        bound, as_of = binding(context), _as_of(as_of)
        result = {'available': False, 'revision': REVISION, 'mode': 'shadow',
                  'entry_authority': False, 'model_input_enabled': False,
                  'historical_backfill_eligible': False, **bound,
                  'as_of': as_of, 'reason': 'no_receipt_before_decision', 'features': {}}
        with self.connection() as con:
            rows = con.execute('SELECT * FROM derivative_observations WHERE context_id=? AND derivative_source_id=? '
                               'AND received_at<=? ORDER BY received_at DESC,id DESC LIMIT 16',
                               (bound['context_id'], bound['derivative_source']['source_id'], as_of)).fetchall()
        if not rows:
            return result
        latest = dict(rows[0]); payload = json.loads(latest['payload_json'])
        if (latest['content_digest'] != _hash(payload) or latest['context_json'] != _json(bound['spot_context'])
                or payload.get('received_at') != latest['received_at']
                or payload.get('funding_source_time') != latest['funding_source_time']
                or payload.get('open_interest_source_time') != latest['open_interest_source_time']
                or payload.get('instrument') != bound['derivative_source']['instrument']):
            return {**result, 'reason': 'derivative_observation_integrity'}
        received = latest['received_at']
        times = (latest['funding_source_time'], latest['open_interest_source_time'])
        result.update(observation_id=latest['id'], received_at=received,
                      source_age_seconds={name: as_of-value for name, value in zip(('funding', 'open_interest'), times)},
                      receipt_age_seconds=as_of-received)
        if max(times) > as_of:
            return {**result, 'reason': 'derivative_source_time_in_future'}
        if as_of-received > MAX_AGE_SECONDS or any(as_of-value > MAX_AGE_SECONDS for value in times):
            return {**result, 'reason': 'derivative_observation_stale'}
        ordered = list(reversed(rows))
        gaps = sum(b['received_at']-a['received_at'] > self.interval_seconds*2
                   for a, b in zip(ordered, ordered[1:]))
        target = received-3600
        baseline = min((r for r in rows[1:] if r['received_at'] <= target),
                       key=lambda r: abs(r['received_at']-target), default=None)
        oi_change, change_reason = None, 'insufficient_prior_observations'
        if baseline is not None:
            interval_rows = [r for r in ordered if r['received_at'] >= baseline['received_at']]
            interval_gap = any(b['received_at']-a['received_at'] > self.interval_seconds*2
                               for a, b in zip(interval_rows, interval_rows[1:]))
            previous = json.loads(baseline['payload_json'])
            if baseline['content_digest'] != _hash(previous):
                change_reason = 'derivative_observation_integrity'
            elif (max(previous['funding_source_time'], previous['open_interest_source_time']) > baseline['received_at']
                  or any(baseline['received_at']-previous[k] > MAX_AGE_SECONDS
                         for k in ('funding_source_time', 'open_interest_source_time'))):
                change_reason = 'prior_derivative_observation_stale'
            elif abs(baseline['received_at']-target) > self.interval_seconds:
                change_reason = 'prior_observation_not_aligned'
            elif interval_gap:
                change_reason = 'derivative_history_gap'
            elif previous['open_interest_usd'] <= 0:
                change_reason = 'prior_open_interest_zero'
            else:
                oi_change = 100*(payload['open_interest_usd']/previous['open_interest_usd']-1)
                if not math.isfinite(oi_change):
                    oi_change, change_reason = None, 'derivative_change_out_of_bounds'
                else:
                    change_reason = 'receipt_timed_change_available'
        features = {key: payload[key] for key in ('open_interest_contracts', 'open_interest_base', 'open_interest_usd')}
        features.update(funding_estimate_bps=payload['funding_estimate']*10000,
                        funding_event_time=payload['funding_event_time'],
                        open_interest_change_1h_pct=oi_change)
        return {**result, 'available': True, 'reason': 'receipt_timed_shadow_context',
                'features': features, 'funding_kind': payload['funding_kind'],
                'funding_method': payload['funding_method'],
                'source_gap_count': gaps, 'open_interest_change_reason': change_reason,
                'funding_event_is_future': payload['funding_event_time'] > as_of,
                'evidence_scope': 'related_OKX_swap_not_spot_candle_source'}

    def coverage_report(self, context, *, as_of):
        bound, as_of = binding(context), _as_of(as_of)
        with self.connection() as con:
            row = con.execute('SELECT COUNT(*) AS n,MIN(received_at) AS first,MAX(received_at) AS last '
                              'FROM derivative_observations WHERE context_id=? AND derivative_source_id=? AND received_at<=?',
                              (bound['context_id'], bound['derivative_source']['source_id'], as_of)).fetchone()
            budget = con.execute("SELECT state,COUNT(*) AS n FROM derivative_http_attempts WHERE started_at>=? AND started_at<=? GROUP BY state",
                                 (as_of-as_of%86400, as_of)).fetchall()
        current = self.features_from_observations(context, as_of=as_of)
        return {'revision': REVISION, 'mode': 'shadow', 'entry_authority': False,
                'collection_enabled': self.enabled,
                'model_input_enabled': False, 'profitability_verified': False,
                'value_added_verified': False, 'ablation_status': 'not_ready',
                'ablation_reason': 'no_joined_mature_forward_labels', **bound,
                'observation_count': row['n'], 'first_received_at': row['first'], 'last_received_at': row['last'],
                'coverage_span_seconds': row['last']-row['first'] if row['n'] else 0,
                'http_attempts_today': {r['state']: r['n'] for r in budget},
                'daily_http_limit': self.daily_http_calls, 'poll_interval_seconds': self.interval_seconds,
                'current': current, 'documentation': SOURCE_DOCUMENTATION,
                'next_required_evidence': 'future_receipt_timed_features_joined_to_frozen_plans_then_temporal_ablation'}
