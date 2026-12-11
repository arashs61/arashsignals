"""Read-only dashboard projection of the scheduler's market analysis."""

import json
import math
import re
import time

from decision_state import decision_snapshot
from market_feeds import CRYPTO_VENUES, instrument
from reversal_watch import inspect as inspect_reversal
from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS
from trade_tracker import parse_utc_timestamp
from tracking_recovery import recorded_tracking_source


NEWS_VALID_SECONDS = 900
MOVEMENT_VALID_SECONDS = 180
MOVEMENT_THRESHOLDS = {"1": .01, "5": .02}
UNAVAILABLE_STATES = {
    "market_data_unavailable", "untrusted_source", "stale_market_data",
    "analysis_failed", "invalid_engine_configuration", "not_enough_candles",
}


def mapping(value):
    return value if isinstance(value, dict) else {}


def object_json(raw):
    try:
        return mapping(json.loads(raw))
    except (ValueError, TypeError):
        return {}


def number(value, *, low=0, high=None):
    if type(value) not in (int, float):
        return None
    try:
        if math.isfinite(value) and low <= value and (high is None or value <= high):
            return value
    except OverflowError:
        pass
    return None


def positive(value):
    result = number(value)
    return result if result and result > 0 else None


def integer(value):
    return value if type(value) is int and 0 <= value <= 2**53 - 1 else None


def code(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_]{1,80}", value) else None


def news_projection(news, now):
    news = mapping(news)
    checked = positive(news.get("checked_at"))
    state = news.get("state")
    if not checked or not 0 <= now - checked <= NEWS_VALID_SECONDS or state not in (
        "clear", "risk", "event_pause", "unavailable"
    ):
        return None
    asset_articles = news.get("asset_articles")
    macro_articles = news.get("macro_articles")
    articles = (asset_articles[:6] if isinstance(asset_articles, list) else [])
    articles += (macro_articles[:6] if isinstance(macro_articles, list) else [])
    risk_urls = news.get("risks")
    risk_urls = [url for url in risk_urls[:12] if isinstance(url, str)] if isinstance(risk_urls, list) else []
    risks = []
    for article in articles:
        article = mapping(article)
        title = article.get("title")
        if isinstance(title, str) and article.get("url") in risk_urls and title not in risks:
            risks.append(title[:180])
    return {
        "state": state,
        "allow_entry": news.get("allow_entry") is True and state == "clear",
        "checked_at": checked,
        "signature": (news["signature"] if isinstance(news.get("signature"), str)
                      and re.fullmatch(r"[a-f0-9]{64}", news["signature"]) else None),
        "risks": risks[:3],
        "article_count": len(articles),
    }


def forecast_projection(status, symbol, frame, closed_open):
    forecast = mapping(status.get("price_forecast"))
    if (forecast.get("available") is not True or forecast.get("symbol") != symbol
            or forecast.get("timeframe") != frame or forecast.get("as_of_bar") != closed_open):
        return []
    horizons = forecast.get("horizons")
    if not isinstance(horizons, list):
        return []
    result = {}
    for detail in horizons[:4]:
        detail = mapping(detail)
        bars = detail.get("horizon_bars")
        if type(bars) is not int or bars not in (3, 6) or detail.get("available") is not True:
            continue
        point, low, high = (positive(detail.get(key)) for key in ("point_price", "low", "high"))
        if point is None or low is None or high is None or not low <= point <= high:
            continue
        result[bars] = {
            "horizon_bars": bars,
            "horizon_seconds": bars * TIMEFRAME_SECONDS[frame],
            "point_price": point,
            "low": low,
            "high": high,
            "model": code(detail.get("model")),
            "audit_samples": integer(detail.get("audit_samples")),
            "observed_coverage": number(detail.get("observed_coverage"), high=1),
            "validated_for_research_use": detail.get("validated_for_research_use") is True,
            "mae_bps": number(detail.get("mae_bps")),
            "baseline_mae_bps": number(detail.get("baseline_mae_bps")),
        }
    return [result[bars] for bars in sorted(result)]


