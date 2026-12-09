"""Same-opportunity Forward study of continuation and closed-retest policies.

An opportunity is frozen once, before its first usable candle opens. Both arms
share the timeframe, exact feed, cost budget, horizon and label coverage. This
dedicated ledger neither calls an AI provider nor updates a published signal.
"""

from collections import Counter
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import math
import random
import re
import statistics

from low_tf_policy import FRAMES, HOLD_BARS, SLICE_BARS, decide
from market_feeds import CRYPTO_VENUES, instrument
from timeframes import TIMEFRAME_SECONDS
from trade_archive import canonical_json, data_fingerprint, source_context, validate_closed_bars
from trade_tracker import evaluate_tracking


REVISION = "market_low_tf_continuation_retest_v2"
SYMBOL = "BINANCE:ETHUSDT"
_READY85_REVISION = "eth_low_tf_continuation_retest_v1"
_READY85_RECIPE = "0cc660a63addb77865b24ba58344066b3e93892f1638bbba76436233329f5f0d"
_READY85_SETTLEMENT_FILES = {
    "timeframes.py": "50243b8b154fb6504f26bd8651bb2a971246157db05fad7425f1879518e4dc74",
    "trade_archive.py": "81dd1b39cf99ead82a50bf800fd5c9193699823260712ccb1dd29b7d10f2a9d7",
    "trade_tracker.py": "5cabe7e9030bf85ec63375e93dee86220de1bbb9cbc34fec8672b05c825cbd31",
}
_EXACT_NONCRYPTO = frozenset(("OANDA", "TWELVEDATA"))
_SITE_SYMBOL = re.compile(r"[A-Z0-9_]{1,24}:[A-Z0-9._-]{3,35}")
ARMS = ("baseline", "challenger")
MIN_PAIRS = 50
MIN_FILLED_PER_ARM = 10
MIN_RETEST_FILLS = 10
MIN_BOOTSTRAP_DAYS = 8
SETTLEMENT_SECONDS = 15
MISSING_BAR_GRACE = 6
MAX_BARS = 2500
MAX_REPORT_PAIRS = 5000
MAX_HISTORICAL_COHORTS = 12


def supports_symbol(symbol):
    if type(symbol) is not str or _SITE_SYMBOL.fullmatch(symbol) is None:
        return False
    try:
        _, ticker, base, _, crypto = instrument(symbol)
    except ValueError:
        return False
    return bool(ticker[0:1].isalnum() and (not crypto or re.fullmatch("[A-Z0-9]+", base)))


def supports_source(symbol, provider):
    if type(provider) is not str or not supports_symbol(symbol):
        return False
    crypto = instrument(symbol)[4]
    return provider in (CRYPTO_VENUES if crypto else _EXACT_NONCRYPTO)


@lru_cache(maxsize=1)
def _recipe():
    directory = Path(__file__).resolve().parent
    names = ("low_tf_forward.py", "low_tf_policy.py", "reversal_watch.py", "signal_engine.py",
             "stop_policy.py", "timeframes.py", "trade_archive.py", "trade_tracker.py",
             "low_tf_runtime.py", "evidence_lab.py", "execution_costs.py", "market_feeds.py")
    return data_fingerprint({name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
                             for name in names})


@lru_cache(maxsize=1)
def _legacy_settlement_compatible():
    # Ready85 formed its signals with the older worker. Only the already
    # frozen tracking contract can be carried over, and it is byte-pinned.
    directory = Path(__file__).resolve().parent
    try:
        return all(hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected
                   for name, expected in _READY85_SETTLEMENT_FILES.items())
    except OSError:
        return False


