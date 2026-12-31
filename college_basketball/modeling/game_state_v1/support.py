"""Isolated historical state/distribution research; no default changes or scheduler."""
import os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[key] = "1"
from pathlib import Path
import json, hashlib
from functools import lru_cache
from datetime import datetime, timezone
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/modeling/game_state_v1"
RESULTS = HERE / "results"


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False, default=str) + "\n")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def primary(g):
    return (
        g["tier"] in ["strict", "estimated"]
        and g["eff_eligible"]
        and g["score_eligible"]
    )


@lru_cache(maxsize=1)
def load_panel():
    comparison = read(ROOT / "modeling/combined_v1/results/comparison.json")
    if (
        sha(ROOT / "data/modeling/combined_v1/predictions.npz")
        != comparison["prediction_sha256"]
    ):
        raise ValueError("Archived combined forecasts changed")
    p = read(ROOT / "data/modeling/combined_v1/panel.json")
    z = np.load(ROOT / "data/modeling/combined_v1/predictions.npz")
    np.testing.assert_array_equal(z["game_ids"], [g["game_id"] for g in p])
    return p, z
