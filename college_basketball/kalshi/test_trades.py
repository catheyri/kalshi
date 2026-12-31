import tempfile
import unittest
import sqlite3
from pathlib import Path

import duckdb

from .client import write_json
from .backfill import SCHEMA,import_catalog
from .trades import build_database,compact,record
from .validate import validate


class CompactionTest(unittest.TestCase):
    def test_full_payloads_overlap_precision_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'run'
            root.mkdir()
            con = duckdb.connect(":memory:")
            self.addCleanup(con.close)
            trade = {"trade_id":"a","ticker":"TEST-E-Y","created_time":"2026-01-01T00:00:00Z",
                     "count_fp":"1.23","yes_price_dollars":"0.1234","no_price_dollars":"0.8766",
                     "future_unknown_field": {"preserved":True}}
            endpoints = {}
            for folder in ["live", "historical"]:
                endpoint = "/"+folder
                write_json(root/folder/"000000.json.gz", {"request":{"endpoint":endpoint},
                    "fetched_at":"2026-12-30T00:00:00Z","response":{"trades":[trade],"cursor":""}})
                endpoints[folder] = {"endpoint":endpoint,"pages":1,"rows":1}
            result = {"ticker":trade["ticker"],"max_ts":100,"root":".","endpoints":endpoints}
            receipt = compact(con,root,result)
            self.assertEqual(receipt["trade_count"],1)
            self.assertEqual(receipt["raw_records"],2)
            self.assertEqual(receipt["count_fp"],"1.23000000")
            rows = con.execute("SELECT yes_price_dollars,extra_fields_json,is_canonical FROM read_parquet(?)",
                               [str(root/receipt["parquet"])]).fetchall()
            self.assertEqual(len(rows),2)
            self.assertEqual(sum(r[2] for r in rows),1)
            self.assertTrue(all('future_unknown_field' in r[1] for r in rows))
            self.assertTrue(all(r[0]=='0.1234' for r in rows))
            self.assertFalse((root/'live/000000.json.gz').exists())
            self.assertEqual(compact(con,root,result),receipt)
            catalog = sqlite3.connect(root/'cbb.sqlite')
            catalog.executescript(SCHEMA)
            import_catalog(catalog, {"series":{"ticker":"TEST","title":"Test"},
                "events":[{"event_ticker":"TEST-E","series_ticker":"TEST"}],
                "markets":[{"ticker":"TEST-E-Y","event_ticker":"TEST-E","volume_fp":"1.23"}],
                "completed_at":"now","pagination":{}})
            record(catalog,receipt)
            catalog.close()
            build_database(root)
            query = duckdb.connect(str(root/'cbb.duckdb'),read_only=True)
            self.assertEqual(query.execute('SELECT COUNT(*) FROM trades').fetchone()[0],1)
            self.assertEqual(query.execute('SELECT COUNT(*) FROM trade_observations').fetchone()[0],2)
            self.assertEqual(str(query.execute('SELECT volume_contracts FROM market_overview').fetchone()[0]),'1.23000000')
            query.close()
            write_json(root/'manifest.json', {'selection':{'series':[{'ticker':'TEST'}]},
                'catalog_status':'complete','trades_status':'complete','trade_storage':'parquet_with_all_source_fields'})
            self.assertTrue(validate(root)['passed'])

    def test_empty_market_has_a_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            con = duckdb.connect(":memory:")
            self.addCleanup(con.close)
            write_json(root/'live/000000.json.gz', {"request":{"endpoint":"/markets/trades"},
                "fetched_at":"now","response":{"trades":[],"cursor":""}})
            result = {"ticker":"TEST-E-Y","max_ts":100,"root":".",
                      "endpoints":{"live":{"pages":1,"endpoint":"/markets/trades"}}}
            receipt = compact(con,root,result)
            self.assertEqual(receipt['trade_count'],0)
            self.assertIsNone(receipt['parquet'])


if __name__ == '__main__':
    unittest.main()
