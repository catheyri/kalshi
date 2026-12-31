"""Exact-margin late behavior, optionally combined with tempo-reference repair."""
from context import *
from tactics_kernel import run_paths


class TacticsSimulator(VolumeSimulator):
    def __init__(self, repair_reference=True, variant="full"):
        super().__init__("frozen", read(V2 / "results/calibration.json")["parameters"], repair_reference)
        if variant not in ["parent", "hazards", "full"]:
            raise ValueError("Unknown tactical variant")
        fit = np.load(DATA / "fitted.npz")
        for key in ["hazards", "make_probability", "and_one", "pppbase"]:
            use_fit = variant == "full" or variant == "hazards" and key == "hazards"
            self.arrays[key] = fit[key if use_fit else "parent_" + key].copy()
        self.variant = variant

    def draws(self, state, draws=2048, seed=SEED, state_aware=True):
        if not state_aware:
            raise ValueError("This candidate requires state-aware event hazards")
        if type(draws) is not int or draws < 1:
            raise ValueError("Positive integer draw count required")
        s, pace, ppp, ft = self.inputs(state)
        b, a = self.bundle, self.arrays
        queue = np.array(
            [
                [
                    f["team"],
                    f["remaining"],
                    f.get("one_and_one", False),
                    f.get("post_owner", -1),
                    f.get("post_shot_clock", 30),
                    f.get("probability", b["ft_probability"]),
                    0,
                ]
                for f in state.get("free_throw_queue", [])
            ],
            float,
        ).reshape(-1, 7)
        reg, final, stats = run_paths(
            s,
            draws,
            seed,
            a["hazards"],
            a["make_probability"],
            a["and_one"],
            a["pppbase"],
            pace,
            ppp,
            ft,
            np.asarray(b["oreb_probability"]),
            np.asarray(b["rebound_delay"]),
            b["pace_reference"],
            b["latent_logit_sd"],
            bool(state.get("shot_clock_uncertain")),
            bool(state.get("arrow_uncertain")),
            b.get("shot_logit_intercept", 0.0),
            np.asarray(state.get("shot_clock_options", [20.0, 30.0]), float),
            queue,
            b["hazard_scale"],
            b["hazard_late_scale"],
            self.calibration,
        )
        if not np.isfinite(final).all():
            raise RuntimeError("Nonterminating simulation path")
        if state["period"] > 2 and state.get("regulation_score") is not None:
            reg[:] = state["regulation_score"]
        if np.any(final < np.asarray(state["score"])) or np.any(
            final[:, 0] == final[:, 1]
        ):
            raise AssertionError("Invalid completed score")
        return reg, final, stats

    def simulate(self, *args, **kwargs):
        result, reg, final, stats = super().simulate(*args, **kwargs)
        result["model"] = "live_ot_tactics_v1_candidate"
        result["tactical_variant"] = self.variant
        return result, reg, final, stats
