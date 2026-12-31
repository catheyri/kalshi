import copy
import unittest
from decision import decide


def passing_evidence():
    delta = dict(mean=-0.02, ci95=[-0.03, -0.01], games=500)
    group = dict(
        games=500,
        paired={
            t: {m: copy.deepcopy(delta) for m in ["crps", "mae"]}
            for t in ["total", "margin"]
        },
        models={
            n: dict(scores=dict(total=dict(bias=b)))
            for n, b in [("default", 1.0), ("tempo", 0.5)]
        },
    )
    group["paired"]["ot_brier"] = dict(mean=0.0)
    return dict(
        groups={
            n: dict(
                overall=copy.deepcopy(group),
                slices=dict(
                    late_close=copy.deepcopy(group), halftime=copy.deepcopy(group)
                ),
            )
            for n in ["primary_2026", "external_2027", "overtime_2027"]
        }
    )


class DecisionTests(unittest.TestCase):
    def test_all_requirements_pass(self):
        self.assertTrue(
            decide(passing_evidence(), dict(passed=True))["eligible_for_promotion"]
        )

    def test_primary_mean_gain_is_not_enough(self):
        x = passing_evidence()
        x["groups"]["primary_2026"]["overall"]["paired"]["total"]["crps"]["ci95"][
            1
        ] = 0.001
        self.assertFalse(decide(x, dict(passed=True))["eligible_for_promotion"])

    def test_overtime_regression_blocks_promotion(self):
        x = passing_evidence()
        x["groups"]["overtime_2027"]["overall"]["paired"]["total"]["mae"]["ci95"][
            1
        ] = 0.101
        self.assertFalse(decide(x, dict(passed=True))["eligible_for_promotion"])

    def test_insufficient_external_games_blocks_promotion(self):
        x = passing_evidence()
        x["groups"]["external_2027"]["overall"]["games"] = 399
        self.assertFalse(decide(x, dict(passed=True))["eligible_for_promotion"])

    def test_bias_uses_absolute_value(self):
        x = passing_evidence()
        g = x["groups"]["external_2027"]["slices"]["halftime"]["models"]
        g["default"]["scores"]["total"]["bias"] = 0.1
        g["tempo"]["scores"]["total"]["bias"] = -0.4
        self.assertFalse(decide(x, dict(passed=True))["eligible_for_promotion"])

    def test_mechanical_failure_blocks_promotion(self):
        self.assertFalse(
            decide(passing_evidence(), dict(passed=False))["eligible_for_promotion"]
        )


if __name__ == "__main__":
    unittest.main()
