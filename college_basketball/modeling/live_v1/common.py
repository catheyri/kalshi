"""Isolated live-model paths and immutable archived priors."""
import os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[key] = "1"
from pathlib import Path
import json, hashlib
from datetime import datetime, timezone
from functools import lru_cache
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/modeling/live_v1"
RESULTS = HERE / "results"


def read(p):
    return json.loads(Path(p).read_text())


def write(p, x):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(x, indent=2, allow_nan=False, default=str) + "\n")


def sha(p):
    with open(p, "rb") as f:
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
def priors():
    panel = read(ROOT / "data/modeling/combined_v1/panel.json")
    path = ROOT / "data/modeling/combined_v1/predictions.npz"
    assert (
        sha(path)
        == read(ROOT / "modeling/combined_v1/results/comparison.json")[
            "prediction_sha256"
        ]
    )
    z = np.load(ROOT / "data/modeling/combined_v1/inputs.npz")
    pred = np.load(path)
    np.testing.assert_array_equal(pred["game_ids"], [g["game_id"] for g in panel])
    pace, ppp = z["pace_richer"], z["ppp_hybrid"]
    means, cov = pred["p1e1u1_mean"], pred["p1e1u1_cov"]
    return {
        g["game_id"]: {
            **g,
            "pace_prior": float(pace[i]),
            "ppp_prior": ppp[i].tolist(),
            "mean_prior": means[i].tolist(),
            "cov_prior": cov[i].tolist(),
        }
        for i, g in enumerate(panel)
        if primary(g)
    }
