"""Acquire and reconstruct only new games; preserve the previously seen history."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from datetime import date, datetime, timezone
import json
import multiprocessing
from pathlib import Path
import sys
import time

import duckdb

from common import (
    HERE,
    ROOT,
    DATA,
    EPOCH,
    sha,
    write_json,
    utc_day,
    load_protocol,
    snapshot_paths,
)

sys.path.insert(0, str(HERE.parent / "bias_v1"))
import build_fresh as adapter

sys.path.insert(0, str(ROOT / "data_collection"))
from download import inventory, download_file, request, now


def acquire(dataset, inputs):
    if dataset == "player_boxes":
        with request(
            "https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/espn_mens_college_basketball_player_boxscores"
        ) as response:
            release = json.load(response)
        source = next(
            a for a in release["assets"] if a["name"] == "player_box_2027.parquet"
        )
        asset = {
            "dataset": dataset,
            "season": 2027,
            "asset_id": source["id"],
            "name": source["name"],
            "expected_bytes": source["size"],
            "expected_digest": source.get("digest"),
            "url": source["browser_download_url"],
            "upstream_updated_at": source["updated_at"],
            "metadata_observed_at": now(),
        }
    else:
        asset = inventory(dataset, 2027, 2027, inputs)[0]
    path = inputs / dataset / str(asset["asset_id"]) / asset["name"]
    digest, action = download_file(asset, path)
    return {
        **asset,
        "path": str(path.relative_to(ROOT)),
        "sha256": digest,
        "action": action,
    }


def initialize(db, dest):
    adapter.DEST = Path(dest)
    # dataset.worker imports a different module named common. Import it with
    # its own directory first, rather than leaking this runner's configuration.
    sys.modules.pop("common", None)
    adapter.init_worker(db)


def process(game):
    return adapter.process(game)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--name", required=True)
    ap.add_argument("--through", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    p = load_protocol()
    dest, out = snapshot_paths(a.name)
    through = date.fromisoformat(a.through)
    if (
        not date.fromisoformat(p["fresh_start_utc"])
        <= through
        <= date.fromisoformat(p["confirmation_end_utc"])
    ):
        raise ValueError("Outside locked period")
    if through > datetime.now(timezone.utc).date():
        raise ValueError("Cannot acquire future outcomes")
    dest.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    mp = out / "snapshot_manifest.json"
    if mp.exists():
        manifest = json.loads(mp.read_text())
        if (
            manifest["through_utc"] != a.through
            or manifest["protocol_sha256"] != sha(HERE / "protocol.json")
            or manifest["builder_sha256"] != sha(__file__)
        ):
            raise ValueError(
                "Snapshot/implementation changed; use a new named snapshot"
            )
    else:
        inputs = DATA / "inputs"
        inputs.mkdir(parents=True, exist_ok=True)
        names = adapter.TABLES + ["player_boxes"]
        with ThreadPoolExecutor(max_workers=3) as pool:
            sources = list(pool.map(lambda name: acquire(name, inputs), names))
        manifest = {
            "created_at_utc": now(),
            "through_utc": a.through,
            "protocol_sha256": sha(HERE / "protocol.json"),
            "builder_sha256": sha(__file__),
            "sources": sources,
            "default_changed": False,
        }
        write_json(mp, manifest)
    for source in manifest["sources"]:
        if sha(ROOT / source["path"]) != source["sha256"]:
            raise ValueError("Source changed")
    sys.path.insert(0, str(ROOT / "possession"))
    import evaluate_v3_2 as frozen

    expected = json.loads(frozen.FREEZE.read_text())
    for k, v in frozen.state_hashes().items():
        if expected[k] != v:
            raise ValueError("Reconstruction contract changed")
    db = dest / "source_cache.duckdb"
    if not db.exists():
        tmp = dest / "source_cache.building.duckdb"
        if tmp.exists():
            tmp.unlink()
        c = duckdb.connect(str(tmp), config={"threads": 2, "memory_limit": "2GB"})
        for table in adapter.TABLES:
            source = next(s for s in manifest["sources"] if s["dataset"] == table)
            c.read_parquet(str(ROOT / source["path"])).create_view("incoming")
            key = "espn_game_id" if table.startswith("ncaa") else "game_id"
            c.execute(
                f"create table {table} as select *,cast({key} as varchar) _gid from incoming order by _gid"
            )
            c.execute(f"create index {table}_gid on {table}(_gid)")
        c.close()
        tmp.replace(db)
    c = duckdb.connect(str(db), read_only=True)
    schedule = adapter.rows(
        c, "select * exclude (_gid) from espn_schedule order by date,game_id"
    )
    c.close()
    schedule = json.loads(json.dumps(schedule, default=str, allow_nan=False))
    start = (date.fromisoformat(p["fresh_start_utc"]) - EPOCH).days
    end = (through - EPOCH).days
    selected = [s for s in schedule if start <= utc_day(s["date"]) <= end]
    complete = [s for s in selected if s["status_type_completed"]]
    if len({s["game_id"] for s in complete}) != len(complete):
        raise ValueError("Duplicate schedule identity")
    old_ids = {
        g["game_id"]
        for g in json.loads((ROOT / p["history"]["efficiency_2027_games"]).read_text())
    }
    if old_ids & {str(s["game_id"]) for s in complete}:
        raise ValueError("Previously examined games entered fresh population")
    write_json(dest / "schedule.json", complete)
    todo = [
        s
        for s in complete
        if not (dest / "labels" / (str(s["game_id"]) + ".json")).exists()
    ]
    began = time.monotonic()
    counts = Counter()
    with ProcessPoolExecutor(
        max_workers=a.workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=initialize,
        initargs=(str(db), str(dest)),
    ) as pool:
        futures = [pool.submit(process, s) for s in todo]
        for i, future in enumerate(as_completed(futures), 1):
            counts[future.result()] += 1
            if i % 100 == 0 or i == len(todo):
                print(
                    i,
                    "/",
                    len(todo),
                    dict(counts),
                    round(time.monotonic() - began, 1),
                    "s",
                    flush=True,
                )
    records = [
        json.loads((dest / "labels" / (str(s["game_id"]) + ".json")).read_text())
        for s in complete
    ]
    games = [{k: v for k, v in r.items() if k != "pace_label"} for r in records]
    write_json(dest / "games.json", games)
    write_json(dest / "pace_labels.json", [r["pace_label"] for r in records])
    scope = [g for g in games if g["in_scope"]]
    audit = {
        "prepared_at_utc": now(),
        "snapshot_manifest_sha256": sha(mp),
        "all_completed": len(games),
        "inferred_di": len(scope),
        "eligible_efficiency": sum(g["eligible"] for g in scope),
        "tiers": dict(Counter(g["tier"] for g in scope)),
        "conference_home": sum(
            bool(g["conference"]) and not g["neutral"] for g in scope
        ),
        "uncompleted_in_scope": [
            {
                "game_id": str(s["game_id"]),
                "date": s["date"],
                "status": s["status_type_name"],
            }
            for s in selected
            if not s["status_type_completed"]
            and s["home_conference_id"] is not None
            and s["away_conference_id"] is not None
        ],
        "processing_errors": [
            {"game_id": g["game_id"], "error": g["processing_error"]}
            for g in games
            if g.get("processing_error")
        ],
        "games_sha256": sha(dest / "games.json"),
        "pace_labels_sha256": sha(dest / "pace_labels.json"),
        "history_overlap": 0,
    }
    write_json(out / "data_audit.json", audit)
    print(json.dumps(audit, indent=2), flush=True)
    if audit["processing_errors"]:
        raise ValueError("Investigate data processing errors before evaluating")


if __name__ == "__main__":
    main()
