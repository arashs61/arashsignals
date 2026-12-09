"""Deterministic personal risk evidence; no signal authority or broker orders.

All amounts use the explicitly declared account currency. Quantity means lots
or contracts, multiplied by contract_size to obtain base units. Missing costs,
inventory and conversion rates remain unknown. No inputs are modified.
"""
from __future__ import annotations

import math
import re
import time

REVISION = 'personal_portfolio_risk_v48'
DEFAULT_DAILY_LOSS_LIMIT_PERCENT = 2.
MAX_ITEMS = 1000
LIMIT_FIELDS = ('max_trade_risk_percent', 'max_portfolio_risk_percent',
                'max_gross_exposure_percent', 'max_instrument_exposure_percent',
                'daily_loss_limit_percent', 'max_daily_trades', 'max_open_positions')
POLICY_FIELDS = set(LIMIT_FIELDS) | {'account_currency', 'account_equity',
    'declaration_source', 'declared_at', 'quote_ttl_seconds',
    'inventory_ttl_seconds', 'day_utc_offset_minutes'}


def _number(value):
    if value is None or isinstance(value, bool):
        raise ValueError('invalid_number')
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError('invalid_number') from None
    if not math.isfinite(result):
        raise ValueError('invalid_number')
    return result


def _text(value, maximum=120):
    return value.strip() if isinstance(value, str) and 0 < len(value.strip()) <= maximum else None


def _currency(value):
    value = _text(value, 12)
    return value.upper() if value and re.fullmatch('[A-Za-z][A-Za-z0-9]{1,11}', value) else None


def _stamp(value, now):
    stamp = _number(value)
    if stamp <= 0 or stamp > now + 5:
        raise ValueError('invalid_time')
    return stamp


def validate_policy(policy, *, now=None):
    """Normalize only explicit declarations; no balance or contract defaults."""
    moment = _number(time.time() if now is None else now)
    if moment <= 0 or not isinstance(policy, dict) or set(policy) - POLICY_FIELDS:
        raise ValueError('invalid_risk_policy')
    result = dict.fromkeys(POLICY_FIELDS)
    result.update(daily_loss_limit_percent=DEFAULT_DAILY_LOSS_LIMIT_PERCENT,
                  quote_ttl_seconds=30., inventory_ttl_seconds=86400.,
                  day_utc_offset_minutes=0)
    result.update(policy)
    for field in ('account_currency',):
        if result[field] is not None:
            result[field] = _currency(result[field])
            if not result[field]:
                raise ValueError('invalid_' + field)
    if result['declaration_source'] is not None:
        result['declaration_source'] = _text(result['declaration_source'], 200)
        if not result['declaration_source']:
            raise ValueError('invalid_policy_source')
    if result['declared_at'] is not None:
        try:
            result['declared_at'] = _stamp(result['declared_at'], moment)
        except ValueError:
            raise ValueError('invalid_policy_declaration_time') from None
    maxima = {'account_equity': 1e15, 'max_trade_risk_percent': 10.,
        'max_portfolio_risk_percent': 100., 'max_gross_exposure_percent': 1e6,
        'max_instrument_exposure_percent': 1e6, 'daily_loss_limit_percent': 10.,
        'max_daily_trades': 10000, 'max_open_positions': 10000,
        'quote_ttl_seconds': 300., 'inventory_ttl_seconds': 86400.}
    for field, maximum in maxima.items():
        value = result[field]
        if value is None and field not in {'quote_ttl_seconds', 'inventory_ttl_seconds'}:
            continue
        try:
            value = _number(value)
        except ValueError:
            raise ValueError('invalid_' + field) from None
        zero_allowed = field in LIMIT_FIELDS
        if value < 0 or (value == 0 and not zero_allowed) or value > maximum:
            raise ValueError('invalid_' + field)
        if field in {'max_daily_trades', 'max_open_positions'} and value != int(value):
            raise ValueError('invalid_' + field)
        result[field] = int(value) if field in {'max_daily_trades', 'max_open_positions'} else value
    try:
        offset = _number(result['day_utc_offset_minutes'])
        if offset != int(offset) or not -720 <= offset <= 840:
            raise ValueError('invalid_offset')
        result['day_utc_offset_minutes'] = int(offset)
    except ValueError:
        raise ValueError('invalid_day_utc_offset_minutes') from None
    return result


