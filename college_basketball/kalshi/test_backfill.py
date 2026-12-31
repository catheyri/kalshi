"""Offline correctness checks for pagination, precision, partitions and idempotence."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from .backfill import SCHEMA, decimal_field, import_catalog, import_trades, trade_routes
from .client import Client, epoch, write_json


class PaginationTest(unittest.TestCase):
    def test_resume_without_network_and_detect_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            client = Client()
            calls = []
            def get(endpoint, params):
                calls.append(params.copy())
                return {"markets": [{"ticker": "a"}], "cursor": "next" if len(calls) == 1 else ""}
            client.get = get
            self.assertEqual(len(list(client.pages(root, "/markets", {}, "markets"))), 2)
            client.get = lambda *a: self.fail("Resume should use cached pages")
            self.assertEqual(len(list(client.pages(root, "/markets", {}, "markets"))), 2)
            with self.assertRaises(ValueError):
                list(client.pages(root, "/markets", {"limit": 10}, "markets"))
        with tempfile.TemporaryDirectory() as tmp:
            client.get = lambda *a: {"markets": [], "cursor": "same"}
            with self.assertRaisesRegex(ValueError, "Repeated cursor"):
                list(client.pages(tmp, "/markets", {}, "markets"))


class DataTest(unittest.TestCase):
    def test_precise_prices_and_missing_values(self):
        self.assertEqual(decimal_field({"p": "0.1234", "c": 99}, "p", "c", 100), "0.1234")
        self.assertEqual(decimal_field({"c": 1}, "p", "c", 100), "0.01")
        self.assertIsNone(decimal_field({}, "p", "c"))

    def test_independent_trade_cutoff(self):
        cutoff = epoch("2026-11-25T00:00:00Z")
        self.assertEqual(trade_routes({}, cutoff), ["/markets/trades", "/historical/trades"])
        self.assertEqual(trade_routes({"status": "finalized", "settlement_ts": "2026-11-24T00:00:00Z"}, cutoff), ["/historical/trades"])
        self.assertEqual(trade_routes({"created_time": "2026-11-25T00:00:00Z"}, cutoff), ["/markets/trades"])
        self.assertEqual(trade_routes({"status": "finalized", "settlement_ts": "2026-11-25T00:00:00Z"}, cutoff), ["/markets/trades", "/historical/trades"])

    def test_catalog_and_overlapping_trade_imports(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.executescript(SCHEMA)
        obj = {"series": {"ticker": "TEST", "title": "Test"},
               "events": [{"event_ticker": "TEST-E", "series_ticker": "TEST"}],
               "markets": [{"ticker": "TEST-E-Y", "event_ticker": "TEST-E", "volume_fp": "2.25", "result": "yes"}],
               "completed_at": "now", "pagination": {}}
        import_catalog(db, obj)
        import_catalog(db, obj)
        self.assertEqual(db.execute("SELECT COUNT(*),volume_fp FROM markets").fetchone(), (1, "2.25"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trade = {"trade_id": "one", "ticker": "TEST-E-Y", "created_time": "2026-01-01T00:00:00Z",
                     "count_fp": "2.25", "yes_price_dollars": "0.1234", "no_price_dollars": "0.8766"}
            for folder in ("live", "historical"):
                write_json(root / folder / "000000.json.gz", {"response": {"trades": [trade]}})
            result = {"ticker": "TEST-E-Y", "root": ".", "completed_at": "now",
                      "endpoints": {k: {"pages": 1, "endpoint": "/" + k} for k in ("live", "historical")}}
            import_trades(db, root, result)
            import_trades(db, root, result)
            self.assertEqual(db.execute("SELECT COUNT(*),yes_price_dollars FROM trades").fetchone(), (1, "0.1234"))
            self.assertEqual(db.execute("SELECT trade_count,count_fp FROM trade_downloads").fetchone(), (1, "2.25"))
            self.assertEqual(db.execute("SELECT outcome_yes FROM market_overview").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
