"""WSGI extension for advisory model review, separate from the frozen engine."""
import hashlib
import json
import os
import re
import threading
import time
from urllib.parse import urlparse

from ai_client import AIError, request_review
from gonka_review import gonka_config, request_gonka
from market_feeds import instrument
from model_review import ModelReview, REVIEW_TIMEOUT, current_signal_facts, public_evidence
from signal_engine import closed_candles, confirmation_history_requirement
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS, confirmation_frames, normalize_timeframe
from decision_policy import technical_window_bars


ENDPOINT = '/api/ai/model-review'


def advisory_transport(app_module, config, messages, *, timeout=REVIEW_TIMEOUT, validate_review=None):
    provider = config.get('provider')
    endpoint = {'openai': 'https://api.openai.com/v1/chat/completions',
        'deepseek': 'https://api.deepseek.com/chat/completions',
        'openrouter': 'https://openrouter.ai/api/v1/chat/completions'}.get(provider)
    if provider == 'custom':
        base = config.get('base_url', '')
        valid, _ = app_module.validate_external_provider_url(base)
        if not valid:
            raise AIError('invalid_provider_url')
        endpoint = base.rstrip('/')
        if not endpoint.endswith('/chat/completions'):
            endpoint += '/chat/completions'
    if not endpoint:
        raise AIError('invalid_provider')
    model = config.get('model') or {'openai': 'gpt-4o-mini', 'deepseek': 'deepseek-chat',
                                  'openrouter': 'openrouter/free'}.get(provider, '')
    options = {'selection': False, 'timeout': timeout, 'validate_review': validate_review}
    if provider == 'openai' and model == 'gpt-5.6-luna':
        options['reasoning_effort'] = 'low'
    return request_review(provider, endpoint, config['api_key'], model, messages, **options)


