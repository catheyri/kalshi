"""Behavioral checks for time boundaries, cache integrity and data ambiguity."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
import duckdb
from .snapshots import extract, SnapshotCache
from .storage import prepare_output, timestamp
from .quality import winner_pair, spread_side, settlement_check, curve_center
from .timing import play_evidence, audit_timing, conference_metadata


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/"trades.parquet"
        self.c = duckdb.connect()
        self.c.execute("SET TimeZone='UTC'")
        self.cutoff = datetime(2026,3,1,12,tzinfo=timezone.utc)
        self.request = dict(ticker="T",checkpoint="m5",cutoff=self.cutoff,max_age_seconds=300.)

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def write(self, trades):
        self.c.execute("CREATE OR REPLACE TABLE fixture(ticker VARCHAR,trade_id VARCHAR,created_time VARCHAR,yes_price_dollars VARCHAR,count_fp VARCHAR,is_canonical BOOLEAN)")
        self.c.executemany("INSERT INTO fixture VALUES (?,?,?,?,?,?)",trades)
        self.c.execute("COPY fixture TO ? (FORMAT PARQUET)",[str(self.path)])

    def trade(self, seconds, price, quantity, identifier="id", canonical=True):
        return ("T",identifier,(self.cutoff+timedelta(seconds=seconds)).isoformat(),str(price),str(quantity),canonical)

    def test_vwap_boundary_quantity_and_canonical_duplicate(self):
        self.write([self.trade(-60,.2,"1.25","z"),self.trade(-60,.6,"3.75","a"),
            self.trade(-60,.9,100,"duplicate",False),self.trade(0,.99,100),self.trade(20,.99,100)])
        r=extract(self.c,[self.path],[self.request])[0]
        self.assertAlmostEqual(r["price"],.5)
        self.assertEqual(r["timestamp_quantity_units"],500)
        self.assertEqual(r["fills"],2)
        self.assertEqual(r["prefix_trades"],2)
        self.assertTrue(r["usable"])
        self.assertEqual(r["distinct_prices"],2)

    def test_missing_and_stale_rows_are_retained(self):
        self.write([self.trade(-301,.3,1)])
        rr=extract(self.c,[self.path],[self.request,{**self.request,"ticker":"MISSING"}])
        self.assertEqual(len(rr),2)
        self.assertTrue(all(not r["usable"] for r in rr))
        self.assertEqual(rr[0]["fills"],0)
        self.assertIsNone(rr[0]["price"])
        self.assertFalse(rr[1]["fresh"])

    def test_bad_latest_timestamp_does_not_fall_back_to_older_price(self):
        self.write([self.trade(-70,.4,1),self.trade(-30,1.5,1),self.trade(-30,.5,"0.005")])
        r=extract(self.c,[self.path],[self.request])[0]
        self.assertIsNone(r["price"])
        self.assertEqual(r["invalid_timestamp_rows"],2)
        self.assertEqual(r["trade_ts"],self.cutoff-timedelta(seconds=30))
        self.assertFalse(r["usable"])

    def test_missing_timestamp_and_duplicate_requests_fail_explicitly(self):
        self.write([self.trade(-60,.5,1),("T","bad","unknown",".5","1",True)])
        r=extract(self.c,[self.path],[self.request])[0]
        self.assertFalse(r["usable"])
        self.assertEqual(r["invalid_time_rows"],1)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            extract(self.c,[self.path],[self.request,self.request])
        with self.assertRaises(ValueError):
            extract(self.c,[self.path],[{**self.request,"cutoff":"2026-01-01T12:00:00"}])

    def test_cache_resume_missing_first_row_and_corruption_detection(self):
        self.write([self.trade(-60,.5,1)])
        cache=SnapshotCache(self.c)
        requests=[{**self.request,"ticker":"A-MISSING"},self.request]
        first,skipped=cache.run(0,[self.path],requests)
        self.assertFalse(skipped)
        second,skipped=cache.run(0,[self.path],requests)
        self.assertTrue(skipped)
        self.assertEqual(first,second)
        self.c.execute("UPDATE snapshots SET price=.1 WHERE ticker='T'")
        with self.assertRaisesRegex(ValueError,"Cached snapshot"):
            cache.run(0,[self.path],requests)

    def test_cache_rejects_changed_source_and_configuration(self):
        self.write([self.trade(-60,.5,1)])
        cache=SnapshotCache(self.c)
        cache.run(0,[self.path],[self.request])
        self.write([self.trade(-60,.6,1)])
        with self.assertRaisesRegex(ValueError,"Source partition"):
            cache.run(0,[self.path],[self.request])
        out=Path(self.tmp.name)/"out"
        prepare_output(out,{"version":1})
        prepare_output(out,{"version":1})
        with self.assertRaisesRegex(ValueError,"Inputs or tooling"):
            prepare_output(out,{"version":2})


class QualityTests(unittest.TestCase):
    def test_pair_rejects_mixed_cutoffs_and_incoherence(self):
        h=dict(ticker="HOME",checkpoint="m5",cutoff="2026-01-01T12:00:00Z",usable=True,price=.6)
        a={**h,"ticker":"AWAY","price":.42}
        self.assertAlmostEqual(winner_pair(h,a)["normalized_home_probability"],.6/1.02)
        self.assertFalse(winner_pair(h,{**a,"price":.7})["usable"])
        self.assertFalse(winner_pair(h,{**a,"cutoff":"2026-01-01T12:00:01Z"})["usable"])

    def test_spread_identity_and_score_labels(self):
        self.assertEqual(spread_side("SPREAD-DATE-ABC8","GAME-DATE-ABC","GAME-DATE-XYZ"),(0,"winner_ticker_code"))
        self.assertEqual(spread_side("SPREAD-DATE-ABC8","GAME-DATE-ABC","GAME-DATE-XYZ","away","home","away"),(None,"uuid_ticker_conflict"))
        self.assertIsNone(spread_side("SPREAD-DATE-ABC8","GAME-DATE-ABC","GAME-DATE-XYZ","unknown","home","away")[0])
        self.assertTrue(settlement_check("spread",8.5,0,90,80,"yes")["matches"])
        self.assertFalse(settlement_check("total",169.5,None,90,80,"no")["matches"])
        self.assertIsNone(settlement_check("winner",None,0,80,80,"yes")["matches"])

    def test_curve_center_is_outcome_blind_and_rejects_inversion_or_stale_data(self):
        a=dict(ticker="A",threshold=140.5,tail=.6,trade_ts="2026-01-01T11:59:00Z",cutoff="2026-01-01T12:00:00Z",prefix_quantity_units=100)
        b={**a,"ticker":"B","threshold":144.5,"tail":.4}
        center,reason=curve_center([a,b])
        self.assertIsNone(reason)
        self.assertEqual(center["line"],142.5)
        self.assertEqual(curve_center([{**a,"outcome":0},{**b,"outcome":1}]),(center,reason))
        self.assertEqual(curve_center([{**a,"tail":.4},{**b,"tail":.6}])[1],"curve_inversion")
        self.assertEqual(curve_center([a,{**b,"trade_ts":b["cutoff"]}])[1],"stale_or_future_curve_point")
        self.assertEqual(curve_center([{**a,"game_id":"1"},{**b,"game_id":"2"}])[1],"mixed_curve_identity")

    def test_timing_flags_and_official_conference_flag_are_preserved(self):
        c=duckdb.connect()
        c.execute("ATTACH ':memory:' AS bulk")
        c.execute("CREATE TABLE bulk.espn_pbp(game_id VARCHAR,game_play_number INTEGER,wallclock VARCHAR,period_number INTEGER,clock_display_value VARCHAR,home_score INTEGER,away_score INTEGER,type_text VARCHAR,text VARCHAR)")
        c.executemany("INSERT INTO bulk.espn_pbp VALUES (?,?,?,?,?,?,?,?,?)",[
            ("1",1,"2026-01-01T11:58:00Z",1,"19:50",2,0,"Made Shot","made"),
            ("1",2,"2026-01-01T12:00:00Z",1,"20:00",2,0,"Start Period","Start game"),
            ("1",3,None,1,"19:40",2,0,"Missed Shot","miss")])
        e=play_evidence(c,["1"])[0]
        flags=audit_timing(dict(start_ts="2026-01-01T12:00:00Z",scheduled_start="2026-01-01T12:00:00Z"),e)["flags"]
        self.assertIn("play_sequence_before_start_marker",flags)
        self.assertIn("missing_ordinary_wallclocks",flags)
        self.assertIn("first_nonzero_ts_before_start_marker",flags)
        c.execute("CREATE TABLE bulk.espn_schedule(game_id VARCHAR,season INTEGER,home_id INTEGER,away_id INTEGER,home_conference_id INTEGER,away_conference_id INTEGER,conference_competition BOOLEAN,season_type INTEGER,tournament_id INTEGER)")
        c.execute("INSERT INTO bulk.espn_schedule VALUES ('1',2026,1,2,7,7,false,3,NULL),('2',2026,1,2,NULL,NULL,false,2,NULL)")
        m=conference_metadata(c,["1","2"])
        self.assertFalse(m[0]["conference_game"])
        self.assertTrue(m[0]["same_conference_ids"])
        self.assertIsNone(m[1]["same_conference_ids"])
        c.close()


if __name__ == "__main__":
    unittest.main()
