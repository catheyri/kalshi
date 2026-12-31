"""Resumable full-schedule execution of pinned pace and lineup engines."""

import argparse
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import multiprocessing
from pathlib import Path
import time

from common import (
    DEFAULT_OUTPUT,
    PACE_TABLES,
    connection,
    fingerprints,
    read,
    rows,
    save,
)
from worker import initialize, process


def load_batch(c, games, datasets):
    c.execute("create or replace temp table batch_ids(season integer,game_id varchar)")
    c.executemany(
        "insert into batch_ids values (?,?)",
        [(g["season"], g["game_id"]) for g in games],
    )
    grouped = {g["game_id"]: {name: [] for name in datasets} for g in games}
    for name in datasets:
        key = "espn_game_id" if name.startswith("ncaa") else "game_id"
        cursor = c.execute(
            f"select p.* from {name} p join batch_ids b on p.season=b.season and cast(p.{key} as varchar)=b.game_id"
        )
        names = [d[0] for d in cursor.description]
        while data := cursor.fetchmany(10000):
            for record in data:
                r = dict(zip(names, record))
                grouped[str(r[key])][name].append(r)
    return grouped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lane", choices=["pace", "lineups"], required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--batch-size", type=int, default=96)
    parser.add_argument(
        "--limit",
        type=int,
        help="Smoke run only; leaves remaining games pending for resume",
    )
    args = parser.parse_args()
    manifest = read(args.output / "run_manifest.json")
    assert (
        fingerprints() == manifest["fingerprints"]
    ), "Inputs/adapter changed; start a new version"
    games = read(args.output / "selection.json")
    destinations = {
        g["game_id"]: args.output
        / "artifacts"
        / args.lane
        / str(g["season"])
        / (g["game_id"] + ".json.gz")
        for g in games
    }
    pending = [g for g in games if not destinations[g["game_id"]].exists()]
    cached = len(games) - len(pending)
    if args.limit:
        pending = pending[: args.limit]
    datasets = (
        PACE_TABLES
        if args.lane == "pace"
        else ["ncaa_pbp", "espn_pbp", "espn_schedule", "player_boxes"]
    )
    c = connection(datasets)
    started = time.monotonic()
    completed = errors = 0
    print(f"{args.lane}: {cached} cached, {len(pending)} pending", flush=True)
    with ProcessPoolExecutor(
        max_workers=args.workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=initialize,
        initargs=(args.lane,),
    ) as pool:
        for start in range(0, len(pending), args.batch_size):
            batch = pending[start : start + args.batch_size]
            loaded = load_batch(c, batch, datasets)
            futures = [
                pool.submit(
                    process,
                    (
                        g,
                        loaded[g["game_id"]],
                        str(destinations[g["game_id"]]),
                        manifest["fingerprints"]["uncertainty_floor"],
                    ),
                )
                for g in batch
            ]
            for future in as_completed(futures):
                r = future.result()
                completed += 1
                if r["error"]:
                    errors += 1
                    print(
                        f"{args.lane}: game {r['game_id']} ERROR {r['error']['type']}: {r['error']['message']}",
                        flush=True,
                    )
            progress = {
                "lane": args.lane,
                "completed_this_run": completed,
                "cached": cached,
                "total": len(games),
                "processing_errors_this_run": errors,
                "elapsed_seconds": round(time.monotonic() - started, 1),
            }
            save(args.output / (args.lane + "_progress.json"), progress)
            print(json.dumps(progress), flush=True)
    c.close()
    assert fingerprints() == manifest["fingerprints"]


if __name__ == "__main__":
    main()
