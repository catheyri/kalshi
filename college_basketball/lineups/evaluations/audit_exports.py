"""Audit frozen exports without altering reconstruction or its evaluation sample."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import duckdb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from evaluate import hashes

ROOT = HERE.parent.parent


def read(path):
    return json.loads(path.read_text())


def check_partition(stints, periods):
    for period in periods:
        ss = sorted(
            (s for s in stints if s["period"] == period),
            key=lambda s: s["start_seconds"],
        )
        endpoint = 0
        for s in ss:
            assert s["start_seconds"] == endpoint
            assert s["duration_seconds"] == s["end_seconds"] - endpoint > 0
            endpoint = s["end_seconds"]
        assert endpoint == (1200 if period <= 2 else 300)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cohort", choices=["development", "holdout"], default="holdout"
    )
    args = parser.parse_args()
    frozen = read(HERE.parent / "freeze_v1.json")
    fingerprint = hashes()
    assert all(frozen[k] == v for k, v in fingerprint.items())
    output = ROOT / "data/lineups/v1" / args.cohort / frozen["engine_sha256"][:12]
    summary = read(output / "summary.json")
    assert all(summary[k] == v for k, v in fingerprint.items())
    selection = read(HERE.parent / "selection_v1.json")[args.cohort]
    game_rows = read(output / "games.json")
    assert Counter(g["game_id"] for g in game_rows) == Counter(
        g["game_id"] for g in selection
    )
    assert len(set(g["game_id"] for g in game_rows)) == len(selection)
    totals = Counter()
    by_season = {}
    issue_counts = Counter()
    conflicts = []
    partial_games = []
    bridge_count = 0
    noncanonical_aliases = []
    all_stints, all_joint, all_players = [], [], []
    for g in game_rows:
        d = read(output / "games" / f"{g['game_id']}.json")
        assert not d["box_minutes_used_as_constraints"]
        assert not d["provider_lineups_used_as_constraints"]
        totals["games"] += 1
        totals["game_seconds"] += d["game_seconds"]
        totals["joint_identified_seconds"] += g["joint_identified_seconds"]
        totals["joint_reliable_seconds"] += g["joint_reliable_seconds"]
        season = by_season.setdefault(str(g["season"]), Counter())
        season["games"] += 1
        for field in [
            "game_seconds",
            "joint_identified_seconds",
            "joint_reliable_seconds",
        ]:
            season[field] += g[field]
        reliable = g["joint_reliable_seconds"]
        totals["games_with_reliable_stretches"] += reliable > 0
        totals["fully_retained_games"] += reliable == d["game_seconds"]
        totals["games_without_joint_reliable_stretches"] += reliable == 0
        if 0 < reliable < d["game_seconds"]:
            partial_games.append(
                {
                    k: g[k]
                    for k in [
                        "game_id",
                        "season",
                        "game_seconds",
                        "joint_reliable_seconds",
                    ]
                }
            )
        side_rosters = {}
        for team in d["teams"]:
            if not team["available"]:
                continue
            assert not team["box_minutes_used_as_constraints"]
            assert not team["provider_lineups_used_as_constraints"]
            ss = [s for s in d["stints"] if s["team_id"] == team["team_id"]]
            check_partition(ss, d["periods"])
            roster = {p["player_id"]: p for p in team["players"]}
            side_rosters[team["side"]] = roster
            issue_counts.update(i["code"] for i in team["issues"])
            bridge_count += len(team["identity_bridges"])
            noncanonical_aliases.extend(
                {"game_id": g["game_id"], "team": team["team"], **b}
                for b in team["identity_bridges"]
                if b["name"].casefold() != roster[b["player_id"]]["name"].casefold()
            )
            for s in ss:
                certain, possible = set(s["certain_player_ids"]), set(
                    s["possible_player_ids"]
                )
                assert certain <= possible <= set(roster)
                assert len(certain) <= 5 <= len(possible)
                if s["lineup_unique"]:
                    assert not s["quarantined"]
                    assert len(s["player_ids"]) == len(set(s["player_ids"])) == 5
                    assert set(s["player_ids"]) == certain == possible
                else:
                    assert s["player_ids"] is None
                if s["eligible_for_lineup_features"]:
                    assert s["lineup_unique"] and s["identity_complete"]
                    assert not team["minute_conflict_players"]
                    assert all(
                        roster[p]["box_player"]
                        and roster[p]["minutes_compatible"] is True
                        for p in s["player_ids"]
                    )
            assert (
                sum(p["lower_seconds"] for p in roster.values())
                <= 5 * d["game_seconds"]
            )
            assert (
                sum(p["upper_seconds"] for p in roster.values())
                >= 5 * d["game_seconds"]
            )
            for p in roster.values():
                lo = sum(
                    s["duration_seconds"]
                    for s in ss
                    if p["player_id"] in s["certain_player_ids"]
                )
                hi = sum(
                    s["duration_seconds"]
                    for s in ss
                    if p["player_id"] in s["possible_player_ids"]
                )
                assert (
                    0
                    <= lo
                    == p["lower_seconds"]
                    <= hi
                    == p["upper_seconds"]
                    <= d["game_seconds"]
                )
                all_players.append(
                    {
                        "game_id": g["game_id"],
                        "season": g["season"],
                        "team_id": team["team_id"],
                        **p,
                    }
                )
            if team["minute_conflict_players"]:
                conflicts.append(
                    {
                        "game_id": g["game_id"],
                        "season": g["season"],
                        "team": team["team"],
                        "team_id": team["team_id"],
                        "issue_counts": dict(
                            Counter(i["code"] for i in team["issues"])
                        ),
                        "unmapped_names": team["unmapped_names"],
                        "players": [
                            {
                                k: p[k]
                                for k in [
                                    "player_id",
                                    "name",
                                    "lower_seconds",
                                    "upper_seconds",
                                    "box_seconds",
                                    "box_tolerance_seconds",
                                ]
                            }
                            for p in roster.values()
                            if p["minutes_compatible"] is False
                        ],
                    }
                )
        if len(side_rosters) == 2:
            assert set(side_rosters["home"]).isdisjoint(side_rosters["away"])
            check_partition(d["joint_stints"], d["periods"])
        for joint in d["joint_stints"]:
            pair = [
                next(
                    s
                    for s in d["stints"]
                    if s["side"] == side
                    and s["period"] == joint["period"]
                    and s["start_seconds"] <= joint["start_seconds"]
                    and s["end_seconds"] >= joint["end_seconds"]
                )
                for side in ["home", "away"]
            ]
            assert joint["eligible_for_lineup_features"] == all(
                s["eligible_for_lineup_features"] for s in pair
            )
            assert joint["both_lineups_identified"] == all(
                s["lineup_unique"] and s["identity_complete"] for s in pair
            )
            assert joint["home_player_ids"] == pair[0]["player_ids"]
            assert joint["away_player_ids"] == pair[1]["player_ids"]
        for field, flag in [
            ("joint_reliable_seconds", "eligible_for_lineup_features"),
            ("joint_identified_seconds", "both_lineups_identified"),
        ]:
            assert g[field] == sum(
                s["duration_seconds"] for s in d["joint_stints"] if s[flag]
            )
        all_stints.extend(
            {"game_id": g["game_id"], "season": g["season"], **s} for s in d["stints"]
        )
        all_joint.extend(
            {"game_id": g["game_id"], "season": g["season"], **s}
            for s in d["joint_stints"]
        )
    assert summary["all_game_seconds"] == totals["game_seconds"]
    for field in [
        "games",
        "joint_identified_seconds",
        "joint_reliable_seconds",
        "games_with_reliable_stretches",
    ]:
        assert summary[field] == totals[field]
    connection = duckdb.connect()
    export_rows = {}
    for name, expected in [
        ("games", game_rows),
        ("team_stints", all_stints),
        ("joint_stints", all_joint),
        ("player_minutes", all_players),
    ]:
        data = read(output / f"{name}.json")
        assert data == expected
        parquet = [
            json.loads(row[0])
            for row in connection.execute(
                "select to_json(p) from read_parquet(?) p",
                [str(output / f"{name}.parquet")],
            ).fetchall()
        ]
        assert parquet == data, f"JSON/Parquet mismatch in {name}"
        export_rows[name] = len(data)
    exact_played = [
        p
        for p in all_players
        if p["played_reference"] and p["minutes_fully_identified"]
    ]
    assert len(exact_played) == summary["fully_identified_played_players"]
    errors = sorted(abs(p["exact_minutes_error_seconds"]) for p in exact_played)
    retained_players = [
        p
        for p in all_players
        if p["played_reference"]
        and p["minutes_fully_identified"]
        and any(
            s["game_id"] == p["game_id"]
            and s["team_id"] == p["team_id"]
            and s["eligible_for_lineup_features"]
            for s in all_stints
        )
    ]
    report = {
        "cohort": args.cohort,
        "engine_sha256": frozen["engine_sha256"],
        "checks_passed": [
            "source_and_frozen_engine_hashes",
            "all_selected_games_retained",
            "team_and_joint_time_partitions",
            "exactly_five_players_in_unique_lineups",
            "disjoint_team_rosters",
            "minute_bounds_reconciled_to_stints",
            "five_player_exposure_conservation",
            "eligible_stint_identity_and_minute_checks",
            "aggregate_totals",
            "json_parquet_round_trip",
        ],
        "totals": dict(totals),
        "by_season": by_season,
        "export_rows": export_rows,
        "partial_games_retained": partial_games,
        "issue_counts": dict(issue_counts),
        "fully_identified_played_players": len(exact_played),
        "within_60_seconds": sum(e <= 60 for e in errors),
        "within_display_tolerance": sum(
            abs(p["exact_minutes_error_seconds"]) <= p["box_display_tolerance_seconds"]
            for p in exact_played
        ),
        "within_display_plus_clock_allowance": sum(
            p["minutes_compatible"] for p in exact_played
        ),
        "absolute_minute_error_seconds": {
            "mean": sum(errors) / len(errors),
            "median": errors[len(errors) // 2],
            "p95": errors[int(0.95 * (len(errors) - 1))],
            "max": max(errors),
        },
        "fully_identified_played_players_on_teams_with_retained_stints": len(
            retained_players
        ),
        "retained_team_player_mae_seconds": sum(
            abs(p["exact_minutes_error_seconds"]) for p in retained_players
        )
        / len(retained_players),
        "conflict_teams": conflicts,
        "cross_source_identity_bridge_count": bridge_count,
        "cross_source_noncanonical_aliases": noncanonical_aliases,
        "interpretation": "Retrospective consistency checks; neither rounded box minutes nor provider snapshots prove exact lineup timing. Minute conflicts remain unresolved, not automatically classified as bad box scores.",
    }
    (HERE / f"{args.cohort}_audit.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in ["conflict_teams", "cross_source_noncanonical_aliases"]
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