def day_window(now, policy):
    """Fixed explicit UTC offset; no assumed exchange session or local timezone."""
    offset = policy.get('day_utc_offset_minutes', 0) * 60
    start = math.floor((_number(now) + offset) / 86400) * 86400 - offset
    return start, start + 86400


def _reason(reasons, code, scope, *, severity='unknown', **evidence):
    reasons.append({'code': code, 'scope': scope, 'severity': severity, **evidence})


def _identity(item):
    values = [_text(item.get(field), 80) for field in ('instrument', 'venue', 'market_type')]
    if not all(values) or values[2].lower() not in {'spot', 'futures', 'cfd'}:
        return None
    return dict(zip(('instrument', 'venue', 'market_type'),
                    (values[0].upper(), values[1].upper(), values[2].lower())))


def _bound(item, identity):
    return isinstance(item, dict) and _identity(item) == identity


def _fresh_quote(item, identity, policy, now, reasons, scope):
    quote = item.get('quote')
    if not isinstance(quote, dict):
        _reason(reasons, 'fresh_quote_missing', scope)
        return None
    if (not identity or not _bound(quote, identity) or not _text(quote.get('source'), 200)
            or not _text(item.get('source_id'), 128)
            or quote.get('source_id') != item.get('source_id')):
        _reason(reasons, 'quote_context_mismatch', scope)
        return None
    try:
        receipt = _stamp(quote.get('received_at'), now)
        if now - receipt >= policy['quote_ttl_seconds']:
            _reason(reasons, 'quote_stale', scope)
            return None
        if quote.get('exchange_time') is not None:
            stamp = _stamp(quote['exchange_time'], now)
            if stamp > receipt + 5 or now - stamp >= policy['quote_ttl_seconds']:
                _reason(reasons, 'exchange_quote_timestamp_stale_or_future', scope)
                return None
        price = _number(quote.get('price'))
        if price <= 0:
            raise ValueError('invalid_price')
        return price
    except ValueError:
        _reason(reasons, 'invalid_quote_price_or_time', scope)
        return None


