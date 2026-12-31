"""Regression checks for refusing promotion when a critical safeguard fails."""
import unittest,copy,importlib.util
from context import *

spec=importlib.util.spec_from_file_location("ot_tactics_decision",HERE/"decision.py")
decision=importlib.util.module_from_spec(spec);spec.loader.exec_module(decision)


def fixture():
    metric=dict(mean=-.01,ci95=[-.02,-.005])
    group=dict(games=800,models={n:dict(scores=dict(total=dict(bias=.1))) for n in ["default","combined"]},
               paired={comparison:{target:{k:copy.deepcopy(metric) for k in ["crps","mae"]} for target in ["total","margin"]} for comparison in ["combined-default","combined-tempo"]})
    for comparison in group["paired"]:group["paired"][comparison]["ot_brier"]=dict(mean=-.001,ci95=[-.002,0])
    return dict(groups={name:dict(overall=copy.deepcopy(group),slices={"halftime":copy.deepcopy(group),"late_close":copy.deepcopy(group)}) for name in ["fresh","overtime","regression_repeat","regression_fresh"]})


class DecisionTests(unittest.TestCase):
    def decide(self,e,verified=True,developed=True):
        return decision.decide(e,dict(passed=verified),dict(promotion_allowed=developed))

    def test_all_rules_required(self):
        self.assertTrue(self.decide(fixture())["eligible_for_promotion"])
        self.assertFalse(self.decide(fixture(),verified=False)["eligible_for_promotion"])
        self.assertFalse(self.decide(fixture(),developed=False)["eligible_for_promotion"])

    def test_fresh_gain_does_not_override_previous_bias(self):
        e=fixture();e["groups"]["regression_repeat"]["slices"]["halftime"]["models"]["combined"]["scores"]["total"]["bias"]=-.41
        d=self.decide(e)
        self.assertTrue(d["checks"]["fresh_total_improvement"]["passed"])
        self.assertFalse(d["eligible_for_promotion"])

    def test_ot_regression_blocks_promotion(self):
        e=fixture();e["groups"]["overtime"]["overall"]["paired"]["combined-default"]["total"]["crps"]["ci95"]=[-.01,.051]
        self.assertFalse(self.decide(e)["eligible_for_promotion"])

    def test_incremental_harm_blocks_promotion(self):
        e=fixture();e["groups"]["fresh"]["overall"]["paired"]["combined-tempo"]["ot_brier"]["mean"]=.0011
        self.assertFalse(self.decide(e)["eligible_for_promotion"])


if __name__=="__main__":unittest.main()