def init_tables(con):
    con.execute("""CREATE TABLE IF NOT EXISTS low_tf_forward_cohorts (
        id TEXT PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
        protocol_json TEXT NOT NULL, created_at REAL NOT NULL,
        last_origin INTEGER NOT NULL DEFAULT 0, reserved_until INTEGER NOT NULL DEFAULT 0,
        observed_origins INTEGER NOT NULL DEFAULT 0, blocked_overlap INTEGER NOT NULL DEFAULT 0,
        watch_json TEXT NOT NULL DEFAULT '{}', watch_event TEXT NOT NULL DEFAULT 'none'
    )""")
    con.execute("""CREATE TABLE IF NOT EXISTS low_tf_forward_pairs (
        cohort_id TEXT NOT NULL REFERENCES low_tf_forward_cohorts(id), origin INTEGER NOT NULL,
        observed_at REAL NOT NULL, first_open INTEGER NOT NULL, mature_at INTEGER NOT NULL,
        plans_json TEXT NOT NULL, frozen_digest TEXT NOT NULL, input_digest TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending', outcome_json TEXT NOT NULL DEFAULT '{}',
        PRIMARY KEY (cohort_id, origin)
    )""")
    con.execute("""CREATE INDEX IF NOT EXISTS low_tf_forward_pending
        ON low_tf_forward_pairs(cohort_id, state, mature_at)""")
    con.execute("""CREATE INDEX IF NOT EXISTS low_tf_forward_latest
        ON low_tf_forward_cohorts(symbol, timeframe, last_origin DESC)""")


def _rows(con, statement, *params):
    cursor = con.execute(statement, params)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, row)) for row in cursor]


def _row(con, statement, *params):
    return next(iter(_rows(con, statement, *params)), None)


def _receipt(state, **fields):
    return {"revision": REVISION, "state": state, "research_only": True, "entry_authority": False,
            "actual_execution_observed": False, **fields}


def _protocol(context, cost_bps):
    return {"revision": REVISION, "recipe": _recipe(), "context": context, "cost_bps": cost_bps,
            "hold_bars": HOLD_BARS, "entry": "first_full_bar_after_receipt",
            "baseline": "current_technical_continuation",
            "challenger": "current_technical_continuation_or_closed_break_retest",
            "outcome_basis": "same_source_closed_ohlc_simulation"}


def _ready85(protocol):
    return (protocol.get("revision") == _READY85_REVISION
            and protocol.get("recipe") == _READY85_RECIPE
            and (protocol.get("context") or {}).get("symbol") == SYMBOL)


def _matching_protocol(row, requested, *, legacy=False):
    protocol = json.loads(row["protocol_json"])
    if (data_fingerprint(protocol) != row["id"]
            or protocol.get("context") != requested["context"]):
        return None
    cost = protocol.get("cost_bps")
    if type(cost) not in (int, float) or not math.isfinite(cost) or not 0 <= cost <= 600:
        return None
    expected = {**requested, "cost_bps": cost}
    if legacy:
        expected.update(revision=_READY85_REVISION, recipe=_READY85_RECIPE)
    return protocol if protocol == expected else None


def _frozen_digest(row, protocol):
    return data_fingerprint({"protocol": protocol, **{key: row[key] for key in
        ("origin", "observed_at", "first_open", "mature_at", "plans_json", "input_digest")}})


def _evaluate(plan, future, now, cost_bps):
    if plan is None:
        return {"state": "abstained", "net_r": 0., "cost_r": 0.}
    state, _ = evaluate_tracking(plan, None, future, int(now), TIMEFRAME_SECONDS)
    if state["status"] == "INVALIDATED":
        return {"state": "no_fill", "net_r": 0., "cost_r": 0.}
    if state["ambiguous"] or state["status"] not in ("STOPPED", "TARGET_COMPLETE", "TIME_EXIT"):
        return {"state": "unqualified_path"}
    filled = state["entry_fill"]
    risk = abs(filled - plan["stop"])
    cost = filled * cost_bps / 10_000 / risk
    return {"state": "filled", "net_r": state["gross_r"] - cost, "cost_r": cost,
            "route": plan["route"], "tp1_before_stop": state["target_stage"] >= 1,
            "target_stage": state["target_stage"]}