def _risk(item, policy, now, reasons, scope, *, position=False):
    result = {'status': 'unknown', 'instrument': None, 'side': None,
              'entry_reference': None, 'base_quantity': None, 'remaining_quantity': None,
              'entry_reference_basis': 'fresh_mark' if position else 'adverse_plan_or_quote',
              'gross_exposure_account': None, 'gross_stop_risk_account': None,
              'round_trip_cost_account': None, 'risk_at_stop_account': None}
    if not isinstance(item, dict):
        _reason(reasons, 'invalid_position' if position else 'invalid_proposal', scope)
        return result
    identity = _identity(item)
    if not identity:
        _reason(reasons, 'instrument_identity_missing', scope)
    else:
        result.update(identity)
    side = {'BUY': 'LONG', 'LONG': 'LONG', 'SELL': 'SHORT', 'SHORT': 'SHORT'}.get(str(item.get('side', '')).upper())
    result['side'] = side
    if not side:
        _reason(reasons, 'invalid_side', scope)
    try:
        _stamp(item.get('declared_at'), now)
        if not _text(item.get('declaration_source'), 200):
            raise ValueError('missing_source')
        unit_binding = True
    except ValueError:
        unit_binding = False
        _reason(reasons, 'unit_declaration_source_or_time_missing', scope)
    values = {}
    for field in ('entry', 'stop', 'quantity', 'contract_size', 'quote_to_account_rate'):
        try:
            values[field] = _number(item.get(field))
            if values[field] <= 0:
                raise ValueError('nonpositive')
        except ValueError:
            values[field] = None
            _reason(reasons, field + '_missing_or_invalid', scope)
    quote_currency, account_currency = _currency(item.get('quote_currency')), _currency(item.get('account_currency'))
    if not quote_currency or not account_currency or account_currency != policy.get('account_currency'):
        _reason(reasons, 'currency_binding_missing_or_mismatched', scope)
        unit_binding = False
    remaining = values['quantity']
    if position:
        try:
            remaining = _number(item.get('remaining_quantity'))
            if remaining < 0 or values['quantity'] is None or remaining > values['quantity']:
                raise ValueError('invalid_remaining')
        except ValueError:
            remaining = None
            _reason(reasons, 'remaining_quantity_missing_or_invalid', scope)
    result['remaining_quantity'] = remaining
    # A fully exited, explicitly sized position needs no current market quote.
    if position and remaining == 0 and unit_binding and all(v is not None for v in values.values()) and identity and side:
        result.update(status='known', base_quantity=0., gross_exposure_account=0.,
                      gross_stop_risk_account=0., round_trip_cost_account=0., risk_at_stop_account=0.)
        return result
    fresh = _fresh_quote(item, identity, policy, now, reasons, scope)
    entry, stop = values['entry'], values['stop']
    if entry and stop and side:
        # An existing position may have a profit-protecting stop beyond its
        # original fill. For a new proposal the stop must still oppose entry.
        geometry_ref = fresh if position else entry
        if geometry_ref is not None and not (stop < geometry_ref if side == 'LONG' else stop > geometry_ref):
            _reason(reasons, 'invalid_stop_geometry', scope, severity='blocked')
            stop = None
        if fresh is not None:
            result['entry_reference'] = fresh if position else max(entry, fresh) if side == 'LONG' else min(entry, fresh)
            if stop is not None and (fresh <= stop if side == 'LONG' else fresh >= stop):
                _reason(reasons, 'stop_already_reached_at_quote', scope, severity='blocked')
    if (quote_currency and quote_currency == account_currency
            and values['quote_to_account_rate'] not in (None, 1.)):
        values['quote_to_account_rate'] = None
        _reason(reasons, 'same_currency_conversion_must_be_one', scope)
    base = None
    if unit_binding and remaining is not None and values['contract_size'] is not None:
        base = remaining * values['contract_size']
        if math.isfinite(base):
            result['base_quantity'] = base
        else:
            base = None
            _reason(reasons, 'numeric_overflow', scope)
    ref, rate = result['entry_reference'], values['quote_to_account_rate']
    if ref is not None and base is not None and rate is not None and identity and side:
        exposure = ref * base * rate
        if math.isfinite(exposure):
            result['gross_exposure_account'] = exposure
        else:
            _reason(reasons, 'numeric_overflow', scope)
        if stop is not None:
            risk = abs(ref - stop) * base * rate
            if math.isfinite(risk):
                result['gross_stop_risk_account'] = risk
            else:
                _reason(reasons, 'numeric_overflow', scope)
    costs = item.get('costs')
    try:
        if (not identity or not _bound(costs, identity)
                or _currency(costs.get('currency')) != account_currency
                or not _text(costs.get('source'), 200)):
            raise ValueError('binding')
        _stamp(costs.get('declared_at'), now)
        amount = _number(costs.get('round_trip_account'))
        if amount < 0:
            raise ValueError('negative_cost')
        # Costs cover the supplied remaining quantity, never silently prorated.
        if position and costs.get('quantity') != remaining:
            raise ValueError('remaining_cost_binding')
        result['round_trip_cost_account'] = amount
    except (ValueError, TypeError, AttributeError):
        _reason(reasons, 'execution_cost_missing_or_unbound', scope)
    gross, cost = result['gross_stop_risk_account'], result['round_trip_cost_account']
    if gross is not None and cost is not None and math.isfinite(gross + cost):
        result['risk_at_stop_account'] = gross + cost
    if result['risk_at_stop_account'] is not None and result['gross_exposure_account'] is not None:
        result['status'] = 'known'
    return result


