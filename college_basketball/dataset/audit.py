"""Checks independent of the reconstruction engines, applied to every game."""

from collections import Counter


def partition(intervals, periods):
    for period in periods:
        end = 0
        for row in sorted(
            (s for s in intervals if s["period"] == period),
            key=lambda s: s["start_seconds"],
        ):
            assert row["start_seconds"] == end, "gap/overlap"
            assert row["duration_seconds"] == row["end_seconds"] - end > 0
            end = row["end_seconds"]
        assert end == (1200 if period <= 2 else 300), "incomplete period"


def check_game(game, pace, lineup):
    for value in [pace, lineup]:
        assert value["game_id"] == game["game_id"] and value["season"] == game["season"]
    label = pace["label"]
    strict = pace.get("strict", {})
    if label["usable_for_pace"]:
        q, r = strict["quality"], strict["reconstruction"]
        assert len(q["teams"]) == 2
        assert all(
            t["score_match"] and not t["box_stat_errors"] for t in q["teams"].values()
        )
        assert r["scoring"] == r["allocated_scoring"]
        assert not label["eligible_for_possession_features"]
        assert label["tier"] in ["strict", "estimated"]
        assert label["home_possessions"] >= 0 and label["away_possessions"] >= 0
        assert (
            abs(
                label["pace_per_40"]
                - (label["home_possessions"] + label["away_possessions"])
                * 1200
                / game["game_seconds"]
            )
            < 1e-8
        )
        if label["tier"] == "strict":
            assert q["eligible_for_pace"] and not q["blockers"]
            assert label["pace_per_40"] == q["pace_per_40"]
            assert label["counts"] == r["counts"]
        else:
            estimate = pace["estimate"]
            assert not q["eligible_for_pace"]
            assert estimate["available"]
            assert estimate["scoring"] == estimate["allocated_scoring"] == r["scoring"]
            assert estimate["minimum_repairs"] <= 4
            assert label["uncertain_event_fraction"] <= 0.25
            assert label["pace_support"][1] - label["pace_support"][0] <= 4
            assert 0 < label["reliability_weight"] < 1
        for side in ["home", "away"]:
            assert (
                abs(
                    sum(p[side + "_possessions"] for p in label["period_counts"])
                    - label[side + "_possessions"]
                )
                < 1e-8
            )
    else:
        assert label["pace_per_40"] is None and label["reliability_weight"] == 0
    result = lineup["result"]
    for team in result.get("teams", []):
        assert team["team_id"] == game[team["side"] + "_team_id"]
        if not team["available"]:
            continue
        stints = [s for s in result["stints"] if s["team_id"] == team["team_id"]]
        partition(stints, result["periods"])
        players = {p["player_id"]: p for p in team["players"]}
        assert len(players) == len(team["players"])
        for stint in stints:
            certain, possible = set(stint["certain_player_ids"]), set(
                stint["possible_player_ids"]
            )
            assert certain <= possible <= set(players)
            assert len(certain) <= 5 <= len(possible)
            if stint["lineup_unique"]:
                assert len(stint["player_ids"]) == len(set(stint["player_ids"])) == 5
                assert certain == possible == set(stint["player_ids"])
                assert not stint["quarantined"]
            else:
                assert stint["player_ids"] is None
            if stint["eligible_for_lineup_features"]:
                assert stint["lineup_unique"] and stint["identity_complete"]
                assert not team["minute_conflict_players"]
                assert all(
                    players[p]["box_player"]
                    and players[p]["minutes_compatible"] is True
                    for p in stint["player_ids"]
                )
        for player in players.values():
            pid = player["player_id"]
            low = sum(
                s["duration_seconds"] for s in stints if pid in s["certain_player_ids"]
            )
            high = sum(
                s["duration_seconds"] for s in stints if pid in s["possible_player_ids"]
            )
            assert (
                0
                <= low
                == player["lower_seconds"]
                <= high
                == player["upper_seconds"]
                <= game["game_seconds"]
            )
        assert (
            sum(p["lower_seconds"] for p in players.values())
            <= 5 * game["game_seconds"]
        )
        assert (
            sum(p["upper_seconds"] for p in players.values())
            >= 5 * game["game_seconds"]
        )
        assert team["reliable_seconds"] == sum(
            s["duration_seconds"] for s in stints if s["eligible_for_lineup_features"]
        )
    if result.get("joint_stints"):
        partition(result["joint_stints"], result["periods"])
        for joint in result["joint_stints"]:
            pair = [
                next(
                    s
                    for s in result["stints"]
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
            for side, stint in zip(["home", "away"], pair):
                assert joint[side + "_team_id"] == game[side + "_team_id"]
                assert joint[side + "_player_ids"] == stint["player_ids"]
            if joint["both_lineups_identified"]:
                assert set(joint["home_player_ids"]).isdisjoint(
                    joint["away_player_ids"]
                )
    for field, flag in [
        ("joint_reliable_seconds", "eligible_for_lineup_features"),
        ("joint_identified_seconds", "both_lineups_identified"),
    ]:
        assert result.get(field, 0) == sum(
            s["duration_seconds"] for s in result.get("joint_stints", []) if s[flag]
        )
    return True


def coverage(games):
    total = sum(g["game_seconds"] or 0 for g in games)
    reliable = sum(g["joint_reliable_seconds"] for g in games)
    return {
        "games": len(games),
        "pace_tiers": dict(Counter(g["pace_tier"] for g in games)),
        "usable_for_pace": sum(g["usable_for_pace"] for g in games),
        "pace_coverage": sum(g["usable_for_pace"] for g in games) / len(games)
        if games
        else None,
        "game_seconds": total,
        "joint_identified_seconds": sum(g["joint_identified_seconds"] for g in games),
        "joint_reliable_seconds": reliable,
        "joint_reliable_time_coverage": reliable / total if total else None,
        "fully_retained_lineup_games": sum(
            g["joint_reliable_seconds"] == g["game_seconds"] for g in games
        ),
        "partly_retained_lineup_games": sum(
            0 < g["joint_reliable_seconds"] < (g["game_seconds"] or 0) for g in games
        ),
        "games_without_joint_reliable_stretches": sum(
            g["joint_reliable_seconds"] == 0 for g in games
        ),
    }