class ModelReviewApplication:
    def __init__(self, app_module, *, service=None, clock=time.time):
        self.app, self.clock, self._service = app_module, clock, service
        self.guard = threading.Lock()

    def service(self):
        with self.guard:
            if self._service is None:
                self._service = ModelReview(self.app.db,
                    lambda config, messages, **options: advisory_transport(self.app, config, messages, **options),
                    self.app.record_ai_connection, clock=self.clock, backup_transport=request_gonka)
        return self._service

    def reply(self, start_response, state, reason, symbol='', frame='', status=None, **extra):
        value = {'state': state, 'reason': reason, 'symbol': symbol, 'timeframe': frame,
            'closed_candle_time': int((status or {}).get('last_closed_time') or 0),
            'input_digest': (status or {}).get('input_digest', ''),
            'scope': 'internal_model_analysis', 'entry_authority': False, **extra}
        return self.app.json_response(start_response, {'model_review': value})

    def snapshot_candles(self, symbol, frame, status):
        """Verify the precise engine input, with no signal generation or archive writes."""
        now = self.clock()
        seconds = TIMEFRAME_SECONDS[frame]
        stamp = int(status.get('last_closed_time') or 0)
        if stamp <= 0 or stamp + seconds > now or stamp + 2 * seconds <= now:
            return None, 'stale_analysis'
        age = status.get('snapshot_age_seconds')
        if age is None or not isinstance(age, (int, float)) or not 0 <= age < seconds:
            return None, 'stale_analysis'
        if status.get('exact') is not True or status.get('sources_consistent') is False:
            return None, 'untrusted_market_data'
        ml = status.get('ml') or {}
        if ml.get('available') is True and ml.get('last_candle_time') != stamp:
            return None, 'analysis_input_changed'
        digest = status.get('input_digest')
        if not isinstance(digest, str) or not re.fullmatch('[a-f0-9]{64}', digest):
            return None, 'analysis_required'
        provider = self.app.provider_key(status.get('provider', ''))
        if not provider:
            return None, 'untrusted_market_data'
        arrays = []
        frames = (frame, *confirmation_frames(frame))
        required = confirmation_history_requirement(frame)
        config = self.app.get_market_data_config()
        with self.app.DATA_ROUTER.closed_history(), self.app.DATA_ROUTER.pin(provider):
            for index, target in enumerate(frames):
                data = self.app.DATA_ROUTER.load(symbol, target, config,
                    minimum_closed=max(technical_window_bars(frame), 60) if index == 0 else required)
                if (not data.get('usable_for_signal') or data.get('provider_key') != provider):
                    return None, 'untrusted_market_data'
                if index == 0 and data.get('history_source_id') != status.get('source_id'):
                    return None, 'analysis_input_changed'
                bars = closed_candles(data.get('candles'), target, now)
                arrays.append(bars[-technical_window_bars(frame):] if index == 0 else bars[-1000:])
        if not arrays[0] or int(arrays[0][-1]['time']) != stamp:
            return None, 'analysis_input_changed'
        if status.get('input_signature_revision')=='direction_archive_v36':
            from direction_history import model_history
            history=ml.get('history') or {}
            maximum=int(history.get('maximum_bars') or ml.get('maximum_training_candles') or 5000)
            context={'symbol':symbol,'timeframe':frame,'provider':provider,'source_id':status['source_id']}
            model_bars,_=model_history(arrays[0],context,self.app.TRADE_MODELS.archive,
                maximum_bars=maximum,now=now)
            arrays.append(model_bars)
        actual = hashlib.sha256(json.dumps(tuple(arrays), sort_keys=True,
            separators=(',', ':'), allow_nan=False).encode()).hexdigest()
        if actual != digest:
            return None, 'analysis_input_changed'
        return arrays[0], ''

    def analysis_snapshot(self, actor, symbol, frame):
        """Read the existing dashboard analysis without changing subscriptions."""
        now = self.clock()
        with self.app.db() as con:
            watched = con.execute('SELECT 1 FROM analysis_watchlist WHERE user_id=? AND symbol=? AND timeframe=?',
                                  (actor, symbol, frame)).fetchone()
            row = con.execute('SELECT status_json,checked_at,context_key FROM analysis_snapshots WHERE symbol=? AND timeframe=?',
                              (symbol, frame)).fetchone()
        if (not watched or not row or row['context_key'] != self.app.recommendation_context()
                or not 0 <= now - row['checked_at'] < TIMEFRAME_SECONDS[frame]):
            return {'exact': False, 'reason': 'analysis_required'}
        status = json.loads(row['status_json'])
        if (status.get('configuration_id') != self.app.recommendation_context()
                or status.get('recipe_id') != self.app.prospective_recipe_id()):
            return {'exact': False, 'reason': 'analysis_required'}
        status['snapshot_age_seconds'] = now - row['checked_at']
        return status

    def current(self, actor, symbol, frame, original):
        now = self.clock()
        if now >= int(original['last_closed_time']) + 2 * TIMEFRAME_SECONDS[frame]:
            return False
        status = self.analysis_snapshot(actor, symbol, frame)
        return (status.get('exact') is True
            and status.get('input_digest') == original.get('input_digest')
            and status.get('last_closed_time') == original.get('last_closed_time')
            and status.get('configuration_id') == original.get('configuration_id'))

    def __call__(self, environ, start_response):
        if urlparse(environ.get('PATH_INFO', '/')).path != ENDPOINT:
            return self.app.app(environ, start_response)
        try:
            if environ.get('REQUEST_METHOD', 'GET') != 'POST':
                return self.app.json_response(start_response, {'error': 'method_not_allowed'}, 405)
            origin = environ.get('HTTP_ORIGIN', '')
            expected = os.getenv('ARASH_PUBLIC_ORIGIN', '').rstrip('/')
            if not expected:
                expected = environ.get('wsgi.url_scheme', 'http') + '://' + environ.get('HTTP_HOST', '')
            if (origin and origin != expected) or environ.get('HTTP_SEC_FETCH_SITE') == 'cross-site':
                return self.app.json_response(start_response, {'error': 'cross_origin_request_denied'}, 403)
            if os.getenv('ARASH_PUBLIC_HTTPS') == '1' and not origin:
                referer = urlparse(environ.get('HTTP_REFERER', ''))
                if f'{referer.scheme}://{referer.netloc}' != expected:
                    return self.app.json_response(start_response, {'error': 'origin_required'}, 403)
            size = int(environ.get('CONTENT_LENGTH') or 0)
            if size < 0:
                raise ValueError('invalid_length')
            if size > 1_000_000:
                return self.app.json_response(start_response, {'error': 'request_too_large'}, 413)
            user = self.app.current_user(environ)
            if not user:
                return self.app.json_response(start_response, {'error': 'authentication_required'}, 401)
            body = self.app.read_body(environ)
            if (not isinstance(body, dict) or set(body) - {'symbol', 'timeframe', 'language'}
                    or not isinstance(body.get('symbol'), str)
                    or not isinstance(body.get('timeframe'), str)
                    or body.get('language', 'fa') not in {'fa', 'en'}):
                return self.app.json_response(start_response, {'error': 'invalid_model_review_input'}, 400)
            symbol = body['symbol'].strip().upper()
            instrument(symbol)
            frame = normalize_timeframe(body['timeframe'])
            if frame not in SIGNAL_TIMEFRAMES:
                raise ValueError('unsupported_signal_timeframe')
            language = body.get('language', 'fa')
            # The dashboard owns scheduling. This route never starts analysis,
            # changes viewed markets, or ticks a signal/trade/study service.
            status = self.analysis_snapshot(user['id'], symbol, frame)
            if status.get('exact') is not True:
                return self.reply(start_response, 'blocked', 'analysis_required', symbol, frame, status)
            config = self.app.get_central_ai_config()
            backup = gonka_config()
            if not config and not backup:
                configured = self.app.get_central_ai_config(include_disabled=True)
                return self.reply(start_response, 'disabled' if configured else 'unconfigured',
                    'external_ai_disabled' if configured else 'external_ai_unconfigured', symbol, frame, status)
            try:
                bars, reason = self.snapshot_candles(symbol, frame, status)
            except Exception:
                return self.reply(start_response, 'blocked', 'market_data_unavailable', symbol, frame, status)
            if reason:
                return self.reply(start_response, 'stale' if reason in {'stale_analysis', 'analysis_input_changed'} else 'blocked',
                                  reason, symbol, frame, status)
            if not self.current(user['id'], symbol, frame, status):
                return self.reply(start_response, 'stale', 'analysis_input_changed', symbol, frame, status)
            signal = current_signal_facts(status, symbol, frame)
            if config:
                from outcome_memory import load_snapshot, context_for, decision_cutoff
                memory = load_snapshot(self.app.db, context_for(self.app, status, symbol, frame),
                                       as_of=decision_cutoff(status, frame))
                evidence = public_evidence(status, symbol, frame, bars, outcome_memory=memory)
            else:
                evidence = {'symbol': symbol, 'timeframe': frame, 'input_digest': status['input_digest'],
                            'closed_candle_time': int(status['last_closed_time'])}
            review = self.service().request(user['id'], config, evidence, language,
                backup=backup, signal=signal,
                user_day=int(os.getenv('ARASH_AI_USER_DAILY_REQUESTS', '20')),
                central_day=int(os.getenv('ARASH_AI_DAILY_REQUESTS', '100')),
                context=status.get('configuration_id', ''),
                still_current=lambda: self.current(user['id'], symbol, frame, status))
            return self.app.json_response(start_response, {'model_review': review})
        except (ValueError, TypeError, KeyError):
            return self.app.json_response(start_response, {'error': 'invalid_request'}, 400)
        except Exception:
            return self.app.json_response(start_response, {'error': 'server_error'}, 500)


def wrap_application(app_module):
    return ModelReviewApplication(app_module)
