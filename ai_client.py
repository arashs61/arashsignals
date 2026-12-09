"""A single JSON-review transport for production reviews and the admin probe."""
import json
import math
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request
from provider_http import NoProviderRedirect, provider_urlopen


class AIError(Exception):
    def __init__(self, code, status=None):
        super().__init__(code)
        self.code, self.status = code, status


def request_review(provider, endpoint, key, model, messages, *, requester=provider_urlopen, selection=False,
                   reasoning_effort=None,before_dispatch=None,timeout=None,validate_review=None):
    deadline = None if timeout is None else time.monotonic() + timeout
    for json_mode in (True, False):
        payload={'model':model,'messages':messages}
        if reasoning_effort is not None:
            payload['reasoning_effort'] = reasoning_effort
        payload['max_completion_tokens' if provider=='openai' and model.startswith(('gpt-5','o')) else 'max_tokens']=2048
        if json_mode:payload['response_format']={'type':'json_object'}
        request=Request(endpoint,data=json.dumps(payload).encode(),headers={
            'Authorization':'Bearer '+key,'Content-Type':'application/json'},method='POST')
        remaining = 30 if deadline is None else deadline - time.monotonic()
        if remaining <= 0:
            raise AIError('provider_connection_failed')
        if before_dispatch is not None:before_dispatch()
        try:
            with requester(request,timeout=remaining) as response:
                raw_response=response.read(1_000_001)
                if len(raw_response)>1_000_000:raise ValueError('provider_response_too_large')
                result=json.loads(raw_response)
        except HTTPError as exc:
            try:
                failure=json.loads(exc.read(16000))
                err=failure.get('error',{}) if isinstance(failure,dict) else {}
            except (ValueError,OSError):err={}
            if not isinstance(err,dict):err={}
            message=str(err.get('message','')).lower()
            raw=str(err.get('code') or err.get('type') or '')
            # Only retry a format incompatibility, never an authentication/billing error.
            allowed={'invalid_api_key','insufficient_quota','rate_limit_exceeded','model_not_found',
                     'permission_denied','unsupported_country_region_territory','insufficient_permissions',
                     'billing_not_active','authentication_error','insufficient_balance'}
            if exc.code==400 and json_mode and raw not in allowed and ('response_format' in message or 'json' in message):continue
            code=raw if raw in allowed else {401:'invalid_api_key',402:'insufficient_balance',
                  403:'permission_denied',404:'model_not_found',429:'provider_rate_or_quota_limit'}.get(exc.code,'invalid_request_error' if exc.code==400 else 'provider_http_error')
            raise AIError(code,exc.code) from None
        except (URLError,TimeoutError,OSError):raise AIError('provider_connection_failed') from None
        except (ValueError,TypeError):raise AIError('invalid_provider_response') from None
        try:
            choice=result['choices'][0]
            if choice.get('finish_reason')=='length':raise AIError('incomplete_provider_response')
            review=json.loads(choice['message']['content'])
            if not isinstance(review,dict) or review.get('decision') not in {'APPROVE','CAUTION','REJECT'}:raise ValueError()
            confidence=float(review['confidence'])
            if not math.isfinite(confidence) or not 0<=confidence<=100:raise ValueError()
            if not isinstance(review.get('reason'),str) or not review['reason'].strip():raise ValueError()
            warnings=review.get('warnings',[])
            if not isinstance(warnings,list) or not all(isinstance(w,str) for w in warnings):raise ValueError()
            if selection and review.get('decision')=='APPROVE' and review.get('plan_id') not in {'original','earlier_exits'}:raise ValueError()
            if validate_review is not None:
                validate_review(review)
            return {**({'plan_id':review.get('plan_id')} if selection else {}), 'decision':review['decision'],'confidence':round(confidence),
                    'reason':review['reason'][:1200],'warnings':[w[:300] for w in warnings[:10]]}
        except (AttributeError,KeyError,IndexError,ValueError,TypeError):raise AIError('invalid_provider_response') from None
    raise AIError('response_format_unsupported',400)
