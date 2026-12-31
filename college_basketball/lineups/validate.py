"""Independent minute checks and partial-game stint exports."""
from collections import Counter
import math
from reconstruct import solve_team, elapsed, key


def _merge(intervals):
    out = []
    fields = [
        "team",
        "team_id",
        "period",
        "player_ids",
        "certain_player_ids",
        "possible_player_ids",
        "lineup_unique",
        "identity_complete",
        "quarantined",
        "eligible_for_lineup_features",
        "minute_validation_status",
    ]
    for row in intervals:
        if (
            out
            and out[-1]["end_seconds"] == row["start_seconds"]
            and all(out[-1][f] == row[f] for f in fields)
        ):
            out[-1]["end_seconds"] = row["end_seconds"]
            out[-1]["duration_seconds"] += row["duration_seconds"]
            out[-1]["event_ids"] += row["event_ids"]
            out[-1]["contains_inferred_transition"] |= row["start_transition_inferred"]
        else:
            out.append(
                {
                    **row,
                    "contains_inferred_transition": row["start_transition_inferred"],
                }
            )
    return out


def check_game(raw, boxes, schedule, reference_events=()):
    gid = str(schedule["game_id"])
    periods = list(range(1, int(schedule["status_period"]) + 1))
    game_seconds = sum(1200 if p <= 2 else 300 for p in periods)
    result = {
        "game_id": gid,
        "game_seconds": game_seconds,
        "periods": periods,
        "teams": [],
        "stints": [],
        "joint_stints": [],
        "issues": [],
        "provider_lineups_used_as_constraints": False,
        "box_minutes_used_as_constraints": False,
    }
    if not raw:
        result["issues"].append("missing_ncaa_events")
        return result
    if len({r["contest_id"] for r in raw}) != 1:
        result["issues"].append("ambiguous_game_mapping")
        return result
    box_teams = {str(b["team_id"]) for b in boxes}
    if len(box_teams) != 2:
        result["issues"].append("missing_or_ambiguous_player_boxes")
        return result
    teams = {
        raw[0][s]: str(raw[0][s + "_espn_team_id"])
        if raw[0].get(s + "_espn_team_id") is not None
        else None
        for s in ["home", "away"]
    }
    matched = {name: tid for name, tid in teams.items() if tid in box_teams}
    if len(matched) == 1:
        other = set(teams) - set(matched)
        remaining = box_teams - set(matched.values())
        if len(other) == len(remaining) == 1:
            matched[other.pop()] = remaining.pop()
    if len(matched) != 2 or len(set(matched.values())) != 2:
        result["issues"].append("unresolved_team_identity")
        return result
    if set(r["period"] for r in raw) != set(periods):
        result["issues"].append("period_count_disagreement")
        return result
    if len({str(b["athlete_id"]) for b in boxes}) != len(boxes):
        result["issues"].append("duplicate_box_player_identity")
        return result
    for side in ["home", "away"]:
        name = raw[0][side]
        tid = matched[name]
        bb = [b for b in boxes if str(b["team_id"]) == tid]
        from identity_bridge import infer_aliases

        bridges = infer_aliases(raw, reference_events, bb, name, tid)
        team = solve_team(raw, bb, name, periods, aliases=bridges)
        team["identity_bridges"] = bridges
        team.update(team_id=tid, side=side)
        if not team["available"]:
            result["teams"].append(team)
            continue
        lookup = {str(b["athlete_id"]): b for b in bb}
        violations = []
        unchecked = []
        for player in team["players"]:
            box = lookup.get(player["player_id"])
            minutes = box.get("minutes") if box else None
            valid = (
                minutes is not None
                and math.isfinite(minutes)
                and 0 <= minutes <= game_seconds / 60 + 1
            )
            seconds = float(minutes) * 60 if valid else None
            # Integer MIN fields do not document rounding direction. ±60s is a
            # conservative display tolerance; fractional minutes use ±1 second.
            tolerance = (
                60.0
                if valid and float(minutes).is_integer()
                else 1.0
                if valid
                else None
            )
            display_tolerance = tolerance
            clock_allowance = 2.0 * player["identified_stint_count"] if valid else None
            if valid:
                tolerance += clock_allowance
            compatible = (
                valid
                and player["lower_seconds"] <= seconds + tolerance
                and player["upper_seconds"] >= seconds - tolerance
            )
            full = abs(player["upper_seconds"] - player["lower_seconds"]) < 1e-9
            player.update(
                box_minutes=minutes,
                box_seconds=seconds,
                box_tolerance_seconds=tolerance,
                box_display_tolerance_seconds=display_tolerance,
                clock_quantization_allowance_seconds=clock_allowance,
                minutes_fully_identified=full,
                minutes_compatible=bool(compatible) if valid else None,
                exact_minutes_error_seconds=player["lower_seconds"] - seconds
                if full and valid
                else None,
                played_reference=bool(valid and minutes > 0),
            )
            if valid and not compatible:
                violations.append(player["player_id"])
            if not valid:
                unchecked.append(player["player_id"])
        status = (
            "conflict"
            if violations
            else "incomplete_reference"
            if unchecked
            else "compatible"
        )
        team["minute_validation_status"] = status
        team["minute_conflict_players"] = violations
        team["unchecked_players"] = unchecked
        for row in team["intervals"]:
            row.update(
                team_id=tid,
                side=side,
                minute_validation_status=status,
                eligible_for_lineup_features=row["lineup_unique"]
                and row["identity_complete"]
                and not violations
                and all(pid not in unchecked for pid in row["player_ids"]),
            )
        # Upstream snapshots are compared AFTER solving. This is a diagnostic,
        # not an independent proof, and cannot fill or select an unknown lineup.
        compared = agreed = 0
        id_by_name = {key(p["name"]): p["player_id"] for p in team["players"]}
        for row in raw:
            t = elapsed(row.get("period"), row.get("clock"))
            if t is None:
                continue
            lineup = [
                id_by_name.get(
                    key(row.get(f"{side}_{i}_clean_name") or row.get(f"{side}_{i}"))
                )
                for i in range(1, 6)
            ]
            if None in lineup or len(set(lineup)) != 5:
                continue
            candidates = [
                s
                for s in team["intervals"]
                if s["period"] == row["period"]
                and s["start_seconds"] <= t <= s["end_seconds"]
                and s["lineup_unique"]
            ]
            if not candidates:
                continue
            compared += 1
            agreed += any(set(s["player_ids"]) == set(lineup) for s in candidates)
        team["provider_snapshot_comparison"] = {
            "compared_rows": compared,
            "agreed_rows": agreed,
            "used_to_select_lineup": False,
        }
        team["identified_seconds"] = sum(
            s["duration_seconds"]
            for s in team["intervals"]
            if s["lineup_unique"] and s["identity_complete"]
        )
        team["reliable_seconds"] = sum(
            s["duration_seconds"]
            for s in team["intervals"]
            if s["eligible_for_lineup_features"]
        )
        stints = _merge(team["intervals"])
        result["stints"].extend(stints)
        team.pop("intervals")
        result["teams"].append(team)
    # Join team intervals only where both sides exist; preserve ambiguous gaps.
    if len(result["teams"]) == 2 and all(t["available"] for t in result["teams"]):
        for period in periods:
            ss = [s for s in result["stints"] if s["period"] == period]
            times = sorted(
                {x for s in ss for x in [s["start_seconds"], s["end_seconds"]]}
            )
            for start, end in zip(times, times[1:]):
                pair = {
                    side: next(
                        s
                        for s in ss
                        if s["side"] == side
                        and s["start_seconds"] <= start
                        and s["end_seconds"] >= end
                    )
                    for side in ["home", "away"]
                }
                result["joint_stints"].append(
                    {
                        "period": period,
                        "start_seconds": start,
                        "end_seconds": end,
                        "duration_seconds": end - start,
                        "home_player_ids": pair["home"]["player_ids"],
                        "away_player_ids": pair["away"]["player_ids"],
                        "eligible_for_lineup_features": all(
                            s["eligible_for_lineup_features"] for s in pair.values()
                        ),
                        "both_lineups_identified": all(
                            s["lineup_unique"] and s["identity_complete"]
                            for s in pair.values()
                        ),
                    }
                )
    result["joint_identified_seconds"] = sum(
        s["duration_seconds"]
        for s in result["joint_stints"]
        if s["both_lineups_identified"]
    )
    result["joint_reliable_seconds"] = sum(
        s["duration_seconds"]
        for s in result["joint_stints"]
        if s["eligible_for_lineup_features"]
    )
    result["has_reliable_stretches"] = result["joint_reliable_seconds"] > 0
    return result
