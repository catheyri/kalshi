"""Separate-process adapters; the frozen engines use conflicting module names."""

from collections import Counter
import signal
import sys
import traceback

from common import ROOT, save

LANE = None
CHECK = None
LABEL = None


def initialize(lane):
    global LANE, CHECK, LABEL
    LANE = lane
    sys.path.insert(0, str(ROOT / ("possession" if lane == "pace" else "lineups")))
    from validate import check_game

    CHECK = check_game
    if lane == "pace":
        from approximate.pipeline import label_game

        LABEL = label_game


def ident(value):
    return str(value) if value is not None else None


def identity_check(tables, schedule):
    """Gate only the affected lane; a missing player box cannot invalidate pace."""
    issues = []
    expected = {ident(schedule.get(s + "_id")) for s in ["home", "away"]}
    if len(expected) != 2 or None in expected:
        issues.append({"code": "invalid_schedule_team_identity", "scope": "both"})
    raw = tables.get("ncaa_pbp", [])
    if raw:
        if len({r.get("contest_id") for r in raw}) != 1:
            issues.append({"code": "multiple_ncaa_contests", "scope": "both"})
        for side in ["home", "away"]:
            ids = {ident(r.get(side + "_espn_team_id")) for r in raw} - {None}
            names = {r.get(side) for r in raw} - {None}
            if len(ids) > 1 or len(names) != 1 or ids - expected:
                issues.append(
                    {
                        "code": "ncaa_schedule_team_identity_conflict",
                        "scope": "both",
                        "source_side": side,
                    }
                )
        if raw[0].get("home_espn_team_id") is not None and raw[0].get(
            "home_espn_team_id"
        ) == raw[0].get("away_espn_team_id"):
            issues.append({"code": "duplicate_ncaa_team_identity", "scope": "both"})
    boxes = tables.get("espn_team_box", [])
    if boxes and (len(boxes) != 2 or {ident(b["team_id"]) for b in boxes} != expected):
        issues.append({"code": "team_box_schedule_identity_conflict", "scope": "pace"})
    players = tables.get("player_boxes", [])
    if players:
        if {ident(p["team_id"]) for p in players} != expected:
            issues.append(
                {
                    "code": "player_box_schedule_team_identity_conflict",
                    "scope": "lineups",
                }
            )
        if len({ident(p["athlete_id"]) for p in players}) != len(players):
            issues.append({"code": "duplicate_player_box_identity", "scope": "lineups"})
    return issues


def unavailable_pace(reason, issues=()):
    return {
        "tier": "unavailable",
        "usable_for_pace": False,
        "strict_eligible": False,
        "pace_per_40": None,
        "regulation_pace": None,
        "counts": None,
        "home_possessions": None,
        "away_possessions": None,
        "period_counts": [],
        "reliability_weight": 0.0,
        "eligible_for_possession_features": False,
        "reason": reason,
        "strict_blockers": list(issues),
    }


def pace_result(tables, schedule, floor):
    issues = identity_check(tables, schedule)
    critical = [i["code"] for i in issues if i["scope"] in ["both", "pace"]]
    if critical:
        return {
            "label": unavailable_pace("identity_conflict", critical),
            "identity_issues": issues,
        }
    reconstruction, quality = CHECK(tables)
    strict = {"reconstruction": reconstruction, "quality": quality}
    label, estimate = LABEL(
        tables["ncaa_pbp"], tables["espn_pbp"], strict, uncertainty_floor=floor
    )
    counts = label.get("counts") or {}
    mapping = {
        ident(t["espn_team_id"]): t["name"] for t in quality.get("teams", {}).values()
    }
    for side in ["home", "away"]:
        name = mapping.get(ident(schedule[side + "_id"]))
        label[side + "_possessions"] = counts.get(name)
    periods = []
    source_order = [reconstruction.get("home"), reconstruction.get("away")]
    for period, values in zip(
        reconstruction.get("periods", []), label.get("period_counts") or []
    ):
        source = values if isinstance(values, dict) else dict(zip(source_order, values))
        periods.append(
            {
                "period": period,
                **{
                    s
                    + "_possessions": source.get(
                        mapping.get(ident(schedule[s + "_id"]))
                    )
                    for s in ["home", "away"]
                },
            }
        )
    label["period_counts"] = periods
    regulation = [p for p in periods if p["period"] <= 2]
    label["regulation_pace"] = (
        sum(p["home_possessions"] + p["away_possessions"] for p in regulation) / 2
        if len(regulation) == 2
        and all(
            p[s + "_possessions"] is not None
            for p in regulation
            for s in ["home", "away"]
        )
        else None
    )
    label["source_home_away_reversed"] = quality.get("source_home_away_reversed")
    label["special_foul_game"] = quality.get("special_foul_game", False)
    label["game_minutes"] = reconstruction.get("game_minutes")
    if label["usable_for_pace"]:
        assert (
            label["home_possessions"] is not None
            and label["away_possessions"] is not None
        )
        assert (
            abs(
                (label["home_possessions"] + label["away_possessions"])
                / 2
                * 40
                / label["game_minutes"]
                - label["pace_per_40"]
            )
            < 1e-8
        )
    return {
        "label": label,
        "strict": strict,
        "estimate": estimate,
        "identity_issues": issues,
    }