def model_projection(status, closed_open, approved_plan):
    ml = mapping(status.get("ml"))
    outcome = mapping(status.get("trade_outcome_model"))
    direction = ml.get("signal")
    available = (ml.get("available") is True and ml.get("last_candle_time") == closed_open
                 and direction in ("LONG", "SHORT", "WAIT"))
    audit = mapping(mapping(ml.get("validation")).get("quality_target")) if available else {}
    probabilities = (
        {name: number(ml.get("probability_" + name), high=1) for name in ("long", "short", "wait")}
        if available else {}
    )
    if not probabilities or None in probabilities.values() or abs(sum(probabilities.values()) - 1) > .005:
        probabilities = None
    tp1_probability = None
    if approved_plan:
        targets = mapping(outcome.get("target_path")).get("targets")
        if isinstance(targets, list):
            for target in targets[:3]:
                target = mapping(target)
                if target.get("target") == 1 and target.get("estimate_available") is True:
                    tp1_probability = number(target.get("probability_hit_before_stop"), high=1)
                    break
    return {
        "direction": direction if available else None,
        "confidence": number(ml.get("confidence"), high=1) if available else None,
        "confidence_required": number(ml.get("min_confidence"), high=1) if available else None,
        "validation_samples": integer(audit.get("samples")),
        "validation_required": integer(audit.get("minimum_samples")),
        "validation_passed": audit.get("supported") is True,
        "probabilities": probabilities,
        "outcome_approved": outcome.get("approved") is True,
        "outcome_reason": code(outcome.get("reason")),
        "probability_profit": number(outcome.get("probability_profit"), high=1) if approved_plan else None,
        "p_tp1_before_stop": tp1_probability,
    }


def plan_projection(record, tracking, kind):
    record = mapping(record)
    side = record.get("side")
    prices = {name: positive(record.get(name)) for name in ("entry", "stop", "tp1", "tp2", "tp3")}
    if None in prices.values():
        return None
    entry, stop, first, second, third = (prices[k] for k in ("entry", "stop", "tp1", "tp2", "tp3"))
    if not ((side == "LONG" and stop < entry < first <= second <= third)
            or (side == "SHORT" and stop > entry > first >= second >= third)):
        return None
    return {
        "kind": kind,
        "id": positive(record.get("id")) if kind == "tracking" else None,
        "experimental": record.get("signal_source") == "server_shadow" if kind == "tracking" else True,
        "side": side,
        "status": code(tracking.get("status")),
        "target_stage": integer(tracking.get("target_stage")),
        **prices,
    }


def _forward(summary, status):
    if summary is None:
        return None
    context = object_json(summary["context_json"])
    bindings = {
        "recipe_id": status.get("recipe_id"),
        "configuration_id": status.get("configuration_id"),
        "source_id": status.get("source_id"),
        "policy_id": mapping(status.get("policy")).get("policy_id"),
    }
    if any(not value or context.get(key) != value for key, value in bindings.items()):
        return None
    return {key: summary[key] for key in ("observed", "accepted", "settled")}


def _active_forward(con, symbol):
    # The Forward subsystem creates its tables lazily. The board also serves
    # fresh installations and must not create those tables on an HTTP read.
    ready = con.execute(
        """SELECT COUNT(*) FROM sqlite_master WHERE type='table'
        AND name IN ('prospective_cohorts','prospective_decisions','prospective_trades')"""
    ).fetchone()[0]
    if ready != 3:
        return {}
    return {r["timeframe"]: r for r in con.execute(
        """SELECT c.timeframe,c.context_json,
          (SELECT COUNT(*) FROM prospective_decisions d WHERE d.cohort_id=c.id) observed,
          (SELECT COUNT(*) FROM prospective_decisions d WHERE d.cohort_id=c.id AND d.accepted=1) accepted,
          (SELECT COUNT(*) FROM prospective_trades t WHERE t.cohort_id=c.id
            AND t.status IN ('STOPPED','TARGET_COMPLETE','TIME_EXIT') AND t.exclusion_reason='') settled
          FROM prospective_cohorts c WHERE c.symbol=? AND c.status='ACTIVE'""",
        (symbol,),
    )}


def _quote(core, symbol, now, frames):
    recent = sorted((row for row in frames if row["exact"] and row["provider"]),
                    key=lambda row: row["checked_at"], reverse=True)
    for row in recent[:3]:
        data = mapping(core.DATA_ROUTER.snapshot(symbol, row["timeframe"]))
        received = positive(data.get("received_at"))
        price = positive(data.get("latest_price"))
        if (received and price and data.get("provider_key") == row["provider"] and 0 <= now - received <= 120
                and data.get("usable_for_signal") is True):
            return {"price": price, "observed_at": received, "provider": row["provider"], "exact": True}
    return None


def _cached_movement_feed(router, symbol, frame):
    # The dashboard observer shares the router's guarded in-memory cache.
    with router.guard:
        state = router.state.get((symbol, frame), {})
        data = {key: state.get(key) for key in ("symbol", "timeframe", "status", "usable_for_signal",
                                                 "provider_key", "received_at")}
        data["candles"] = tuple({key: candle.get(key) for key in ("time", "open", "close")}
                                for candle in (state.get("candles") or ())[-4:])
        return data