def _advance(con, protocol, cohort_id, indexed, now, seconds):
    pending = _rows(con, """SELECT * FROM low_tf_forward_pairs
        WHERE cohort_id=? AND state='pending' AND mature_at+?<=? ORDER BY origin LIMIT 100""",
                    cohort_id, SETTLEMENT_SECONDS, now)
    for row in pending:
        stamps = range(row["first_open"], row["mature_at"], seconds)
        if any(stamp not in indexed for stamp in stamps):
            if now < row["mature_at"] + MISSING_BAR_GRACE * seconds:
                continue
            state, result = "excluded", {"reason": "outcome_history_gap"}
        elif row["frozen_digest"] != _frozen_digest(row, protocol):
            state, result = "excluded", {"reason": "frozen_plan_digest_mismatch"}
        else:
            plans = json.loads(row["plans_json"])
            future = [indexed[stamp] for stamp in stamps]
            arms = {key: _evaluate(plans[key], future, now, protocol["cost_bps"]) for key in ARMS}
            if any(arm["state"] == "unqualified_path" for arm in arms.values()):
                state, result = "excluded", {"reason": "ambiguous_or_incomplete_path"}
            else:
                state, result = "settled", {"arms": arms, "outcome_digest": data_fingerprint(future)}
        con.execute("""UPDATE low_tf_forward_pairs SET state=?, outcome_json=?
            WHERE cohort_id=? AND origin=? AND state='pending'""",
                    (state, canonical_json(result), cohort_id, row["origin"]))


def _inputs(symbol, frame, status, candles, now, cost_bps):
    if not supports_symbol(symbol) or frame not in FRAMES:
        raise ValueError("unsupported_cohort")
    if (not all(status.get(key) is True for key in
                ("exact", "sources_consistent", "confirmation_history_complete"))
            or type(status.get("technical_ready")) is not bool):
        raise ValueError("unverified_market_context")
    if type(now) not in (float, int) or not math.isfinite(now) or now <= 0:
        raise ValueError("invalid_receipt_time")
    if type(cost_bps) not in (float, int) or not math.isfinite(cost_bps) or not 0 <= cost_bps <= 600:
        raise ValueError("invalid_assumed_cost")
    context = source_context({"symbol": symbol, "timeframe": frame,
                              "provider": status.get("provider_key"), "source_id": status.get("source_id") or ""})
    if not supports_source(symbol, context["provider"]):
        raise ValueError("unsupported_market_source")
    if status.get("symbol", symbol) != symbol or status.get("timeframe", frame) != frame:
        raise ValueError("decision_market_context_mismatch")
    candidate = status.get("candidate")
    if candidate is not None and (candidate.get("symbol") != symbol or candidate.get("timeframe") != frame
            or candidate.get("source_id", context["source_id"]) != context["source_id"]
            or candidate.get("data_provider", context["provider"]) != context["provider"]):
        raise ValueError("candidate_market_context_mismatch")
    seconds = TIMEFRAME_SECONDS[frame]
    origin = int(now) // seconds * seconds
    if now < origin + SETTLEMENT_SECONDS:
        raise ValueError("waiting_for_candle_settlement")
    last = status.get("last_closed_time")
    checked = status.get("evaluated_at")
    if (type(last) is not int or last != origin - seconds or type(checked) not in (int, float)
            or not origin <= checked <= now):
        raise ValueError("stale_or_unbound_decision")
    if not isinstance(candles, (list, tuple)) or len(candles) < SLICE_BARS:
        raise ValueError("insufficient_decision_history")
    bars = validate_closed_bars(candles[-MAX_BARS:], context, now=now)
    seen = [bar["time"] for bar in bars]
    if seen != sorted(set(seen)) or seen[-1] != last:
        raise ValueError("decision_history_time_mismatch")
    if seen[-SLICE_BARS:] != list(range(origin - seconds * SLICE_BARS, origin, seconds)):
        raise ValueError("decision_history_gap")
    return context, bars, origin, seconds


