"""Behavioral checks for the experimental adapter and causal feature boundary."""
import unittest
from market_context import *
from anchor_model import initialize, MODELS, draw, adjusted, project, shift
from score import metrics, crps, paired


class MarketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize()
        states=read(DATA/"selected_states.json")
        cls.examples=[next(s for s in states if s["checkpoint"]==cp)
            for cp in ["pregame","halftime","p2_30","ot1_60","pending_p2_30"]]

    def test_default_adapter_is_exact_current_default(self):
        sys.path.insert(0,str(HERE.parent/"defaults"))
        from live_backend import DefaultLiveSimulator
        baseline=DefaultLiveSimulator()
        for s in self.examples:
            state=inputs(s)
            a=baseline.draws(state,128,SEED)
            b=MODELS["default"].draws(state,128,SEED)
            np.testing.assert_array_equal(a[0],b[0])
            np.testing.assert_array_equal(a[1],b[1])

    def test_future_fields_and_unknown_features_cannot_change_forecast(self):
        for s in self.examples:
            contaminated={**s,"actual_final":[300,1],"actual_ot":99,
                "future_market_probability":.999,"home_score":400,"result":"yes"}
            self.assertEqual(inputs(s),inputs(contaminated))
            for model in MODELS.values():
                x=draw(model,inputs(s),64,SEED)[0]
                y=draw(model,inputs(contaminated),64,SEED)[0]
                np.testing.assert_array_equal(x,y)

    def test_initial_possession_is_exact_equal_mixture(self):
        s=inputs(self.examples[0]); model=MODELS["default"]
        mixture=draw(model,s,128,SEED,True)[0]
        for owner in [0,1]:
            direct=model.draws({**s,"possession":owner,"arrow":1-owner},64,SEED+19001*owner)[1]
            np.testing.assert_array_equal(mixture[owner*64:(owner+1)*64],direct)

    def test_winner_shift_keeps_pace_and_total_ppp(self):
        s=inputs(self.examples[0]); q=adjusted(s,.1)
        self.assertEqual(s["pace_prior"],q["pace_prior"])
        self.assertAlmostEqual(sum(s["ppp_prior"]),sum(q["ppp_prior"]))
        self.assertAlmostEqual(q["ppp_prior"][0]-q["ppp_prior"][1],s["ppp_prior"][0]-s["ppp_prior"][1]+.2)
        for d,c in [(-5,-5),(5,5),(-5,5),(5,-5)]:
            d,c=project(s,d,c)
            self.assertGreaterEqual(min(adjusted(s,d,c)["ppp_prior"]),.2-1e-10)

    def test_contract_side_and_joint_cells(self):
        f=np.array([[70,60],[60,70],[80,65],[75,80]])
        state={"actual_final":[70,60],"actual_additional_ot":0}
        market={"lines":{"total":{"strike":135.5,"side":1,"outcome":0},
            "spread":{"strike":5.5,"side":-1,"outcome":0}}}
        m=metrics(f,np.zeros(4),state,market,{"total":[100]*6,"margin":[0]*6})
        self.assertEqual(m["spread_line_probability"],.25)
        self.assertEqual(m["total_line_probability"],.5)
        self.assertAlmostEqual(m["joint_brier"],.875)
        self.assertAlmostEqual(crps(np.array([0.,2.]),1.),.5)

    def test_cluster_uses_games_not_number_of_snapshots(self):
        rows=[]
        for gid,n,loss in [("a",1,1.),("b",10,0.)]:
            rows += [{"game_id":gid,"week":gid,"metrics":{"a":{"m":loss},"b":{"m":0.}}}]*n
        result=paired(rows,"a","b","m")
        self.assertEqual(result["games"],2)
        self.assertEqual(result["change"],.5)


if __name__=="__main__":unittest.main()
