"""Pinned inputs and serialization for the three-season production dataset."""

import gzip
import hashlib
import json
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_OUTPUT = ROOT / "data/dataset/v1"
SEASONS = [2024, 2025, 2026]
PACE_TABLES = [
    "ncaa_pbp",
    "ncaa_possessions",
    "ncaa_team_box",
    "espn_pbp",
    "espn_team_box",
    "espn_schedule",
]


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def bundle(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def save(path, value, *, compressed=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(
        value,
        default=str,
        allow_nan=False,
        separators=(",", ":") if compressed else None,
        indent=None if compressed else 2,
    ).encode()
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(
        gzip.compress(encoded, compresslevel=3, mtime=0)
        if compressed
        else encoded + b"\n"
    )
    temp.replace(path)


def artifact(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))


def rows(connection, sql, params=()):
    cursor = connection.execute(sql, params)
    names = [c[0] for c in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def source_files():
    bulk = read(ROOT / "data/bulk/manifest.json")
    files = [f for f in bulk["files"] if f["season"] in SEASONS]
    for f in files:
        if f["status"] != "verified":
            raise ValueError("Unverified source: " + f["path"])
    boxes = read(ROOT / "lineups/player_box_manifest.json")
    return files + [{**f, "dataset": "player_boxes"} for f in boxes["files"]]


def connection(datasets=None):
    c = duckdb.connect(config={"threads": 2, "memory_limit": "3GB"})
    files = source_files()
    for name in sorted({f["dataset"] for f in files}):
        if datasets is not None and name not in datasets:
            continue
        c.read_parquet(
            [str(ROOT / f["path"]) for f in files if f["dataset"] == name],
            union_by_name=True,
        ).create_view(name)
    return c


def fingerprints(*, verify_bytes=True):
    strict = ROOT / "possession"
    frozen = read(strict / "freeze_v3_2.json")
    for field, names in [
        ("engine_sha256", "engine_files"),
        ("validator_sha256", "validator_files"),
    ]:
        assert bundle([strict / name for name in frozen[names]]) == frozen[field]
    assert sha(ROOT / "data/bulk/manifest.json") == frozen["bulk_manifest_sha256"]
    reference = strict / "reference_inputs_v3_2_evaluation.json"
    assert sha(reference) == frozen["reference_inputs_sha256"]
    inventory = read(reference)
    reference_paths = {ROOT / f["path"] for f in inventory["files"]}
    assert set((ROOT / inventory["cache_directory"]).glob("*.json")) == reference_paths
    if verify_bytes:
        for f in inventory["files"]:
            assert sha(ROOT / f["path"]) == f["sha256"]
    approx = strict / "approximate"
    approx_hash = bundle(
        [p for p in approx.glob("*.py") if not p.name.startswith("test_")]
        + [approx / "development_selection.json"]
    )
    approx_summary = read(approx / "evaluations/summary.json")
    assert approx_hash == approx_summary["engine_sha256"]
    lineup = ROOT / "lineups"
    lineup_hash = bundle(
        [p for p in lineup.glob("*.py") if not p.name.startswith("test_")]
    )
    assert lineup_hash == read(lineup / "freeze_v1.json")["engine_sha256"]
    files = [
        {k: f[k] for k in ["path", "sha256", "dataset", "season"]}
        for f in source_files()
    ]
    if verify_bytes:
        for f in files:
            assert sha(ROOT / f["path"]) == f["sha256"], f["path"]
    return {
        "strict_engine_sha256": frozen["engine_sha256"],
        "strict_validator_sha256": frozen["validator_sha256"],
        "strict_reference_inventory_sha256": sha(reference),
        "approximate_engine_sha256": approx_hash,
        "lineup_engine_sha256": lineup_hash,
        "uncertainty_floor": approx_summary["uncertainty_floor"],
        "bulk_manifest_sha256": frozen["bulk_manifest_sha256"],
        "player_box_manifest_sha256": sha(lineup / "player_box_manifest.json"),
        "worker_sha256": sha(HERE / "worker.py"),
        "common_sha256": sha(Path(__file__)),
        "sources": files,
    }
