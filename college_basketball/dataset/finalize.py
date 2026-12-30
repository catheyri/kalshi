"""Audit every reconstructed game and publish queryable full-season tables."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import time

import duckdb

from audit import check_game, coverage
from common import (
    DEFAULT_OUTPUT,
    ROOT,
    artifact,
    connection,
    fingerprints,
    literal,
    read,
    rows,
    save,
    sha,
)

BOX_FIELDS = [
    "field_goals_made",
    "field_goals_attempted",
    "three_point_field_goals_made",
    "three_point_field_goals_attempted",
    "free_throws_made",
    "free_throws_attempted",
    "offensive_rebounds",
    "defensive_rebounds",
    "total_rebounds",
    "assists",
    "steals",
    "blocks",
    "fouls",
    "total_turnovers",
    "team_turnovers",
    "turnovers",
]
TABLE_NAMES = [
    "games",
    "game_teams",
    "period_teams",
    "lineup_team_stints",
    "lineup_joint_stints",
    "player_minutes",
    "lineup_team_quality",
    "player_identity_links",
    "event_fragments",
    "processing_errors",
    "identity_issues",
]


class Streams:
    def __init__(self, out):
        self.directory = out / "jsonl"
        self.directory.mkdir(exist_ok=True)
        self.counts = Counter({name: 0 for name in TABLE_NAMES})
        self.handles = {
            name: gzip.open(
                self.directory / (name + ".jsonl.gz"),
                "wt",
                encoding="utf-8",
                compresslevel=3,
            )
            for name in TABLE_NAMES
        }

    def add(self, name, row):
        self.handles[name].write(
            json.dumps(row, default=str, allow_nan=False, separators=(",", ":")) + "\n"
        )
        self.counts[name] += 1

    def close(self):
        for handle in self.handles.values():
            handle.close()


def build_game(base, pace, lineup, special):
    label, result = pace["label"], lineup["result"]
    q = pace.get("strict", {}).get("quality", {})
    interval = label.get("pace_interval")
    return {
        **base,
        "pace_tier": label["tier"],
        "usable_for_pace": label["usable_for_pace"],
        "strict_eligible": label["strict_eligible"],
        "strict_pace_per_40": label.get("strict_pace_per_40"),
        "pace_per_40": label["pace_per_40"],
        "regulation_pace": label.get("regulation_pace"),
        "home_possessions": label.get("home_possessions"),
        "away_possessions": label.get("away_possessions"),
        "pace_interval_low": interval[0] if interval else None,
        "pace_interval_high": interval[1] if interval else None,
        "reliability_weight": label["reliability_weight"],
        "weight_is_heuristic": True,
        "pace_unavailable_reason": label.get("reason"),
        "strict_blockers": label.get("strict_blockers", []),
        "strict_ordering_status": label.get("strict_ordering_status"),
        "source_home_away_reversed": label.get("source_home_away_reversed"),
        "special_foul_game": special.get(base["game_id"]),
        "reference_correction_used": bool(q.get("box_reference_corrections")),
        "supplemental_reference_cache_present": (
            ROOT
            / "data/penalty_review/espn_summaries_v3_2"
            / (base["game_id"] + ".json")
        ).exists(),
        "joint_identified_seconds": result.get("joint_identified_seconds", 0),
        "joint_reliable_seconds": result.get("joint_reliable_seconds", 0),
        "count_eligible": label["usable_for_pace"],
        "state_eligible": False,
        "duration_eligible": False,
        "lineup_has_reliable_stretches": result.get("joint_reliable_seconds", 0) > 0,
        "pace_processing_error": pace["processing_error"] is not None,
        "lineup_processing_error": lineup["processing_error"] is not None,
        "score_labels_usable": all(
            isinstance(base[s + "_score"], (int, float)) and base[s + "_score"] >= 0
            for s in ["home", "away"]
        )
        and base["home_team_id"] != base["away_team_id"]
        and base["home_score"] != base["away_score"],
        "lineup_issues": result.get("issues", []),
    }


def export_team_rows(streams, game, pace, lineup, boxes):
    label, result = pace["label"], lineup["result"]
    quality = pace.get("strict", {}).get("quality", {})
    by_id = {str(t["espn_team_id"]): t for t in quality.get("teams", {}).values()}
    period_counts = {p["period"]: p for p in label.get("period_counts", [])}
    for side in ["home", "away"]:
        tid = game[side + "_team_id"]
        other = "away" if side == "home" else "home"
        candidates = [b for b in boxes if str(b["team_id"]) == tid]
        box = candidates[0] if len(candidates) == 1 else {}
        matched = by_id.get(tid, {})
        box_identity = (
            len(candidates) == 1
            and str(box.get("opponent_team_id")) == game[other + "_team_id"]
        )
        box_score_ok = box_identity and box.get("team_score") == game[side + "_score"]
        team = next((t for t in result.get("teams", []) if t["team_id"] == tid), {})
        common = {
            "game_id": game["game_id"],
            "season": game["season"],
            "team_id": tid,
            "side": side,
        }
        observations = {
            **common,
            "opponent_team_id": game[other + "_team_id"],
            "game_date": game["game_date"],
            "team_name": game[side + "_team_name"],
            "conference_id": game[side + "_conference_id"],
            "division_status": game[side + "_division_status"],
            "points": game[side + "_score"],
            "regulation_points": game[side + "_regulation_score"],
            "opponent_points": game[other + "_score"],
            "neutral_site": game["neutral_site"],
            "game_seconds": game["game_seconds"],
            "overtime": game["overtime"],
            "pace_tier": game["pace_tier"],
            "usable_for_pace": game["usable_for_pace"],
            "possessions": game[side + "_possessions"],
            "reliability_weight": game["reliability_weight"],
            "points_per_possession": game[side + "_score"] / game[side + "_possessions"]
            if game["usable_for_pace"] and game[side + "_possessions"]
            else None,
            "box_identity_verified": box_identity,
            "box_score_matches_schedule": box_score_ok,
            "box_count_estimate": matched.get("box_estimate"),
            "archived_box_statistics": {k: box.get(k) for k in BOX_FIELDS},
            "archived_box_stat_errors_json": json.dumps(
                matched.get("archived_box_stat_errors", {}), sort_keys=True
            ),
            "effective_box_stat_errors_json": json.dumps(
                matched.get("box_stat_errors", {}), sort_keys=True
            ),
            "reference_corrections_json": json.dumps(
                [
                    r
                    for r in quality.get("box_reference_corrections", [])
                    if str(r.get("team_id")) == tid
                ],
                default=str,
            ),
            "team_lineup_identified_seconds": team.get("identified_seconds", 0),
            "team_lineup_reliable_seconds": team.get("reliable_seconds", 0),
            "joint_reliable_seconds": game["joint_reliable_seconds"],
        }
        streams.add("game_teams", observations)
        for period in range(1, (game["status_period"] or 0) + 1):
            counts = period_counts.get(period, {}).get(side + "_possessions")
            scores = game[side + "_period_scores"]
            points = scores[period - 1] if scores else None
            streams.add(
                "period_teams",
                {
                    **common,
                    "period": period,
                    "is_regulation": period <= 2,
                    "period_seconds": 1200 if period <= 2 else 300,
                    "possessions": counts,
                    "pace_tier": game["pace_tier"],
                    "count_eligible": game["usable_for_pace"] and counts is not None,
                    "points": points,
                    "period_points_reconcile_to_final": scores is not None,
                    "points_per_possession": points / counts
                    if points is not None and counts
                    else None,
                    "duration_eligible": False,
                    "state_eligible": False,
                },
            )
        streams.add(
            "lineup_team_quality",
            {
                **common,
                "available": team.get("available", False),
                "reason": team.get("reason")
                or (";".join(result.get("issues", [])) if not team else None),
                "minute_validation_status": team.get("minute_validation_status"),
                "minute_conflict_players": team.get("minute_conflict_players", []),
                "unchecked_players": team.get("unchecked_players", []),
                "identified_seconds": team.get("identified_seconds", 0),
                "reliable_seconds": team.get("reliable_seconds", 0),
                "unmapped_names": [x["name"] for x in team.get("unmapped_names", [])],
                "issue_codes": sorted({x["code"] for x in team.get("issues", [])}),
            },
        )
        for player in team.get("players", []):
            streams.add("player_minutes", {**common, **player})
        for bridge in team.get("identity_bridges", []):
            source_ids = {
                e["ncaa_player_id"]
                for e in bridge["evidence"]
                if e.get("ncaa_player_id") is not None
            }
            for native in source_ids:
                streams.add(
                    "player_identity_links",
                    {
                        **common,
                        "ncaa_player_id": str(native),
                        "espn_player_id": bridge["player_id"],
                        "ncaa_name": bridge["name"],
                        "method": bridge["method"],
                        "matched_event_clocks": len(
                            {(e["period"], e["elapsed"]) for e in bridge["evidence"]}
                        ),
                        "source_event_ids": [
                            e["ncaa_event_id"] for e in bridge["evidence"]
                        ],
                    },
                )


def publish_tables(out, streams):
    target = out / "tables"
    target.mkdir(exist_ok=True)
    c = duckdb.connect(
        str(out / "dataset.duckdb"), config={"threads": 2, "memory_limit": "3GB"}
    )
    for name, count in streams.counts.items():
        source = streams.directory / (name + ".jsonl.gz")
        dest = target / (name + ".parquet")
        if count == 0:
            schemas = {
                "processing_errors": "game_id varchar,season integer,lane varchar,type varchar,message varchar,traceback varchar",
                "identity_issues": "game_id varchar,season integer,lane varchar,code varchar,scope varchar,detail_json varchar",
                "event_fragments": "game_id varchar,season integer,game_usable_for_pace boolean,points_by_source_team_json varchar",
            }
            if name not in schemas:
                raise ValueError("Unexpected empty required full-season table: " + name)
            c.execute(f"create or replace temp table empty_export({schemas[name]})")
            c.execute(
                f"copy(select * from empty_export) to {literal(dest)} (format parquet)"
            )
            c.execute(
                f"create or replace view {name} as select * from read_parquet({literal(dest)})"
            )
            continue
        c.execute(
            f"copy(select * from read_json_auto({literal(source)},format='newline_delimited',sample_size=-1,maximum_object_size=50000000)) to {literal(dest)} (format parquet,compression zstd)"
        )
        c.execute(
            f"create or replace view {name} as select * from read_parquet({literal(dest)})"
        )
        assert c.execute(f"select count(*) from {name}").fetchone()[0] == count
    for path in out.glob("*.parquet"):
        c.execute(
            f"create or replace view {path.stem} as select * from read_parquet({literal(path)})"
        )
    from common import source_files

    sources = [
        ROOT / f["path"] for f in source_files() if f["dataset"] == "player_boxes"
    ]
    c.execute(
        f"create or replace view source_player_boxes as select * from read_parquet([{','.join(literal(p) for p in sources)}],union_by_name=true)"
    )
    c.execute(
        "create or replace view reliable_lineup_stretches as select * from lineup_joint_stints where eligible_for_lineup_features"
    )
    c.execute(
        "create or replace view usable_pace_games as select * from games where usable_for_pace"
    )
    c.execute(
        """create or replace view player_identity_link_conflicts as
        select season,ncaa_player_id,count(distinct espn_player_id) espn_player_count,
          list(distinct espn_player_id order by espn_player_id) espn_player_ids,
          list(distinct team_id order by team_id) teams,count(distinct game_id) games
        from player_identity_links group by 1,2 having count(distinct espn_player_id)>1"""
    )
    c.execute(
        f"copy(select * from player_identity_link_conflicts) to {literal(target / 'player_identity_link_conflicts.parquet')} (format parquet,compression zstd)"
    )
    return c


def coverage_reports(c, games):
    grouped = {}
    for name, key in [
        ("season", lambda g: str(g["season"])),
        ("month", lambda g: g["game_date"][:7]),
        ("overtime", lambda g: str(g["overtime"])),
        ("division_stratum", lambda g: g["division_stratum"]),
        ("special_foul", lambda g: str(g["special_foul_game"])),
        (
            "margin",
            lambda g: "0-5"
            if abs(g["home_score"] - g["away_score"]) <= 5
            else "6-15"
            if abs(g["home_score"] - g["away_score"]) <= 15
            else "16+",
        ),
        (
            "supplemental_reference",
            lambda g: str(g["supplemental_reference_cache_present"]),
        ),
        (
            "source_availability",
            lambda g: ",".join(
                n
                for n in ["ncaa_pbp", "espn_pbp", "espn_team_box", "player_boxes"]
                if g[n + "_rows"] > 0
            ),
        ),
    ]:
        groups = defaultdict(list)
        for game in games:
            groups[key(game)].append(game)
        grouped[name] = {k: coverage(v) for k, v in sorted(groups.items())}
    metrics = """count(*) team_games,count(*) filter(where usable_for_pace) usable_pace_team_games,
        count(*) filter(where pace_tier='strict') strict_team_games,
        count(*) filter(where pace_tier='estimated') estimated_team_games,
        sum(game_seconds) game_seconds,sum(team_lineup_reliable_seconds) team_lineup_reliable_seconds,
        sum(joint_reliable_seconds) joint_reliable_seconds,
        sum(team_lineup_reliable_seconds)/sum(game_seconds) team_lineup_time_coverage,
        sum(joint_reliable_seconds)/sum(game_seconds) joint_lineup_time_coverage"""
    grouped["team_season"] = rows(
        c,
        "select season,team_id,any_value(team_name) team_name,"
        + metrics
        + " from game_teams group by 1,2 order by 1,2",
    )
    grouped["conference_season"] = rows(
        c,
        "select season,conference_id,"
        + metrics
        + " from game_teams group by 1,2 order by 1,2",
    )
    grouped["tier_comparison"] = rows(
        c,
        """select pace_tier,count(*) games,avg(abs(home_score-away_score)) mean_absolute_margin,
        avg(home_score+away_score) mean_total_points,avg(cast(overtime as integer)) overtime_fraction,
        avg(joint_reliable_seconds/game_seconds) mean_joint_lineup_coverage from games group by 1""",
    )
    return grouped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--wait-for-workers",
        action="store_true",
        help="Audit available artifacts while remaining workers finish",
    )
    args = parser.parse_args()
    out = args.output.resolve()
    if (out / "completed.json").exists():
        raise ValueError(
            "Preserve completed dataset; use its catalog or start another version"
        )
    manifest = read(out / "run_manifest.json")
    assert fingerprints() == manifest["fingerprints"]
    assert sha(out / "selection.json") == manifest["selection_sha256"]
    assert sha(out / "base_games.json") == manifest["base_games_sha256"]
    base_games = read(out / "base_games.json")
    assert len(base_games) == manifest["games"]
    assert len({g["game_id"] for g in base_games}) == len(base_games)
    for lane in ["pace", "lineups"]:
        expected = {
            out / "artifacts" / lane / str(g["season"]) / (g["game_id"] + ".json.gz")
            for g in base_games
        }
        actual = set((out / "artifacts" / lane).glob("*/*.json.gz"))
        assert actual <= expected, lane + " unexpected artifact"
        if not args.wait_for_workers:
            assert actual == expected, lane + " incomplete"
    sources = connection(["espn_team_box", "ncaa_pbp"])
    sources.read_json(str(out / "base_games.json"), format="array").create_view(
        "completed_backbone"
    )
    sources.execute(
        f"""copy(
        select n.season,n.contest_id,cast(n.espn_game_id as varchar) mapped_espn_game_id,
          any_value(n.game_date) source_date,any_value(n.home) source_home,
          any_value(n.away) source_away,count(*) event_rows
        from ncaa_pbp n left join completed_backbone g
          on n.season=g.season and cast(n.espn_game_id as varchar)=g.game_id
        where g.game_id is null group by 1,2,3
        ) to {literal(out / 'unmatched_ncaa_contests.parquet')} (format parquet,compression zstd)"""
    )
    boxes = defaultdict(list)
    for b in rows(sources, "select * from espn_team_box"):
        boxes[str(b["game_id"])].append(b)
    special = {
        str(r["game_id"]): r["special"]
        for r in rows(
            sources,
            "select espn_game_id game_id,bool_or(lower(coalesce(event_description,'')) like '%technical%' or lower(coalesce(event_description,'')) like '%flagrant%') special from ncaa_pbp group by 1",
        )
    }
    sources.close()
    streams = Streams(out)
    games, errors, artifact_inventory = [], [], []
    issue_games = Counter()
    blockers = Counter()
    frozen_pace = {
        g["game_id"]: g
        for g in read(ROOT / "data/possession/approximate/v2/game_labels.json")
    }
    frozen_lineups = {}
    for cohort in ["development", "holdout"]:
        frozen_lineups.update(
            {
                g["game_id"]: g
                for g in read(ROOT / "lineups" / (cohort + "_results.json"))["games"]
            }
        )
    regression = {
        "pace_games_compared": 0,
        "pace_differences": [],
        "lineup_games_compared": 0,
        "lineup_differences": [],
    }
    try:
        for index, base in enumerate(base_games, 1):
            gid = base["game_id"]
            loaded = {}
            for lane in ["pace", "lineups"]:
                path = (
                    out / "artifacts" / lane / str(base["season"]) / (gid + ".json.gz")
                )
                while args.wait_for_workers and not path.exists():
                    time.sleep(1)
                loaded[lane] = artifact(path)
                artifact_inventory.append(
                    {
                        "lane": lane,
                        "game_id": gid,
                        "season": base["season"],
                        "sha256": sha(path),
                    }
                )
            pace, lineup = loaded["pace"], loaded["lineups"]
            check_game(base, pace, lineup)
            game = build_game(base, pace, lineup, special)
            game["pace_artifact"] = str(
                (
                    out / "artifacts/pace" / str(base["season"]) / (gid + ".json.gz")
                ).relative_to(ROOT)
            )
            game["lineup_artifact"] = str(
                (
                    out / "artifacts/lineups" / str(base["season"]) / (gid + ".json.gz")
                ).relative_to(ROOT)
            )
            games.append(game)
            streams.add("games", game)
            export_team_rows(streams, game, pace, lineup, boxes[gid])
            for lane, value in loaded.items():
                if value["processing_error"]:
                    record = {
                        "game_id": gid,
                        "season": base["season"],
                        "lane": lane,
                        **value["processing_error"],
                    }
                    errors.append(record)
                    streams.add("processing_errors", record)
                for issue in value.get("identity_issues", []):
                    streams.add(
                        "identity_issues",
                        {
                            "game_id": gid,
                            "season": base["season"],
                            "lane": lane,
                            "code": issue["code"],
                            "scope": issue["scope"],
                            "detail_json": json.dumps(issue, sort_keys=True),
                        },
                    )
                    issue_games[(lane, issue["code"])] += 1
            blockers.update(pace["label"].get("strict_blockers", []))
            for name, key in [
                ("lineup_team_stints", "stints"),
                ("lineup_joint_stints", "joint_stints"),
            ]:
                for s in lineup["result"].get(key, []):
                    streams.add(name, {"game_id": gid, "season": base["season"], **s})
            estimate = pace.get("estimate")
            if estimate and estimate.get("available"):
                for fragment in estimate.get("segments", []):
                    streams.add(
                        "event_fragments",
                        {
                            "game_id": gid,
                            "season": base["season"],
                            "game_usable_for_pace": pace["label"]["usable_for_pace"],
                            **{k: v for k, v in fragment.items() if k != "points"},
                            "points_by_source_team_json": json.dumps(
                                fragment.get("points", {}), sort_keys=True
                            ),
                        },
                    )
            if gid in frozen_pace:
                regression["pace_games_compared"] += 1
                fields = [
                    "strict_eligible",
                    "strict_pace_per_40",
                    "tier",
                    "pace_per_40",
                    "counts",
                    "pace_interval",
                    "reliability_weight",
                    "regulation_pace",
                ]
                different = [
                    k for k in fields if pace["label"].get(k) != frozen_pace[gid].get(k)
                ]
                if different:
                    regression["pace_differences"].append(
                        {"game_id": gid, "fields": different}
                    )
            if gid in frozen_lineups:
                regression["lineup_games_compared"] += 1
                fields = ["joint_identified_seconds", "joint_reliable_seconds"]
                different = [k for k in fields if game[k] != frozen_lineups[gid][k]]
                if different:
                    regression["lineup_differences"].append(
                        {"game_id": gid, "fields": different}
                    )
            if index % 500 == 0:
                print(f"audited/exported {index}/{len(base_games)}", flush=True)
    finally:
        streams.close()
    assert (
        not regression["pace_differences"] and not regression["lineup_differences"]
    ), regression
    c = publish_tables(out, streams)
    assert c.execute("select count(*) from games").fetchone()[0] == manifest["games"]
    assert (
        c.execute("select count(*) from game_teams").fetchone()[0]
        == 2 * manifest["games"]
    )
    assert (
        c.execute(
            "select count(*) from games g left join base_games b using(game_id,season) where b.game_id is null"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select count(*) from lineup_team_stints where eligible_for_lineup_features and (len(player_ids)!=5 or len(list_distinct(player_ids))!=5 or not identity_complete or quarantined)"
        ).fetchone()[0]
        == 0
    )
    assert (
        c.execute(
            "select count(*) from player_minutes where lower_seconds>upper_seconds or lower_seconds<0"
        ).fetchone()[0]
        == 0
    )
    assert c.execute(
        "select sum(duration_seconds) from lineup_joint_stints where eligible_for_lineup_features"
    ).fetchone()[0] == sum(g["joint_reliable_seconds"] for g in games)
    slices = coverage_reports(c, games)
    minute_stats = rows(
        c,
        """select count(*) fully_identified_played_players,avg(abs(exact_minutes_error_seconds)) mean_absolute_seconds,
        median(abs(exact_minutes_error_seconds)) median_absolute_seconds,quantile_cont(abs(exact_minutes_error_seconds),.95) p95_absolute_seconds,
        max(abs(exact_minutes_error_seconds)) max_absolute_seconds,
        count(*) filter(where abs(exact_minutes_error_seconds)<=box_display_tolerance_seconds) within_display_allowance,
        count(*) filter(where minutes_compatible) within_combined_allowance
        from player_minutes where played_reference and minutes_fully_identified""",
    )[0]
    summary = {
        "dataset_version": manifest["dataset_version"],
        "scope": manifest["scope"],
        "overall": coverage(games),
        "by_season": slices["season"],
        "export_rows": dict(streams.counts),
        "pace_unavailable_reasons": dict(
            Counter(
                g["pace_unavailable_reason"] for g in games if not g["usable_for_pace"]
            )
        ),
        "strict_blocker_game_counts": dict(blockers),
        "lineup_team_minute_statuses": rows(
            c,
            "select minute_validation_status,reason,count(*) team_games from lineup_team_quality group by 1,2 order by 3 desc",
        ),
        "minute_consistency": minute_stats,
        "processing_error_count": len(errors),
        "identity_issue_counts": [
            {"lane": k[0], "code": k[1], "games": v}
            for k, v in sorted(issue_games.items())
        ],
        "player_identity_link_conflicts": rows(
            c, "select * from player_identity_link_conflicts"
        ),
        "regression_against_frozen_samples": regression,
        "limits": [
            "Full-corpus coverage, not independently measured accuracy.",
            "Division membership inferred from conference metadata; unknown is not non-D-I.",
            "Historical outcomes and hindsight-reconstructed lineups are not live/as-of predictors.",
            "Estimated possessions and minute tolerances retain their frozen uncertainty policies.",
            "Lineup eligibility does not certify possession timing or within-clock scoring attribution.",
            "Supplemental reference boxes were collected for prior validation selections, not every game; coverage is reported by cache availability.",
        ],
    }
    save(out / "coverage.json", slices)
    save(out / "summary.json", summary)
    save(out / "processing_errors.json", errors)
    save(out / "artifact_inventory.json", artifact_inventory)
    c.close()
    assert fingerprints() == manifest["fingerprints"]
    file_manifest = {
        str(p.relative_to(out)): {"sha256": sha(p), "bytes": p.stat().st_size}
        for p in sorted(
            list(out.glob("tables/*.parquet")) + list(out.glob("*.parquet"))
        )
    }
    save(out / "table_manifest.json", file_manifest)
    save(
        out / "completed.json",
        {
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "games_audited": len(games),
            "run_manifest_sha256": sha(out / "run_manifest.json"),
            "artifact_inventory_sha256": sha(out / "artifact_inventory.json"),
            "table_manifest_sha256": sha(out / "table_manifest.json"),
            "summary_sha256": sha(out / "summary.json"),
            "catalog_sha256": sha(out / "dataset.duckdb"),
            "coverage_sha256": sha(out / "coverage.json"),
            "finalizer_sha256": sha(Path(__file__)),
            "audit_sha256": sha(Path(__file__).with_name("audit.py")),
            "checks": [
                "all_18835_schedule_games_present",
                "frozen_inputs_and_engines_unchanged",
                "pace_scoring_and_box_checks",
                "canonical_home_away_by_team_id",
                "period_count_conservation",
                "team_and_joint_time_partitions",
                "five_player_lineups",
                "minute_bounds_recomputed",
                "eligibility_rules",
                "frozen_sample_regression",
                "parquet_counts_and_exposure",
            ],
        },
    )
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
