"""Create local DuckDB views and an ID-based PBP coverage inventory.

Views reference verified Parquet assets without copying their payloads. Coverage
is availability against ESPN's schedule, not a validation of individual events.
"""

import json
from pathlib import Path

import duckdb

from download import DATA, ROOT, atomic_json, now


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def main():
    manifest = json.loads((DATA / "manifest.json").read_text())
    if any(f.get("status") != "verified" for f in manifest["files"]):
        raise SystemExit("Finish the download successfully before building the catalog")
    required = {"ncaa_pbp", "espn_pbp", "espn_schedule"}
    if not required.issubset(manifest["datasets"]):
        raise SystemExit("Coverage requires ncaa_pbp, espn_pbp, and espn_schedule")
    path = DATA / "basketball.duckdb"
    with duckdb.connect(str(path), config={"threads": 2, "memory_limit": "1GB"}) as c:
        c.execute("BEGIN TRANSACTION")
        for dataset in manifest["datasets"]:
            paths = [str((ROOT / f["path"]).resolve()) for f in manifest["files"] if f["dataset"] == dataset]
            # Names come from the fixed downloader registry, not user text.
            if not dataset.replace("_", "").isalnum():
                raise ValueError("Invalid dataset identifier")
            files = "[" + ",".join(literal(p) for p in paths) + "]"
            c.execute(f'CREATE OR REPLACE VIEW "{dataset}" AS SELECT * FROM read_parquet({files}, union_by_name=true)')
        c.execute("""CREATE OR REPLACE TABLE ncaa_game_ids AS
            SELECT season,cast(contest_id AS VARCHAR) contest_id,
              max(cast(espn_game_id AS VARCHAR)) espn_game_id
            FROM ncaa_pbp GROUP BY 1,2""")
        c.execute("""CREATE OR REPLACE TABLE espn_game_ids AS
            SELECT DISTINCT season,cast(game_id AS VARCHAR) game_id FROM espn_pbp""")
        c.execute("""CREATE OR REPLACE TABLE pbp_coverage AS
            SELECT s.season,cast(s.game_id AS VARCHAR) game_id,s.date,
              s.home_display_name,s.away_display_name,
              coalesce(try_cast(s.status_type_completed AS BOOLEAN),false) completed,
              s.status_type_name,
              e.game_id IS NOT NULL has_espn_pbp,
              n.espn_game_id IS NOT NULL has_ncaa_pbp_match
            FROM espn_schedule s
            LEFT JOIN espn_game_ids e ON s.season=e.season AND cast(s.game_id AS VARCHAR)=e.game_id
            LEFT JOIN (SELECT DISTINCT season,espn_game_id FROM ncaa_game_ids
              WHERE espn_game_id IS NOT NULL) n
              ON s.season=n.season AND cast(s.game_id AS VARCHAR)=n.espn_game_id""")
        summary = c.execute("""SELECT season,count(*) schedule_rows,
            count(DISTINCT game_id) schedule_games,
            count(*) FILTER(WHERE completed) completed_games,
            count(*) FILTER(WHERE completed AND has_espn_pbp) completed_with_espn_pbp,
            count(*) FILTER(WHERE completed AND has_ncaa_pbp_match) completed_with_ncaa_pbp_match,
            count(*) FILTER(WHERE completed AND NOT has_espn_pbp AND NOT has_ncaa_pbp_match) completed_missing_both
            FROM pbp_coverage GROUP BY season ORDER BY season""")
        columns = [x[0] for x in summary.description]
        rows = [dict(zip(columns, r)) for r in summary.fetchall()]
        unmatched = c.execute("""SELECT season,count(*) FROM ncaa_game_ids
            WHERE espn_game_id IS NULL GROUP BY season ORDER BY season""").fetchall()
        c.execute("""CREATE OR REPLACE TABLE collection_snapshot AS
            SELECT ? AS inventory_path, ? AS built_at_utc""", [manifest["inventory_path"], now()])
        c.execute("COMMIT")
        missing_path = DATA / "missing_pbp_candidates.json"
        gaps = c.execute("SELECT * FROM pbp_coverage WHERE completed AND NOT has_espn_pbp AND NOT has_ncaa_pbp_match ORDER BY season,game_id")
        keys = [x[0] for x in gaps.description]
        atomic_json(missing_path, [dict(zip(keys, r)) for r in gaps.fetchall()])
    report = {"built_at": now(), "inventory_path": manifest["inventory_path"],
              "seasons": rows, "ncaa_games_without_espn_mapping": dict(unmatched),
              "limitations": ["Missing NCAA match can be a mapping gap, not a missing game.",
                              "Completed status is taken from ESPN; postponed/canceled games are excluded.",
                              "Availability of PBP does not establish event completeness or accuracy."]}
    atomic_json(DATA / "coverage.json", report)
    lines = ["# Play-by-play availability by season", "", f"Built: {report['built_at']}", "",
             "Counts use the downloaded ESPN schedule's completed status. NCAA matches use the archive's ESPN ID mapping. These are availability checks, not event-quality checks.", "",
             "| Ending year | Completed games | ESPN PBP | NCAA PBP matched | Missing both / investigate |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for row in rows:
        lines.append(f"| {row['season']} | {row['completed_games']:,} | {row['completed_with_espn_pbp']:,} | {row['completed_with_ncaa_pbp_match']:,} | {row['completed_missing_both']:,} |")
    lines += ["", "A missing NCAA match can reflect an ID-mapping gap. Files contain the provider's processing and can be corrected later. The latest season is partial. Candidate game IDs are saved in ignored `data/bulk/missing_pbp_candidates.json`; full manifests and coverage details are in the same directory."]
    (Path(__file__).parent / "coverage_status.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"catalog": str(path), "seasons": len(rows),
                      "completed_schedule_games": sum(r['completed_games'] for r in rows),
                      "missing_both_candidates": sum(r['completed_missing_both'] for r in rows)}, indent=2))


if __name__ == "__main__":
    main()
