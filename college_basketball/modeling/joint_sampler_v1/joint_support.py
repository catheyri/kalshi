import os

for k in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[k] = "1"
from pathlib import Path
import sys, json, hashlib
from datetime import datetime, timezone
import numpy as np
from scipy import stats, special

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/modeling/joint_sampler_v1"
OUT = HERE / "results"
sys.path.insert(0, str(HERE.parent / "game_state_v1"))
from support import load_panel, primary

SEED = 20270109
ALPHAS = [0.1, 0.05, 0.025, 0.01, 0.005, 0.001]
NAMES = [
    "normal",
    "normal_fitted",
    "student_t",
    "skew_normal",
    "hybrid",
    "empirical_raw",
    "empirical_95",
    "empirical_gaussian",
    "empirical_independent",
]
A = np.array([[1.0, 1.0], [1.0, -1.0]])


def read(p):
    return json.loads(Path(p).read_text())


def write(p, v):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(v, indent=2, allow_nan=False, default=str) + "\n")


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def halfpoint(x):
    return np.floor(x) + 0.5


class WeeklyBootstrap:
    def __init__(self, days):
        _, self.ix = np.unique((np.asarray(days) + 3) // 7, return_inverse=True)
        self.n = np.bincount(self.ix)
        self.weights = np.random.default_rng(SEED).multinomial(
            len(self.n), np.ones(len(self.n)) / len(self.n), size=2500
        )
        self.denominator = self.weights @ self.n

    def summary(self, x):
        x = np.asarray(x, float)
        sums = np.bincount(self.ix, weights=x)
        means = self.weights @ sums / self.denominator
        return dict(
            mean=float(x.mean()), ci95=np.quantile(means, [0.025, 0.975]).tolist()
        )


def frozen_families():
    r = read(HERE.parent / "game_state_v1/results/distribution_shape.json")
    constructors = {
        "normal_fixed": stats.norm,
        "normal_fitted": stats.norm,
        "student_t": stats.t,
        "skew_normal": stats.skewnorm,
    }
    return {
        target: {
            name: fn(*r["targets"][target]["families"][name]["parameters"])
            for name, fn in constructors.items()
        }
        for target in ["total", "margin"]
    }
