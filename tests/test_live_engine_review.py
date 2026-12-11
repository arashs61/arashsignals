from concurrent.futures import Future
from contextlib import contextmanager, closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ai_client import AIError
from ai_decision import select, UndispatchedEntryActor
from background_tasks import AnalysisScheduler, init_tables
import market_decision_board
from opportunity_watch import payload as opportunities
from performance import automatic_performance
from prepared_direction import PreparedDirection
from trade_tracker import sql_time


SYMBOL = "BINANCE:ETHUSDT"
NOW = 1_800_000_010


class FinalSelectionTest(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.path = Path(area.name) / "app.db"
        self.now = NOW
        self.calls = []
        self.result = {"ready": True, "candidate": dict(symbol=SYMBOL, timeframe="5", signal_time=NOW-10,
            side="LONG", entry=100, stop=95, tp1=108, tp2=111, tp3=116)}

    def call(self, answer, config=None, deadline=NOW + 100):
        def transport(cfg, _messages):
            self.calls.append(cfg["_entry_review_timeout"])
            if isinstance(answer, Exception):
                raise answer
            return answer() if callable(answer) else answer
        return select(self.result, [], {"signature": "news"},
                      {"api_key": "test-key", "provider": "openai"} if config is None else config,
                      self.path, transport, deadline=deadline, clock=lambda: self.now)

    def test_temporary_failure_retries_once_during_the_same_window(self):
        fail = AIError("provider_connection_failed")
        self.assertEqual(self.call(fail)["reason"], "ai_decision_service_error")
        self.assertEqual(self.call(fail)["reason"], "ai_decision_service_error")
        self.assertEqual(len(self.calls), 1)
        self.now += 6
        self.assertEqual(self.call(fail)["reason"], "ai_decision_service_error")
        self.now += 6
        self.assertEqual(self.call({"decision": "APPROVE", "plan_id": "original"})["reason"], "ai_decision_service_error")
        self.assertEqual(len(self.calls), 2)

    def test_caution_is_not_rejection_and_is_reused_without_provider_request(self):
        answer = {"decision": "CAUTION", "reason": "Not enough evidence"}
        self.assertEqual(self.call(answer)["reason"], "ai_decision_caution")
        reused = self.call({"decision": "REJECT"})
        self.assertEqual(reused["ai_review"]["state"], "caution")
        self.assertFalse(reused["ai_review"]["attempted"])
        self.assertEqual(len(self.calls), 1)

    def test_approval_preserves_candidate_geometry_and_uses_known_plan(self):
        result = self.call({"decision": "APPROVE", "plan_id": "original", "entry": 999})
        self.assertTrue(result["ready"])
        self.assertEqual(result["candidate"]["entry"], 100)
        self.assertEqual(result["ai_review"]["state"], "approved")

    def test_expired_reply_and_expired_dispatch_are_not_approval(self):
        def slow():
            self.now += 9
            return {"decision": "APPROVE", "plan_id": "original"}
        result = self.call(slow, deadline=NOW + 8)
        self.assertEqual(result["reason"], "ai_decision_stale")
        self.assertFalse(result["ready"])
        self.assertEqual(self.calls, [8])
        self.call(slow, deadline=NOW + 8)
        self.assertEqual(len(self.calls), 1)

    def test_unconfigured_and_missing_watcher_are_separate(self):
        self.assertEqual(self.call(None, {})["reason"], "ai_decision_not_enabled")
        self.assertFalse(self.calls)
        self.assertEqual(self.call(UndispatchedEntryActor())["reason"], "ai_decision_actor_unavailable")
        self.assertEqual(self.call({"decision": "REJECT"})["reason"], "ai_decision_rejected")


class DirectionPreparationTest(unittest.TestCase):
    def test_queued_training_is_not_run_inline_or_reused_across_input(self):
        jobs = []
        calls = []
        actual_clock = [NOW]
        def submit(fn, *args):
            task = Future()
            jobs.append((task, fn, args))
            return task
        queue = PreparedDirection(lambda *a, **k: calls.append(a) or {"approved": True, "signal": "LONG"},
                                  clock=lambda: actual_clock[0], executor=SimpleNamespace(submit=submit), capacity=1)
        def request(key, enqueue=True):
            return queue.request(key, [{"time": NOW-300}], "5", SYMBOL, 10, NOW+100, enqueue=enqueue)
        self.assertEqual(request("a", False)["reason"], "direction_not_requested")
        self.assertEqual(request("a")["reason"], "direction_model_pending")
        self.assertEqual(request("b")["reason"], "direction_queue_busy")
        self.assertFalse(calls)
        task, fn, args = jobs.pop()
        task.set_result(fn(*args))
        self.assertTrue(request("a")["prepared"])
        self.assertEqual(request("b", False)["reason"], "direction_not_requested")
        actual_clock[0] += 100
        self.assertEqual(request("a")["reason"], "direction_window_expired")


class MarketBoardTest(unittest.TestCase):
    def test_expired_text_rows_cannot_consume_the_live_symbol_limit(self):
        with TemporaryDirectory() as area:
            path = Path(area) / "app.db"
            with closing(sqlite3.connect(path)) as con, con:
                init_tables(con)
                con.execute("CREATE TABLE signals(symbol TEXT,signal_source TEXT,status TEXT,expires_at TEXT,created_at TEXT)")
                con.executemany("INSERT INTO signals VALUES(?,?,?,?,?)", [
                    (f"BINANCE:AAA{i:03d}", "server_native", "active", sql_time(NOW-1), sql_time(NOW-600))
                    for i in range(41)
                ] + [(SYMBOL, "server_native", "active", sql_time(NOW+35), sql_time(NOW-10))])
            call = []
            def board(_core, symbol, _user, now):
                call.append(symbol)
                return {"frames": [{"timeframe": "5", "engine_entry_approved": True, "entry_deadline": now+35,
                    "plan": {"entry": 100, "stop": 95, "tp1": 108, "tp2": 110, "tp3": 115, "side": "LONG"}}]}
            core = SimpleNamespace(DB_PATH=path, recommendation_context=lambda: "ctx",
                                   market_decision_board=SimpleNamespace(payload=board))
            self.assertEqual(opportunities(core, 1, now=NOW)["confirmed"][0]["symbol"], SYMBOL)
            self.assertEqual(call, [SYMBOL])

    def test_refreshed_same_news_allows_exact_saved_plan_changed_news_does_not(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.row_factory = sqlite3.Row
            init_tables(con)
            con.executescript("""CREATE TABLE users(id INTEGER, active INTEGER, role TEXT, membership_expires_at TEXT);
                CREATE TABLE signals(id INTEGER,symbol TEXT,source_symbol TEXT,timeframe TEXT,signal_source TEXT,expires_at TEXT);
                CREATE TABLE signal_tracking(signal_id INTEGER,status TEXT);""")
            source = "a" * 64
            plan = dict(symbol=SYMBOL, timeframe="5", side="LONG", entry=100, stop=95,
                        tp1=108, tp2=110, tp3=115, signal_time=NOW-10)
            record = {**plan, "id": 1, "source_id": source, "data_provider": "KUCOIN",
                      "signal_source": "server_native", "status": "active", "expires_at": sql_time(NOW+45)}
            news = {"signature": "c" * 64, "state": "clear", "checked_at": NOW-20, "allow_entry": True}
            status = dict(last_closed_time=NOW-310, exact=True, sources_consistent=True, source_id=source,
                          confirmation_history_complete=True, provider_key="KUCOIN", candidate=plan,
                          entry_authority=True, state="ready", news=news)
            con.execute("INSERT INTO analysis_snapshots VALUES(?,?,?,?,?,0,0)",
                        (SYMBOL, "5", "ctx", json.dumps(status), NOW-4))
            current = {**news, "checked_at": NOW-3}
            @contextmanager
            def db():
                yield con
            core = SimpleNamespace(db=db, recommendation_context=lambda: "ctx",
                  active_display_signal=lambda _con, _symbol, frame: record if frame == "5" else None,
                  read_signal_tracking=lambda *_: {"status": "PENDING_ENTRY"},
                  MARKET_INTELLIGENCE=SimpleNamespace(news=lambda *_: current), DATA_ROUTER=SimpleNamespace())
            def approved():
                with patch.object(market_decision_board, "_quote", return_value={}), \
                        patch.object(market_decision_board, "_movement", return_value=None), \
                        patch.object(market_decision_board, "decision_snapshot",
                                     return_value={"new_entry_allowed": True, "entry_deadline": NOW+45}):
                    return next(frame["engine_entry_approved"] for frame in
                                market_decision_board.payload(core, SYMBOL, 1, now=NOW)["frames"] if frame["timeframe"]=="5")
            self.assertTrue(approved())
            current["signature"] = "d" * 64
            self.assertFalse(approved())
            current.update(signature=news["signature"], state="risk")
            self.assertFalse(approved())


class PerformanceTest(unittest.TestCase):
    def test_stop_phases_time_exit_unknown_and_cohort_denominator_are_separate(self):
        base = dict(symbol=SYMBOL, timeframe="15", entry_fill=100, stop=95, tp1=108,
                    side="LONG", exact_source=True, tracking_protocol="observed_closed_bars_v1",
                    signal_source="server_shadow", round_trip_cost_bps=10)
        rows = [
            {**base, "tracking_status":"STOPPED", "target_stage":0, "gross_r":-1},
            {**base, "tracking_status":"STOPPED", "target_stage":1, "gross_r":.3},
            {**base, "tracking_status":"TIME_EXIT", "target_stage":0, "gross_r":.2},
            {**base, "tracking_status":"STOPPED", "target_stage":0, "ambiguous":True, "gross_r":1},
            {**base, "tracking_status":"ENTRY_UNVERIFIED", "target_stage":0},
            {**base, "tracking_status":"STOPPED", "target_stage":0, "gross_r":1, "signal_source":"server_native"},
        ]
        shadow = next(row for row in automatic_performance(rows) if row["signal_source"]=="server_shadow")
        self.assertEqual((shadow["stop_before_tp1"],shadow["stop_after_tp1"],shadow["time_exits"]), (1,1,1))
        self.assertEqual((shadow["entry_unverified"],shadow["ambiguous_closed"],shadow["win_rate_denominator"]), (1,1,3))
        self.assertEqual((shadow["wins"],shadow["losses"]), (2,1))


class SchedulerAuditTest(unittest.TestCase):
    def test_attempt_audit_differentiates_insertion_reuse_and_not_reached(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.row_factory = sqlite3.Row
            init_tables(con)
            con.executescript("""CREATE TABLE users(id INTEGER, active INTEGER,role TEXT,membership_expires_at TEXT);
                INSERT INTO users VALUES(1,1,'admin','');
                INSERT INTO analysis_watchlist VALUES(1,'BINANCE:ETHUSDT','15',1);
                INSERT INTO analysis_snapshots(symbol,timeframe,due_at) VALUES('BINANCE:ETHUSDT','15',1799999990)""")
            @contextmanager
            def db():
                with con:
                    yield con
            status = {"state":"no_setup","exact":True,"technical_ready":False,"reason":"early_level_not_reached",
                      "last_closed_time": NOW-910, "stage_latency_ms":{"feed":120}, "publication":{
                      "native":{"disposition":"reused_candle"},"shadow":{"disposition":"inserted"}}}
            scheduler = AnalysisScheduler(db, lambda *_: (None,status), lambda: "ctx",
                                          {"15":900}, clock=lambda:NOW)
            self.assertTrue(scheduler.run_once(one_minute=False, coverage_lane="watch"))
            row = dict(con.execute("SELECT * FROM engine_attempt_audit").fetchone())
            self.assertEqual((row["native_disposition"],row["shadow_disposition"],row["ai_state"]),
                             ("reused_candle","inserted","not_reached"))
            self.assertEqual(row["queue_ms"], 20000)
