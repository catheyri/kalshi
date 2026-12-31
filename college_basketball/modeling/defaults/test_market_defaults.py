"""Portable tests against frozen study paths, plus price-boundary failures."""
import copy
import json
import subprocess
import sys
import unittest
from datetime import timedelta
import numpy as np
from runtime import HERE
from market_backend import MarketLiveSession, packet, fit, timestamp, pregame_scores, shifted
from simulator import distribution


class MarketDefaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures=json.loads((HERE/"market_test_fixtures.json").read_text())
        cls.session=MarketLiveSession(legacy_half=True)

    def test_fit_and_prediction_match_frozen_research_paths(self):
        with np.load(HERE/"market_test_paths.npz") as z:
            for i,f in enumerate(self.fixtures):
                out=self.session.forecast(f["message"],2048,f["seed"])
                gid=f["message"]["state"]["game_id"]
                anchor=self.session.cache[gid][1]
                self.assertEqual(anchor["winner"],f["winner_anchor"])
                self.assertEqual(anchor["joint"],f["joint_anchor"])
                wf,jf=z[f"{i}_winner"],z[f"{i}_joint"]
                self.assertEqual(out["winner"]["home_win_probability"],float(np.mean(wf[:,0]>wf[:,1])))
                expected=distribution(jf)
                self.assertEqual(out["total"],expected["total"])
                self.assertEqual(out["home_margin"],expected["home_margin"])
                self.assertFalse(out["heads_reconciled"])
                self.assertAlmostEqual(sum(out["joint_strict_over_cover"].values()),1.)

    def test_missing_total_uses_same_winner_paths(self):
        f=self.fixtures[1]
        out=self.session.forecast(f["message"],128,77)
        self.assertEqual(out["total_margin_prior"],"winner_half_no_total_quote")
        self.assertEqual(out["winner"]["home_win_probability"],out["joint_total_margin_home_win_probability"])

    def test_rejects_future_stale_naive_and_wrong_identity_quotes(self):
        base=self.fixtures[0]["message"]
        cutoff=timestamp(base["market"]["start_time"])-timedelta(minutes=5)
        for field,value in [("timestamp",cutoff.isoformat()),("timestamp",(cutoff-timedelta(minutes=6)).isoformat()),
            ("timestamp","2026-01-01T00:00:00"),("timestamp",123),("team_id","wrong"),("probability",float("nan"))]:
            m=copy.deepcopy(base);m["market"]["home"][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):packet(m["pregame"],m["market"])
        m=copy.deepcopy(base);m["pregame"]["asof_time"]=(cutoff+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):packet(m["pregame"],m["market"])
        m=copy.deepcopy(base);m["market"]["total"]["direction"]="under"
        with self.assertRaises(ValueError):packet(m["pregame"],m["market"])

    def test_cached_anchor_cannot_be_replaced_or_double_applied(self):
        f=self.fixtures[0];self.session.forecast(f["message"],32,17)
        m=copy.deepcopy(f["message"]);m["market"]["home"]["probability"]+=.001
        with self.assertRaisesRegex(ValueError,"replace"):self.session.forecast(m,32,17)
        m={"state":copy.deepcopy(f["message"]["state"])};m["state"]["ppp_prior"][0]+=.01
        with self.assertRaisesRegex(ValueError,"original unanchored"):self.session.forecast(m,32,17)
        m={"state":copy.deepcopy(f["message"]["state"])};m["state"]["team_ids"]=list(reversed(m["state"]["team_ids"]))
        with self.assertRaisesRegex(ValueError,"identity"):self.session.forecast(m,32,17)

    def test_pregame_marginalizes_initial_possession(self):
        f=self.fixtures[0];m=copy.deepcopy(f["message"])
        pre,_,_=packet(m["pregame"],m["market"]);m["state"]=pre;m["pregame_forecast"]=True
        out=self.session.forecast(m,128,91)
        a=self.session.cache[pre["game_id"]][1]["winner"]
        scores=pregame_scores(self.session.model,shifted(pre,.5*a["d"],.5*a["c"]),128,91)
        self.assertEqual(out["winner"]["home_win_probability"],float(np.mean(scores[:,0]>scores[:,1])))
        with self.assertRaisesRegex(ValueError,"even"):self.session.forecast(m,127,91)

    def test_future_labels_never_change_paths(self):
        f=self.fixtures[0];a=self.session.forecast(f["message"],128,55)
        m={"state":{**f["message"]["state"],"actual_final":[200,1],"future_winner":0},"total_line":145.5,"home_handicap":-3.5}
        b=self.session.forecast(m,128,55)
        self.assertEqual(a,b)
        m["total_line"]="145.5";m["home_handicap"]="-3.5"
        self.assertEqual(a,self.session.forecast(m,128,55))

    def test_portable_stream_recovers_and_reuses_frozen_anchor(self):
        m=self.fixtures[0]["message"]
        cp=subprocess.run([sys.executable,str(HERE/"predict.py"),"market-live","--stdin","--draws","32"],
            input='{"state":{}}\n'+json.dumps(m)+'\n'+json.dumps({"state":m["state"]})+'\n',
            text=True,capture_output=True)
        self.assertEqual(cp.returncode,0,cp.stderr)
        rows=[json.loads(s)for s in cp.stdout.splitlines()]
        self.assertFalse(rows[0]["forecast_produced"])
        self.assertEqual(rows[1]["model_status"],"default_with_validated_pregame_market")
        self.assertEqual(rows[1]["market_snapshot_sha256"],rows[2]["market_snapshot_sha256"])
        self.assertEqual(rows[1]["winner"],rows[2]["winner"])


if __name__=="__main__":unittest.main()
