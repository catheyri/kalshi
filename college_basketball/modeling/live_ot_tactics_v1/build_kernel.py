"""Small auditable derivative: change only the margin lookup in the frozen kernel."""
from context import *


def main():
    source = (VOLUME / "volume_kernel.py").read_text()
    assert source.count("mb = lead_bin(lead)") == 1
    source = source.replace('from behavior import time_bin, lead_bin, shot_bin',
                            'from behavior import time_bin, lead_bin, shot_bin\nfrom fit import exact_margin_bin')
    source = source.replace("mb = lead_bin(lead)", "mb = exact_margin_bin(lead)")
    source = source.replace('"""Instrumented live_fouls_v2 kernel. Generation rules and RNG order unchanged."""',
                            '"""Exact-margin lookup derivative; legal transitions and RNG order unchanged."""')
    (HERE / "tactics_kernel.py").write_text(source)
    source = (VOLUME / "volume_model.py").read_text()
    start = source.index("    def draws(")
    end = source.index("    def simulate(")
    header = '''"""Exact-margin late behavior, optionally combined with tempo-reference repair."""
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

'''
    tail = '''    def simulate(self, *args, **kwargs):
        result, reg, final, stats = super().simulate(*args, **kwargs)
        result["model"] = "live_ot_tactics_v1_candidate"
        result["tactical_variant"] = self.variant
        return result, reg, final, stats
'''
    (HERE / "tactics_model.py").write_text(header+source[start:end]+tail)
    write(OUT / "kernel_provenance.json", dict(
        created_at_utc=now(), original=sha(VOLUME / "volume_kernel.py"),
        generated=sha(HERE / "tactics_kernel.py"),
        change="Replace margin lookup with exact one-possession margin index; expanded parent arrays reproduce original probabilities.",
        generator=sha(HERE / "build_kernel.py")))


if __name__ == "__main__":
    main()