def observe(con, *, symbol, frame, status, candles, now, cost_bps):
    """Freeze one closed decision or advance existing pairs inside the caller transaction."""
    try:
        context, bars, origin, seconds = _inputs(symbol, frame, status, candles, now, cost_bps)
    except (AttributeError, KeyError, TypeError, ValueError, OverflowError) as exc:
        return _receipt("waiting", reason=str(exc))

    now = float(now)
    protocol = _protocol(context, float(cost_bps))
    cohort_id = data_fingerprint(protocol)
    # Acquire the write reservation before reading last_origin/watch. The
    # caller commits or rolls back settlement, watch and new pair together.
    con.execute("""INSERT OR IGNORE INTO low_tf_forward_cohorts
        (id,symbol,timeframe,protocol_json,created_at) VALUES (?,?,?,?,?)""",
                (cohort_id, symbol, frame, canonical_json(protocol), now))
    cohort = _row(con, "SELECT * FROM low_tf_forward_cohorts WHERE id=?", cohort_id)
    indexed = {bar["time"]: bar for bar in bars}
    _advance(con, protocol, cohort_id, indexed, now, seconds)
    earlier = _rows(con, """SELECT c.id,c.protocol_json FROM low_tf_forward_cohorts c
        WHERE c.symbol=? AND c.timeframe=? AND c.id!=?
          AND json_extract(c.protocol_json,'$.context.provider')=?
          AND json_extract(c.protocol_json,'$.context.source_id')=?
          AND json_extract(c.protocol_json,'$.recipe')=?
          AND EXISTS (SELECT 1 FROM low_tf_forward_pairs p
            WHERE p.cohort_id=c.id AND p.state='pending' AND p.mature_at+?<=?)
        ORDER BY c.created_at LIMIT 10""", symbol, frame, cohort_id, context["provider"],
                context["source_id"], protocol["recipe"], SETTLEMENT_SECONDS, now)
    for previous in earlier:
        inherited = _matching_protocol(previous, protocol)
        if inherited is not None:
            _advance(con, inherited, previous["id"], indexed, now, seconds)
    legacy_origin, legacy_reservation = 0, 0
    if symbol == SYMBOL and _legacy_settlement_compatible():
        legacy = _rows(con, """SELECT id,protocol_json,last_origin,reserved_until FROM low_tf_forward_cohorts
            WHERE symbol=? AND timeframe=?
              AND json_extract(protocol_json,'$.revision')=? AND json_extract(protocol_json,'$.recipe')=?
              AND json_extract(protocol_json,'$.context.provider')=?
              AND json_extract(protocol_json,'$.context.source_id')=?
            ORDER BY last_origin DESC LIMIT ?""", symbol, frame, _READY85_REVISION, _READY85_RECIPE,
                context["provider"], context["source_id"], MAX_HISTORICAL_COHORTS)
        for previous in legacy:
            inherited = _matching_protocol(previous, protocol, legacy=True)
            if inherited is None:
                continue
            _advance(con, inherited, previous["id"], indexed, now, seconds)
            if inherited["cost_bps"] == protocol["cost_bps"]:
                legacy_origin = max(legacy_origin, previous["last_origin"])
                legacy_reservation = max(legacy_reservation, previous["reserved_until"])
    if origin <= cohort["last_origin"]:
        return _receipt("already_observed", cohort_id=cohort_id, origin=origin)
    if origin <= legacy_origin:
        return _receipt("inherited_already_observed", cohort_id=cohort_id, origin=origin)

    watch = json.loads(cohort["watch_json"]) if cohort["last_origin"] == origin - seconds else None
    first_open = origin + seconds
    mature_at = first_open + HOLD_BARS * seconds
    plans, watch, watch_event = decide(status, bars, context=context, origin=origin,
        first_open=first_open, observed_at=now, cost_bps=float(cost_bps), watch=watch)
    reserved_until = max(cohort["reserved_until"], legacy_reservation)
    overlap = any(plans.values()) and first_open < reserved_until
    state = "no_setup"
    if overlap:
        state = "overlap_excluded"
    elif any(plans.values()):
        row = {"origin": origin, "observed_at": now, "first_open": first_open, "mature_at": mature_at,
               "plans_json": canonical_json(plans), "input_digest": data_fingerprint(bars[-SLICE_BARS:])}
        con.execute("""INSERT INTO low_tf_forward_pairs
            (cohort_id,origin,observed_at,first_open,mature_at,plans_json,frozen_digest,input_digest)
            VALUES (?,?,?,?,?,?,?,?)""", (cohort_id, origin, now, first_open, mature_at,
                row["plans_json"], _frozen_digest(row, protocol), row["input_digest"]))
        reserved_until, state = mature_at, "pair_frozen"
    con.execute("""UPDATE low_tf_forward_cohorts SET last_origin=?,reserved_until=?,
        observed_origins=observed_origins+1,blocked_overlap=blocked_overlap+?,watch_json=?,watch_event=? WHERE id=?""",
                (origin, reserved_until, int(overlap), canonical_json(watch or {}), watch_event, cohort_id))
    return _receipt(state, cohort_id=cohort_id, origin=origin, watch_state=watch_event)


