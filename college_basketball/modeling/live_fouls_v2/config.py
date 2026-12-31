"""Isolated historical foul/bonus candidate. Frozen live_v1 stays immutable."""
from pathlib import Path
import sys
import os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[key] = "1"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "live_v1"))
from common import read, write, sha, now, np, priors
from simulator import LiveSimulator

DATA = ROOT / "data/modeling/live_fouls_v2"
OUT = HERE / "results"
OLD = ROOT / "data/modeling/live_update_research_v1"
LIVE_DATA = ROOT / "data/modeling/live_v1"
SEED = 20270103
PARAMETERS = [
    "common_h1",
    "shooting_h1",
    "speed_h1",
    "shot_logit_h1",
    "common_h2",
    "shooting_h2",
    "speed_h2",
    "shot_logit_h2",
]
IDENTITY = np.array([1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0])


def verify_frozen():
    for p, digest in read(HERE.parent / "live_v1/evaluation_freeze.json")[
        "files"
    ].items():
        assert sha(ROOT / p) == digest, p


def features(state):
    return {k: v for k, v in state.items() if not k.startswith("actual_")}
