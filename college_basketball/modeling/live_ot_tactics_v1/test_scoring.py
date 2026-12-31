import unittest,copy
from context import *
from scoring import score as original_score
from scoring_extra import score
from tactics_model import TacticsSimulator


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.states=read(ROOT/"data/modeling/tempo_combined_priors_v1/states.json")
        cls.model=TacticsSimulator(True,"full")

    def test_original_scores_unchanged(self):
        for s in [next(x for x in self.states if x["checkpoint"]=="halftime"),next(x for x in self.states if x["period"]==3)]:
            a=original_score(s,self.model,256);b=score(s,self.model,256)
            for key,value in a.items():self.assertEqual(value,b[key],key)

    def test_future_labels_do_not_change_forecast(self):
        s=next(x for x in self.states if x["checkpoint"]=="halftime")
        altered=copy.deepcopy(s)
        altered["actual_final"]=[x+20 for x in altered["actual_final"]]
        altered["actual_additional_ot"]=1-altered["actual_additional_ot"]
        a=score(s,self.model,256);b=score(altered,self.model,256)
        for key in ["ot_probability","ot_points_expected","win_probability","total_mcse"]:
            self.assertEqual(a[key],b[key],key)
        self.assertNotEqual(a["ot_points_actual"],b["ot_points_actual"])

    def test_ot_point_decomposition(self):
        s=next(x for x in self.states if x["checkpoint"]=="halftime")
        x=score(s,self.model,256)
        bias=x["ot_points_expected"]-x["ot_points_actual"]
        self.assertAlmostEqual(x["final"]["total"]["bias"],x["regulation"]["total"]["bias"]+bias)


if __name__=="__main__":unittest.main()
