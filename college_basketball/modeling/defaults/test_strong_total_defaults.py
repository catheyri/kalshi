"""Portable oracle paths from the locked stronger-anchor historical replay."""
import copy
import json
import unittest
import numpy as np
from runtime import HERE
from market_backend import MarketLiveSession
from simulator import distribution,market_probabilities


class StrongTotalDefaultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixtures=json.loads((HERE/"strong_total_test_fixtures.json").read_text())
        cls.session=MarketLiveSession()

    def test_new_default_matches_frozen_paths_at_all_checkpoints(self):
        with np.load(HERE/"strong_total_test_paths.npz")as z:
            for i,f in enumerate(self.fixtures):
                with self.subTest(game=f["message"]["state"]["game_id"],checkpoint=f["checkpoint"]):
                    out=self.session.forecast(f["message"],2048,f["seed"])
                    a=self.session.cache[f["message"]["state"]["game_id"]][1]
                    self.assertEqual(a["winner"],f["winner_anchor"])
                    self.assertEqual(a["joint"],f["joint_anchor"])
                    wf,tf,mf=(z[f"{i}_{head}"]for head in ["winner","total","margin"])
                    self.assertEqual(out["winner"]["home_win_probability"],float(np.mean(wf[:,0]>wf[:,1])))
                    self.assertEqual(out["total"],distribution(tf)["total"])
                    self.assertEqual(out["home_margin"],distribution(mf)["home_margin"])
                    self.assertEqual(out["markets"]["total"],market_probabilities(tf,total_line=145.5)["total"])
                    self.assertEqual(out["markets"]["spread"],market_probabilities(mf,home_handicap=-3.5)["spread"])
                    self.assertEqual(out["joint_reference"]["total"],distribution(mf)["total"])
                    self.assertEqual(out["within_primary_validation_window"],f["checkpoint"]!="p2_120")

    def test_reference_joint_cells_never_masquerade_as_promoted_joint(self):
        out=self.session.forecast(self.fixtures[1]["message"],256,77)
        self.assertFalse(out["heads_reconciled"])
        self.assertEqual(out["output_schema_version"],2)
        self.assertEqual(out["target_priors"],dict(winner="winner_half",total="joint_full",margin="joint_half"))
        self.assertNotIn("joint_strict_over_cover",out)
        self.assertNotIn("joint_total_margin_home_win_probability",out)
        ref=out["joint_reference"];cells=ref["joint_strict_over_cover"]
        self.assertAlmostEqual(sum(cells.values()),1.)
        self.assertEqual(cells["over_not_cover"]+cells["over_cover"],ref["markets"]["total"]["over"])
        self.assertEqual(cells["not_over_cover"]+cells["over_cover"],ref["markets"]["spread"]["home_cover"])

    def test_missing_total_uses_target_specific_winner_fallback(self):
        f=next(f for f in self.fixtures if "total"not in f["message"]["market"])
        out=self.session.forecast(f["message"],128,79)
        self.assertEqual(out["target_priors"]["total"],"winner_full_no_total_quote")
        self.assertEqual(out["target_priors"]["margin"],"winner_half_no_total_quote")
        self.assertEqual(out["winner"]["home_win_probability"],out["joint_reference"]["home_win_probability"])
        base=np.asarray(f["message"]["pregame"]["ppp_prior"])
        np.testing.assert_allclose(np.asarray(out["adjusted_ppp"]["total"])-base,2*(np.asarray(out["adjusted_ppp"]["margin"])-base))

    def test_integer_lines_preserve_push_mass_and_no_betting_cutoff_is_installed(self):
        m=copy.deepcopy(self.fixtures[3]["message"])
        m.update(total_line=145.,home_handicap=-3.)
        out=self.session.forecast(m,512,81)
        self.assertFalse(out["within_primary_validation_window"])
        self.assertEqual(out["target_priors"]["total"],"joint_full")
        for market,keys in [("total",["over","under","push"]),("spread",["home_cover","away_cover","push"])]:
            self.assertAlmostEqual(sum(out["markets"][market][k]for k in keys),1.)


if __name__=="__main__":unittest.main()
