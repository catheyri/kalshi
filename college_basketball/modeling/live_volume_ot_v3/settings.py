"""Independent volume/OT investigation; all prior candidates stay immutable."""
from pathlib import Path
import sys, os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
V2 = HERE.parent / "live_fouls_v2"
sys.path.insert(0, str(V2))
from config import read, write, sha, now, np, priors, LiveSimulator
from candidate import FoulSimulator as Baseline

DATA = ROOT / "data/modeling/live_volume_ot_v3"
OUT = HERE / "results"
OLD_DATA = ROOT / "data/modeling/live_fouls_v2"
LIVE_DATA = ROOT / "data/modeling/live_v1"
SEED = 20270105


def verify_frozen():
    for p, h in read(HERE.parent / "live_v1/evaluation_freeze.json")["files"].items():
        assert sha(ROOT / p) == h, p
    for p, h in read(V2 / "results/artifact_manifest.json")["files"].items():
        assert sha(ROOT / p) == h, p


def features(s):
    return {k: v for k, v in s.items() if not k.startswith("actual_")}
