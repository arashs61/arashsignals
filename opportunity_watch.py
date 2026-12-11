"""Read-only watch board. Balanced scores are never executable."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time

from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS

REVISION = "watch-v1"
WEAK_MARGIN = 0.08
WATCH_STATES = {"no_setup", "ready", "waiting", "preview", "pending"}
SYMBOL = re.compile(r"[A-Z0-9_]{1,24}:[A-Z0-9._-]{3,35}\Z")
REASON = re.compile(r"[a-z0-9_]{1,80}\Z")

def obj(x):
    return x if isinstance(x, dict) else {}

def num(x, lower=0, upper=1e15):
    return x if type(x) in (float, int) and lower <= x <= upper else None

def reason_code(x):
    return x if isinstance(x, str) and REASON.fullmatch(x) else "not_confirmed"

def verdict(status, side, why, now):
    if why != "ai_direction_disagreement" or status.get("technical_ready") is not True:
        return None
    if status.get("analysis_scope") == "technical_preflight":
        return None
    if obj(status.get("paper_geometry")).get("allowed") is not True:
        return None
    freshness = obj(status.get("entry_freshness"))
    if freshness.get("expired") is not False:
        return None
    news = obj(status.get("news"))
    checked = num(news.get("checked_at"))
    if news.get("state") != "clear" or news.get("allow_entry") is not True or checked is None or not 0 <= now-checked <= 900:
        return None
    ml = obj(status.get("ml"))
    if ml.get("available") is not True or ml.get("forecast_skill_supported") is not True:
        return None
    other = "SHORT" if side == "LONG" else "LONG"
    if ml.get("signal") != other:
        return None
    own = num(ml.get("probability_" + side.lower()), 0, 1)
    opposing = num(ml.get("probability_" + other.lower()), 0, 1)
    if own is None or opposing is None:
        return None
    margin = opposing-own
    if margin <= 0 or margin > WEAK_MARGIN + 1e-12:
        return None
    return {"rule": "weak_model_disagreement", "margin_pct": round(margin*100, 2), "entry_allowed": False}

def plan_levels(plan, side):
    """Project only source prices consistent with the direction and entry."""
    entry, stop = (num(plan.get(key), 1e-12) for key in ("entry", "stop"))
    if entry is None or stop is None:
        return {}
    if not ((side == "LONG" and stop < entry) or (side == "SHORT" and stop > entry)):
        return {}
    result = {"entry": entry, "stop": stop}
    previous = None
    for key in ("tp1", "tp2", "tp3"):
        price = num(plan.get(key), 1e-12)
        if price is None:
            continue
        if side == "LONG":
            valid = price > entry and (previous is None or price >= previous)
        else:
            valid = price < entry and (previous is None or price <= previous)
        if valid:
            result[key] = price
            previous = price
    return result


def project(symbol, frame, checked, status, now):
    if not isinstance(symbol, str) or not SYMBOL.fullmatch(symbol) or frame not in SIGNAL_TIMEFRAMES:
        return None
    seconds = TIMEFRAME_SECONDS[frame]
    if num(checked) is None or not 0 <= now-checked <= min(150, seconds*3):
        return None
    if status.get("state") not in WATCH_STATES or any(status.get(k) is not True for k in ("exact","sources_consistent","confirmation_history_complete")):
        return None
    closed_open = num(status.get("last_closed_time"))
    if closed_open is None or not closed_open+seconds <= now < closed_open+2*seconds:
        return None
    candidate = obj(status.get("candidate"))
    side = candidate.get("side")
    if side not in ("LONG", "SHORT") or candidate.get("symbol") != symbol or str(candidate.get("timeframe")) != frame:
        return None
    levels = plan_levels(candidate, side)
    if "tp1" not in levels:
        return None
    score = num(status.get("technical_score"), 0, 100)
    if score is None:
        score = num(candidate.get("technical_score"), 0, 100)
    why = reason_code(status.get("reason"))
    return {"symbol":symbol, "timeframe":frame, "side":side, **levels,
            "score":score, "reason":why, "checked_at":checked,
            "expires_at":min(closed_open+2*seconds,checked+min(150,seconds*3)),
            "entry_allowed":False, "balanced":verdict(status,side,why,now)}

def payload(core, user_id, now=None):
    now = time.time() if now is None else now
    context = core.recommendation_context()
    with closing(sqlite3.connect(Path(core.DB_PATH).resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as con:
        con.execute("PRAGMA query_only=ON")
        source = con.execute("SELECT symbol,timeframe,checked_at,status_json FROM analysis_snapshots WHERE context_key=? AND checked_at>? ORDER BY checked_at DESC LIMIT 2000", (context, now-150)).fetchall()
        issued = con.execute("""SELECT DISTINCT symbol FROM signals
          WHERE signal_source='server_native' AND status='active'
            AND CASE
              WHEN typeof(expires_at) IN ('integer','real') THEN expires_at
              WHEN trim(expires_at) != '' AND trim(expires_at) NOT GLOB '*[^0-9]*'
                THEN CAST(expires_at AS INTEGER)
              ELSE CAST(strftime('%s',expires_at) AS INTEGER)
            END > ?
          ORDER BY symbol LIMIT 40""", (now,)).fetchall()
        counts = dict(con.execute("""SELECT signal_source,count(*) FROM signals
           WHERE created_at>=datetime(?,'unixepoch','-8 days')
           AND signal_source IN ('server_native','server_shadow') GROUP BY 1""", (now,)).fetchall())
    watch = []
    for symbol, frame, checked, encoded in source:
        try:
            v = project(symbol, frame, checked, obj(json.loads(encoded)), now)
        except (ValueError,TypeError):
            continue
        if v:
            watch.append(v)
    confirmed = []
    for (symbol,) in issued:
        if not isinstance(symbol,str) or not SYMBOL.fullmatch(symbol):
            continue
        for row in core.market_decision_board.payload(core,symbol,user_id,now=now).get("frames", []):
            plan = obj(row.get("plan"))
            deadline = num(row.get("entry_deadline"))
            frame, side = row.get("timeframe"), plan.get("side")
            if (row.get("engine_entry_approved") is True and deadline and deadline > now
                    and frame in SIGNAL_TIMEFRAMES and side in ("LONG", "SHORT")):
                confirmed.append({
                    "symbol": symbol, "timeframe": frame, "side": side,
                    "deadline": deadline, "entry_allowed": True,
                    **plan_levels(plan, side),
                })
    approved_keys = {(x["symbol"],x["timeframe"]) for x in confirmed}
    watch = [x for x in watch if (x["symbol"],x["timeframe"]) not in approved_keys]
    watch.sort(key=lambda x:(x["score"] if x["score"] is not None else -1,x["checked_at"]),reverse=True)
    return {"revision":REVISION,"server_time":now,"watch":watch[:150],"watch_count":len(watch),
            "balanced_count":sum(x["balanced"] is not None for x in watch),
            "confirmed":sorted(confirmed,key=lambda x:x["deadline"]),
            "paper_8d":counts.get("server_shadow",0),"confirmed_8d":counts.get("server_native",0),
            "comparison_mode":"snapshot_only_no_order","weak_margin_pct":8,
            # No documented site-backend credentials are configured. The UI offers a copyable
            # request for the ChatGPT integration without asking a third-party service.
            "traderspy": {"state": "disabled"}}
