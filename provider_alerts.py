"""Read-only admin alerts from observed AI failures and the local quota ledger."""
import math
import time

from provider_health import identity
from request_limits import effective_limit, RequestLimits

CREDIT_ERRORS = frozenset({'insufficient_quota', 'insufficient_balance', 'billing_not_active'})
AUTH_ERRORS = frozenset({'invalid_api_key', 'authentication_error', 'insufficient_permissions', 'permission_denied'})
RATE_ERRORS = frozenset({'rate_limit_exceeded', 'provider_rate_or_quota_limit'})


def _service_alert(con, config, now):
    service_name = str(config.get('provider') or '')[:40]
    key = identity(config)
    last = con.execute('SELECT id,ok,error,checked_at FROM provider_health_events '
        'WHERE identity=? AND checked_at<=? ORDER BY checked_at DESC,id DESC LIMIT 1', (key, now)).fetchone()
    billing = con.execute('SELECT id,checked_at FROM provider_health_events '
        "WHERE identity=? AND checked_at<=? AND ok=0 AND error IN (?,?,?) "
        'ORDER BY checked_at DESC,id DESC LIMIT 1', (key, now, *sorted(CREDIT_ERRORS))).fetchone()
    # A timeout after a billing rejection does not establish recovery.
    if billing and not con.execute('SELECT 1 FROM provider_health_events WHERE identity=? AND ok=1 '
            'AND checked_at<=? AND (checked_at>? OR (checked_at=? AND id>?)) LIMIT 1',
            (key, now, billing[1], billing[1], billing[0])).fetchone():
        return {'code':'api_credit_unavailable', 'severity':'error', 'provider':service_name,
                'observed_at':billing[1], 'stale':now-billing[1]>900, 'recovery_verified':False}
    if last and not last[1]:
        error = last[2]
        code = ('api_authentication_failed' if error in AUTH_ERRORS else
                'api_provider_limit' if error in RATE_ERRORS else 'api_connection_unavailable')
        return {'code':code, 'severity':'warning', 'provider':service_name, 'observed_at':last[3],
                'stale':now-last[3]>900, 'recovery_verified':False}
    return None


def snapshot(con, config, actor, *, enabled=True, user_limit=20, central_limit=100, now=None, backup=None):
    """Never call a provider, spend quota or infer a monetary balance."""
    now = float(time.time() if now is None else now)
    if not math.isfinite(now) or now <= 0:
        raise ValueError('invalid_alert_time')
    tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    backup = backup or {}
    backup_configured = bool(backup.get('api_key'))
    primary_configured = bool(config.get('api_key'))
    effective_config = config if enabled and primary_configured else backup or config
    result = {'enabled': bool(enabled or backup_configured), 'configured': primary_configured or backup_configured,
              'provider': str(effective_config.get('provider') or '')[:40], 'alerts': [],
              'checked_at': now, 'balance_known': False, 'provider_calls': 0,
              'entry_authority': False, 'budgets': []}
    if not result['enabled'] or not result['configured']:
        return result
    if 'provider_health_events' in tables:
        for service, available in ((config, enabled and primary_configured), (backup, backup_configured)):
            if available:
                alert = _service_alert(con, service, now)
                if alert:
                    result['alerts'].append(alert)
    if 'request_limits' in tables:
        for scope, who, limit in (('ai_user_day',actor,user_limit),('ai_central_day','central',central_limit)):
            limit=max(0,int(limit));bucket=int(now//86400)
            if 'request_limit_bonuses' in tables:
                limit=effective_limit(con,scope,who,limit,86400,now)
            row=con.execute('SELECT count FROM request_limits WHERE scope=? AND identity=? AND bucket=?',
                            (scope,RequestLimits.identity(who),bucket)).fetchone()
            used=max(0,int(row[0])) if row else 0
            budget={'scope':scope,'limit':limit,'used':used,'remaining':max(0,limit-used),
                    'resets_at':(bucket+1)*86400}
            result['budgets'].append(budget)
            if used>=limit:
                result['alerts'].append({'code':'site_daily_limit','severity':'warning',**budget})
    return result
