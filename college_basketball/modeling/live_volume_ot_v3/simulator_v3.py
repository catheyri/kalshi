"""Opt-in calibrated component simulator. Defaults remain unchanged."""
from settings import *
from volume_model import VolumeSimulator
from transition_kernel import run_paths

PARAMETER_NAMES = [
    "common_foul",
    "shooting_foul",
    "speed",
    "fg_logit",
    "turnover",
    "oreb_logit",
    "ft_logit",
]


def old_parameters():
    p = read(V2 / "results/calibration.json")["parameters"]
    return np.array(
        [p[:4] + [1.0, 0.0, 0.0], p[4:] + [1.0, 0.0, 0.0], p[4:] + [1.0, 0.0, 0.0]],
        float,
    )


class TransitionSimulator(VolumeSimulator):
    def __init__(self, tag="frozen", parameters=None, repair_reference=True):
        super().__init__(
            tag, read(V2 / "results/calibration.json")["parameters"], repair_reference
        )
        if parameters is None:
            parameters = read(OUT / "calibration.json")["parameters"]
        self.calibration = np.asarray(parameters, float)
        if self.calibration.shape != (3, 7) or not np.isfinite(self.calibration).all():
            raise ValueError("Three phases by seven finite parameters required")
        if np.any(self.calibration[:, [0, 1, 2, 4]] <= 0):
            raise ValueError("Event rate multipliers must be positive")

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
        result, reg, final, stats = LiveSimulator.simulate(self, *args, **kwargs)
        result.update(
            model="live_volume_ot_v3_candidate",
            raw_efficiency_update=False,
            parameters={
                phase: dict(zip(PARAMETER_NAMES, row.tolist()))
                for phase, row in zip(
                    ["first_half", "second_half", "overtime"], self.calibration
                )
            },
            pace_reference=self.bundle["pace_reference"],
            defaults_changed=False,
        )
        return result, reg, final, stats