def _inventory(positions, proposal, policy, now, reasons):
    complete, items = False, []
    if isinstance(positions, dict) and isinstance(positions.get('items'), list) and len(positions['items']) <= MAX_ITEMS:
        items = positions['items']
        try:
            stamp = _stamp(positions.get('as_of'), now)
            complete = (positions.get('complete') is True and bool(_text(positions.get('source'), 200))
                        and now - stamp < policy['inventory_ttl_seconds'])
        except ValueError:
            pass
    if not complete:
        _reason(reasons, 'position_inventory_incomplete_or_stale', 'portfolio')
    assessed, seen = [], set()
    for index, item in enumerate(items):
        scope = 'position:' + str(index)
        position_id = _text(item.get('position_id'), 120) if isinstance(item, dict) else None
        if position_id is None or position_id in seen:
            complete = False
            _reason(reasons, 'position_identity_missing_or_duplicate', scope)
        seen.add(position_id)
        assessed.append(_risk(item, policy, now, reasons, scope, position=True))
    def subtotal(values):
        try:
            value = math.fsum(values)
            if not math.isfinite(value):
                raise ValueError('nonfinite_total')
            return value
        except (OverflowError, ValueError):
            _reason(reasons, 'portfolio_numeric_overflow', 'portfolio')
            return None
    known_risk = subtotal(p['risk_at_stop_account'] for p in assessed if p['risk_at_stop_account'] is not None)
    known_exposure = subtotal(p['gross_exposure_account'] for p in assessed if p['gross_exposure_account'] is not None)
    risk_known = complete and all(p['risk_at_stop_account'] is not None for p in assessed)
    exposure_known = complete and all(p['gross_exposure_account'] is not None for p in assessed)
    open_known = complete and all(p['remaining_quantity'] is not None for p in assessed)
    matching = [p for p in assessed if p['instrument'] == proposal['instrument'] and p['remaining_quantity'] != 0]
    overlap = sum(p['remaining_quantity'] is not None and p['remaining_quantity'] > 0 for p in matching)
    if overlap:
        _reason(reasons, 'same_instrument_overlap', 'portfolio', severity='info', count=overlap)
    matching_exposure = subtotal(p['gross_exposure_account'] for p in matching if p['gross_exposure_account'] is not None)
    result = {'inventory_complete': complete, 'positions': assessed,
        'known_position_count': len(assessed), 'open_position_count': sum(p['remaining_quantity'] > 0 for p in assessed) if open_known else None,
        'known_gross_risk_account': known_risk, 'known_gross_exposure_account': known_exposure,
        'gross_risk_account': known_risk if risk_known else None,
        'gross_exposure_account': known_exposure if exposure_known else None,
        'same_instrument_position_count': overlap if open_known else None,
        'after_proposal_risk_account': None, 'after_proposal_gross_exposure_account': None,
        'after_proposal_instrument_exposure_account': None}
    for target, subtotal, known, addition in (
        ('after_proposal_risk_account', known_risk, risk_known, proposal['risk_at_stop_account']),
        ('after_proposal_gross_exposure_account', known_exposure, exposure_known, proposal['gross_exposure_account']),
        ('after_proposal_instrument_exposure_account', matching_exposure, exposure_known, proposal['gross_exposure_account'])):
        if known and subtotal is not None and addition is not None and math.isfinite(subtotal + addition):
            result[target] = subtotal + addition
    return result


def _daily(daily, policy, now, reasons):
    start, end = day_window(now, policy)
    result = {'day_start': start, 'day_end': end, 'net_pnl_account': None,
              'known_net_pnl_subtotal_account': 0., 'opened_count': None, 'complete': False}
    if not isinstance(daily, dict) or not isinstance(daily.get('items'), list) or len(daily['items']) > MAX_ITEMS:
        _reason(reasons, 'daily_history_missing', 'daily')
        return result
    complete = (daily.get('complete') is True and bool(_text(daily.get('source'), 200))
        and daily.get('day_start') == start and daily.get('day_end') == end
        and _currency(daily.get('currency')) == policy.get('account_currency'))
    seen, amounts = {}, []
    for item in daily['items']:
        try:
            if not isinstance(item, dict) or not _text(item.get('event_id'), 120):
                raise ValueError('invalid_event')
            stamp, pnl = _stamp(item.get('occurred_at'), now), _number(item.get('pnl'))
            if not start <= stamp < end:
                raise ValueError('outside_day')
            identity = item['event_id']
            if identity in seen:
                if seen[identity] != (stamp, pnl):
                    raise ValueError('conflicting_event')
                continue
            seen[identity] = (stamp, pnl)
            amounts.append(pnl)
        except (ValueError, TypeError):
            complete = False
            _reason(reasons, 'daily_event_invalid_or_conflicting', 'daily')
    try:
        subtotal = math.fsum(amounts)
    except (ValueError, OverflowError):
        subtotal = None
    if subtotal is None or not math.isfinite(subtotal):
        complete, subtotal = False, None
    result['known_net_pnl_subtotal_account'] = subtotal
    if complete:
        result.update(complete=True, net_pnl_account=subtotal)
    else:
        _reason(reasons, 'daily_history_incomplete_or_mismatched', 'daily')
    try:
        count = _number(daily.get('opened_count'))
        if count < 0 or count != int(count) or not complete:
            raise ValueError('invalid_count')
        result['opened_count'] = int(count)
    except ValueError:
        _reason(reasons, 'daily_opened_count_unknown', 'daily')
    return result


