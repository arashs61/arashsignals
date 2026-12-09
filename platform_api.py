"""Authenticated personal risk and bounded research adapters; no order authority."""
import hashlib
import json
from pathlib import Path
import re
import time
from urllib.parse import parse_qs

from invoice_registry import address_key, reserved_address_keys, shared_availability
from portfolio_risk_service import PortfolioRiskService
from scenario_research_service import ScenarioResearchService
from launch_readiness import build_launch_readiness
import low_tf_routes

SCENARIOS = ScenarioResearchService()
ROUTES = {
    '/api/account/risk-policy': {'GET', 'POST'},
    '/api/account/risk-check': {'POST'},
    '/api/scenario-research': {'GET', 'POST'},
    '/api/admin/launch-readiness': {'GET'},
    **low_tf_routes.ROUTES,
}


def market(payload, frames):
    symbol, frame = payload.get('symbol', ''), payload.get('timeframe', '')
    if (not isinstance(symbol, str) or not isinstance(frame, str)
            or not re.fullmatch(r'[A-Z0-9_]+:[A-Z0-9._-]{2,40}', symbol)
            or frame not in frames):
        raise ValueError('invalid_market_context')
    return symbol, frame


def _runtime_hashes(base):
    """Hash the runtime code and web assets shipped in this application image."""
    root = Path(base).resolve()
    paths = set(root.glob('*.py'))
    paths.update((root / 'vendor').rglob('*.py'))
    paths.update(path for path in (root / 'static').rglob('*')
                 if path.suffix.lower() in {
                     '.html', '.css', '.js', '.mjs', '.json', '.wasm', '.svg', '.png', '.jpg',
                     '.jpeg', '.webp', '.avif', '.gif', '.ico', '.woff', '.woff2', '.ttf', '.otf', '.eot',
                 })
    paths.update(root / name for name in (
        'requirements.txt', 'tools/data_backup.py', 'tools/verify_backup_receipt.py',
    ))
    required = {root / name for name in ('app.py', 'wsgi.py', 'platform_api.py', 'static/dashboard.html')}
    if not required.issubset(paths) or len(paths) > 1000:
        raise ValueError('Incomplete runtime manifest')
    result = {}
    for path in sorted(paths):
        if (not path.is_file() or not path.resolve().is_relative_to(root)
                or any(parent.is_symlink() for parent in (path, *path.parents) if parent != root and parent.is_relative_to(root))):
            raise ValueError('Invalid runtime manifest path')
        with path.open('rb') as stream:
            result[path.relative_to(root).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return result


def _verification(base, expected_build=None):
    """Runtime receipts exclude host packaging files but bind every runtime asset."""
    try:
        receipt = Path(base) / 'release_verification.json'
        if receipt.is_symlink():
            return {}
        value = json.loads(receipt.read_text(encoding='utf-8'))
        if not isinstance(value, dict) or (expected_build is not None and value.get('build') != expected_build):
            return {}
        if 'runtime_sha256' in value:
            members = value['runtime_sha256']
            if not isinstance(members, dict) or not members or members != _runtime_hashes(base):
                return {}
        else:
            # Legacy full-package receipts retain their original path contract.
            members = value['source_sha256']
            if not isinstance(members, dict) or not members or len(members) > 1000:
                return {}
            root = Path(base).resolve()
            for name, digest in members.items():
                if not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts:
                    return {}
                path = root / name
                if (path.is_symlink() or not path.resolve().is_relative_to(root)
                        or path.suffix not in {'.py', '.js', '.cjs', '.css', '.html', '.yaml', '.txt'}
                        or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
                    return {}
        return {key: value.get(key) is True for key in (
            'software_tests_passed', 'cross_user_auth_verified', 'manual_account_e2e_verified')}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _operations(data_dir, now=None):
    """Only a recent local verification receipt can attest backup/restore."""
    moment = time.time() if now is None else now
    try:
        v = json.loads((Path(data_dir) / 'backup_verification.json').read_text(encoding='utf-8'))
        stamp = v['verified_at']
        if (type(stamp) not in {int, float} or not 0 <= moment - stamp <= 86400
                or v.get('schema') != 1 or v.get('isolated_restore') is not True
                or not isinstance(v.get('archive_sha256'), str)
                or not re.fullmatch('[0-9a-f]{64}', v['archive_sha256'])
                or type(v.get('sqlite_checked')) is not int or v['sqlite_checked'] < 1):
            return {}
        return {'verified_backup': True, 'isolated_restore_verified': True}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def launch_report(a):
    import os
    config = a.get_membership_config()
    payment_mode = config.get('payment_mode', 'dedicated_address')
    with a.db() as con:
        if payment_mode == 'shared_amount':
            wallet = config.get('wallet_address', '')
            invoice_total = int(bool(wallet))
            invoice_available = int(bool(wallet) and not shared_availability(con, wallet, config['amount_usdt']))
        else:
            addresses = {address_key(address) for address in config['invoice_wallets']}
            invoice_total = len(addresses)
            invoice_available = len(addresses - reserved_address_keys(con))
        admins = con.execute("SELECT password_hash FROM users WHERE role='admin' AND active=1").fetchall()
    safe = bool(admins) and not any(a.password_ok(default, row['password_hash'])
        for row in admins for default in ('admin', 'ChangeMe_Immediately_2026'))
    runtime = _verification(a.BASE, getattr(a, 'APP_BUILD', None))
    # Local tests cannot attest an external hostname, mailbox or payment chain.
    runtime.update(public_http_e2e_verified=None, email_delivery_verified=None,
                   paid_registration_e2e_verified=None)
    return build_launch_readiness(
        deployment=os.getenv('ARASH_DEPLOYMENT', 'local'),
        public_origin=os.getenv('ARASH_PUBLIC_ORIGIN', ''),
        public_https=os.getenv('ARASH_PUBLIC_HTTPS') == '1', admin_password_safe=safe,
        smtp_configured=bool(a.get_smtp_config()), payment_enabled=bool(config['enabled']),
        invoice_total=invoice_total, invoice_available=invoice_available, payment_mode=payment_mode,
        runtime=runtime, backup=_operations(a.DB_PATH.parent), evidence={})


def dispatch(a, environ, start_response):
    path, method = environ.get('PATH_INFO', ''), environ.get('REQUEST_METHOD', 'GET')
    reply = lambda payload, status=200: a.json_response(start_response, payload, status)
    user = a.current_user(environ)
    if not user:
        return reply({'error': 'unauthorized'}, 401)
    if path == '/api/admin/launch-readiness' and user['role'] != 'admin':
        return reply({'error': 'forbidden'}, 403)
    if method not in ROUTES.get(path, set()):
        return reply({'error': 'method_not_allowed'}, 405)
    if path in low_tf_routes.ROUTES:
        return low_tf_routes.dispatch(a, environ, start_response, user, path, method)
    if path == '/api/admin/launch-readiness':
        if not a.LIMITS.allow('launch_report', user['id'], 12, 60):
            return reply({'error': 'rate_limit'}, 429)
        return reply(launch_report(a))
    if int(environ.get('CONTENT_LENGTH') or 0) > 65536:
        return reply({'error': 'request_too_large'}, 413)
    body = a.read_body(environ) if method == 'POST' else {
        k: v[0] for k, v in parse_qs(environ.get('QUERY_STRING', '')).items()}
    if not isinstance(body, dict):
        return reply({'error': 'invalid_request'}, 400)
    if method == 'POST' and not a.LIMITS.allow('personal_research', user['id'], 20, 60):
        return reply({'error': 'rate_limit'}, 429)
    try:
        if path == '/api/account/risk-policy':
            if set(body) - {'policy', 'expected_revision'}:
                raise ValueError('unexpected_fields')
            with a.db() as con:
                PortfolioRiskService.ensure_schema(con)
                service = PortfolioRiskService(con)
                if method == 'POST':
                    if 'policy' not in body:
                        raise ValueError('policy_required')
                    con.execute('BEGIN IMMEDIATE')
                    result = service.save_policy(user['id'], body['policy'],
                        expected_revision=body.get('expected_revision'))
                else:
                    result = service.load_policy(user['id'])
            return reply(result)
        if path == '/api/account/risk-check':
            if set(body) - {'proposal', 'positions', 'daily'} or 'proposal' not in body:
                raise ValueError('invalid_risk_request')
            with a.db() as con:
                PortfolioRiskService.ensure_schema(con)
                result = PortfolioRiskService(con).report(user['id'], body['proposal'],
                    positions=body.get('positions'), daily=body.get('daily'))
            return reply(result)
        if set(body) - {'symbol', 'timeframe', 'context_id', 'job_id'}:
            raise ValueError('unexpected_fields')
        symbol, frame = market(body, a.SIGNAL_TIMEFRAMES)
        descriptor = SCENARIOS.current_context(symbol, frame)
        current = descriptor.get('context_id') if descriptor.get('available') else None
        if method == 'POST':
            if not current or body.get('context_id') != current:
                return reply({'error': 'context_stale', 'context': descriptor}, 409)
            result = SCENARIOS.submit(user['id'], current, expected_context_id=current)
            return reply(result, 202)
        if body.get('job_id'):
            result = SCENARIOS.report(user['id'], body['job_id'], expected_context_id=current)
            # No current server snapshot is not evidence that an old job is fresh.
            result['context_matches'] = bool(current and result.get('context_id') == current)
            return reply(result)
        return reply({'context': descriptor})
    except ValueError as error:
        code = str(error)
        status = 404 if code == 'job_not_found' else 429 if code in {
            'queue_full', 'user_job_active'} else 409 if code in {
            'context_stale', 'context_mismatch', 'risk_policy_revision_conflict'} else 400
        return reply({'error': code[:100]}, status)