def canonicalize_lineups(result, schedule):
    side_by_id = {ident(schedule[s + "_id"]): s for s in ["home", "away"]}
    source_teams = {t["side"]: t for t in result.get("teams", [])}
    reversed_sides = (
        len(source_teams) == 2
        and side_by_id.get(source_teams["home"]["team_id"]) == "away"
    )
    for t in result.get("teams", []):
        t["source_side"] = t["side"]
        t["side"] = side_by_id.get(t["team_id"])
        assert t["side"] is not None
    for s in result.get("stints", []):
        s["source_side"] = s["side"]
        s["side"] = side_by_id[s["team_id"]]
    for s in result.get("joint_stints", []):
        if reversed_sides:
            s["home_player_ids"], s["away_player_ids"] = (
                s["away_player_ids"],
                s["home_player_ids"],
            )
        s["home_team_id"] = ident(schedule["home_id"])
        s["away_team_id"] = ident(schedule["away_id"])
    result["source_home_away_reversed"] = reversed_sides
    return result


def lineup_result(tables, schedule):
    # Missing native IDs are not a shared player called "None". Preserve these
    # reference rows separately; any actual actors still enter the frozen solver
    # as unmapped identities, quarantining only stretches that need them.
    unresolved_boxes = [
        p for p in tables["player_boxes"] if p.get("athlete_id") is None
    ]
    tables = {
        **tables,
        "player_boxes": [
            p for p in tables["player_boxes"] if p.get("athlete_id") is not None
        ],
    }
    issues = identity_check(tables, schedule)
    if unresolved_boxes:
        issues.append(
            {
                "code": "missing_player_box_native_id",
                "scope": "reference_only",
                "rows": len(unresolved_boxes),
            }
        )
    critical = [i["code"] for i in issues if i["scope"] in ["both", "lineups"]]
    if critical:
        return {
            "result": {
                "teams": [],
                "stints": [],
                "joint_stints": [],
                "issues": critical,
                "joint_identified_seconds": 0,
                "joint_reliable_seconds": 0,
            },
            "identity_issues": issues,
            "unresolved_player_box_rows": unresolved_boxes,
        }
    result = CHECK(
        tables["ncaa_pbp"], tables["player_boxes"], schedule, tables["espn_pbp"]
    )
    canonicalize_lineups(result, schedule)
    return {
        "result": result,
        "identity_issues": issues,
        "unresolved_player_box_rows": unresolved_boxes,
    }


def timed_out(signum, frame):
    raise TimeoutError("Per-game computation exceeded 120 seconds")


def process(task):
    game, tables, destination, floor = task
    schedule = tables["espn_schedule"][0]
    result = {
        "game_id": game["game_id"],
        "season": game["season"],
        "lane": LANE,
        "source_rows": {k: len(v) for k, v in tables.items()},
        "processing_error": None,
    }
    signal.signal(signal.SIGALRM, timed_out)
    signal.alarm(120)
    try:
        result.update(
            pace_result(tables, schedule, floor)
            if LANE == "pace"
            else lineup_result(tables, schedule)
        )
    except Exception as exc:
        result["processing_error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        if LANE == "pace":
            result["label"] = unavailable_pace("processing_error:" + type(exc).__name__)
        else:
            result["result"] = {
                "teams": [],
                "stints": [],
                "joint_stints": [],
                "issues": ["processing_error:" + type(exc).__name__],
                "joint_reliable_seconds": 0,
                "joint_identified_seconds": 0,
            }
    finally:
        signal.alarm(0)
    save(destination, result, compressed=True)
    return {
        "game_id": game["game_id"],
        "error": result["processing_error"],
        "tier": result.get("label", {}).get("tier"),
        "reliable_seconds": result.get("result", {}).get("joint_reliable_seconds", 0),
    }
