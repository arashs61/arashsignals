"""Read-only public-launch evidence, separate from signal profitability.

The caller supplies facts from deployment/configuration and verification records.
This module does no I/O and never treats configured services as tested services.
Only whitelisted booleans, counts, fixed codes and fixed text leave the report.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit

REVISION = 'public_launch_evidence_v48'


def _fact(value):
    return value if type(value) is bool else None


def _count(value):
    return value if type(value) is int and 0 <= value <= 1000000 else None


def _record(value):
    return value if isinstance(value, dict) else {}


def _public_origin(value):
    """Reject placeholders and non-public endpoints, without returning the URL."""
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        origin = urlsplit(value)
        hostname = origin.hostname
        port = origin.port
        if (origin.scheme != 'https' or not hostname or origin.username is not None
                or origin.password is not None or origin.path not in {'', '/'}
                or origin.query or origin.fragment or port not in {None, 443}
                or '\\' in value or any(ch.isspace() for ch in value)):
            return False
        hostname = hostname.lower().rstrip('.')
        if (hostname in {'localhost', 'example.com', 'example.org', 'example.net'}
                or hostname.endswith(('.localhost', '.local', '.invalid', '.test', '.example'))
                or hostname.endswith(('.example.com', '.example.org', '.example.net'))
                or '.' not in hostname):
            return False
        try:
            return ipaddress.ip_address(hostname).is_global
        except ValueError:
            # Configuration evidence only: DNS, TLS and reachability are separate.
            return all(label and len(label) <= 63 and label[0] != '-'
                       and label[-1] != '-' and all(c.isascii() and (c.isalnum() or c == '-') for c in label)
                       for label in hostname.split('.'))
    except (ValueError, TypeError):
        return False


def build_launch_readiness(*, deployment='local', public_origin='', public_https=False,
                          admin_password_safe=None, smtp_configured=None,
                          payment_enabled=False, invoice_total=None, invoice_available=None,
                          payment_mode='dedicated_address', runtime=None, backup=None, evidence=None):
    """Build an explicit launch checklist; unknown evidence stays missing.

    runtime accepts exact booleans: software_tests_passed,
    cross_user_auth_verified, public_http_e2e_verified,
    manual_account_e2e_verified, email_delivery_verified,
    paid_registration_e2e_verified. backup accepts verified_backup and
    isolated_restore_verified. evidence accepts execution_costs_measured and
    prospective_performance_qualified. Additional keys are ignored, never echoed.

    These are evidence assertions by a trusted server-side caller, not settings
    that an HTTP client may use to self-certify a release.
    """
    run, copies, market = map(_record, (runtime, backup, evidence))
    checks = []
    paid = _fact(payment_enabled)

    def check(code, value, title, *, scope='technical', required=True,
              false_state='missing', configured_only=False):
        fact = _fact(value)
        checks.append({'code': code, 'scope': scope, 'required': bool(required),
                       'status': 'not_required' if not required else 'ready' if fact is True
                       else false_state if fact is False else 'missing',
                       'verified': fact, 'configured_only': configured_only, 'title': title})

    check('public_deployment', deployment == 'public', 'محیط سرور عمومی انتخاب شده است')
    check('public_origin', _public_origin(public_origin), 'دامنهٔ عمومی HTTPS تنظیم شده است', configured_only=True)
    check('secure_cookies', public_https is True or public_https == '1',
          'کوکی امن برای HTTPS فعال است', configured_only=True)
    check('administrator_password', admin_password_safe, 'رمز مدیر از رمزهای پیش‌فرض تغییر کرده است', false_state='blocked')
    check('software_verification', run.get('software_tests_passed'), 'آزمون نسخهٔ همین نرم‌افزار موفق بوده است')
    check('account_isolation', run.get('cross_user_auth_verified'), 'جداسازی حساب‌ها و محدودیت دسترسی آزموده شده است', false_state='blocked')
    check('verified_backup', copies.get('verified_backup'), 'نسخهٔ پشتیبان سازگار و بررسی‌شده موجود است')
    check('isolated_restore', copies.get('isolated_restore_verified'), 'بازیابی در محیط جداگانه آزموده شده است')
    check('public_browser_workflow', run.get('public_http_e2e_verified'), 'ورود، خروج و انقضای حساب روی دامنهٔ عمومی آزموده شده است')
    # A manual finite-expiry account remains a supported commercial workflow.
    # An unknown billing mode must not silently select the easier manual path.
    check('billing_mode_known', paid is not None, 'روش فعال‌سازی حساب مشخص است', scope='commercial')
    check('manual_accounts', run.get('manual_account_e2e_verified'), 'ساخت و انقضای حساب توسط مدیر آزموده شده است',
          scope='commercial', required=paid is not True)
    check('smtp_configuration', smtp_configured, 'سرویس ایمیل ثبت‌نام تنظیم شده است',
          scope='commercial', required=paid is True, configured_only=True)
    check('email_delivery', run.get('email_delivery_verified'), 'تحویل واقعی ایمیل فعال‌سازی آزموده شده است',
          scope='commercial', required=paid is True)
    total, available = _count(invoice_total), _count(invoice_available)
    pool_consistent = total is not None and available is not None and available <= total
    shared = payment_mode == 'shared_amount'
    invoice_label = ('صدور فاکتور با مبلغ دقیق روی آدرس مشترک ممکن است' if shared
                     else 'آدرس اختصاصی استفاده‌نشده برای فاکتور موجود است')
    check('invoice_pool', (available > 0) if pool_consistent else None,
          invoice_label, scope='commercial',
          required=paid is True, false_state='blocked', configured_only=True)
    check('paid_registration', run.get('paid_registration_e2e_verified'),
          'ثبت‌نام، فاکتور، تأیید سروری پرداخت و تمدید روی محیط عمومی آزموده شده است',
          scope='commercial', required=paid is True)
    check('measured_execution_costs', market.get('execution_costs_measured'),
          'هزینهٔ اجرای همین بروکر و نماد با شاهد معتبر مشخص است', scope='signal_evidence')
    check('independent_performance', market.get('prospective_performance_qualified'),
          'عملکرد مستقل مدل طبق پروتکل تعیین‌شده تأیید شده است', scope='signal_evidence')

    def passed(scope):
        return all(item['status'] == 'ready' for item in checks if item['scope'] == scope and item['required'])

    technical, workflow, signal = (passed(scope) for scope in ('technical', 'commercial', 'signal_evidence'))
    public_preconditions = technical and workflow
    if any(item['required'] and item['status'] == 'blocked' for item in checks if item['scope'] != 'signal_evidence'):
        state = 'blocked'
    elif public_preconditions:
        state = 'verified_public_workflow'
    elif deployment != 'public':
        state = 'waiting_for_public_environment'
    else:
        state = 'verification_required'
    return {'revision': REVISION, 'state': state,
            'deployment': 'public' if deployment == 'public' else 'local',
            'membership_mode': 'automatic_paid_registration' if paid is True
            else 'manual_admin_activation' if paid is False else 'unknown',
            'technical_public_ready': technical,
            'commercial_workflow_ready': public_preconditions,
            'signal_evidence_ready': signal,
            'profitability_guaranteed': False,
            'invoice_pool': {'configured': total, 'available': available if pool_consistent else None,
                             'payment_mode': payment_mode,
                             'never_reuse_consumed_addresses': not shared},
            'checks': checks,
            'note': 'تنظیم‌شدن سرویس با آزمون واقعی آن فرق دارد. نتیجهٔ آمادگی انتشار، تضمین دقت یا سود سیگنال نیست.'}
