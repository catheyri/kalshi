from settings import *
import inspect, subprocess

s = (V2 / "kernel.py").read_text()
s = s.replace("stats = np.zeros((draws, 27))", "stats = np.zeros((draws, 50))")
s = s.replace(
    "                free_throw(s, np.random.random() < s[FTPROB])",
    "                made_ft = np.random.random() < s[FTPROB]\n                stats[n, 31] += int(made_ft)\n                free_throw(s, made_ft)",
)
s = s.replace(
    "                rebound(s, team, True)",
    "                if team == offense:\n                    stats[n, 27 + int(from_ft)] += 1\n                rebound(s, team, True)",
)
s = s.replace(
    "                made = np.random.random() < prob",
    "                stats[n, 32] += int(value == 3)\n                made = np.random.random() < prob\n                stats[n, 29 + int(value == 3)] += int(made)",
)
s = s.replace(
    "                if period == 2:\n",
    """                if period == int(initial[P]):
                    stats[n, 42] = s[H] + s[A]
                    stats[n, 43] = s[FGH] + s[FGA]
                    stats[n, 44] = s[FTH] + s[FTA]
                    stats[n, 45] = generated_fouls.sum()
                    stats[n, 46] = generated_turnovers.sum()
                    stats[n, 47] = stats[n, 27] + stats[n, 28]
                    stats[n, 48] = 2 * stats[n, 29] + 3 * stats[n, 30]
                    stats[n, 49] = stats[n, 31]
                if period == 2:
                    stats[n, 35] = s[FGH] + s[FGA]
                    stats[n, 36] = s[FTH] + s[FTA]
                    stats[n, 37] = generated_turnovers.sum()
                    stats[n, 38] = stats[n, 27] + stats[n, 28]
                    stats[n, 39] = 2 * stats[n, 29] + 3 * stats[n, 30]
                    stats[n, 40] = stats[n, 31]
                    stats[n, 41] = generated_fouls.sum()
""",
)
s = s.replace(
    '"""Generated derivative of live_v1.run_paths; see build_kernel.py. Isolated candidate."""',
    '"""Instrumented live_fouls_v2 kernel. Generation rules and RNG order unchanged."""',
)
(HERE / "volume_kernel.py").write_text(s)
method = inspect.getsource(Baseline.draws)
header = '''"""Opt-in volume candidate with observed-training tempo normalization."""
from settings import *
from volume_kernel import run_paths


class VolumeSimulator(Baseline):
    def __init__(self, tag="frozen", parameters=None, repair_reference=True):
        if parameters is None:
            parameters = read(OUT / "calibration.json")["parameters"]
        super().__init__(tag, calibration=parameters)
        self.repair_reference = repair_reference
        if repair_reference:
            refs = read(OUT / "pace_reference.json")
            conversion = refs["development"] / refs["old_development"]
            self.bundle["pace_reference"] = refs[tag]
            # Preserve the calibrated development engine's units. Transfer its
            # early and late rate controls into the observed-tempo reference.
            self.bundle["hazard_scale"] *= conversion
            self.bundle["hazard_late_scale"] *= conversion

'''
footer = """
    def simulate(self, *args, **kwargs):
        result, reg, final, stats = super().simulate(*args, **kwargs)
        result["model"] = "live_volume_ot_v3_candidate"
        result["pace_reference"] = self.bundle["pace_reference"]
        result["reference_repaired"] = self.repair_reference
        return result, reg, final, stats
"""
(HERE / "volume_model.py").write_text(header + method + footer)
subprocess.run(
    ["black", str(HERE / "volume_kernel.py"), str(HERE / "volume_model.py"), "--quiet"],
    check=True,
)
write(
    OUT / "instrumentation.json",
    dict(
        created_at_utc=now(),
        original_kernel_sha256=sha(V2 / "kernel.py"),
        kernel_sha256=sha(HERE / "volume_kernel.py"),
        wrapper_sha256=sha(HERE / "volume_model.py"),
        defaults_changed=False,
    ),
)
