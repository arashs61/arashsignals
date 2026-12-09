"""Authenticated independent AI endpoint; all other application routes delegate."""
import copy
from functools import partial
import json
import os
import re
import time
from urllib.parse import parse_qs, urlparse

from ai_client import AIError
from independent_review import (IndependentReview, SCOPE, blind_evidence, context_for,
    fingerprint, freeze_engine, request_opinion, vetted_news)
from market_feeds import instrument
from model_review_api import ModelReviewApplication
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS, normalize_timeframe


ENDPOINT = '/api/ai/independent-review'


class IndependentReviewApplication:
    def __init__(self, core, delegate, *, clock=time.time, service=None, observer=None, reporter=None):
        self.core, self.delegate, self.clock = core, delegate, clock
        self.reporter = reporter
        self.snapshot = ModelReviewApplication(core, clock=clock)
        self.service = service or IndependentReview(core.db,
            partial(request_opinion, validate_provider=core.validate_external_provider_url),
            core.record_ai_connection, clock=clock, observer=observer)

    def _context(self, actor, symbol, frame):
        status = self.snapshot.analysis_snapshot(actor, symbol, frame)
        provider = self.core.provider_key(status.get('provider', ''))
        context = context_for(status, symbol, frame, provider)
        news, critical_hash = vetted_news(status, self.clock())
        context['news_hash'] = fingerprint(news['headlines'])
        stamp = context['closed_candle_time']
        seconds = TIMEFRAME_SECONDS[frame]
        context['trusted'] = (status.get('exact') is True
            and status.get('sources_consistent') is not False
            and bool(status.get('source_id'))
            and bool(re.fullmatch('[a-f0-9]{64}', context['input_digest']))
            and stamp > 0 and stamp + seconds <= self.clock() < stamp + 2 * seconds)
        return status, context, critical_hash

    def _current(self, actor, symbol, frame, original):
        try:
            _, fresh, _ = self._context(actor, symbol, frame)
            return (fresh['trusted'] and all(fresh.get(key) == original.get(key) for key in
                ('context_hash', 'input_digest', 'closed_candle_time', 'news_hash'))
                and self.snapshot.current(actor, symbol, frame, {
                    'last_closed_time': original['closed_candle_time'],
                    'input_digest': original['input_digest'],
                    'configuration_id': original['configuration_id']}))
        except Exception:
            return False

    def _reply(self, start_response, value, actor):
        if self.reporter is not None:
            try:
                enriched = self.reporter(actor, copy.deepcopy(value))
                if not isinstance(enriched, dict):
                    raise ValueError()
                value = enriched
            except Exception:
                value = {**value, 'report_enrichment': {'state': 'unavailable',
                    'reason': 'independent_report_unavailable', 'paid_ai_calls': 0}}
        return self.core.json_response(start_response, {'independent_review': value})

    @staticmethod
    def _unavailable(state, reason, context):
        return {'state': state, 'reason': reason, 'scope': SCOPE, 'entry_authority': False,
            'symbol': context.get('symbol', ''), 'timeframe': context.get('timeframe', ''),
            'current': False, 'stale': False, 'cached': False, 'current_context': context,
            'admission': {'eligible': False, 'reason': reason, 'next_due_at': None}}

    def __call__(self, environ, start_response):
        if urlparse(environ.get('PATH_INFO', '/')).path != ENDPOINT:
            return self.delegate(environ, start_response)
        try:
            method = environ.get('REQUEST_METHOD', 'GET')
            if method not in {'GET', 'POST'}:
                return self.core.json_response(start_response, {'error': 'method_not_allowed'}, 405)
            origin = environ.get('HTTP_ORIGIN', '')
            expected = os.getenv('ARASH_PUBLIC_ORIGIN', '').rstrip('/')
            if not expected:
                expected = environ.get('wsgi.url_scheme', 'http') + '://' + environ.get('HTTP_HOST', '')
            if (origin and origin != expected) or environ.get('HTTP_SEC_FETCH_SITE') == 'cross-site':
                return self.core.json_response(start_response, {'error': 'cross_origin_request_denied'}, 403)
            if method == 'POST' and os.getenv('ARASH_PUBLIC_HTTPS') == '1' and not origin:
                referer = urlparse(environ.get('HTTP_REFERER', ''))
                if f'{referer.scheme}://{referer.netloc}' != expected:
                    return self.core.json_response(start_response, {'error': 'origin_required'}, 403)
            size = int(environ.get('CONTENT_LENGTH') or 0)
            if size < 0:
                raise ValueError()
            if size > 1_000_000:
                return self.core.json_response(start_response, {'error': 'request_too_large'}, 413)
            user = self.core.current_user(environ)
            if not user:
                return self.core.json_response(start_response, {'error': 'authentication_required'}, 401)
            if method == 'GET':
                values = parse_qs(environ.get('QUERY_STRING', ''), keep_blank_values=True)
                if any(len(value) != 1 for value in values.values()):
                    raise ValueError()
                body = {key: value[0] for key, value in values.items()}
            else:
                body = self.core.read_body(environ)
            if (not isinstance(body, dict) or set(body) - {'symbol', 'timeframe', 'language'}
                    or not isinstance(body.get('symbol'), str)
                    or not isinstance(body.get('timeframe'), str)
                    or body.get('language', 'fa') not in {'fa', 'en'}):
                return self.core.json_response(start_response, {'error': 'invalid_independent_review_input'}, 400)
            symbol = body['symbol'].strip().upper()
            instrument(symbol)
            frame = normalize_timeframe(body['timeframe'])
            if frame not in SIGNAL_TIMEFRAMES:
                raise ValueError()
            language = body.get('language', 'fa')
            status, context, critical_hash = self._context(user['id'], symbol, frame)
            config = self.core.get_central_ai_config()
            if not config:
                configured = self.core.get_central_ai_config(include_disabled=True)
                value = self._unavailable('disabled' if configured else 'unconfigured',
                    'external_ai_disabled' if configured else 'external_ai_unconfigured', context)
                return self._reply(start_response, value, user['id'])
            # Match the existing application fallback; a configured forty-call
            # account remains forty, and absence of an env value never raises it.
            user_day = int(os.getenv('ARASH_AI_USER_DAILY_REQUESTS', '20'))
            central_day = int(os.getenv('ARASH_AI_DAILY_REQUESTS', '100'))
            frozen = freeze_engine(status, symbol, frame)
            if method == 'GET':
                # Strictly read-only: no feed download, scheduler request, expiry
                # cleanup, observer delivery, model work, or quota reservation.
                return self._reply(start_response, self.service.report(user['id'], config, context,
                    language, priority_side=frozen['priority_side'], critical_hash=critical_hash,
                    user_day=user_day, central_day=central_day), user['id'])
            report = self.service.report(user['id'], config, context, language,
                priority_side=frozen['priority_side'], critical_hash=critical_hash,
                user_day=user_day, central_day=central_day)
            if not report['admission']['eligible']:
                return self._reply(start_response, report, user['id'])
            # Reuse the existing source/archive/signature verifier. Its result
            # never enters the model, signal, subscription or study pipelines.
            try:
                bars, reason = self.snapshot.snapshot_candles(symbol, frame, status)
            except Exception:
                bars, reason = None, 'market_data_unavailable'
            if reason:
                return self._reply(start_response, self._unavailable('blocked', reason, context), user['id'])
            if not self._current(user['id'], symbol, frame, context):
                return self._reply(start_response, self._unavailable('blocked', 'analysis_input_changed', context), user['id'])
            try:
                evidence, critical_hash = blind_evidence(status, symbol, frame, bars,
                    market_provider=context['market_provider'], now=self.clock())
            except AIError as exc:
                return self._reply(start_response, self._unavailable('blocked', exc.code, context), user['id'])
            value = self.service.request(user['id'], config, evidence, context, frozen, language,
                critical_hash=critical_hash, user_day=user_day, central_day=central_day,
                still_current=lambda: self._current(user['id'], symbol, frame, context),
                observer_context={'actor': user['id'], 'server_status': copy.deepcopy(status),
                                  'bars': copy.deepcopy(bars)})
            return self._reply(start_response, value, user['id'])
        except (ValueError, TypeError, KeyError, OverflowError, json.JSONDecodeError):
            return self.core.json_response(start_response, {'error': 'invalid_request'}, 400)
        except Exception:
            return self.core.json_response(start_response, {'error': 'server_error'}, 500)


def wrap_independent_application(core, delegate, *, observer=None, reporter=None, clock=time.time):
    return IndependentReviewApplication(core, delegate, observer=observer, reporter=reporter, clock=clock)
