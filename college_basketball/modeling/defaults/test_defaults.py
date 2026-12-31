"""Portable release tests: no ignored source dataset is required."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import numpy as np

from runtime import HERE, load_registry, pregame
from live_backend import DefaultLiveSimulator


class DefaultsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = DefaultLiveSimulator()
        cls.state = json.loads(
            (HERE.parent / "live_v1/examples/halftime_blowout.json").read_text()
        )
        if "state" in cls.state:
            cls.state = cls.state["state"]
        cls.game = json.loads((HERE / "weights/pregame.json").read_text())[0]["game_id"]

    def test_pregame_identity_components_and_covariance(self):
        p = pregame(self.game)
        np.testing.assert_allclose(
            p["mean_scores"],
            p["pace_prior"] * np.asarray(p["ppp_prior"]),
            rtol=0,
            atol=1e-12,
        )
        self.assertTrue((np.linalg.eigvalsh(p["score_covariance"]) > 0).all())
        self.assertEqual(p["variant"], "p1e1u1")
        self.assertEqual(p["model_status"], "default")
        self.assertLess(p["latest_allowed_outcome_start_day"], p["day"])

    def test_pregame_never_silently_substitutes_unknown_game(self):
        with self.assertRaisesRegex(ValueError, "No archived forecast"):
            pregame("not-a-game")
        with self.assertRaises(ValueError):
            pregame(self.game, -1)

    def test_no_outcomes_exported_as_forecast_inputs(self):
        rows = json.loads((HERE / "weights/pregame.json").read_text())
        allowed = {
            "game_id",
            "date",
            "day",
            "season",
            "home_id",
            "away_id",
            "home_name",
            "away_name",
        }
        self.assertTrue(all(set(g) == allowed for g in rows))

    def test_asset_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p / "asset").write_text("changed")
            r = {
                "schema_version": 1,
                "assets": {"asset": hashlib.sha256(b"original").hexdigest()},
            }
            (p / "registry.json").write_text(json.dumps(r))
            with self.assertRaisesRegex(ValueError, "Release asset changed"):
                load_registry(p)

    def test_raw_efficiency_update_is_off(self):
        a = copy.deepcopy(self.state)
        b = copy.deepcopy(self.state)
        a["observed_box"] = [[25, 10, 2, 5, 8, 20], [25, 10, 2, 5, 8, 20]]
        b["observed_box"] = [[25, 10, 2, 5, 8, 60], [25, 10, 2, 5, 8, 60]]
        np.testing.assert_array_equal(self.model.inputs(a)[2], self.model.inputs(b)[2])

    def test_live_points_and_overtime(self):
        for name in ["halftime_blowout", "one_and_one", "overtime_start"]:
            state = json.loads(
                (HERE.parent / f"live_v1/examples/{name}.json").read_text()
            )
            state = state.get("state", state)
            out, reg, final, stats = self.model.simulate(state, draws=128, seed=8)
            self.assertEqual(out["model"], "live_fouls_v2")
            self.assertEqual(out["model_status"], "default")
            self.assertFalse(out["raw_efficiency_update"])
            self.assertTrue(np.isfinite(final).all())
            self.assertTrue((final >= np.asarray(state["score"])).all())
            self.assertTrue((final[:, 0] != final[:, 1]).all())

    def test_mixture_uses_promoted_model(self):
        result, final = self.model.simulate_mixture(
            [{"weight": 1, "state": self.state}], draws=128, seed=7
        )
        self.assertEqual(result["model"], "live_fouls_v2")
        self.assertEqual(result["model_status"], "default")
        self.assertEqual(len(final), 128)

    def test_stream_recovers_after_invalid_message(self):
        cp = subprocess.run(
            [
                sys.executable,
                str(HERE / "predict.py"),
                "live",
                "--stdin",
                "--draws",
                "32",
            ],
            input='{"bad":1}\n' + json.dumps(self.state) + "\n",
            text=True,
            capture_output=True,
        )
        self.assertEqual(cp.returncode, 0, cp.stderr)
        rows = [json.loads(x) for x in cp.stdout.splitlines()]
        self.assertFalse(rows[0]["forecast_produced"])
        self.assertEqual(rows[1]["model"], "live_fouls_v2")


if __name__ == "__main__":
    unittest.main()