def _selected_cohort(con, symbol, frame, cohort_id):
    if cohort_id is not None:
        return _row(con, """SELECT * FROM low_tf_forward_cohorts
            WHERE symbol=? AND timeframe=? AND id=? AND last_origin>0""", symbol, frame, cohort_id)
    return _row(con, """SELECT * FROM low_tf_forward_cohorts WHERE symbol=? AND timeframe=? AND last_origin>0
        ORDER BY last_origin DESC, created_at DESC, id DESC LIMIT 1""", symbol, frame)


def recent_plans(con, symbol, frame, *, limit=40, cohort_id=None):
    """Frozen plans, with publication timing, for isolated broker quote replay."""
    if not supports_symbol(symbol) or frame not in FRAMES:
        return []
    cohort = _selected_cohort(con, symbol, frame, cohort_id)
    if not cohort:
        return []
    protocol = json.loads(cohort["protocol_json"])
    rows = _rows(con, """SELECT * FROM low_tf_forward_pairs WHERE cohort_id=?
        ORDER BY origin DESC LIMIT ?""", cohort["id"], min(100, max(1, int(limit))))
    return [{"cohort_id": cohort["id"], "origin": row["origin"], "observed_at": row["observed_at"],
             "first_open": row["first_open"], "mature_at": row["mature_at"], "frozen_digest": row["frozen_digest"],
             "context": protocol["context"], **json.loads(row["plans_json"])}
            for row in rows if row["frozen_digest"] == _frozen_digest(row, protocol)]


def _arm_stats(arms):
    filled = [arm for arm in arms if arm["state"] == "filled"]
    net = [arm["net_r"] for arm in arms]
    equity = peak = drawdown = 0.
    for value in net:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return {"fills": len(filled), "no_fill": sum(item["state"] == "no_fill" for item in arms),
            "abstained": sum(item["state"] == "abstained" for item in arms),
            "net_r": sum(net), "mean_net_r_per_opportunity": statistics.mean(net),
            "max_drawdown_r": drawdown,
            "tp1_before_stop_rate_on_fills": statistics.mean(arm["tp1_before_stop"] for arm in filled)}


