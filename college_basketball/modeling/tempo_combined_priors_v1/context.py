from pathlib import Path
import json, hashlib
from datetime import datetime, timezone
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "data/modeling/tempo_combined_priors_v1"
OUT = HERE / "results"
PREVIOUS = HERE.parent / "tempo_reference_v1"
SEED = 20270109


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
