"""Bounded JSON action transport for tool-using agents; credentials stay private."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request
from provider_http import NoProviderRedirect as NoRedirect, provider_urlopen as no_redirect_request

from ai_client import AIError


ENDPOINTS = {
    'openai': 'https://api.openai.com/v1/chat/completions',
    'deepseek': 'https://api.deepseek.com/chat/completions',
    'openrouter': 'https://openrouter.ai/api/v1/chat/completions',
}
DEFAULT_MODELS = {'openai': 'gpt-4o-mini', 'deepseek': 'deepseek-chat',
                  'openrouter': 'openrouter/free'}
PUBLIC_ERRORS = frozenset({'invalid_api_key', 'insufficient_quota',
    'rate_limit_exceeded', 'model_not_found', 'permission_denied',
    'unsupported_country_region_territory', 'insufficient_permissions',
    'billing_not_active', 'authentication_error', 'insufficient_balance'})

# Only fixed vocabulary is allowed in persisted rejection diagnostics. Provider
# output (including unexpected keys, names and values) is never a diagnostic.
PROTOCOL_DETAILS = frozenset({'unspecified', 'response_envelope_invalid',
    'response_too_large', 'response_json_invalid', 'response_content_invalid',
    'response_truncated', 'action_not_allowed', 'tools_object_keys',
    'tools_calls_not_array', 'tools_batch_size', 'tool_call_not_object',
    'tool_call_keys', 'tool_name_not_string', 'tool_unknown_or_wrong_role',
    'tool_handler_unavailable', 'tool_arguments_invalid', 'required_first_missing',
    'finish_before_observations', 'finish_object_keys', 'finish_assessment_invalid',
    'finish_confidence_invalid', 'finish_summary_invalid', 'finish_evidence_invalid',
    'finish_worker_evidence_missing', 'finish_plan_type_invalid',
    'finish_plan_not_allowed', 'finish_plan_unobserved'})
PROTOCOL_SHAPES = frozenset({'tools_object', 'finish_object', 'other_object',
    'array', 'string', 'number', 'boolean', 'null', 'invalid_json', 'unknown'})


def action_shape(value):
    """Describe a JSON value using a fixed enum, never its actual contents."""
    if isinstance(value, dict):
        action = value.get('action')
        return 'tools_object' if action == 'tools' else 'finish_object' if action == 'finish' else 'other_object'
    if isinstance(value, list):
        return 'array'
    if value is None:
        return 'null'
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, (int, float)):
        return 'number'
    return 'string' if isinstance(value, str) else 'unknown'


class ActionProtocolError(AIError):
    """AIError with bounded, public-safe schema diagnostics."""
    def __init__(self, code, detail='unspecified', shape='unknown'):
        super().__init__(code)
        self.detail = detail if detail in PROTOCOL_DETAILS else 'unspecified'
        self.shape = shape if shape in PROTOCOL_SHAPES else 'unknown'


def request_action(config, messages, *, requester=no_redirect_request, validate_url=None,
                   before_dispatch=None):
    """Call a configured provider, charging each HTTP attempt before dispatch.

    A JSON-format-only incompatibility may fall back once. Without a budget
    callback that fallback is disabled, so no unaccounted request is possible.
    No authentication, quota, network or malformed-response retry is made.
    """
    provider = config.get('provider')
    endpoint = ENDPOINTS.get(provider)
    if provider == 'custom':
        endpoint = str(config.get('base_url') or '').rstrip('/')
        if validate_url is None or not validate_url(endpoint)[0]:
            raise AIError('invalid_provider_url')
        if not endpoint.endswith('/chat/completions'):
            endpoint += '/chat/completions'
    if not endpoint:
        raise AIError('invalid_provider')
    key = config.get('api_key')
    if not isinstance(key, str) or not key.strip():
        raise AIError('invalid_api_key')
    model = config.get('model') or DEFAULT_MODELS.get(provider, '')
    if not isinstance(model, str) or not model:
        raise AIError('model_not_found')
    for json_mode in (True, False):
        payload = {'model': model, 'messages': messages}
        token_key = 'max_completion_tokens' if provider == 'openai' and model.startswith(('gpt-5', 'o')) else 'max_tokens'
        payload[token_key] = 1600
        if config.get('reasoning_effort') is not None:
            payload['reasoning_effort'] = config['reasoning_effort']
        if json_mode:
            payload['response_format'] = {'type': 'json_object'}
        request = Request(endpoint, data=json.dumps(payload, allow_nan=False).encode(),
                          headers={'Authorization': 'Bearer ' + key,
                                   'Content-Type': 'application/json'}, method='POST')
        if before_dispatch is not None:
            before_dispatch()
        try:
            with requester(request, timeout=30) as response:
                raw = response.read(131073)
                if len(raw) > 131072:
                    raise ActionProtocolError('invalid_provider_response', 'response_too_large')
                result = json.loads(raw)
        except HTTPError as exc:
            try:
                failure = json.loads(exc.read(16000))
                error = failure.get('error', {}) if isinstance(failure, dict) else {}
            except (ValueError, OSError, TypeError):
                error = {}
            if not isinstance(error, dict):
                error = {}
            code = str(error.get('code') or error.get('type') or '')
            message = str(error.get('message') or '').lower()
            # Check authentication/billing codes before the format fallback.
            if code in PUBLIC_ERRORS:
                raise AIError(code, exc.code) from None
            if exc.code == 400 and json_mode and ('response_format' in message or 'json' in message):
                if before_dispatch is not None:
                    continue
                raise AIError('response_format_unsupported', exc.code) from None
            mapped = {401: 'invalid_api_key', 402: 'insufficient_balance',
                      403: 'permission_denied', 404: 'model_not_found',
                      429: 'provider_rate_or_quota_limit'}
            raise AIError(mapped.get(exc.code, 'invalid_request_error' if exc.code == 400 else 'provider_http_error'), exc.code) from None
        except (URLError, TimeoutError, OSError):
            raise AIError('provider_connection_failed') from None
        except (ValueError, TypeError):
            raise ActionProtocolError('invalid_provider_response', 'response_json_invalid', 'invalid_json') from None
        try:
            choice = result['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ActionProtocolError('incomplete_provider_response', 'response_truncated')
            content = choice['message']['content']
        except (AttributeError, KeyError, IndexError, TypeError):
            raise ActionProtocolError('invalid_provider_response', 'response_envelope_invalid') from None
        if not isinstance(content, str):
            raise ActionProtocolError('invalid_provider_response', 'response_content_invalid')
        try:
            action = json.loads(content)
        except (ValueError, TypeError):
            raise ActionProtocolError('invalid_provider_response', 'response_json_invalid', 'invalid_json') from None
        if not isinstance(action, dict) or action.get('action') not in ('tools', 'finish'):
            raise ActionProtocolError('invalid_provider_response', 'action_not_allowed', action_shape(action))
        return action
    raise AIError('response_format_unsupported', 400)
