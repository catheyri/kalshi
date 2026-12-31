"""Promoted V2 runtime using versioned weights, with unchanged simulation math."""
import sys
from pathlib import Path
import json
import numpy as np
from runtime import HERE, load_registry

# The frozen research files use short imports. Load this backend in its own
# prediction process, never together with unrelated experiment entry points.
sys.path.insert(0, str(HERE.parent / "live_fouls_v2"))
from candidate import FoulSimulator
from live import LiveSession


class DefaultLiveSimulator(FoulSimulator):
    def __init__(self):
        self.release = load_registry()
        self.tag = self.release["live"]["tag"]
        self.bundle = json.loads((HERE / "weights/live.json").read_text())
        with np.load(HERE / "weights/live.npz", allow_pickle=False) as z:
            self.arrays = {k: z[k] for k in z.files}
        self.calibration = np.asarray(self.release["live"]["calibration"], float)
        if (
            self.calibration.shape != (8,)
            or not np.isfinite(self.calibration).all()
            or np.any(self.calibration[[0, 1, 2, 4, 5, 6]] <= 0)
        ):
            raise ValueError("Invalid promoted calibration")
        if self.bundle["in_game_efficiency_prior_possessions"] != 0:
            raise ValueError("Promoted raw efficiency update must be off")

    def label(self, result):
        result.pop("defaults_changed", None)
        result.update(
            model="live_fouls_v2",
            model_status="default",
            default_release=self.release["release_id"],
            raw_efficiency_update=False,
        )
        return result

    def simulate(self, *args, **kwargs):
        result, reg, final, stats = super().simulate(*args, **kwargs)
        return self.label(result), reg, final, stats

    def simulate_mixture(self, *args, **kwargs):
        result, final = super().simulate_mixture(*args, **kwargs)
        return self.label(result), final