def assess_portfolio(proposal, positions, policy, now, *, daily=None):
    """Assess declared personal limits, keeping unknowns and known blockers.

    Exact equality to a risk/exposure cap is permitted; reaching the daily loss
    threshold or the daily/open-position count cap prevents another proposal.
    Opposing positions never offset gross exposure or stop risk. This result is
    display evidence and must never block recording an already executed trade.
    """
    moment = _number(now)
    if moment <= 0:
        raise ValueError('invalid_now')
    reasons = []
    try:
        normalized = validate_policy(policy, now=moment)
        policy_valid = True
    except ValueError:
        normalized, policy_valid = validate_policy({}, now=moment), False
        _reason(reasons, 'stored_or_supplied_policy_invalid', 'policy')
    policy_declared = bool(normalized['declaration_source'] and normalized['declared_at'])
    equity = normalized['account_equity'] if policy_declared else None
    if equity is None or not normalized['account_currency']:
        _reason(reasons, 'account_equity_or_currency_unknown', 'policy')
    if not policy_declared:
        _reason(reasons, 'policy_source_or_time_missing', 'policy')
    proposed = _risk(proposal, normalized, moment, reasons, 'proposal')
    portfolio = _inventory(positions, proposed, normalized, moment, reasons)
    day = _daily(daily, normalized, moment, reasons)
    checks = []
    metrics = (
        ('max_trade_risk_percent', proposed['risk_at_stop_account'], 'trade_risk_limit_exceeded', False),
        ('max_portfolio_risk_percent', portfolio['after_proposal_risk_account'], 'portfolio_risk_limit_exceeded', False),
        ('max_gross_exposure_percent', portfolio['after_proposal_gross_exposure_account'], 'gross_exposure_limit_exceeded', False),
        ('max_instrument_exposure_percent', portfolio['after_proposal_instrument_exposure_account'], 'instrument_exposure_limit_exceeded', False),
        ('daily_loss_limit_percent', max(0., -day['net_pnl_account']) if day['net_pnl_account'] is not None else None, 'daily_loss_lock', True),
        ('max_daily_trades', day['opened_count'], 'daily_trade_limit_reached', True),
        ('max_open_positions', portfolio['open_position_count'], 'open_position_limit_reached', True))
    for field, measured, code, at_cap in metrics:
        configured = normalized[field]
        percent = field.endswith('_percent')
        limit = equity * configured / 100 if percent and equity is not None and configured is not None else configured if not percent else None
        check = {'control': field, 'status': 'unknown', 'measured': measured, 'limit': limit}
        if configured == 0 and policy_declared:
            check['status'] = 'disabled'
        elif configured is None:
            _reason(reasons, 'limit_not_declared', field)
        elif not policy_declared or measured is None or limit is None:
            _reason(reasons, 'limit_inputs_unknown', field)
        else:
            violated = measured >= limit if at_cap else measured > limit
            check['status'] = 'blocked' if violated else 'passed'
            if violated:
                _reason(reasons, code, field, severity='blocked', measured=measured, limit=limit)
        checks.append(check)
    # Preserve deterministic ordering, but suppress duplicate parsing reasons.
    unique, keys = [], set()
    for reason in reasons:
        key = (reason['code'], reason['scope'], reason['severity'])
        if key not in keys:
            unique.append(reason)
            keys.add(key)
    blocked = any(r['severity'] == 'blocked' for r in unique)
    unknown = (not policy_valid or any(r['severity'] == 'unknown' for r in unique))
    status = 'blocked' if blocked else 'unknown' if unknown else 'within_declared_limits'
    return {'revision': REVISION, 'scope': 'personal_declared_account', 'status': status,
        'eligible': False if blocked else None if unknown else True,
        'entry_authority': False, 'executed_trade_recording_allowed': True,
        'checked_at': moment, 'account_currency': normalized['account_currency'],
        'proposal': proposed, 'portfolio': portfolio, 'daily': day, 'checks': checks,
        'policy': normalized if policy_valid else None, 'reasons': unique,
        'limitations': ['User declarations and site records are not a connected broker account.',
            'Stops and declared costs are risk estimates, not guaranteed maximum losses.',
            'Personal eligibility does not change global signal qualification or approve an order.']}
