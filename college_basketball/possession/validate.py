"""Validate reconstruction on frozen development or held-out game selections."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import duckdb

from reconstruct import VERSION, reconstruct

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).parent
DATASETS = ["ncaa_pbp", "ncaa_possessions", "ncaa_team_box", "espn_pbp", "espn_team_box", "espn_schedule"]
BOX_STATS = {"fga": "field_goals_attempted", "fgm": "field_goals_made", "tpa": "three_point_field_goals_attempted",
             "tpm": "three_point_field_goals_made", "fta": "free_throws_attempted", "ftm": "free_throws_made", "to": "total_turnovers"}


def read_rows(c, query, args=None):
    r = c.execute(query, args or [])
    keys = [x[0] for x in r.description]
    return [dict(zip(keys, row)) for row in r.fetchall()]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def engine_hash():
    digest = hashlib.sha256()
    for name in ["reconstruct.py", "ordering.py"]:
        digest.update(name.encode() + b"\0" + (HERE / name).read_bytes())
    return digest.hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


def match_boxes(raw, boxes):
    """Match identities independently of home/away labels at neutral sites.

    A lower-division opponent may have no crosswalk ID. If exactly one team is
    mapped unambiguously, the other box is the unique remaining opponent.
    """
    matched = {}
    for side in ["home", "away"]:
        team_id = raw[0].get(side + "_espn_team_id")
        candidates = [b for b in boxes if team_id is not None and str(b["team_id"]) == str(team_id)]
        if len(candidates) == 1:
            matched[side] = candidates[0]
    if len(matched) == 1 and len(boxes) == 2:
        side = "away" if "home" in matched else "home"
        used = next(iter(matched.values()))["team_id"]
        remaining = [b for b in boxes if b["team_id"] != used]
        if len(remaining) == 1 and raw[0].get(side + "_espn_team_id") is None:
            matched[side] = remaining[0]
    if len(matched) != 2 or matched["home"]["team_id"] == matched["away"]["team_id"]:
        return None
    return matched


def check_game(tables):
    from source_type_repairs import corroborate_untyped_fouls
    raw, type_repairs = corroborate_untyped_fouls(tables["ncaa_pbp"], tables["espn_pbp"])
    from cross_source import cross_source_penalty_clocks
    raw, cross_repairs = cross_source_penalty_clocks(raw, tables["espn_pbp"])
    cross_repairs = type_repairs + cross_repairs
    from held_awards import cross_source_held_awards
    raw, held_repairs = cross_source_held_awards(raw, tables["espn_pbp"])
    cross_repairs += held_repairs
    from event_alignment import cross_source_scoring_foul_phases
    raw, phase_repairs = cross_source_scoring_foul_phases(raw, tables["espn_pbp"])
    cross_repairs += phase_repairs
    from native_rebound_intervals import cross_source_rebound_intervals
    raw, interval_repairs = cross_source_rebound_intervals(raw, tables["espn_pbp"])
    cross_repairs += interval_repairs
    result = reconstruct(raw, tables["espn_pbp"])
    if raw and not result["boundary_eligible"]:
        from event_alignment import cross_source_event_clocks
        aligned, alignment_repairs = cross_source_event_clocks(raw, tables["espn_pbp"])
        if alignment_repairs:
            alternative = reconstruct(aligned, tables["espn_pbp"])
            conflict = result.get("count_certificate", {}).get("eligible") and result["counts"] != alternative["counts"]
            if (alternative["boundary_eligible"] or alternative.get("count_certificate", {}).get("eligible")) and not conflict:
                alternative["source_chronology_diagnostics"] = result["issues"]
                raw, result = aligned, alternative
                cross_repairs += alignment_repairs
    result["repairs"] = cross_repairs + result["repairs"]
    if cross_repairs:
        result["exact_event_order"] = False
        result["cross_source_corroborated"] = True
        if any(r["code"] not in ["cross_source_held_ball_award", "cross_source_scoring_foul_phase", "cross_source_missing_foul_type"] for r in cross_repairs):
            result["uncertain_event_clocks"] = True
    from source_normalization import canonicalize
    raw, _ = canonicalize(raw)
    blockers, teams = [], {}
    if not raw:
        return result, {"eligible_for_pace": False, "blockers": ["missing_ncaa_events"], "teams": {}}
    if len({x["contest_id"] for x in raw}) != 1:
        blockers.append("ambiguous_ncaa_game_mapping")
    if len(tables["espn_team_box"]) != 2 or len(tables["espn_schedule"]) != 1:
        return result, {"eligible_for_pace": False, "blockers": ["missing_or_ambiguous_box_or_schedule"], "teams": {}}
    schedule = tables["espn_schedule"][0]
    from reference_adapter import cached_turnover_reference
    reference_boxes, reference_corrections, reference_rejections = cached_turnover_reference(tables) if schedule.get("game_id") is not None else (tables["espn_team_box"], [], [])
    matched_boxes = match_boxes(raw, reference_boxes)
    if matched_boxes is None:
        return result, {"eligible_for_pace": False, "blockers": ["unresolved_team_identity"], "teams": {}}
    if not schedule["status_type_completed"]:
        blockers.append("game_not_completed")
    if schedule.get("status_period") is None or int(schedule["status_period"]) != max(result.get("periods") or [0]):
        blockers.append("period_count_disagreement")
    total_box_points = sum(b["team_score"] for b in matched_boxes.values())
    ncaa_points_complete = bool(tables["ncaa_possessions"]) and sum(p.get("pts") or 0 for p in tables["ncaa_possessions"]) == total_box_points
    espn_points_complete = bool(tables["espn_pbp"]) and sum(p.get("score_value") or 0 for p in tables["espn_pbp"] if p.get("scoring_play")) == total_box_points
    for side in ["home", "away"]:
        box = matched_boxes[side]
        espn_side = box["team_home_away"]
        if espn_side not in ["home", "away"] or str(schedule.get(espn_side + "_id")) != str(box["team_id"]):
            blockers.append("box_schedule_team_identity_mismatch")
        name = raw[0][side]
        rows = [x for x in raw if x["event_team"] == name]
        stats = {
            "fga": sum(x["event_type"] in {"Three Point Jumper", "Two Point Jumper", "Layup", "Dunk", "Hook", "Tip In"} for x in rows),
            "fgm": sum(x["event_type"] in {"Three Point Jumper", "Two Point Jumper", "Layup", "Dunk", "Hook", "Tip In"} and x["event_result"] == "made" for x in rows),
            "tpa": sum(x["event_type"] == "Three Point Jumper" for x in rows),
            "tpm": sum(x["event_type"] == "Three Point Jumper" and x["event_result"] == "made" for x in rows),
            "fta": sum(x["event_type"] == "Free Throw" for x in rows),
            "ftm": sum(x["event_type"] == "Free Throw" and x["event_result"] == "made" for x in rows),
            "to": sum(x["event_type"] == "Turnover" and "wrongbasket" not in (x["event_description"] or "").lower() for x in rows),
        }
        stat_errors = {k: {"events": v, "box": box[BOX_STATS[k]]} for k, v in stats.items() if v != box[BOX_STATS[k]]}
        archived_box = next(b for b in tables["espn_team_box"] if b["team_id"] == box["team_id"])
        archived_stat_errors = {k: {"events": v, "box": archived_box[BOX_STATS[k]]} for k, v in stats.items() if v != archived_box[BOX_STATS[k]]}
        rebound_errors = {}
        held_rebound_proof = any(r["code"] == "named_rebound_identifies_simultaneous_held_award" for r in result["repairs"])
        rebound_foul_proof = any(r["code"] in ["same_clock_rebound_before_nonshooting_award", "made_bonus_rebound_before_foul_award", "named_rebound_ordinary_foul_control"] for r in result["repairs"])
        held_control_proof = any(r["code"] == "named_control_held_retention_requires_stat_match" for r in result["repairs"])
        native_rebound_proof = any(r["code"] == "cross_source_rebound_interval" for r in result["repairs"])
        if result.get("count_certificate", {}).get("eligible") or held_rebound_proof or rebound_foul_proof or held_control_proof or native_rebound_proof:
            for kind, field in [("Offensive Rebound", "offensive_rebounds"), ("Defensive Rebound", "defensive_rebounds")]:
                observed = sum(x["event_type"] == kind and "deadball" not in (x["event_description"] or "").lower() for x in rows)
                if observed != box.get(field):
                    rebound_errors[field] = {"events": observed, "box": box.get(field)}
            if rebound_errors:
                blockers.append("native_rebound_box_mismatch" if native_rebound_proof else "ledger_rebound_box_mismatch" if result.get("count_certificate", {}).get("eligible") else "held_rebound_box_mismatch" if held_rebound_proof else "held_control_box_mismatch" if held_control_proof else "rebound_foul_box_mismatch")
        if held_control_proof:
            steals = sum(x["event_type"] == "Steal" for x in rows)
            if steals != box.get("steals"):
                blockers.append("held_control_box_mismatch")
                rebound_errors["steals"] = {"events": steals, "box": box.get("steals")}
        score_match = espn_side in ["home", "away"] and result["allocated_scoring"][name] == box["team_score"] == int(schedule[espn_side + "_score"])
        if not score_match:
            blockers.append("score_mismatch")
        if stat_errors:
            blockers.append("box_stat_mismatch")
        old = [p for p in tables["ncaa_possessions"] if p["poss_team"] == name]
        espn_rows = [p for p in tables["espn_pbp"] if p["offense_team_id"] == box["team_id"] and p["possession_number"] is not None]
        espn = {p["possession_number"] for p in espn_rows}
        ncaa_complete = ncaa_points_complete and {p.get("period") for p in old} == set(result.get("periods", []))
        espn_complete = espn_points_complete and {p.get("period_number") for p in espn_rows} == set(result.get("periods", []))
        nb = [b for b in tables["ncaa_team_box"] if b["team"] == name]
        teams[side] = {
            "name": name, "box_name": box["team_display_name"], "box_score": box["team_score"],
            "espn_team_id": box["team_id"], "espn_home_away": espn_side,
            "reconstructed_score": result["allocated_scoring"][name], "score_match": score_match,
            "reconstructed_possessions": result["counts"][name], "ncaa_provider_possessions": len(old) if old and ncaa_complete else None,
            "ncaa_provider_naive_points": sum(p["pts"] for p in old) if old else None,
            "espn_provider_possessions": len(espn) if espn and espn_complete else None,
            "box_stat_errors": stat_errors, "archived_box_stat_errors": archived_stat_errors, "rebound_stat_errors": rebound_errors,
            "assist_disagreement": bool(nb and nb[0]["ast"] != box["assists"]),
            "box_estimate": (box["field_goals_attempted"] - box["offensive_rebounds"] + box["total_turnovers"] + .475 * box["free_throws_attempted"])
                if all(box[k] is not None for k in ["field_goals_attempted", "offensive_rebounds", "total_turnovers", "free_throws_attempted"]) else None,
        }
    duration = sum(p.get("duration_seconds", 0) for p in result["possessions"])
    if duration != 60 * result.get("game_minutes", 0):
        blockers.append("duration_coverage_mismatch")
    for period in result.get("periods", []):
        counts = [sum(p["period"] == period and p["offense"] == team for p in result["possessions"]) for team in [result["home"], result["away"]]]
        if result.get("count_certificate", {}).get("eligible"):
            counts = result["period_count_proof"][result["periods"].index(period)]
        if abs(counts[0] - counts[1]) > 1:
            blockers.append("period_possession_imbalance")
    diagnostics = {}
    warnings = ["archived_box_reference_conflict_reconciled"] if reference_corrections else []
    if len(teams) == 2 and result.get("game_minutes"):
        factor = 40 / result["game_minutes"]
        reconstructed = sum(t["reconstructed_possessions"] for t in teams.values()) / 2 * factor
        for label in ["ncaa_provider_possessions", "espn_provider_possessions", "box_estimate"]:
            if all(t[label] is not None for t in teams.values()):
                reference = sum(t[label] for t in teams.values()) / 2 * factor
                diagnostics[label] = {"reference_per_40": reference, "difference_per_40": reconstructed - reference}
                # References are not ground truth; large disagreement sends a
                # game to review instead of adjusting its reconstructed count.
                if abs(reconstructed - reference) > (5 if label == "box_estimate" else 2):
                    if label == "box_estimate":
                        blockers.append("large_box_estimate_gap")
                    else:
                        warnings.append("large_" + label + "_gap")
        provider_diffs = [d["difference_per_40"] for name, d in diagnostics.items() if name != "box_estimate"]
        if provider_diffs and all(abs(d) > 2 for d in provider_diffs):
            blockers.append("large_provider_count_gap")
    if any(x["code"] == "unadministered_ordinary_technical_marker" and (x.get("detail") or {}).get("requires_full_graph_control_proof") for x in result["issues"]) and result.get("ordering_status") not in ["unique", "count_invariant"]:
        blockers.append("technical_turnover_requires_complete_graph")
    if (any(r["code"] == "isolated_made_ft_count_evidence" for r in result["repairs"])
            and result.get("ordering_status") not in ["unique", "count_invariant"]):
        blockers.append("isolated_ft_requires_complete_graph")
    if (any(r["code"] == "cross_source_rebound_interval" for r in result["repairs"])
            and result.get("ordering_status") not in ["unique", "count_invariant"]):
        blockers.append("native_rebound_interval_requires_complete_graph")
    pace_issues = [] if result.get("count_certificate", {}).get("eligible") else result["issues"]
    def marker_control_proven(marker):
        detail = marker.get("detail") or {}
        if not detail.get("requires_full_graph_control_proof"):
            return True
        if result.get("ordering_status") not in ["unique", "count_invariant"]:
            return False
        marker_ids, turnover_ids = set(marker.get("event_ids", [])), detail.get("associated_turnover_ids", [])
        proofs = [set(r["event_ids"]) for r in result["repairs"] if r["code"] in
                  ["unadministered_technical_with_corroborated_live_turnover", "technical_turnover_observed_control_alternative"]]
        return bool(marker_ids and turnover_ids) and all(any(tid in ids and marker_ids <= ids for ids in proofs) for tid in turnover_ids)
    if len(teams) == 2 and all(t["score_match"] and not ({"fta", "ftm"} & set(t["box_stat_errors"])) for t in teams.values()):
        qualified_markers = [x for x in pace_issues if x["code"] == "unadministered_ordinary_technical_marker"
                             and (x.get("detail") or {}).get("requires_external_fta_reconciliation")
                             and (x.get("detail") or {}).get("requires_external_ftm_reconciliation")
                             and (x.get("detail") or {}).get("requires_external_score_reconciliation")
                             and marker_control_proven(x)]
        if qualified_markers:
            warnings.append("ordinary_technical_marker_administration_unknown_counts_reconciled")
            pace_issues = [x for x in pace_issues if x not in qualified_markers]
    if (result.get("ordering_status") in ["unique", "count_invariant"] and len(teams) == 2
            and all(t["score_match"] and not t["box_stat_errors"] for t in teams.values())):
        terminal_proofs = [r for r in result["repairs"] if r["code"] == "isolated_made_ft_count_evidence"
                           and isinstance(r.get("detail"), dict)
                           and r["detail"].get("requires_full_graph") is True
                           and r["detail"].get("requires_external_all_core") is True
                           and r["detail"].get("numbering_status") == "unresolved"]
        qualified_trips = [x for x in pace_issues if x["code"] == "incomplete_ft_trip"
                           and len(x.get("event_ids", [])) == 1
                           and any(r["detail"].get("candidate_ft_ids") == x["event_ids"]
                                   and set(x["event_ids"]) <= set(r["event_ids"])
                                   for r in terminal_proofs)]
        if qualified_trips:
            warnings.append("isolated_ft_numbering_unresolved_terminal_count_qualified")
            pace_issues = [x for x in pace_issues if x not in qualified_trips]
    blockers += [x["code"] for x in pace_issues]
    reference_certificate = None
    reference_only = {"large_provider_count_gap", "large_box_estimate_gap"}
    if blockers and set(blockers) <= reference_only and result.get("ordering_status") in ["unique", "count_invariant"]:
        from hybrid_counts import independent_ledger
        corroboration = independent_ledger(raw, tables["espn_pbp"])
        rebounds_agree = all(sum(x["event_type"] == kind and "deadball" not in (x["event_description"] or "").lower() for x in raw if x["event_team"] == raw[0][side]) == matched_boxes[side].get(field)
                             for side in ["home", "away"] for kind, field in [("Offensive Rebound", "offensive_rebounds"), ("Defensive Rebound", "defensive_rebounds")])
        if corroboration["eligible"] and corroboration["counts"] == result["counts"] and rebounds_agree:
            reference_certificate = corroboration
            warnings.extend(sorted(set(blockers)))
            warnings.append("graph_and_independent_ledger_override_reference_estimates")
            blockers = []
    eligible = not blockers and len(teams) == 2
    candidate = sum(result["counts"].values()) / 2 * 40 / result["game_minutes"] if result.get("game_minutes") else None
    quality = {
        "eligible_for_pace": eligible, "blockers": sorted(set(blockers)), "warnings": warnings, "teams": teams,
        "ordering_status": result.get("ordering_status", "unresolved"),
        "count_certificate": result.get("count_certificate"),
        "reference_override_certificate": reference_certificate,
        "box_reference_corrections": reference_corrections,
        "box_reference_rejections": reference_rejections,
        "chronology_issues": result.get("chronology_issues", []),
        "diagnostic_possession_rows": result.get("diagnostic_possession_rows", False),
        "uncertain_event_clocks": result.get("uncertain_event_clocks", False),
        "cross_source_corroborated": result.get("cross_source_corroborated", False),
        "eligible_for_possession_features": eligible and result.get("exact_event_order", False),
        "pace_per_40": candidate if eligible else None,
        "diagnostic_count_average_per_40": candidate,
        "comparisons": diagnostics,
        "periods": result.get("periods"), "duration_coverage_seconds": duration,
        "rows": len(raw), "event_score_conserved": result["scoring"] == result["allocated_scoring"],
        "source_home_away_reversed": matched_boxes["home"]["team_home_away"] != "home",
        "lineup_complete_rows": sum(all(x.get(f"{s}_{i}") and x.get(f"{s}_{i}_player_id") for s in ["home", "away"] for i in range(1, 6)) for x in raw),
        "special_foul_game": any("technical" in (x["event_description"] or "").lower() or "flagrant" in (x["event_description"] or "").lower() for x in raw),
        "repairs": result["repairs"], "issues": pace_issues,
    }
    return result, quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=["development", "holdout", "diagnostic", "regression"], default="development")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/bulk/manifest.json")
    args = parser.parse_args()
    selection = json.loads((HERE / "validation_sample.json").read_text())
    manifest = json.loads(args.manifest.read_text())
    if args.cohort == "diagnostic":
        games = [{"game_id": g["game_id"], "season": g["season"]} for g in json.loads((ROOT / "research/sample_validation.json").read_text())["games"]]
        games.append({"game_id": "401708421", "season": 2025})  # Known flagrant-scoring case; never part of random rates.
    else:
        games = selection[args.cohort]
    files = [f for f in manifest["files"] if f["season"] in [2024, 2025, 2026] and f["dataset"] in DATASETS]
    if len(files) != 18 or any(f["status"] != "verified" for f in files):
        raise ValueError("Need all six verified datasets for 2024–2026")
    for f in files:
        if sha(ROOT / f["path"]) != f["sha256"]:
            raise ValueError(f"Changed input: {f['path']}")
    engine_sha = engine_hash()
    if args.cohort == "holdout":
        frozen = json.loads((HERE / "frozen_engine.json").read_text())
        if frozen["engine_sha256"] != engine_sha or frozen["validator_sha256"] != sha(Path(__file__)) or frozen["selection_sha256"] != sha(HERE / "validation_sample.json"):
            raise ValueError("Freeze engine, validator, and selection before held-out validation; changes require a new evaluation version")
    c = duckdb.connect(config={"threads": 2, "memory_limit": "1GB", "temp_directory": str(ROOT / "data/possession/tmp")})
    c.execute("CREATE TABLE selected_games(season INTEGER, game_id VARCHAR)")
    c.executemany("INSERT INTO selected_games VALUES (?,?)", [(g["season"], g["game_id"]) for g in games])
    for dataset in DATASETS:
        c.read_parquet([str(ROOT / f["path"]) for f in files if f["dataset"] == dataset], union_by_name=True).create_view("source_" + dataset)
        key = "espn_game_id" if dataset.startswith("ncaa") else "game_id"
        c.execute(f"CREATE TABLE {dataset} AS SELECT s.* FROM source_{dataset} s JOIN selected_games g ON s.season=g.season AND cast(s.{key} AS VARCHAR)=g.game_id")
    cache = ROOT / "data/possession" / args.cohort / engine_sha[:12]
    records = []
    exported_possessions = []
    for i, game in enumerate(games, 1):
        tables = {}
        for dataset in DATASETS:
            key = "espn_game_id" if dataset.startswith("ncaa") else "game_id"
            tables[dataset] = read_rows(c, f"SELECT * FROM {dataset} WHERE season=? AND cast({key} AS VARCHAR)=?", [game["season"], game["game_id"]])
        result, quality = check_game(tables)
        save(cache / (game["game_id"] + ".json"), {"game": game, "reconstruction": result, "quality": quality})
        # Store compact raw evidence for each flagged/repaired event, enough to
        # inspect boundaries without committing entire source event streams.
        interesting = {eid for x in result.get("issues", []) + result.get("repairs", []) for eid in x.get("event_ids", [])}
        evidence = [{k: e[k] for k in ["game_play_number", "period", "clock", "event_team", "event_description"]}
                    for e in tables["ncaa_pbp"] if any(isinstance(eid, int) and abs(e["game_play_number"] - eid) <= 1 for eid in interesting)]
        save(cache / (game["game_id"] + "_evidence.json"), evidence)
        records.append({**game, **quality, "artifact": str((cache / (game["game_id"] + ".json")).relative_to(ROOT))})
        for p in result["possessions"]:
            exported_possessions.append({"game_id": game["game_id"], "season": game["season"],
                **{k: p[k] for k in ["possession_id", "period", "offense", "start_seconds", "end_seconds", "start_reason", "end_reason", "duration_seconds"]},
                "home": result["home"], "away": result["away"], "home_points": p["points"][result["home"]],
                "away_points": p["points"][result["away"]], "event_ids": p["event_ids"],
                "eligible_for_possession_features": quality.get("eligible_for_possession_features", False),
                "eligible_for_pace": quality["eligible_for_pace"]})
        if i % 25 == 0 or i == len(games):
            print(f"{args.cohort}: {i}/{len(games)} checked", flush=True)
    save(cache / "possession_export.json", exported_possessions)
    save(cache / "game_export.json", [{"game_id": g["game_id"], "season": g["season"],
        "eligible_for_pace": g["eligible_for_pace"], "pace_per_40": g.get("pace_per_40"),
        "eligible_for_possession_features": g.get("eligible_for_possession_features", False),
        "ordering_status": g.get("ordering_status", "unresolved"),
        "uncertain_event_clocks": g.get("uncertain_event_clocks", False),
        "blockers": g["blockers"], "artifact": g["artifact"]} for g in records])
    for name in ["possession", "game"]:
        source = str(cache / (name + "_export.json")).replace("'", "''")
        target = str(cache / (name + "s.parquet")).replace("'", "''")
        c.execute(f"COPY (SELECT * FROM read_json_auto('{source}', format='array')) TO '{target}' (FORMAT PARQUET)")
    c.close()
    eligible = [g for g in records if g["eligible_for_pace"]]
    summary = {
        "games": len(records), "eligible_for_pace": len(eligible),
        "eligible_for_possession_features": sum(g.get("eligible_for_possession_features", False) for g in records),
        "count_invariant_eligible": sum(g.get("ordering_status") == "count_invariant" for g in eligible),
        "clock_window_eligible": sum(g.get("uncertain_event_clocks", False) for g in eligible),
        "scoring_matches_box": sum(len(g["teams"]) == 2 and all(t["score_match"] for t in g["teams"].values()) for g in records),
        "core_box_stats_match": sum(len(g["teams"]) == 2 and all(not t["box_stat_errors"] for t in g["teams"].values()) for g in records),
        "event_score_conserved": sum(g.get("event_score_conserved", False) for g in records),
        "overtime_games": sum(max(g.get("periods") or [0]) > 2 for g in records),
        "overtime_eligible": sum(max(g.get("periods") or [0]) > 2 for g in eligible),
        "special_foul_games": sum(g.get("special_foul_game", False) for g in records),
        "games_with_repairs": sum(bool(g.get("repairs")) for g in records),
        "blocker_game_counts": dict(Counter(code for g in records for code in g["blockers"])),
        "repair_game_counts": dict(Counter(code for g in records for code in {x["code"] for x in g.get("repairs", [])})),
    }
    report = {"version": VERSION, "cohort": args.cohort, "created_at_utc": datetime.now(timezone.utc).isoformat(),
              "engine_sha256": engine_sha, "validator_sha256": sha(Path(__file__)), "selection_sha256": sha(HERE / "validation_sample.json"),
              "inventory_path": manifest["inventory_path"], "inputs": [{k: f[k] for k in ["path", "sha256", "dataset", "season", "url"]} for f in files],
              "summary": summary, "games": records}
    save(HERE / (args.cohort + "_results.json"), report)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
