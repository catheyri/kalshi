"""Isolated exact-margin investigation; archived experiments stay immutable."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PREVIOUS = HERE.parent / "tempo_combined_priors_v1"
TEMPO = HERE.parent / "tempo_reference_v1"
VOLUME = HERE.parent / "live_volume_ot_v3"
sys.path.insert(0, str(TEMPO))
import study as frozen
from study import read, write, sha, now, np, VolumeSimulator, V2, features

DATA = ROOT / "data/modeling/live_ot_tactics_v1"
OUT = HERE / "results"
SEED = 20270110


def verify_archives():
    frozen.verify_frozen()
    for folder in [TEMPO, PREVIOUS, HERE.parent / "joint_sampler_v1"]:
        manifest = read(folder / "results/artifact_manifest.json")
        for p, digest in manifest["files"].items():
            assert sha(ROOT / p) == digest, p


def current_priors():
    p = frozen.priors()
    recent = read(ROOT / "data/modeling/tempo_combined_priors_v1/priors.json")
    for gid, g in p.items():
        if g["season"] == 2027:
            q = recent[gid]
            for k in ["home_id", "away_id", "day"]:
                assert str(g[k]) == str(q[k]), (gid, k)
            g.update({k: q[k] for k in ["pace_prior", "ppp_prior", "mean_prior"]})
            g["cov_prior"] = None
    return p
