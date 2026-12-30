"""Read the frozen dataset without changing the possession or lineup pipeline."""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_DATA = ROOT / "data/dataset/v1"
EPOCH = date(1970, 1, 1)


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def read_rows(c, query):
    q = c.execute(query)
    return [dict(zip([d[0] for d in q.description], r)) for r in q.fetchall()]


def utc_day(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("A timezone-aware schedule timestamp is required")
    return (value.astimezone(timezone.utc).date() - EPOCH).days


def assemble(games, teams, periods):
    """Retain every game and explicit exclusion reasons; joins use canonical IDs."""
    if len({g["game_id"] for g in games}) != len(games):
        raise ValueError("Duplicate game identity")
    team_map = {}
    for t in teams:
        key = (t["game_id"], t["team_id"])
        if key in team_map:
            raise ValueError("Duplicate team-game identity")
        team_map[key] = t
    period_map = defaultdict(list)
    seen = set()
    for p in periods:
        key = (p["game_id"], p["team_id"], p["period"])
        if key in seen:
            raise ValueError("Duplicate period-team identity")
        seen.add(key)
        period_map[key[:2]].append(p)
    output = []
    for g in games:
        if g["home_team_id"] == g["away_team_id"]:
            raise ValueError("Self matchup")
        day = utc_day(g["start_time_utc"]) if g["start_time_valid"] else None
        row = {
            "game_id": g["game_id"],
            "season": g["season"],
            "day": day,
            "home_id": g["home_team_id"],
            "away_id": g["away_team_id"],
            "home_name": g["home_team_name"],
            "away_name": g["away_team_name"],
            "neutral": float(bool(g["neutral_site"])),
            "conference": float(
                g["home_conference_id"] is not None
                and g["home_conference_id"] == g["away_conference_id"]
            ),
            "in_scope": g["home_conference_id"] is not None
            and g["away_conference_id"] is not None,
            "tier": g["pace_tier"],
            "weight": g["reliability_weight"],
            "overtime": g["overtime"],
            "special_foul_game": g["special_foul_game"],
            "lineup_has_reliable_stretches": g["lineup_has_reliable_stretches"],
            "reasons": [],
        }
        if day is None:
            row["reasons"].append("invalid_start_time")
        nov1 = (date(g["season"] - 1, 11, 1) - EPOCH).days
        row["season_progress"] = (
            min(1.5, max(0, (day - nov1) / 120)) if day is not None else 0.0
        )
        if not g["usable_for_pace"] or g["pace_tier"] not in {"strict", "estimated"}:
            row["reasons"].append("unavailable_possession_count")
        for side, other in [("home", "away"), ("away", "home")]:
            key = (g["game_id"], g[side + "_team_id"])
            t = team_map.get(key)
            if (
                t is None
                or t["side"] != side
                or t["opponent_team_id"] != g[other + "_team_id"]
            ):
                raise ValueError(f"Canonical team identity mismatch: {key}")
            if t["season"] != g["season"]:
                raise ValueError(f"Season identity mismatch: {key}")
            if not t["box_identity_verified"] or not t["box_score_matches_schedule"]:
                row["reasons"].append(side + "_box_identity_or_score")
            ps = period_map[key]
            reg = sorted(
                (p for p in ps if p["period"] in (1, 2)), key=lambda p: p["period"]
            )
            valid_score = (
                len(reg) == 2
                and all(p["points"] is not None for p in reg)
                and all(p["period_points_reconcile_to_final"] for p in ps)
            )
            score = sum(p["points"] for p in reg) if valid_score else None
            if (
                score is None
                or score != g[side + "_regulation_score"]
                or score != t["regulation_points"]
            ):
                row["reasons"].append(side + "_regulation_score")
            row[side + "_points"] = score
            valid_count = len(reg) == 2 and all(
                p["count_eligible"]
                and p["possessions"] is not None
                and math.isfinite(p["possessions"])
                and p["possessions"] > 0
                for p in reg
            )
            count = sum(p["possessions"] for p in reg) if valid_count else None
            row[side + "_possessions"] = count
            if not valid_count:
                row["reasons"].append(side + "_regulation_exposure")
            if any(p["season"] != g["season"] or p["side"] != side for p in ps):
                raise ValueError(f"Period identity mismatch: {key}")
        if not row["reasons"]:
            mean_count = (row["home_possessions"] + row["away_possessions"]) / 2
            if abs(mean_count - g["regulation_pace"]) > 1e-9:
                raise ValueError("Regulation exposures do not reproduce certified pace")
            if not 0 < row["weight"] <= 1:
                raise ValueError("Invalid training reliability weight")
        row["eligible"] = not row["reasons"]
        output.append(row)
    return sorted(output, key=lambda g: (g["season"], g["day"] or -1, g["game_id"]))


def coverage(games):
    def counts(group):
        usable = [g for g in group if g["eligible"]]
        return {
            "scheduled_games": len(group),
            "usable_games": len(usable),
            "usable_fraction": len(usable) / len(group) if group else None,
            "usable_by_tier": dict(Counter(g["tier"] for g in usable)),
            "exclusion_reasons": dict(Counter(r for g in group for r in g["reasons"])),
            "usable_without_reliable_lineups": sum(
                not g["lineup_has_reliable_stretches"] for g in usable
            ),
            "usable_overtime_games": sum(g["overtime"] for g in usable),
        }

    return {
        "all_schedule": counts(games),
        "inferred_di": counts([g for g in games if g["in_scope"]]),
        "by_season": {
            str(s): counts([g for g in games if g["season"] == s and g["in_scope"]])
            for s in sorted({g["season"] for g in games})
        },
        "outside_inferred_di": sum(not g["in_scope"] for g in games),
        "membership_caveat": "Conference affiliation is a proxy; unknown membership is not labeled non-DI.",
    }


def load(data_dir=DEFAULT_DATA):
    data_dir = Path(data_dir)
    paths = {
        name: data_dir / "tables" / (name + ".parquet")
        for name in ["games", "game_teams", "period_teams"]
    }
    hashes = {name: sha(path) for name, path in paths.items()}
    inventory = json.loads((data_dir / "table_manifest.json").read_text())
    for name, digest in hashes.items():
        if digest != inventory["tables/" + name + ".parquet"]["sha256"]:
            raise ValueError("Frozen dataset table hash mismatch: " + name)
    c = duckdb.connect()
    tables = {}
    for name, path in paths.items():
        c.read_parquet(str(path)).create_view(name)
        tables[name] = read_rows(c, f"SELECT * FROM {name}")
    c.close()
    games = assemble(tables["games"], tables["game_teams"], tables["period_teams"])
    if hashes != {name: sha(path) for name, path in paths.items()}:
        raise ValueError("Source tables changed during read")
    return games, {"table_sha256": hashes, "coverage": coverage(games)}
