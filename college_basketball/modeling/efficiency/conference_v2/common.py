"""Immutable protocol and history shared by the conference-only experiment."""
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, EPOCH, sha, write_json, utc_day

DATA = ROOT / "data/modeling/efficiency_conference_v2"


def load_protocol():
    p = json.loads((HERE / "protocol.json").read_text())
    for path, digest in p["source_hashes"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Locked source changed: " + path)
    for key, path in p["history"].items():
        if sha(ROOT / path) != p["history_sha256"][key]:
            raise ValueError("History changed: " + key)
    return p


def snapshot_paths(name):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", name):
        raise ValueError("Use a simple lowercase snapshot name")
    return DATA / "snapshots" / name, HERE / "results" / name