def _movement(router, symbol, now):
    """Describe a recent price move from cached closed crypto candles."""
    if not instrument(symbol)[-1]:
        return None
    latest = None
    for frame, threshold in MOVEMENT_THRESHOLDS.items():
        seconds = TIMEFRAME_SECONDS[frame]
        data = _cached_movement_feed(router, symbol, frame)
        received = positive(data.get("received_at"))
        provider = data.get("provider_key")
        if (data.get("symbol") != symbol or data.get("timeframe") != frame
                or data.get("status") != "direct" or data.get("usable_for_signal") is not True
                or provider not in CRYPTO_VENUES or not received or received > now):
            continue
        for candle in data.get("candles", []):
            opened_at = integer(candle.get("time"))
            opened, closed = positive(candle.get("open")), positive(candle.get("close"))
            if not opened_at or opened_at % seconds or opened is None or closed is None:
                continue
            closed_at = opened_at + seconds
            expires_at = closed_at + MOVEMENT_VALID_SECONDS
            if not closed_at <= received <= now < expires_at:
                continue
            change = (closed - opened) / opened
            if not math.isfinite(change) or abs(change) < threshold:
                continue
            event = {
                "timeframe": frame, "direction": "UP" if change > 0 else "DOWN",
                "change_ratio": change, "open": opened, "close": closed,
                "closed_at": closed_at, "expires_at": expires_at, "provider": provider,
            }
            # At a shared close, prefer the five-minute move to a component candle.
            if latest is None or closed_at >= latest["closed_at"]:
                latest = event
    return latest


