"""Read the stored plan's venue for chart display without affecting engine feeds."""

import re
import time
from urllib.parse import parse_qs

from chart_history import ChartHistoryError, allowed_provider
from market_feeds import FeedError, FeedRouter, NAMES, history_source_id, instrument
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe


class ChartPlanFeedApplication:
    def __init__(self, application, core):
        self.application = application
        self.core = core
        self.plan_router = FeedRouter(fetcher=core.DATA_ROUTER.fetcher, preserve_pinned_history=True)

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO")
        raw_query = environ.get("QUERY_STRING", "")
        if (environ.get("REQUEST_METHOD", "GET") != "GET"
                or path not in {"/api/candles", "/api/candles/history"} or "chart_plan=" not in raw_query):
            return self.application(environ, start_response)
        respond = self.core.json_response
        if not self.core.current_user(environ):
            return respond(start_response, {"error": "unauthorized"}, 401)
        try:
            query = parse_qs(raw_query, keep_blank_values=True, max_num_fields=16)
        except ValueError:
            return respond(start_response, {"error": "invalid_chart_plan_request"}, 400)
        modes = query.get("chart_plan", [])
        if path == "/api/candles/history":
            if modes == ["recorded"]:
                return self._recorded_history(query, start_response)
            return self.application(environ, start_response)
        if len(modes) > 1:
            return respond(start_response, {"error": "invalid_chart_plan_request"}, 400)
        if modes not in (["auto"], ["recorded"]):
            return self.application(environ, start_response)
        try:
            symbol = query.get("symbol", ["OANDA:XAUUSD"])[0].upper()
            timeframe = normalize_timeframe(query.get("timeframe", ["5"])[0])
            instrument(symbol)
            minimum_closed = int(query.get("min_closed", ["30"])[0])
            if not 30 <= minimum_closed <= 200:
                raise ValueError("invalid history requirement")
            plan_ids = query.get("plan_id", []) if modes == ["recorded"] else []
            if modes == ["recorded"] and not plan_ids:
                return self.application(environ, start_response)
            plan_id = self._plan_id(plan_ids) if plan_ids else None
        except ValueError:
            return respond(start_response, {"error": "invalid_chart_plan_request"}, 400)

        plan = self._plan(symbol, timeframe, plan_id)
        if not plan or plan.get("data_provider") not in NAMES:
            return self.application(environ, start_response)

        provider = plan["data_provider"]
        config = self.core.get_market_data_config()
        plan_source = {"plan_id": plan["id"], "provider": provider, "state": "fallback"}
        original = self._load_original(plan, symbol, timeframe, config, minimum_closed)
        if original is not None:
            plan_source["state"] = "matched"
            return respond(start_response, {**original, "plan_source": plan_source})

        # Bind the fallback snapshot to this load. Another request may update the
        # shared router's last venue between loading the bars and serializing them.
        with self.core.DATA_ROUTER.pin(None):
            try:
                candles, label, exact = self.core.market_candles(symbol, timeframe, minimum_closed=minimum_closed)
            except FeedError:
                return respond(start_response, {
                    "candles": [], "error": "market_data_unavailable",
                    "data_status": self.core.DATA_ROUTER.snapshot(symbol, timeframe),
                    "plan_source": plan_source,
                }, 503)
            status = self.core.DATA_ROUTER.snapshot(symbol, timeframe)
        if self._matches(plan, candles, exact, status):
            plan_source["state"] = "matched"
        return respond(start_response, {
            "candles": candles, "symbol": symbol, "timeframe": timeframe,
            "provider": label, "exact_source": exact, "data_status": status, "plan_source": plan_source,
        })

    def _recorded_history(self, query, start_response):
        respond = self.core.json_response
        symbol = query.get("symbol", [""])[0].upper()
        timeframe = query.get("timeframe", [""])[0].upper()
        provider = query.get("provider", [""])[0].upper()
        source_id = query.get("source_id", [""])[0]
        try:
            plan_id = self._plan_id(query.get("plan_id", []))
            before = int(query.get("before", ["0"])[0])
            limit = int(query.get("limit", ["300"])[0])
            if (not re.fullmatch(r"[A-Z0-9._-]{1,30}:[A-Z0-9._-]{1,30}", symbol)
                    or timeframe not in TIMEFRAME_SECONDS or not 0 < before <= int(time.time())
                    or not 1 <= limit <= 500 or not re.fullmatch(r"[a-f0-9]{64}", source_id)):
                raise ValueError("invalid paging parameters")
            config = self.core.get_market_data_config()
            if not allowed_provider(provider, symbol, config):
                return respond(start_response, {"error": "unsupported_provider"}, 400)
            plan = self._plan(symbol, timeframe, plan_id)
            if (not plan or plan.get("data_provider") != provider
                    or source_id != history_source_id(symbol, timeframe, provider, config)
                    or plan.get("source_id") and plan["source_id"] != source_id):
                return respond(start_response, {"error": "history_source_changed"}, 409)
            result = self.core.CHART_HISTORY.load(symbol, timeframe, provider, before, limit, config, source_id)
            return respond(start_response, result)
        except ChartHistoryError as exc:
            code = str(exc)
            status = 429 if code in {"rate_limit", "history_busy", "history_throttled"} else 503
            return respond(start_response, {"error": code, "retry_after": exc.retry_after}, status)
        except (ValueError, TypeError, KeyError):
            return respond(start_response, {"error": "invalid_history_request"}, 400)

    @staticmethod
    def _plan_id(values):
        if len(values) != 1 or not re.fullmatch(r"[1-9][0-9]{0,18}", values[0]):
            raise ValueError("invalid plan ID")
        identifier = int(values[0])
        if identifier >= 2**63:
            raise ValueError("invalid plan ID")
        return identifier

    def _plan(self, symbol, timeframe, identifier):
        with self.core.db() as con:
            if identifier is None:
                return self.core.active_display_signal(con, symbol, timeframe)
            row = con.execute(
                """SELECT * FROM signals WHERE id=? AND UPPER(source_symbol)=? AND UPPER(timeframe)=?
                   AND signal_source IN ('server_shadow','server_native','tradingview_webhook')""",
                (identifier, symbol, timeframe),
            ).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _matches(plan, candles, exact, status):
        return bool(candles and exact and status.get("provider_key") == plan["data_provider"]
                    and status.get("usable_for_signal") is True
                    and (not plan.get("source_id") or status.get("history_source_id") == plan["source_id"]))

    def _load_original(self, plan, symbol, timeframe, config, minimum_closed):
        provider = plan["data_provider"]
        if provider not in self.plan_router.providers(symbol, config):
            return None
        with self.plan_router.pin(provider):
            try:
                data = self.plan_router.load(symbol, timeframe, config, minimum_closed=minimum_closed)
            except FeedError:
                return None
            status = self.plan_router.snapshot(symbol, timeframe)
        candles = data.get("candles", [])
        if not self._matches(plan, candles, data.get("usable_for_signal"), status):
            return None
        label = data["provider"]
        if not data["source_matches_selection"]:
            label += " · منبع ثبت طرح"
        return {
            "candles": candles, "symbol": symbol, "timeframe": timeframe,
            "provider": label, "exact_source": True, "data_status": status,
        }

