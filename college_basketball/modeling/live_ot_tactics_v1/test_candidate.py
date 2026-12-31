import unittest
from context import *
from tactics_model import TacticsSimulator
from fit import exact_margin_bin, PARENT
from rules import *


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.states = read(ROOT / "data/modeling/tempo_combined_priors_v1/states.json")

    def test_parent_lookup(self):
        from behavior import lead_bin
        for margin in range(-60,61):
            self.assertEqual(PARENT[exact_margin_bin(margin)], lead_bin(margin))

    def test_identity_replay(self):
        parameters = read(V2 / "results/calibration.json")["parameters"]
        for repair in [False,True]:
            old = VolumeSimulator("frozen", parameters, repair)
            new = TacticsSimulator(repair, "parent")
            for s in [next(x for x in self.states if x["checkpoint"]=="halftime"),
                      next(x for x in self.states if x["period"]==3),
                      next(x for x in self.states if x["phase"]=="free_throw")]:
                a = old.draws(features(s),128,1234)
                b = new.draws(features(s),128,1234)
                for x,y in zip(a,b):
                    np.testing.assert_array_equal(x,y)

    def test_training_changes_are_local(self):
        z = np.load(DATA / "fitted.npz")
        for key in ["hazards", "make_probability", "and_one", "pppbase"]:
            np.testing.assert_array_equal(z[key][4:], z["parent_"+key][4:])
            np.testing.assert_array_equal(z[key][:,[0,1,2,6,10,11,12]], z["parent_"+key][:,[0,1,2,6,10,11,12]])
        np.testing.assert_allclose(z["hazards"].sum(axis=-1),1,atol=1e-12)
        self.assertTrue((z["hazards"]>0).all())

    def test_legal_completed_paths(self):
        model = TacticsSimulator(True,"full")
        for period in [1,2,3]:
            s = next(x for x in self.states if x["period"]==period and x["remaining"]>0)
            reg,final,st=model.draws(features(s),512,512+period)
            self.assertTrue(np.isfinite(final).all())
            self.assertTrue((final==np.floor(final)).all())
            self.assertTrue((final>=np.asarray(s["score"])).all())
            self.assertTrue((final[:,0]!=final[:,1]).all())
            if period<=2:
                np.testing.assert_array_equal(reg[:,0]==reg[:,1],st[:,4]>0)
            np.testing.assert_allclose(final.sum(axis=1)-sum(s["score"]),2*st[:,29]+3*st[:,30]+st[:,31])

    def test_overtime_rules(self):
        s = np.zeros(SIZE)
        s[P]=2;s[H]=60;s[A]=60;s[PH]=LIVE;s[FH]=10;s[FA]=9
        end_period(s,1)
        self.assertEqual(s[P],3);self.assertEqual(s[R],300)
        self.assertEqual(s[FH],10);self.assertEqual(s[FA],9)
        s[R]=0;end_period(s,0)
        self.assertEqual(s[P],4)
        s[H]+=1;s[R]=0;end_period(s,0)
        self.assertEqual(s[PH],FINAL)


if __name__=="__main__":
    unittest.main()
