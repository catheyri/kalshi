import unittest
from context import *
from tactics_model import TacticsSimulator
from clock_model import ClockSimulator
from clock_fit import TIME_PARENT,late_time_bin
from behavior import time_bin


class ClockTests(unittest.TestCase):
    def test_parent_clock_mapping(self):
        for period in [1,2,3,4]:
            for remaining in [0,.1,3,3.1,7,7.1,15,15.1,30,30.1,60,120,300,600,1200]:
                self.assertEqual(TIME_PARENT[late_time_bin(remaining,period)],time_bin(remaining,period))

    def test_parent_identity(self):
        states=read(ROOT/"data/modeling/tempo_combined_priors_v1/states.json")
        old=TacticsSimulator(True,"full");new=ClockSimulator(True,True)
        for s in [next(s for s in states if s["checkpoint"]=="halftime"),next(s for s in states if s["period"]==3),next(s for s in states if s["phase"]=="free_throw")]:
            for x,y in zip(old.draws(features(s),128,404),new.draws(features(s),128,404)):
                np.testing.assert_array_equal(x,y)

    def test_locality_and_normalization(self):
        z=np.load(DATA/"clock_fitted.npz")
        for key in ["hazards","make_probability","and_one","pppbase"]:
            np.testing.assert_array_equal(z[key][3:],z["parent_"+key][3:])
            np.testing.assert_array_equal(z[key][:,[0,1,2,10,11,12]],z["parent_"+key][:,[0,1,2,10,11,12]])
        np.testing.assert_allclose(z["hazards"].sum(axis=-1),1,atol=1e-12)

    def test_legal_final_and_overtime(self):
        s=next(s for s in read(ROOT/"data/modeling/tempo_combined_priors_v1/states.json") if s["period"]==2 and s["remaining"]<60 and s["score"][0]==s["score"][1])
        reg,final,stats=ClockSimulator().draws(features(s),2048,402)
        self.assertTrue((final[:,0]!=final[:,1]).all())
        np.testing.assert_array_equal(reg[:,0]==reg[:,1],stats[:,4]>0)
        np.testing.assert_allclose(final.sum(axis=1)-sum(s["score"]),2*stats[:,29]+3*stats[:,30]+stats[:,31])


if __name__=="__main__":unittest.main()
