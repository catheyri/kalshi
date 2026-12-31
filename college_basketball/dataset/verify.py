"""Read-only integrity, denominator and full JSON/Parquet round-trip checks."""

import argparse
from pathlib import Path

import duckdb

from common import DEFAULT_OUTPUT, fingerprints, literal, read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output.resolve()
    completed = read(out / "completed.json")
    manifest = read(out / "run_manifest.json")
    assert fingerprints() == manifest["fingerprints"]
    for name, key in [
        ("run_manifest.json", "run_manifest_sha256"),
        ("artifact_inventory.json", "artifact_inventory_sha256"),
        ("table_manifest.json", "table_manifest_sha256"),
        ("summary.json", "summary_sha256"),
        ("coverage.json", "coverage_sha256"),
        ("dataset.duckdb", "catalog_sha256"),
    ]:
        assert sha(out / name) == completed[key], name
    assert sha(Path(__file__).with_name("finalize.py")) == completed["finalizer_sha256"]
    assert sha(Path(__file__).with_name("audit.py")) == completed["audit_sha256"]
    for name, record in read(out / "table_manifest.json").items():
        assert sha(out / name) == record["sha256"], name
    inventory = read(out / "artifact_inventory.json")
    for entry in inventory:
        path = (
            out
            / "artifacts"
            / entry["lane"]
            / str(entry["season"])
            / (entry["game_id"] + ".json.gz")
        )
        assert sha(path) == entry["sha256"], str(path)
    c = duckdb.connect(
        str(out / "dataset.duckdb"),
        read_only=True,
        config={"threads": 2, "memory_limit": "3GB"},
    )
    summary = read(out / "summary.json")
    expected = {(g["season"], g["game_id"]) for g in read(out / "selection.json")}
    actual = c.execute("select season,cast(game_id as varchar) from games").fetchall()
    assert len(actual) == len(set(actual)) == len(expected) and set(actual) == expected
    for name, count in summary["export_rows"].items():
        assert c.execute(f"select count(*) from {name}").fetchone()[0] == count
        if not count:
            continue
        source = out / "jsonl" / (name + ".jsonl.gz")
        source_sql = f"select * from read_json_auto({literal(source)},format='newline_delimited',sample_size=-1,maximum_object_size=50000000)"
        assert c.execute(f"select count(*) from ({source_sql})").fetchone()[0] == count
        differences = c.execute(
            f"select count(*) from (({source_sql}) except all (select * from {name}))"
        ).fetchone()[0]
        assert differences == 0, name + " JSON/Parquet mismatch"
        print(f"verified {name}: {count} rows", flush=True)
    assert (
        c.execute(
            "select count(*) from game_teams where (side='home' and team_id!= (select home_team_id from games where games.game_id=game_teams.game_id)) or (side='away' and team_id!= (select away_team_id from games where games.game_id=game_teams.game_id))"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select count(*) from games where state_eligible or duration_eligible"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select count(*) from games where not usable_for_pace and (pace_per_40 is not null or reliability_weight!=0)"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select sum(duration_seconds) from reliable_lineup_stretches"
        ).fetchone()[0]
        == summary["overall"]["joint_reliable_seconds"]
    )
    c.close()
    report = {
        "passed": True,
        "selected_games": len(expected),
        "artifacts_verified": len(inventory),
        "full_json_parquet_round_trip_tables": list(summary["export_rows"]),
        "frozen_inputs_and_engines_verified": True,
        "table_and_catalog_hashes_verified": True,
        "canonical_team_sides_verified": True,
        "unavailable_targets_remain_null": True,
        "no_possession_state_or_duration_certification": True,
        "verify_sha256": sha(Path(__file__)),
    }
    save(out / "verification.json", report)
    print(report)


if __name__ == "__main__":
    main()
