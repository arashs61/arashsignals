"""Persistent connection observations; a successful test never approves a trade."""
import hashlib
import json
import math
import time

REVISION='provider_health_v41'
ERRORS=frozenset({'invalid_api_key','insufficient_quota','rate_limit_exceeded','model_not_found',
 'permission_denied','unsupported_country_region_territory','insufficient_permissions',
 'billing_not_active','authentication_error','insufficient_balance','provider_connection_failed',
 'provider_rate_or_quota_limit','provider_http_error','invalid_request_error','invalid_provider_response',
 'incomplete_provider_response','response_format_unsupported'})

def identity(config):
    # Transient generation options do not change the connection being tested.
    value={k:str(config.get(k) or '') for k in ('provider','model','base_url','api_key')}
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS provider_health_events(
      id INTEGER PRIMARY KEY,identity TEXT NOT NULL,provider TEXT NOT NULL,model TEXT NOT NULL,
      ok INTEGER NOT NULL,error TEXT NOT NULL,checked_at REAL NOT NULL,source TEXT NOT NULL)''')
    con.execute('CREATE INDEX IF NOT EXISTS idx_provider_health_latest ON provider_health_events(identity,checked_at,id)')

def record(con,config,ok,error='',*,now=None,source='transport'):
    stamp=float(time.time() if now is None else now)
    if not math.isfinite(stamp) or stamp<=0 or not isinstance(ok,bool):raise ValueError('invalid_health_observation')
    if source not in {'transport','authorized_diagnostic'}:raise ValueError('invalid_health_source')
    provider=str(config.get('provider') or '')[:40];model=str(config.get('model') or '')[:120]
    code='' if ok else error if error in ERRORS else 'provider_http_error'
    con.execute('INSERT INTO provider_health_events(identity,provider,model,ok,error,checked_at,source) VALUES(?,?,?,?,?,?,?)',
                (identity(config),provider,model,int(ok),code,stamp,source))

def public(con,config,*,now=None,max_age=900):
    result={'revision':REVISION,'tested':False,'entry_authority':False,'fresh':False,'current_ok':None}
    if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='provider_health_events'").fetchone():return result
    stamp=float(time.time() if now is None else now)
    row=con.execute('SELECT ok,error,checked_at,source FROM provider_health_events WHERE identity=? ORDER BY checked_at DESC,id DESC LIMIT 1',(identity(config),)).fetchone()
    if not row:return result
    ok,error,checked,source=row
    fresh=math.isfinite(stamp) and 0<=stamp-checked<=max_age
    result.update(tested=True,ok=bool(ok),error=error,checked_at=checked,source=source,
                  fresh=fresh,current_ok=bool(ok) if fresh else None)
    return result
