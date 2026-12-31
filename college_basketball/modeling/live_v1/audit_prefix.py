"""Independent next-observed-actor check; diagnostics never filter forecasts."""
from common import *
from replay import Prefix, groups, stream
from collections import Counter
import duckdb


def main():
    allstates = read(DATA / "snapshots.json")
    ids = sorted({s["game_id"] for s in allstates if s["season"] == 2026})
    chosen = set(
        np.random.default_rng(20261231).choice(ids, min(1200, len(ids)), replace=False)
    )
    meta = duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True)
    reverse = dict(
        meta.execute(
            "select game_id,source_home_away_reversed from games where season=2026"
        ).fetchall()
    )
    meta.close()
    fs = read(ROOT / "data/bulk/manifest.json")["files"]
    path = ROOT / next(
        f["path"] for f in fs if f["season"] == 2026 and f["dataset"] == "ncaa_pbp"
    )
    c = duckdb.connect(config={"threads": 2})
    c.read_parquet(str(path)).create_view("src")
    sql = "select cast(espn_game_id as varchar) gid, game_play_number,period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
    counts = Counter()
    for gid, rows in stream(c, sql):
        if gid not in chosen:
            continue
        p = Prefix(2026)
        for group in groups(rows, reverse[gid]):
            p.consume(group)
        counts.update(p.counts)
    report = {
        "created_at_utc": now(),
        "games": len(chosen),
        "counts": dict(counts),
        "used_to_filter_evaluation": False,
        "interpretation": "Next unambiguous decision actor checks an earlier inferred owner. Disagreement can reflect unrecorded control changes or feed ordering; it is not a proof that every inferred shot clock is exact.",
    }
    for window in ["late", "other"]:
        yes = counts["next_actor_" + window + "_agrees"]
        no = counts["next_actor_" + window + "_disagrees"]
        report[window + "_actor_agreement"] = yes / (yes + no) if yes + no else None
    write(RESULTS / "prefix_validation.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    main()
