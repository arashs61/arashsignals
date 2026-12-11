import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from trade_tracker import sql_time


class ProductionSourceContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        area = TemporaryDirectory()
        cls.addClassCleanup(area.cleanup)
        settings = patch.dict(os.environ, {"ARASH_DB_PATH": str(Path(area.name) / "app.db")})
        settings.start()
        cls.addClassCleanup(settings.stop)
        import app
        cls.app = app
        cls.addClassCleanup(app.TRADE_MODELS.close)
        app.init_db()

    def test_native_receipt_new_duplicate_expired_pending_and_open(self):
        stamp = int(time.time()) - 30
        symbol = "BINANCE:ADAUSDT"
        candidate = {"symbol": symbol, "timeframe": "15", "signal_time": stamp, "side": "LONG",
                     "entry": 100.0,"stop": 95.0,"tp1": 108.0,"tp2": 110.0,"tp3": 115.0,
                     "score": 80, "data_provider": "KUCOIN", "policy_snapshot": self.app.live_policy(),
                     "successor_source": {"symbol": symbol, "timeframe": "15", "provider": "KUCOIN",
                                          "source_id": "a" * 64}}
        store = self.app.store_server_signal
        first_receipt, reused_receipt = {}, {}
        first = store(candidate, publication=first_receipt)
        duplicate = store(candidate, publication=reused_receipt)
        self.assertEqual(first["source_id"], "a" * 64)
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(first_receipt["disposition"], "inserted")
        self.assertEqual(reused_receipt["disposition"], "reused_open_or_pending")
        with self.app.db() as con:
            con.execute("UPDATE signals SET expires_at=? WHERE id=?", (sql_time(stamp), first["id"]))
        second_receipt = {}
        second = store({**candidate, "signal_time": stamp + 1}, publication=second_receipt)
        self.assertEqual(second_receipt["disposition"], "inserted")
        self.assertNotEqual(second["id"], first["id"])
        with self.app.db() as con:
            con.execute("UPDATE signals SET expires_at=? WHERE id=?", (sql_time(stamp), second["id"]))
            con.execute("UPDATE signal_tracking SET status='OPEN',entry_fill=100 WHERE signal_id=?", (second["id"],))
        held = store({**candidate, "signal_time": stamp + 2})
        self.assertEqual(held["id"], second["id"])

    def test_unqualified_close_exposes_no_countable_result(self):
        row = dict(tracking_status="STOPPED", entry_fill=100, entry=100, side="LONG", stop=95,
                   tp1=108, tp2=110, tp3=115, gross_r=1, exact_source=False, ambiguous=True,
                   total_cost=0, quantity=1, quote_rate=1, round_trip_cost_bps=10,
                   tracking_protocol="observed_closed_bars_v1")
        qualification = self.app.decorate_paper_outcome(row)
        self.assertFalse(qualification["eligible"])
        self.assertIsNone(row["net_r"])
        self.assertIsNone(row["hypothetical_pnl"])
        self.assertEqual(row["net_result"], "UNKNOWN")
