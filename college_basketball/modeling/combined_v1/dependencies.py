"""Explicit imports of frozen research components without editing their modules."""
import os

for key in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
    os.environ[key] = "1"
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent
ROOT = MODEL.parent
DATA = ROOT / "data/modeling/combined_v1"
RESULTS = HERE / "results"
CYCLE = MODEL / "research_cycle_v1"
JOINT = MODEL / "joint_uncertainty_v1"
EFF = MODEL / "efficiency"

sys.path.insert(0, str(CYCLE))
import common as cycle

sys.path.insert(0, str(JOINT))
import shared as joint
from calibration import build_features
from efficiency_uncertainty import projected_ppp_covariance
import numpy as np


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


variance = module("combined_frozen_variance", JOINT / "model.py")
evaluation = module("combined_frozen_evaluation", JOINT / "evaluate.py")
efficiency = joint.load_efficiency_module()
# bias_v1 imports the historical mean model by its original short module name.
sys.modules["model"] = efficiency
sys.path.insert(0, str(EFF / "bias_v1"))
from model_v1 import DebiasedEfficiency

routing = module("combined_frozen_routing", EFF / "conference_v2/routing.py")
sha, write, now = cycle.sha, cycle.write, cycle.now


def read(path):
    return json.loads(Path(path).read_text())


def check_protocol():
    p = read(HERE / "protocol.json")
    for path, digest in p["files"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Frozen dependency changed: " + path)
    for index_path in p["artifact_indexes"]:
        for path, record in read(ROOT / index_path)["files"].items():
            if sha(ROOT / path) != record["sha256"]:
                raise ValueError("Prior research archive changed: " + path)
    joint.frozen_contract()
    return p


def new(path):
    if Path(path).exists():
        raise ValueError("Refuse to overwrite completed artifact: " + str(path))
