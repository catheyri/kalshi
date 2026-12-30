"""Build the complete schedule backbone, source inventory and identity tables."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from common import (
    DEFAULT_OUTPUT,
    SEASONS,
    connection,
    fingerprints,
    literal,
    rows,
    save,
    sha,
)


def period_scores(value, periods, final):
    if value is None:
        return None
    try:
        numbers = [
            float(v) for v in re.findall(r"['\"]value['\"]\s*:\s*([0-9.]+)", str(value))
        ]
        if (
            len(numbers) != periods
            or any(not v.is_integer() for v in numbers)
            or sum(numbers) != final
        ):
            return None
        return [int(v) for v in numbers]
    except (ValueError, TypeError):
        return None


def export_query(c, out, name, query):
    c.execute(
        f"copy ({query}) to {literal(out / (name + '.parquet'))} (format parquet, compression zstd)"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output.resolve()
    if (out / "run_manifest.json").exists():
        raise ValueError(
            "Build already initialized; run build.py to resume or use another output directory"
        )
    out.mkdir(parents=True, exist_ok=True)
    fingerprint = fingerprints()
    c = connection()
    c.execute(
        "create temp table completed as select * from espn_schedule where status_type_completed and season in (2024,2025,2026)"
    )
    duplicates = rows(
        c,
        "select season,game_id,count(*) rows from completed group by 1,2 having count(*)>1",
    )
    if duplicates:
        save(out / "schedule_duplicate_conflicts.json", duplicates)
        raise ValueError(
            "Ambiguous completed schedule; do not silently choose a duplicate"
        )
    c.execute(
        """create temp table appearances as
        select season,cast(game_id as varchar) game_id,cast(home_id as varchar) team_id,
               cast(away_id as varchar) opponent_team_id,home_display_name team_name,
               home_conference_id conference_id,'home' side from completed
        union all select season,cast(game_id as varchar),cast(away_id as varchar),
               cast(home_id as varchar),away_display_name,away_conference_id,'away' from completed"""
    )
    c.execute(
        """create temp table team_seasons as
        select season,team_id,list(distinct team_name order by team_name) names,
          count(distinct game_id) games,count(distinct conference_id) conference_count,
          list(distinct conference_id order by conference_id) filter(where conference_id is not null) conference_ids,
          case when count(distinct conference_id)=1 then 'division_i_inferred_from_conference'
               when count(distinct conference_id)>1 then 'conflicting_affiliation'
               else 'unknown_division' end division_status,
          false official_membership_verified
        from appearances group by 1,2"""
    )
    c.execute(
        """create temp table conference_labels as select season,groups_id conference_id,
        list(distinct groups_name order by groups_name) source_labels from completed
        where groups_id is not null and groups_name is not null group by 1,2"""
    )
    c.execute(
        """create temp table team_crosswalk as
        with links as (select season,home_ncaa_team_id ncaa_team_id,home_espn_team_id espn_team_id,
                      contest_id,home source_name from ncaa_pbp
          union all select season,away_ncaa_team_id,away_espn_team_id,contest_id,away from ncaa_pbp)
        select season,cast(ncaa_team_id as varchar) ncaa_team_id,
          list(distinct cast(espn_team_id as varchar) order by cast(espn_team_id as varchar)) filter(where espn_team_id is not null) espn_team_ids,
          list(distinct source_name order by source_name) source_names,
          count(distinct contest_id) contests,count(distinct espn_team_id)>1 identity_conflict
        from links where ncaa_team_id is not null group by 1,2"""
    )
    c.execute(
        """create temp table player_seasons as
        select season,cast(athlete_id as varchar) player_id,
          list(distinct athlete_display_name order by athlete_display_name) source_names,
          list(distinct cast(team_id as varchar) order by cast(team_id as varchar)) team_ids,
          count(distinct game_id) games,count(distinct team_id)>1 multiple_teams_observed,
          count(distinct athlete_display_name)>1 name_variants_observed
        from player_boxes where athlete_id is not null group by 1,2"""
    )
    c.execute(
        """create temp table player_team_seasons as
        select season,cast(athlete_id as varchar) player_id,cast(team_id as varchar) team_id,
          list(distinct athlete_display_name order by athlete_display_name) source_names,
          min(game_date) first_observed_game_date,max(game_date) last_observed_game_date,
          count(distinct game_id) games,sum(case when not did_not_play then 1 else 0 end) not_dnp_rows
        from player_boxes where athlete_id is not null group by 1,2,3"""
    )
    c.execute(
        """create temp table player_identity_flags as
        select season,cast(game_id as varchar) game_id,cast(athlete_id as varchar) player_id,
          count(*) rows,count(distinct team_id) teams,list(distinct athlete_display_name) names
        from player_boxes where athlete_id is not null group by 1,2,3 having count(*)>1 or count(distinct team_id)>1"""
    )
    source_counts = {}
    unmatched = []
    for name in ["ncaa_pbp", "espn_pbp", "espn_team_box", "player_boxes"]:
        key = "espn_game_id" if name.startswith("ncaa") else "game_id"
        counts = rows(
            c,
            f"select season,cast({key} as varchar) game_id,count(*) rows from {name} group by 1,2",
        )
        source_counts[name] = {(r["season"], r["game_id"]): r["rows"] for r in counts}
        unmatched.extend(
            {"dataset": name, **r}
            for r in rows(
                c,
                f"select p.season,cast(p.{key} as varchar) game_id,count(*) rows from {name} p left join completed s on p.season=s.season and p.{key}=s.game_id where s.game_id is null group by 1,2",
            )
        )
    teams = {
        (r["season"], r["team_id"]): r for r in rows(c, "select * from team_seasons")
    }
    games = []
    for s in rows(c, "select * from completed order by season,date,game_id"):
        gid, season = str(s["game_id"]), s["season"]
        periods = int(s["status_period"]) if s["status_period"] is not None else None
        game = {
            "game_id": gid,
            "season": season,
            "game_date": str(s["game_date"]),
            "start_time_utc": s["date"],
            "start_time_valid": s["time_valid"],
            "neutral_site": s["neutral_site"],
            "venue_id": str(s["venue_id"]) if s["venue_id"] is not None else None,
            "venue_name": s["venue_full_name"],
            "season_type": s["season_type"],
            "status_period": periods,
            "game_seconds": 2400 + max(0, periods - 2) * 300
            if periods and periods >= 2
            else None,
            "overtime": periods > 2 if periods else None,
            "completed": True,
            "retrospective_only": True,
            "official_division_membership_verified": False,
        }
        for side in ["home", "away"]:
            tid = str(s[side + "_id"])
            team = teams[(season, tid)]
            game.update(
                {
                    side + "_team_id": tid,
                    side + "_team_name": s[side + "_display_name"],
                    side + "_score": s[side + "_score"],
                    side + "_conference_id": s[side + "_conference_id"],
                    side + "_division_status": team["division_status"],
                }
            )
            scores = period_scores(s[side + "_linescores"], periods, s[side + "_score"])
            game[side + "_period_scores"] = scores
            game[side + "_regulation_score"] = (
                sum(scores[:2]) if scores and len(scores) >= 2 else None
            )
        game["division_stratum"] = (
            "both_conference_affiliated"
            if all(
                game[s + "_division_status"] == "division_i_inferred_from_conference"
                for s in ["home", "away"]
            )
            else "unknown_or_conflicting_affiliation"
        )
        for name, counts in source_counts.items():
            game[name + "_rows"] = counts.get((season, gid), 0)
        games.append(game)
    save(
        out / "selection.json",
        [{"game_id": g["game_id"], "season": g["season"]} for g in games],
    )
    save(out / "base_games.json", games)
    c.read_json(str(out / "base_games.json"), format="array").create_view("base_games")
    for name in [
        "base_games",
        "team_seasons",
        "conference_labels",
        "team_crosswalk",
        "player_seasons",
        "player_team_seasons",
        "player_identity_flags",
    ]:
        export_query(c, out, name, "select * from " + name)
    export_query(
        c,
        out,
        "schedule_not_completed",
        "select season,cast(game_id as varchar) game_id,date,home_display_name,away_display_name,status_type_name from espn_schedule where not coalesce(status_type_completed,false)",
    )
    export_query(
        c,
        out,
        "unresolved_player_boxes",
        "select * from player_boxes where athlete_id is null",
    )
    save(out / "unmatched_source_games.json", unmatched)
    identity = {
        "team_crosswalk_conflicts": rows(
            c, "select * from team_crosswalk where identity_conflict"
        ),
        "team_season_affiliation_conflicts": rows(
            c, "select * from team_seasons where conference_count>1"
        ),
        "duplicate_player_game_identities": rows(
            c, "select * from player_identity_flags"
        ),
        "missing_player_native_ids": rows(
            c,
            "select season,count(*) rows,count(distinct game_id) games from player_boxes where athlete_id is null group by 1 order by 1",
        ),
        "player_season_multiple_teams": rows(
            c, "select * from player_seasons where multiple_teams_observed"
        ),
        "team_season_status_counts": rows(
            c,
            "select season,division_status,count(*) team_seasons from team_seasons group by 1,2 order by 1,2",
        ),
        "unmatched_source_game_groups": len(unmatched),
        "policy": "Native ESPN IDs remain canonical. No cross-player merging by name. Multiple teams and name variants are review flags, not proof of identity errors. Division is inferred only from observed conference affiliation; absence of affiliation stays unknown, not non-D-I. Official membership and schedules have not been independently reconciled.",
    }
    save(out / "identity_preflight.json", identity)
    assert len(games) == len({(g["season"], g["game_id"]) for g in games})
    assert fingerprints() == fingerprint
    manifest = {
        "dataset_version": "1.0.0",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "seasons": SEASONS,
        "population": "Every completed game in the pinned ESPN schedule; no conference, source, pace, or lineup-success selection",
        "games": len(games),
        "by_season": dict(Counter(g["season"] for g in games)),
        "selection_sha256": sha(out / "selection.json"),
        "base_games_sha256": sha(out / "base_games.json"),
        "fingerprints": fingerprint,
        "prepare_sha256": sha(Path(__file__)),
        "scope": "Full historical dataset build, not a fresh accuracy holdout or model-training run. Missing lanes and ambiguous stretches remain in denominator.",
        "timing": "Retrospective outcomes; no live/as-of feature certification. Per-game reconstruction timeout 120 seconds; failures retained with reasons.",
    }
    save(out / "run_manifest.json", manifest)
    print(
        json.dumps(
            {
                "games": len(games),
                "by_season": manifest["by_season"],
                "identity": identity,
            },
            default=str,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