def _block_interval(pairs):
    days = {}
    for origin, delta in pairs:
        days.setdefault(origin // 86_400, []).append(delta)
    if len(days) < MIN_BOOTSTRAP_DAYS:
        return None
    daily = [(sum(values), len(values)) for values in days.values()]
    sampler = random.Random(20261128)
    result = []
    for _ in range(1000):
        blocks = sampler.choices(daily, k=len(daily))
        result.append(sum(total for total, _ in blocks) / sum(count for _, count in blocks))
    result.sort()
    return {"method": "utc_day_block_bootstrap", "days": len(days), "bounds_95": [result[24], result[974]]}


def _history(con, symbol, frame, selected_id):
    cohorts = _rows(con, """SELECT c.id,c.protocol_json,c.last_origin,
        SUM(CASE WHEN p.state='pending' THEN 1 ELSE 0 END) AS pending_pairs,
        SUM(CASE WHEN p.state='settled' THEN 1 ELSE 0 END) AS paired_eligible_n,
        SUM(CASE WHEN p.state='excluded' THEN 1 ELSE 0 END) AS excluded_pairs
        FROM low_tf_forward_cohorts c LEFT JOIN low_tf_forward_pairs p ON p.cohort_id=c.id
        WHERE c.symbol=? AND c.timeframe=? AND c.id!=? AND c.last_origin>0
        GROUP BY c.id ORDER BY c.last_origin DESC,c.created_at DESC,c.id DESC LIMIT ?""",
                    symbol, frame, selected_id, MAX_HISTORICAL_COHORTS)
    history = []
    for cohort in cohorts:
        protocol = json.loads(cohort["protocol_json"])
        legacy = _ready85(protocol)
        if not cohort["pending_pairs"]:
            settlement = "complete"
        elif legacy:
            settlement = ("pending_in_original_context" if _legacy_settlement_compatible()
                          else "awaiting_original_tracker")
        elif protocol["recipe"] == _recipe() and protocol["revision"] == REVISION:
            settlement = "pending_in_original_context"
        else:
            settlement = "awaiting_original_protocol"
        history.append({"cohort_id": cohort["id"], "protocol_revision": protocol["revision"],
                        "last_origin": cohort["last_origin"], "cost_bps": protocol["cost_bps"],
                        "provider": protocol["context"]["provider"],
                        "legacy_ready85": legacy, "settlement_state": settlement,
                        "pending_pairs": cohort["pending_pairs"], "paired_eligible_n": cohort["paired_eligible_n"],
                        "excluded_pairs": cohort["excluded_pairs"]})
    return history


def report(con, symbol, frame, *, cohort_id=None):
    """Aggregate progress and paired outcomes with no promotion or entry authority."""
    base = {"symbol": symbol, "timeframe": frame, "holding_bars": HOLD_BARS,
            "minimum_paired_outcomes": MIN_PAIRS, "minimum_fills_per_arm": MIN_FILLED_PER_ARM,
            "minimum_retest_fills": MIN_RETEST_FILLS, "sample_sufficient": False, "metrics": None,
            "observed_origins": 0, "pending_pairs": 0, "paired_eligible_n": 0,
            "baseline_fills": 0, "challenger_fills": 0, "retest_fills": 0,
            "watch_state": "none", "last_origin": None, "historical_cohorts": [],
            "label_basis": "same_source_closed_ohlc_simulation", "automatic_promotion": False}
    if not supports_symbol(symbol) or frame not in FRAMES:
        return _receipt("unsupported", **base)
    cohort = _selected_cohort(con, symbol, frame, cohort_id)
    if not cohort:
        return _receipt("cohort_not_found" if cohort_id is not None else "awaiting_first_observation", **base)
    protocol = json.loads(cohort["protocol_json"])
    rows = _rows(con, """SELECT origin,state,outcome_json FROM low_tf_forward_pairs
        WHERE cohort_id=? ORDER BY origin DESC LIMIT ?""", cohort["id"], MAX_REPORT_PAIRS)
    rows.reverse()
    qualified = [(row["origin"], json.loads(row["outcome_json"])["arms"])
                 for row in rows if row["state"] == "settled"]
    fills = Counter(key for _, pair in qualified for key, arm in pair.items() if arm["state"] == "filled")
    retests = sum(pair["challenger"].get("route") == "retest_reversal" for _, pair in qualified)
    sufficient = len(qualified) >= MIN_PAIRS and min(fills[key] for key in ARMS) >= MIN_FILLED_PER_ARM and retests >= MIN_RETEST_FILLS
    base.update(context=protocol["context"], cohort_id=cohort["id"], cost_basis="assumed_round_trip_bps",
                cost_bps=protocol["cost_bps"], observed_origins=cohort["observed_origins"],
                protocol_revision=protocol["revision"], legacy_ready85=_ready85(protocol),
                historical_cohorts=_history(con, symbol, frame, cohort["id"]),
                overlap_excluded=cohort["blocked_overlap"], paired_eligible_n=len(qualified),
                pending_pairs=sum(row["state"] == "pending" for row in rows),
                excluded_reasons=dict(Counter(json.loads(row["outcome_json"])["reason"]
                    for row in rows if row["state"] == "excluded")),
                retest_fills=retests, baseline_fills=fills["baseline"], challenger_fills=fills["challenger"],
                last_origin=cohort["last_origin"], watch_state=cohort["watch_event"], sample_sufficient=sufficient)
    if sufficient:
        deltas = [(origin, pair["challenger"]["net_r"] - pair["baseline"]["net_r"])
                  for origin, pair in qualified]
        base["metrics"] = {"arms": {key: _arm_stats([pair[key] for _, pair in qualified]) for key in ARMS},
                           "paired_mean_net_r_delta": statistics.mean(delta for _, delta in deltas),
                           "paired_delta_interval": _block_interval(deltas),
                           "strategy_portfolio_replayed": False}
    return _receipt("ready_for_review" if sufficient else "collecting", **base)
