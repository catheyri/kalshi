"""Apply the unchanged possession gate to the preregistered 2027 source snapshot."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date, datetime, timezone
import gzip
import json
import multiprocessing
from pathlib import Path
import re
import signal
import sys
import time

import duckdb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, EPOCH, sha, write_json, utc_day

DEST = ROOT / "data/modeling/efficiency_bias_v1"
TABLES = [
    "ncaa_pbp",
    "ncaa_possessions",
    "ncaa_team_box",
    "espn_pbp",
    "espn_team_box",
    "espn_schedule",
]
DB = None
WORKER = None


def rows(c, query, params=()):
    q = c.execute(query, params)
    return [dict(zip([d[0] for d in q.description], r)) for r in q.fetchall()]


def period_scores(raw, period_count, final):
    values = [
        float(v) for v in re.findall(r"['\"]value['\"]\s*:\s*([0-9.]+)", str(raw))
    ]
    if (
        len(values) != period_count
        or sum(values) != final
        or any(not v.is_integer() for v in values)
    ):
        return None
    return list(map(int, values))


def init_worker(path):
    global DB, WORKER
    DB = duckdb.connect(
        path, read_only=True, config={"threads": 1, "memory_limit": "384MB"}
    )
    sys.path.insert(0, str(ROOT / "dataset"))
    import worker

    worker.initialize("pace")
    WORKER = worker

    def expired(signum, frame):
        raise TimeoutError("Frozen reconstruction exceeded 90 seconds")

    signal.signal(signal.SIGALRM, expired)


def process(s):
    gid = str(s["game_id"])
    path = DEST / "labels" / (gid + ".json")
    if path.exists():
        return json.loads(path.read_text())["tier"]
    tables = {
        t: rows(DB, f"SELECT * EXCLUDE (_gid) FROM {t} WHERE _gid=?", [gid])
        for t in TABLES
    }
    signal.alarm(90)
    try:
        artifact = WORKER.pace_result(tables, s, 1.0)
    except Exception as exc:
        artifact = {
            "label": WORKER.unavailable_pace("processing_error"),
            "processing_error": type(exc).__name__ + ": " + str(exc),
        }
    finally:
        signal.alarm(0)
    label = artifact["label"]
    period_count = int(s["status_period"] or 0)
    day = utc_day(s["date"])
    game = {
        "game_id": gid,
        "season": int(s["season"]),
        "day": day,
        "home_id": str(s["home_id"]),
        "away_id": str(s["away_id"]),
        "home_name": s["home_display_name"],
        "away_name": s["away_display_name"],
        "neutral": float(bool(s["neutral_site"])),
        "conference": float(
            s["home_conference_id"] is not None
            and s["home_conference_id"] == s["away_conference_id"]
        ),
        "in_scope": s["home_conference_id"] is not None
        and s["away_conference_id"] is not None,
        "season_progress": min(
            1.5, max(0, (day - (date(2026, 11, 1) - EPOCH).days) / 120)
        ),
        "tier": label["tier"],
        "weight": label["reliability_weight"],
        "overtime": period_count > 2,
        "special_foul_game": label.get("special_foul_game", False),
        "lineup_has_reliable_stretches": None,
        "lineup_status": "not_reconstructed_for_this_team_level_experiment",
        "reasons": [],
        "source_home_away_reversed": label.get("source_home_away_reversed", False),
    }
    if not label["usable_for_pace"]:
        game["reasons"].append(label.get("reason") or "unavailable_possession_count")
    if not s["time_valid"]:
        game["reasons"].append("invalid_start_time")
    for side in ["home", "away"]:
        scores = period_scores(
            s[side + "_linescores"], period_count, s[side + "_score"]
        )
        game[side + "_points"] = (
            sum(scores[:2]) if scores is not None and len(scores) >= 2 else None
        )
        if game[side + "_points"] is None:
            game["reasons"].append(side + "_regulation_score")
        periods = [p for p in label.get("period_counts", []) if p["period"] in [1, 2]]
        counts = [p.get(side + "_possessions") for p in periods]
        game[side + "_possessions"] = (
            sum(counts)
            if len(periods) == 2 and all(n is not None and n > 0 for n in counts)
            else None
        )
        if game[side + "_possessions"] is None:
            game["reasons"].append(side + "_regulation_exposure")
        boxes = [
            b
            for b in tables["espn_team_box"]
            if str(b["team_id"]) == str(s[side + "_id"])
        ]
        if (
            len(boxes) != 1
            or boxes[0]["team_score"] != s[side + "_score"]
            or boxes[0]["team_home_away"] != side
        ):
            game["reasons"].append(side + "_box_identity_or_score")
    game["eligible"] = not game["reasons"]
    if game["eligible"]:
        assert (
            abs(
                (game["home_possessions"] + game["away_possessions"]) / 2
                - label["regulation_pace"]
            )
            < 1e-9
        )
        assert 0 < game["weight"] <= 1
    if artifact.get("processing_error"):
        game["processing_error"] = artifact["processing_error"]
    pace_label = {
        **s,
        **label,
        "game_id": gid,
        "home_name": s["home_display_name"],
        "away_name": s["away_display_name"],
    }
    # All source rows/diagnostics are retained; no reconstruction changes for 2027.
    artifact_path = DEST / "reconstruction" / (gid + ".json.gz")
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_bytes(
        gzip.compress(
            json.dumps(artifact, default=str, allow_nan=False).encode(),
            compresslevel=3,
            mtime=0,
        )
    )
    write_json(
        path, {**game, "pace_label": pace_label, "artifact_sha256": sha(artifact_path)}
    )
    return game["tier"]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    protocol_path = HERE / "results/protocol.json"
    protocol = json.loads(protocol_path.read_text())
    for path, digest in protocol["source_hashes"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Locked source changed: " + path)
    sys.path.insert(0, str(ROOT / "possession"))
    import evaluate_v3_2 as frozen

    if (
        sha(ROOT / "possession/freeze_v3_2.json")
        != protocol["reconstruction_freeze_sha256"]
    ):
        raise ValueError("Freeze changed")
    expected = json.loads(frozen.FREEZE.read_text())
    for key, value in frozen.state_hashes().items():
        if expected[key] != value:
            raise ValueError("Reconstruction contract changed: " + key)
    for source in protocol["sources"]:
        if sha(ROOT / source["path"]) != source["sha256"]:
            raise ValueError("Source asset changed")
    DEST.mkdir(parents=True, exist_ok=True)
    contract = {
        "protocol_sha256": sha(protocol_path),
        "builder_sha256": sha(__file__),
        "frozen_state": frozen.state_hashes(),
    }
    cp = DEST / "build_contract.json"
    if cp.exists() and json.loads(cp.read_text()) != contract:
        raise ValueError("Builder or contract changed during resumable build")
    write_json(cp, contract)
    db = DEST / "source_cache.duckdb"
    if not db.exists():
        temp = DEST / "source_cache.building.duckdb"
        if temp.exists():
            temp.unlink()
        c = duckdb.connect(str(temp), config={"threads": 2, "memory_limit": "2GB"})
        for table in TABLES:
            source = next(s for s in protocol["sources"] if s["dataset"] == table)
            c.read_parquet(str(ROOT / source["path"])).create_view("incoming")
            key = "espn_game_id" if table.startswith("ncaa") else "game_id"
            c.execute(
                f"CREATE TABLE {table} AS SELECT *, cast({key} AS VARCHAR) _gid FROM incoming ORDER BY _gid"
            )
            c.execute(f"CREATE INDEX {table}_gid ON {table}(_gid)")
        c.close()
        temp.replace(db)
    c = duckdb.connect(str(db), read_only=True)
    schedule = rows(
        c,
        "SELECT * EXCLUDE (_gid) FROM espn_schedule WHERE status_type_completed ORDER BY date,game_id",
    )
    # Extra archived schedule columns include datetime/date objects. Preserve
    # their values as ISO strings before JSON caching or process transport.
    schedule = json.loads(json.dumps(schedule, default=str, allow_nan=False))
    start = (date.fromisoformat(protocol["fresh_start_utc"]) - EPOCH).days
    end = (date.fromisoformat(protocol["fresh_end_utc"]) - EPOCH).days
    schedule = [s for s in schedule if start <= utc_day(s["date"]) <= end]
    if len({s["game_id"] for s in schedule}) != len(schedule):
        raise ValueError("Duplicate schedule identities")
    c.close()
    write_json(DEST / "schedule.json", schedule)
    todo = [
        s
        for s in schedule
        if not (DEST / "labels" / (str(s["game_id"]) + ".json")).exists()
    ]
    counts = Counter()
    began = time.monotonic()
    with ProcessPoolExecutor(
        max_workers=a.workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=init_worker,
        initargs=(str(db),),
    ) as pool:
        futures = [pool.submit(process, s) for s in todo]
        for i, future in enumerate(as_completed(futures), 1):
            counts[future.result()] += 1
            if i % 250 == 0 or i == len(todo):
                print(
                    i,
                    "/",
                    len(todo),
                    dict(counts),
                    round(time.monotonic() - began, 1),
                    "s",
                    flush=True,
                )
    labels = [
        json.loads((DEST / "labels" / (str(s["game_id"]) + ".json")).read_text())
        for s in schedule
    ]
    games = [{k: v for k, v in r.items() if k != "pace_label"} for r in labels]
    write_json(DEST / "games.json", games)
    write_json(DEST / "pace_labels.json", [r["pace_label"] for r in labels])
    scope = [g for g in games if g["in_scope"]]
    audit = {
        "protocol_sha256": sha(protocol_path),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "all_completed": len(games),
        "inferred_di": len(scope),
        "usable_efficiency": sum(g["eligible"] for g in scope),
        "tiers": dict(Counter(g["tier"] for g in scope)),
        "unusable_reasons": dict(Counter(r for g in scope for r in g["reasons"])),
        "processing_errors": [
            {"game_id": g["game_id"], "error": g["processing_error"]}
            for g in games
            if g.get("processing_error")
        ],
        "source_reversals": sum(bool(g["source_home_away_reversed"]) for g in scope),
        "games_sha256": sha(DEST / "games.json"),
        "pace_labels_sha256": sha(DEST / "pace_labels.json"),
        "build_contract_sha256": sha(cp),
    }
    write_json(HERE / "results/fresh_data_audit.json", audit)
    print(json.dumps(audit, indent=2), flush=True)
    if audit["processing_errors"]:
        raise ValueError("Processing errors require investigation before evaluation")


if __name__ == "__main__":
    main()
