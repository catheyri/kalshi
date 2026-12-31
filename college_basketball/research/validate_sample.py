"""Reproducible, read-only validation of 10 randomly sampled completed games.

Uses the downloaded manifest, not mutable upstream feeds. Does not repair data.
Run with college_basketball/.venv/bin/python from any working directory.
"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random

import duckdb


ROOT = Path(__file__).resolve().parents[1]
ALLOCATION = {2024: 3, 2025: 3, 2026: 4}
SEED = 20261229
STAT_FIELDS = {
    "fga": "field_goals_attempted", "fgm": "field_goals_made",
    "tpa": "three_point_field_goals_attempted", "tpm": "three_point_field_goals_made",
    "fta": "free_throws_attempted", "ftm": "free_throws_made",
    "orb": "offensive_rebounds", "drb": "defensive_rebounds",
    "to": "total_turnovers", "ast": "assists", "blk": "blocks",
}


def rows(c, sql, params=None):
    result = c.execute(sql, params or [])
    return [dict(zip([x[0] for x in result.description], row)) for row in result.fetchall()]


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n")


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def strict_sum(values):
    values = list(values)
    return sum(values) if values and all(x is not None for x in values) else None


def points(event, source):
    # is_made_shot excludes free throws in these enriched datasets.
    made = event["event_result"] == "made" if source == "ncaa" else event["scoring_play"]
    return event["shot_value" if source == "ncaa" else "score_value"] if made else 0


def elapsed(period, clock):
    if not isinstance(period, int) or period < 1 or not isinstance(clock, str):
        return None
    try:
        minutes, seconds = clock.split(":")
        minutes, seconds = int(minutes), float(seconds)
        remaining = 60 * minutes + seconds
        length = 1200 if period <= 2 else 300
        if minutes < 0 or not 0 <= seconds < 60 or not 0 <= remaining <= length:
            return None
        start = (period - 1) * 1200 if period <= 2 else 2400 + (period - 3) * 300
        return start + length - remaining
    except (ValueError, TypeError):
        return None


def brief(event, source):
    fields = (["game_play_number", "period", "clock", "event_description", "event_team",
               "poss_num", "poss_team", "ft_trip_id", "ft_number", "ft_attempts"]
              if source == "ncaa" else
              ["game_play_number", "id", "period_number", "clock_display_value", "text",
               "team_id", "possession_number", "offense_team_id", "ft_trip_id"])
    return {k: event.get(k) for k in fields}


def stream_checks(events, source):
    period, clock, team, poss, offense = (
        ("period", "clock", "event_team", "poss_num", "poss_team") if source == "ncaa" else
        ("period_number", "clock_display_value", "team_id", "possession_number", "offense_team_id"))
    times = [elapsed(e[period], e[clock]) for e in events]
    score_keys = [s + ("_running_score" if source == "ncaa" else "_score") for s in ["home", "away"]]
    delta_mismatches = []
    previous_scores = [0, 0]
    for event in events:
        current_scores = [event[k] for k in score_keys]
        if all(v is not None for v in current_scores + previous_scores):
            observed = [b - a for a, b in zip(previous_scores, current_scores)]
            expected = [points(event, source) if event[team] == event[s if source == "ncaa" else s + "_team_id"] else 0 for s in ["home", "away"]]
            if observed != expected:
                delta_mismatches.append({"event": brief(event, source), "score_change_home_away": observed,
                                         "event_points_home_away": expected})
        previous_scores = current_scores
    regression = []
    for previous, current in zip(events, events[1:]):
        if any(previous[k] is not None and current[k] is not None and current[k] < previous[k] for k in score_keys):
            regression.append(brief(current, source))
    trips = defaultdict(list)
    for event in events:
        if event.get("is_free_throw") and event.get("ft_trip_id") is not None:
            trips[(event[period], event[team], event["ft_trip_id"])].append(event)
    split_trips = [v for v in trips.values() if len({e[poss] for e in v if e[poss] is not None}) > 1]
    return {
        "rows": len(events),
        "duplicate_play_numbers": len(events) - len({e["game_play_number"] for e in events}),
        "duplicate_full_rows": len(events) - len({json.dumps(e, sort_keys=True, default=str) for e in events}),
        "duplicate_source_ids": (len(events) - len({e["id"] for e in events})) if source == "espn" else None,
        "invalid_or_missing_clocks": sum(t is None for t in times),
        "backward_clock_steps": sum(a is not None and b is not None and b < a for a, b in zip(times, times[1:])),
        "missing_fields": {k: sum(e[k] is None for e in events) for k in [period, clock, team, poss, offense, *score_keys]},
        "periods": sorted({e[period] for e in events if e[period] is not None}),
        "final_clock": events[-1][clock],
        "score_regressions": regression,
        "scoring_without_possession": [brief(e, source) for e in events if points(e, source) and (e[poss] is None or e[offense] is None)],
        "scoring_for_other_possession_team": [brief(e, source) for e in events if points(e, source) and e[team] != e[offense]],
        "missing_scoring_value": sum(points(e, source) is None for e in events),
        "zero_or_invalid_scoring_value": sum((e["event_result"] == "made" if source == "ncaa" else e["scoring_play"]) and points(e, source) not in [1, 2, 3] for e in events),
        "score_change_vs_event_mismatches": delta_mismatches,
        "missing_event_text": sum(not e["event_description" if source == "ncaa" else "text"] for e in events),
        "field_goals_missing_shot_value": sum(bool(e["is_field_goal"]) and e["shot_value"] is None for e in events),
        "split_free_throw_trips": [[brief(e, source) for e in trip] for trip in split_trips],
        "order_repaired_rows": sum(bool(e.get("order_repair")) for e in events),
        "score_sources": dict(Counter(e.get("score_source") for e in events)),
    }


def event_stats(events, source):
    made = lambda e: (e["event_result"] == "made") if source == "ncaa" else bool(e["scoring_play"])
    missing_shot_value = any(e["is_field_goal"] and e["shot_value"] is None for e in events)
    return {
        "fga": sum(bool(e["is_field_goal"]) for e in events),
        "fgm": sum(bool(e["is_field_goal"]) and made(e) for e in events),
        "tpa": None if missing_shot_value else sum(bool(e["is_field_goal"]) and e["shot_value"] == 3 for e in events),
        "tpm": None if missing_shot_value else sum(bool(e["is_field_goal"]) and e["shot_value"] == 3 and made(e) for e in events),
        "fta": sum(bool(e["is_free_throw"]) for e in events),
        "ftm": sum(bool(e["is_free_throw"]) and made(e) for e in events),
        "to": sum(bool(e["is_turnover"]) for e in events),
    }


def audit_game(game, tables):
    result = {**game, "source_rows": {k: len(v) for k, v in tables.items()}}
    required = ["ncaa_pbp", "ncaa_possessions", "ncaa_team_box", "ncaa_schedule",
                "espn_pbp", "espn_team_box", "espn_schedule"]
    if any(not tables.get(k) for k in required):
        return {**result, "status": "incomplete", "missing_sources": [k for k in required if not tables.get(k)]}
    n = sorted(tables["ncaa_pbp"], key=lambda e: e["game_play_number"])
    e = sorted(tables["espn_pbp"], key=lambda e: e["game_play_number"])
    p = sorted(tables["ncaa_possessions"], key=lambda e: e["poss_num"])
    if (len(tables["espn_team_box"]) != 2 or len(tables["ncaa_team_box"]) != 2
            or len(tables["espn_schedule"]) != 1 or len(tables["ncaa_schedule"]) != 1
            or len({x["contest_id"] for x in n}) != 1):
        return {**result, "status": "ambiguous_mapping"}
    result["contest_id"] = n[0]["contest_id"]
    result["ncaa"] = stream_checks(n, "ncaa")
    result["espn"] = stream_checks(e, "espn")
    for mismatch in result["espn"]["score_change_vs_event_mismatches"]:
        event = mismatch["event"]
        event_time = elapsed(event["period_number"], event["clock_display_value"])
        mismatch["ncaa_events_at_same_time"] = [brief(x, "ncaa") for x in n
            if event_time is not None and elapsed(x["period"], x["clock"]) == event_time]
    result["ncaa"].update({
        "score_rebuilt_flag_rows": sum(bool(x["score_rebuilt_flag"]) for x in n),
        "score_rebuilt_examples": [{**brief(x, "ncaa"), **{k: x[k] for k in
            ["home_score", "away_score", "home_running_score", "away_running_score"]}}
            for x in n if x["score_rebuilt_flag"]],
        "lineup_statuses": dict(Counter(x["status"] for x in n)),
        "rows_with_missing_lineup_names": sum(any(not x[f"{s}_{i}"] for s in ["home", "away"] for i in range(1, 6)) for x in n),
        "rows_with_duplicate_lineup_names": sum(any(len({x[f"{s}_{i}"] for i in range(1, 6)}) != 5 for s in ["home", "away"]) for x in n),
        "rows_with_missing_lineup_player_ids": sum(any(not x[f"{s}_{i}_player_id"] for s in ["home", "away"] for i in range(1, 6)) for x in n),
        "missing_event_team_espn_ids": sum(x["event_team_espn_team_id"] is None for x in n),
        "named_player_events_missing_player_id": sum(bool(x["player_1"]) and x["player_1"].upper() != "TEAM" and x["player_1_id"] is None for x in n),
        "missing_lineup_name_examples": [{"game_play_number": x["game_play_number"], "period": x["period"], "clock": x["clock"],
            "names": [x[f"{s}_{i}"] for s in ["home", "away"] for i in range(1, 6)]}
            for x in n if any(not x[f"{s}_{i}"] for s in ["home", "away"] for i in range(1, 6))][:3],
        "game_seconds_disagree_with_clock": sum(x["game_seconds"] != elapsed(x["period"], x["clock"]) for x in n),
    })
    result["teams"] = {}
    for side in ["home", "away"]:
        box = next(b for b in tables["espn_team_box"] if b["team_home_away"] == side)
        team = n[0][side]
        ncaa_box = next(b for b in tables["ncaa_team_box"] if b["team"] == team)
        en = [x for x in n if x["event_team"] == team]
        ee = [x for x in e if x["team_id"] == box["team_id"]]
        pp = [x for x in p if x["poss_team"] == team]
        possession_groups = defaultdict(list)
        for x in ee:
            possession_groups[x["possession_number"]].append(points(x, "espn"))
        scores = {
            "espn_box": box["team_score"],
            "espn_box_shot_arithmetic": 2 * box["field_goals_made"] + box["three_point_field_goals_made"] + box["free_throws_made"],
            "espn_schedule": int(tables["espn_schedule"][0][side + "_score"]),
            "ncaa_schedule": tables["ncaa_schedule"][0][side + "_score"],
            "ncaa_derived_box": ncaa_box["pts"],
            "ncaa_possessions_by_owner": strict_sum(x["pts"] for x in pp),
            "ncaa_made_events_by_scoring_team": strict_sum(points(x, "ncaa") for x in en),
            "ncaa_final_running_score": n[-1][side + "_running_score"],
            "espn_made_events_by_scoring_team": strict_sum(points(x, "espn") for x in ee),
            "espn_possessions_by_scoring_team": strict_sum(strict_sum(v) for k, v in possession_groups.items() if k is not None),
            "espn_events_by_possession_owner": strict_sum(points(x, "espn") for x in e if x["offense_team_id"] == box["team_id"] and x["possession_number"] is not None),
            "espn_final_running_score": e[-1][side + "_score"],
        }
        stat_differences = []
        unavailable_stats = []
        for label, stats in [("ncaa_derived_box", ncaa_box), ("ncaa_events", event_stats(en, "ncaa")), ("espn_events", event_stats(ee, "espn"))]:
            for key, value in stats.items():
                if key in STAT_FIELDS and (value is None or box[STAT_FIELDS[key]] is None):
                    unavailable_stats.append({"source": label, "stat": key})
                elif key in STAT_FIELDS and value != box[STAT_FIELDS[key]]:
                    stat_differences.append({"source": label, "stat": key, "value": value, "espn_box": box[STAT_FIELDS[key]]})
        nc = len(pp)
        ec = len({x["possession_number"] for x in e if x["offense_team_id"] == box["team_id"] and x["possession_number"] is not None})
        result["teams"][side] = {
            "name": box["team_display_name"], "ncaa_name": team, "espn_team_id": box["team_id"],
            "ncaa_espn_team_id": n[0][side + "_espn_team_id"],
            "scores": scores, "all_scores_match": all(v == box["team_score"] for v in scores.values()),
            "stat_differences": stat_differences,
            "unavailable_stat_comparisons": unavailable_stats,
            "ncaa_possessions": nc, "espn_possessions": ec,
            "ncaa_box_o_poss": ncaa_box["o_poss"],
            "box_possession_estimate": box["field_goals_attempted"] - box["offensive_rebounds"] + box["total_turnovers"] + .475 * box["free_throws_attempted"],
        }
    grouped = defaultdict(list)
    for x in n:
        grouped[x["poss_num"]].append(x)
    mismatches = []
    for x in p:
        events = grouped.get(x["poss_num"], [])
        total = strict_sum(points(y, "ncaa") for y in events)
        if total != x["pts"] or any(y["poss_team"] != x["poss_team"] for y in events):
            mismatches.append({"poss_num": x["poss_num"], "table_pts": x["pts"], "event_pts": total})
    same_team = [(a, b) for a, b in zip(p, p[1:]) if a["period"] == b["period"] and a["poss_team"] == b["poss_team"]]
    game_seconds = 2400 + 300 * max(0, max(x["period"] for x in n) - 2)
    result["possessions"] = {
        "duplicate_keys": len(p) - len({x["poss_num"] for x in p}),
        "missing_pbp_keys": sorted(set(x["poss_num"] for x in p) - set(grouped)),
        "missing_table_keys": sorted(set(grouped) - set(x["poss_num"] for x in p)),
        "event_points_or_owner_mismatches": mismatches,
        "negative_or_missing_duration": sum(x["last_event_time"] is None or x["last_event_time"] < 0 for x in p),
        "zero_duration": sum(x["last_event_time"] == 0 for x in p),
        "max_duration_seconds": max(x["last_event_time"] for x in p if x["last_event_time"] is not None),
        "summed_duration_seconds": strict_sum(x["last_event_time"] for x in p),
        "regulation_plus_ot_seconds": game_seconds,
        "same_team_consecutive_within_period": [{"poss_nums": [a["poss_num"], b["poss_num"]], "team": a["poss_team"],
            "events": [brief(y, "ncaa") for number in [a["poss_num"], b["poss_num"]] for y in grouped[number]]} for a, b in same_team],
        "ncaa_pace_per_40": sum(t["ncaa_possessions"] for t in result["teams"].values()) / 2 * 2400 / game_seconds,
        "espn_pace_per_40": sum(t["espn_possessions"] for t in result["teams"].values()) / 2 * 2400 / game_seconds,
        "box_estimated_pace_per_40": sum(t["box_possession_estimate"] for t in result["teams"].values()) / 2 * 2400 / game_seconds,
    }
    result["status"] = "audited"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/bulk/manifest.json")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    selected = [f for f in manifest["files"] if f["season"] in ALLOCATION]
    expected = {(s, d) for s in ALLOCATION for d in
                ["ncaa_pbp", "ncaa_possessions", "ncaa_schedule", "ncaa_team_box", "espn_pbp", "espn_schedule", "espn_team_box"]}
    if {(f["season"], f["dataset"]) for f in selected} != expected:
        raise ValueError("Need all seven datasets for seasons 2024–2026")
    for f in selected:
        if f["status"] != "verified" or digest(ROOT / f["path"]) != f["sha256"]:
            raise ValueError(f"Unverified or changed input: {f['path']}")
    c = duckdb.connect(config={"threads": 2, "memory_limit": "1GB"})
    for dataset in sorted({f["dataset"] for f in selected}):
        c.read_parquet([str(ROOT / f["path"]) for f in selected if f["dataset"] == dataset], union_by_name=True).create_view(dataset)
    rng = random.Random(SEED)
    sample, population_counts = [], {}
    for season, number in ALLOCATION.items():
        population = rows(c, """SELECT season,cast(game_id AS VARCHAR) game_id,date,
            home_display_name,away_display_name FROM espn_schedule
            WHERE season=? AND try_cast(status_type_completed AS BOOLEAN) ORDER BY cast(game_id AS VARCHAR)""", [season])
        if len({x["game_id"] for x in population}) != len(population):
            raise ValueError("Duplicate schedule games would bias sampling")
        population_counts[season] = len(population)
        sample.extend(rng.sample(population, number))
    cache = ROOT / "data/validation" / f"sample_{SEED}"
    write_json(cache / "sample.json", sample)
    results = []
    for game in sample:
        tables = {}
        for dataset in sorted({f["dataset"] for f in selected} - {"ncaa_schedule"}):
            key = "espn_game_id" if dataset.startswith("ncaa") else "game_id"
            tables[dataset] = rows(c, f"SELECT * FROM {dataset} WHERE season=? AND cast({key} AS VARCHAR)=?", [game["season"], game["game_id"]])
        tables["ncaa_schedule"] = []
        for contest in sorted({x["contest_id"] for x in tables["ncaa_pbp"]}):
            tables["ncaa_schedule"] += rows(c, "SELECT * FROM ncaa_schedule WHERE season=? AND contest_id=?", [game["season"], contest])
        write_json(cache / f"{game['game_id']}.json", tables)
        results.append(audit_game(game, tables))
    c.close()
    report = {
        "audited_at_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
        "sampling": "Stratified random sample without replacement: 3/3/4 games from completed ESPN schedules for ending years 2024/2025/2026. Sorted IDs, Python random.Random(seed). No PBP-availability filter or replacements.",
        "population_counts": population_counts, "allocation": ALLOCATION,
        "manifest": str(args.manifest.resolve().relative_to(ROOT)), "manifest_sha256": digest(args.manifest),
        "inventory_path": manifest["inventory_path"],
        "inputs": [{k: f[k] for k in ["dataset", "season", "path", "sha256", "url", "asset_id"]} for f in selected],
        "limitations": ["Small sample is diagnostic, not a population error-rate estimate. No overtime games happened to be selected.",
                        "Provider-processed NCAA boxes and schedules share the event lineage; ESPN box scores provide a separate comparison, not guaranteed independent official adjudication.",
                        "Pace uses each provider's possession labels. Box estimate FGA - ORB + TO + 0.475*FTA is a heuristic, not a gold-standard count.",
                        "Clock, scoring and lineup checks cannot prove all event boundaries or substitutions are correct. No source records were changed."],
        "games": results,
    }
    output = ROOT / "research/sample_validation.json"
    write_json(output, report)
    print(json.dumps({"report": str(output), "games": len(results), "audited": sum(g["status"] == "audited" for g in results),
        "score_pass_games": sum(g["status"] == "audited" and all(t["all_scores_match"] for t in g["teams"].values()) for g in results)}, indent=2))


if __name__ == "__main__":
    main()