def payload(core, symbol, user_id, *, now=None):
    """Project shared market observations and the caller's pin state."""
    now = time.time() if now is None else now
    configuration = core.recommendation_context()
    in_coverage = getattr(core, 'automatic_signal_coverage', None)
    coverage = {frame for market, frame, _ in in_coverage() if market == symbol} if in_coverage else set()
    with core.db() as con:
        snapshots = {r["timeframe"]: r for r in con.execute(
            "SELECT timeframe, checked_at, context_key, status_json FROM analysis_snapshots WHERE symbol=?",
            (symbol,),
        )}
        monitored = {r[0] for r in con.execute(
            """SELECT w.timeframe FROM analysis_watchlist w JOIN users u ON u.id=w.user_id
              WHERE w.symbol=? AND u.active=1 AND
              (u.role='admin' OR u.membership_expires_at='' OR julianday(u.membership_expires_at)>julianday('now'))""",
            (symbol,),
        )}
        pins = {r[0] for r in con.execute(
            "SELECT timeframe FROM analysis_watchlist WHERE user_id=? AND symbol=? AND pinned=1",
            (user_id, symbol),
        )}
        studies = _active_forward(con, symbol)
        records = {}
        for frame in SIGNAL_TIMEFRAMES:
            active = core.active_display_signal(con, symbol, frame)
            if active:
                tracked = core.read_signal_tracking(con, active["id"])
                records[frame] = (dict(active), dict(tracked) if tracked else {})
        latest_native = {r["timeframe"]: dict(r) for r in con.execute("""
            SELECT s.timeframe,s.expires_at,t.status AS tracking_status FROM signals s
            LEFT JOIN signal_tracking t ON t.signal_id=s.id
            WHERE s.id IN (SELECT MAX(id) FROM signals WHERE source_symbol=?
                           AND signal_source='server_native' GROUP BY timeframe)
            """, (symbol,))}

    latest_news = None
    statuses = {f: object_json(r["status_json"]) for f, r in snapshots.items()}
    for frame, status in statuses.items():
        if snapshots[frame]["context_key"] != configuration:
            continue
        snapshot_news = news_projection(status.get("news"), now)
        if snapshot_news and (
            latest_news is None or snapshot_news["checked_at"] > latest_news["checked_at"]
            or (snapshot_news["checked_at"] == latest_news["checked_at"] and not snapshot_news["allow_entry"])
        ):
            latest_news = snapshot_news
    intelligence = getattr(core, "MARKET_INTELLIGENCE", None)
    if intelligence is not None:
        # This reads the in-memory news receipt. It never refreshes providers.
        latest_news = news_projection(intelligence.news(symbol, now), now)

    frames = []
    for frame in SIGNAL_TIMEFRAMES:
        seconds = TIMEFRAME_SECONDS[frame]
        row = snapshots.get(frame)
        status = statuses.get(frame, {})
        checked = positive(row["checked_at"]) if row else None
        closed_open = integer(status.get("last_closed_time"))
        closed_at = closed_open + seconds if closed_open else None
        preflight = status.get('analysis_scope') == 'technical_preflight'
        check_window = seconds if preflight else min(150, seconds * 3)
        recently_checked = bool(checked and row["context_key"] == configuration
                                and 0 <= now - checked <= check_window)
        fresh = bool(recently_checked and closed_at and closed_at <= now < closed_at + seconds)
        state = code(status.get("state"))
        relevant_failure = recently_checked and state in UNAVAILABLE_STATES
        exact = fresh and status.get("exact") is True and status.get("sources_consistent") is True
        complete = exact and status.get("confirmation_history_complete") is True
        trusted = bool(complete)
        record, tracking = records.get(frame, ({}, {}))
        record_source = record.get("data_provider")
        venue = code(status.get("provider_key"))
        stored_source = recorded_tracking_source(record) if record else None
        bound_source = record.get("source_id") or (stored_source or {}).get("source_id")
        same_venue = bool(record_source and record_source == venue
                          and bound_source and bound_source == status.get("source_id"))
        plan = plan_projection(record, tracking, "tracking") if record else None
        candidate = mapping(status.get("candidate"))
        candidate_matches = candidate.get("symbol") == symbol and candidate.get("timeframe") == frame
        if not plan and trusted and candidate_matches and mapping(status.get("paper_geometry")).get("allowed") is True:
            plan = plan_projection(candidate, {}, "developing")
        technical_setup = None
        technical_score = integer(status.get("technical_score"))
        if technical_score is None:
            technical_score = integer(candidate.get("technical_score"))
        if (trusted and candidate_matches and candidate.get("side") in ("LONG", "SHORT")
                and technical_score is not None and technical_score <= 100):
            technical_setup = {"side": candidate["side"], "score": technical_score,
                               "ready": status.get("technical_ready") is True}
        model = mapping(status.get("trade_outcome_model"))
        own_news = news_projection(status.get("news"), now)
        pending = tracking.get("status") in (None, "", "PENDING_ENTRY")
        entry_deadline = None
        if (trusted and record and plan and same_venue and pending and candidate_matches
                and status.get("entry_authority") is True and own_news and own_news["allow_entry"]
                and latest_news and latest_news["allow_entry"]
                and own_news["signature"] and own_news["signature"] == latest_news["signature"]):
            verdict = decision_snapshot(record, tracking, status, int(now), seconds)
            deadline = positive(verdict.get("entry_deadline"))
            if verdict.get("new_entry_allowed") is True and deadline and deadline > now:
                entry_deadline = min(deadline, closed_at + seconds, checked + min(150, seconds * 3),
                                     min(own_news["checked_at"], latest_news["checked_at"]) + NEWS_VALID_SECONDS)
        approved = entry_deadline is not None and entry_deadline > now
        prior = latest_native.get(frame, {})
        past_deadline = 0 < parse_utc_timestamp(prior.get("expires_at")) <= now
        expired = past_deadline and prior.get("tracking_status") in {None, "EXPIRED", "PENDING_ENTRY", "ENTRY_UNVERIFIED"}
        bound_outcome = approved and model.get("approved") is True and (
            mapping(status.get("entry_model")).get("basis") == "trade_outcome"
        )
        frames.append({
            "timeframe": frame,
            "seconds": seconds,
            "checked_at": checked,
            "closed_at": closed_at,
            "provider": venue,
            "monitored": frame in monitored or frame in studies or frame in coverage,
            "pinned": frame in pins,
            "fresh": fresh,
            "exact": exact,
            "confirmation_complete": complete,
            "state": (state or "unavailable") if fresh or relevant_failure else ("stale" if checked else "missing"),
            "analysis_scope": "technical_preflight" if preflight and recently_checked else None,
            "reason": code(status.get("reason")) if fresh or relevant_failure else None,
            "forecast": forecast_projection(status, symbol, frame, closed_open) if trusted else [],
            "model": model_projection(status, closed_open, bound_outcome) if trusted else None,
            "technical_setup": technical_setup,
            "plan": plan,
            "reversal": inspect_reversal(status, frame, now) if trusted and candidate_matches else None,
            "engine_entry_approved": approved,
            "entry_deadline": entry_deadline if approved else None,
            "previous_entry_expired": expired,
            "forward": _forward(studies.get(frame), status) if trusted else None,
        })
    return {"symbol": symbol, "server_time": now, "quote": _quote(core, symbol, now, frames),
            "news": latest_news, "frames": frames, "movement": _movement(core.DATA_ROUTER, symbol, now)}
