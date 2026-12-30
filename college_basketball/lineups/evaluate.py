"""Frozen sample validation of partial-game lineup reconstruction and minutes."""
import argparse, hashlib, json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median
import duckdb
from validate import check_game
from reconstruct import VERSION

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def rows(c, sql, args=()):
    r = c.execute(sql, args)
    return [dict(zip([d[0] for d in r.description], row)) for row in r.fetchall()]


def hashes():
    d = hashlib.sha256()
    for p in sorted(HERE.glob("*.py")):
        if not p.name.startswith("test_"):
            d.update(p.name.encode() + b"\0" + p.read_bytes())
    box = json.loads((HERE / "player_box_manifest.json").read_text())
    for f in box["files"]:
        assert sha(ROOT / f["path"]) == f["sha256"]
    selection = json.loads((HERE / "selection_v1.json").read_text())
    manifest = json.loads((ROOT / "data/bulk/manifest.json").read_text())
    assert sha(ROOT / "data/bulk/manifest.json") == selection["bulk_manifest_sha256"]
    sources = [
        f
        for f in manifest["files"]
        if f["season"] in [2024, 2025, 2026]
        and f["dataset"] in ["ncaa_pbp", "espn_pbp", "espn_schedule"]
    ]
    for f in sources:
        assert sha(ROOT / f["path"]) == f["sha256"]
    return {
        "engine_sha256": d.hexdigest(),
        "selection_sha256": sha(HERE / "selection_v1.json"),
        "player_box_manifest_sha256": sha(HERE / "player_box_manifest.json"),
        "source_files": [{"path": f["path"], "sha256": f["sha256"]} for f in sources],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--cohort", choices=["development", "holdout"], default="development"
    )
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--output", type=Path)
    a = ap.parse_args()
    fingerprint = hashes()
    freeze = HERE / "freeze_v1.json"
    if a.freeze:
        if freeze.exists():
            raise ValueError("Refuse to overwrite frozen evaluation")
        save(
            freeze,
            {
                "version": VERSION,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                **fingerprint,
            },
        )
        print("Frozen before holdout reconstruction")
        return
    if a.cohort == "holdout":
        f = json.loads(freeze.read_text())
        assert all(f[k] == v for k, v in fingerprint.items())
    selection = json.loads((HERE / "selection_v1.json").read_text())
    games = selection[a.cohort]
    out = (
        a.output
        or ROOT / "data/lineups/v1" / a.cohort / fingerprint["engine_sha256"][:12]
    ).resolve()
    if (out / "summary.json").exists():
        raise ValueError("Preserve completed results; choose another output directory")
    c = duckdb.connect(
        str(ROOT / "data/bulk/basketball.duckdb"), read_only=True, config={"threads": 2}
    )
    c.execute("create temp table lineup_selected(game_id varchar)")
    c.executemany(
        "insert into lineup_selected values (?)", [(g["game_id"],) for g in games]
    )
    c.execute(
        "create temp table lineup_events as select p.* from ncaa_pbp p join lineup_selected s on cast(p.espn_game_id as varchar)=s.game_id"
    )
    c.execute(
        "create temp table lineup_reference as select p.* from espn_pbp p join lineup_selected s on cast(p.game_id as varchar)=s.game_id"
    )
    manifest = json.loads((HERE / "player_box_manifest.json").read_text())
    c.execute(
        "create temp table player_boxes as select p.* from read_parquet(?,union_by_name=true) p join lineup_selected s on cast(p.game_id as varchar)=s.game_id",
        [[str(ROOT / f["path"]) for f in manifest["files"]]],
    )
    records = []
    stints = []
    joint = []
    players = []
    for i, g in enumerate(games, 1):
        gid = g["game_id"]
        raw = rows(
            c,
            "select * from lineup_events where cast(espn_game_id as varchar)=?",
            [gid],
        )
        bb = rows(
            c, "select * from player_boxes where cast(game_id as varchar)=?", [gid]
        )
        schedules = rows(
            c, "select * from espn_schedule where cast(game_id as varchar)=?", [gid]
        )
        assert len(schedules) == 1
        refs = rows(
            c, "select * from lineup_reference where cast(game_id as varchar)=?", [gid]
        )
        result = check_game(raw, bb, schedules[0], refs)
        save(out / "games" / f"{gid}.json", result)
        for s in result["stints"]:
            stints.append({"game_id": gid, "season": g["season"], **s})
        for s in result["joint_stints"]:
            joint.append({"game_id": gid, "season": g["season"], **s})
        for t in result["teams"]:
            for p in t.get("players", []):
                players.append(
                    {
                        "game_id": gid,
                        "season": g["season"],
                        "team_id": t["team_id"],
                        **p,
                    }
                )
        records.append(
            {
                **g,
                "game_seconds": result["game_seconds"],
                "joint_identified_seconds": result.get("joint_identified_seconds", 0),
                "joint_reliable_seconds": result.get("joint_reliable_seconds", 0),
                "issues": result["issues"],
                "team_statuses": [
                    {
                        k: t.get(k)
                        for k in [
                            "team",
                            "team_id",
                            "available",
                            "reason",
                            "minute_validation_status",
                            "minute_conflict_players",
                            "identified_seconds",
                            "reliable_seconds",
                        ]
                    }
                    for t in result["teams"]
                ],
            }
        )
        print(
            f'{a.cohort} {i}/{len(games)} {gid} reliable={result.get("joint_reliable_seconds",0)}/{result["game_seconds"]}',
            flush=True,
        )
    total = sum(g["game_seconds"] for g in records)
    eligible = [
        p
        for p in players
        if p["played_reference"]
        and p["minutes_fully_identified"]
        and p["exact_minutes_error_seconds"] is not None
    ]
    summary = {
        "version": VERSION,
        "cohort": a.cohort,
        **fingerprint,
        "games": len(records),
        "games_with_reliable_stretches": sum(
            g["joint_reliable_seconds"] > 0 for g in records
        ),
        "all_game_seconds": total,
        "joint_identified_seconds": sum(g["joint_identified_seconds"] for g in records),
        "joint_reliable_seconds": sum(g["joint_reliable_seconds"] for g in records),
        "joint_reliable_time_coverage": sum(
            g["joint_reliable_seconds"] for g in records
        )
        / total,
        "team_minute_statuses": dict(
            Counter(
                t.get("minute_validation_status") or t.get("reason")
                for g in records
                for t in g["team_statuses"]
            )
        ),
        "played_players": sum(p["played_reference"] for p in players),
        "fully_identified_played_players": len(eligible),
        "minute_error_mae_seconds": mean(
            abs(p["exact_minutes_error_seconds"]) for p in eligible
        )
        if eligible
        else None,
        "minute_error_median_seconds": median(
            abs(p["exact_minutes_error_seconds"]) for p in eligible
        )
        if eligible
        else None,
        "fully_identified_players_within_display_tolerance": sum(
            p["minutes_compatible"] for p in eligible
        ),
        "player_interval_compatible": sum(
            p["minutes_compatible"] is True for p in players
        ),
        "player_interval_conflicts": sum(
            p["minutes_compatible"] is False for p in players
        ),
        "notes": [
            "Integer source minutes use ±60s display tolerance, fractional minutes ±1s, plus2s per identified stint for clock quantization.",
            "Minute values and provider lineup columns never select a lineup.",
            "Only unique identity-complete stretches with compatible player minutes and no team minute conflict are feature-eligible.",
            "Whole-game box agreement does not prove every substitution time; unreliable stretches remain exported.",
        ],
        "output_directory": str(out.relative_to(ROOT)),
    }
    for name, data in [
        ("games", records),
        ("team_stints", stints),
        ("joint_stints", joint),
        ("player_minutes", players),
    ]:
        save(out / f"{name}.json", data)
        if data:
            src = str(out / f"{name}.json").replace("'", "''")
            dest = str(out / f"{name}.parquet").replace("'", "''")
            c.execute(
                f"copy(select * from read_json_auto('{src}',format='array',maximum_object_size=50000000))to'{dest}'(format parquet)"
            )
    assert hashes() == fingerprint
    save(out / "summary.json", summary)
    save(HERE / f"{a.cohort}_results.json", {"summary": summary, "games": records})
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
