"""Frozen v3.2 evaluation on fresh selections; scores and reference data stay external.

Run regression/development while iterating. Freeze only when satisfied with code,
then evaluate holdout once; changed code/selection requires a new evaluation.
"""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import duckdb

import reconstruct
import validate

HERE = Path(__file__).parent
ROOT = HERE.parent
SELECTION = HERE / "selection_v3_2.json"
FREEZE = HERE / "freeze_v3_2.json"
REFERENCE_MANIFEST = HERE / "reference_inputs_v3_2_evaluation.json"
NON_ENGINE = {"validate.py", "evaluate_v3.py", "evaluate_v3_1.py", "evaluate_v3_2.py", "review_exclusions.py"}


def engine_files():
    return sorted(p for p in HERE.glob("*.py") if not p.name.startswith("test_") and p.name not in NON_ENGINE)


def bundle_hash(paths):
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def reference_input_hash(source_manifest=None):
    """Verify all reference cache bytes and additions before hashing inventory.

    The adapter reads this directory, so the complete readable inventory must
    match, including pre-existing audit caches and failed-fetch metadata. No
    reference response or holdout outcome is inspected here.
    """
    manifest = json.loads(REFERENCE_MANIFEST.read_text())
    if (manifest.get("version") != 1
            or manifest.get("policy") != "raw_ncaa_box_stat_disagreement_v2"
            or manifest.get("include_holdout") is not True
            or manifest.get("selection_uses_reconstruction") is not False
            or manifest.get("fetched_before_holdout_outcome_inspection") is not True):
        raise ValueError("Unsupported or incomplete reference input policy")
    root = ROOT.resolve()

    def source_path(relative):
        path = (ROOT / relative).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Reference input path leaves basketball directory")
        return path

    if (source_path(manifest["selection_path"]) != SELECTION.resolve()
            or manifest["selection_sha256"] != validate.sha(SELECTION)):
        raise ValueError("Reference inputs use a different game selection")
    if manifest["fetcher_sha256"] != validate.sha(HERE / "fetch_reference_summaries.py"):
        raise ValueError("Reference fetch policy changed after input collection")
    cache = source_path(manifest["cache_directory"])
    if cache != (ROOT / "data/penalty_review/espn_summaries_v3_2").resolve():
        raise ValueError("Reference inventory does not cover the adapter cache")
    recorded = {}
    for entry in manifest["files"]:
        path = source_path(entry["path"])
        if path.parent != cache or path.suffix != ".json" or path in recorded:
            raise ValueError("Invalid or duplicate reference cache inventory entry")
        recorded[path] = entry
    if set(cache.glob("*.json")) != set(recorded):
        raise ValueError("Reference cache inventory changed after input collection")
    for path, entry in recorded.items():
        if path.stat().st_size != entry["bytes"] or validate.sha(path) != entry["sha256"]:
            raise ValueError("Reference cache contents changed after input collection")
    bulk = json.loads(Path(source_manifest or ROOT / "data/bulk/manifest.json").read_text())
    expected_sources = {(f["dataset"], f["season"]): (f["path"], f["sha256"])
                        for f in bulk["files"] if f["dataset"] in ["ncaa_pbp", "espn_team_box"]
                        and f["season"] in [2024, 2025, 2026]}
    actual_sources = {(f["dataset"], f["season"]): (f["path"], f["sha256"])
                      for f in manifest["source_inputs"]}
    if len(expected_sources) != 6 or len(manifest["source_inputs"]) != 6 or actual_sources != expected_sources:
        raise ValueError("Reference fetch policy used different source inputs")
    for relative, digest in actual_sources.values():
        if validate.sha(source_path(relative)) != digest:
            raise ValueError("Reference source input changed after collection")
    return validate.sha(REFERENCE_MANIFEST)


def state_hashes(source_manifest=None):
    return {"engine_files": [p.name for p in engine_files()],
            "engine_sha256": bundle_hash(engine_files()),
            "validator_files": ["evaluate_v3_2.py", "validate.py"],
            "validator_sha256": bundle_hash([HERE / "evaluate_v3_2.py", HERE / "validate.py"]),
            "selection_sha256": validate.sha(SELECTION),
            "bulk_manifest_sha256": validate.sha(Path(source_manifest or ROOT / "data/bulk/manifest.json")),
            "reference_inputs_sha256": reference_input_hash(source_manifest)}


def verify_unchanged(start_hashes, source_manifest=None):
    """Refuse a final report if the runtime bundle or inputs drifted mid-run."""
    if state_hashes(source_manifest) != start_hashes:
        raise ValueError("Engine, validator, selection or reference inputs changed during evaluation; no final report was written")


def summarize(records):
    def rate(group):
        accepted = sum(g["eligible_for_pace"] for g in group)
        return {"games": len(group), "eligible": accepted,
                "coverage": accepted / len(group) if group else None,
                "blocker_game_counts": dict(Counter(b for g in group for b in g["blockers"]))}
    special = [g for g in records if g.get("special_foul_game", False)]
    regular = [g for g in records if not g.get("special_foul_game", False)]
    eligible = [g for g in records if g["eligible_for_pace"]]
    result = {**rate(records), "special_foul": rate(special), "no_special_foul": rate(regular),
              "by_season": {str(s): rate([g for g in records if g["season"] == s]) for s in sorted({g["season"] for g in records})},
              "overtime": rate([g for g in records if max(g.get("periods") or [0]) > 2]),
              "scoring_matches_box": sum(len(g["teams"]) == 2 and all(t["score_match"] for t in g["teams"].values()) for g in records),
              "core_box_stats_match": sum(len(g["teams"]) == 2 and all(not t["box_stat_errors"] for t in g["teams"].values()) for g in records),
              "archived_core_box_stats_match": sum(len(g["teams"]) == 2 and all(not t.get("archived_box_stat_errors", t["box_stat_errors"]) for t in g["teams"].values()) for g in records),
              "corrected_reference_games": sum(bool(g.get("box_reference_corrections")) for g in records),
              "corrected_reference_team_field_counts": dict(Counter(field for g in records
                  for _, field in {(c.get("team_id"), c["field"]) for c in g.get("box_reference_corrections", [])})),
              "event_score_conserved": sum(g.get("event_score_conserved", False) for g in records),
              "reference_assessed": sum(len(g["teams"]) == 2 for g in records),
              "accepted_ordering_status": dict(Counter(g.get("ordering_status", "unresolved") for g in eligible)),
              "accepted_clock_uncertainty": sum(g.get("uncertain_event_clocks", False) for g in eligible),
              "eligible_for_possession_features": sum(g.get("eligible_for_possession_features", False) for g in records),
              "repair_game_counts": dict(Counter(code for g in records for code in {x["code"] for x in g.get("repairs", [])})),
              "warning_game_counts": dict(Counter(code for g in records for code in g.get("warnings", [])))}
    if special and regular:
        result["special_minus_regular_coverage_pp"] = 100 * (result["special_foul"]["coverage"] - result["no_special_foul"]["coverage"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", choices=["development", "regression", "diagnostic", "known", "prior_holdout", "holdout"], default="regression")
    parser.add_argument("--freeze", action="store_true", help="Record immutable hashes before any fresh holdout inspection; refuses overwrite")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/bulk/manifest.json")
    parser.add_argument("--limit", type=int, help="Development/regression smoke run only; never a held-out estimate")
    args = parser.parse_args()
    selection = json.loads(SELECTION.read_text())
    hashes = state_hashes(args.manifest)
    prior = {str(g["game_id"]) for key in ["development", "regression"] for g in selection[key]}
    excluded = set(selection["excluded_game_ids"])
    fresh = {str(g["game_id"]) for g in selection["holdout"]}
    assert len(fresh) == len(selection["holdout"]) == 1000
    assert not (fresh & (prior | excluded))
    if args.freeze:
        if FREEZE.exists():
            raise ValueError("Existing freeze must not be overwritten; preserve it and create a new evaluation version")
        validate.save(FREEZE, {"version": reconstruct.VERSION, "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
                              **hashes, "fresh_games": len(fresh),
                              "statement": "Frozen before any fresh holdout outcome inspection. All 1000 selected games are retained, including missing data. Any subsequent engine, validator, selection or reference-input change requires a new evaluation."})
        print(json.dumps({"freeze": str(FREEZE), **hashes}, indent=2))
        return
    if args.cohort == "holdout":
        if args.limit is not None:
            raise ValueError("Never inspect a partial holdout during development")
        frozen = json.loads(FREEZE.read_text())
        if any(frozen[k] != value for k, value in hashes.items()):
            raise ValueError("Engine, validator, selection or reference inputs changed after freeze")
    if args.cohort in ["diagnostic", "known"]:
        games = [{"game_id": str(g["game_id"]), "season": g["season"]} for g in json.loads((ROOT / "research/sample_validation.json").read_text())["games"]]
        games.append({"game_id": "401708421", "season": 2025})
        if args.cohort == "known":
            games = selection["development"] + selection["regression"] + games
            assert len({g["game_id"] for g in games}) == len(games) == 3671
    else:
        games = selection[args.cohort]
    if args.limit:
        games = games[:args.limit]
    manifest = json.loads(args.manifest.read_text())
    files = [f for f in manifest["files"] if f["season"] in [2024, 2025, 2026] and f["dataset"] in validate.DATASETS]
    if len(files) != 18 or any(f["status"] != "verified" for f in files):
        raise ValueError("Need verified PBP, box, schedule and reference files")
    for f in files:
        if validate.sha(ROOT / f["path"]) != f["sha256"]:
            raise ValueError(f"Changed source file: {f['path']}")
    c = duckdb.connect(config={"threads": 2, "memory_limit": "1GB", "temp_directory": str(ROOT / "data/possession/tmp")})
    c.execute("CREATE TABLE selected_games(season INTEGER, game_id VARCHAR)")
    c.executemany("INSERT INTO selected_games VALUES (?,?)", [(g["season"], g["game_id"]) for g in games])
    for dataset in validate.DATASETS:
        c.read_parquet([str(ROOT / f["path"]) for f in files if f["dataset"] == dataset], union_by_name=True).create_view("source_" + dataset)
        key = "espn_game_id" if dataset.startswith("ncaa") else "game_id"
        c.execute(f"CREATE TABLE {dataset} AS SELECT s.* FROM source_{dataset} s JOIN selected_games g ON s.season=g.season AND cast(s.{key} AS VARCHAR)=g.game_id")
    suffix = f"_first{args.limit}" if args.limit else ""
    label = args.cohort + suffix
    cache = ROOT / "data/possession/v3_2" / label / hashes["engine_sha256"][:12]
    records, possession_rows = [], []
    for i, game in enumerate(games, 1):
        tables = {}
        for dataset in validate.DATASETS:
            key = "espn_game_id" if dataset.startswith("ncaa") else "game_id"
            tables[dataset] = validate.read_rows(c, f"SELECT * FROM {dataset} WHERE season=? AND cast({key} AS VARCHAR)=?", [game["season"], game["game_id"]])
        result, quality = validate.check_game(tables)
        # These intrinsic checks also apply when reference data is absent.
        quality["rows"] = len(tables["ncaa_pbp"])
        quality["event_score_conserved"] = result.get("scoring") == result.get("allocated_scoring")
        quality["special_foul_game"] = any("technical" in (e["event_description"] or "").lower() or "flagrant" in (e["event_description"] or "").lower() for e in tables["ncaa_pbp"])
        if quality["eligible_for_pace"]:
            assert quality["event_score_conserved"] and len(quality["teams"]) == 2
            assert all(t["score_match"] and not t["box_stat_errors"] for t in quality["teams"].values())
            assert not quality["blockers"]
        validate.save(cache / (game["game_id"] + ".json"), {"game": game, "reconstruction": result, "quality": quality})
        interesting = {eid for x in result.get("issues", []) + result.get("repairs", []) for eid in x.get("event_ids", [])}
        evidence = [{k: e[k] for k in ["game_play_number", "period", "clock", "event_team", "event_description"]}
                    for e in tables["ncaa_pbp"] if any(isinstance(eid, int) and abs(e["game_play_number"] - eid) <= 1 for eid in interesting)]
        validate.save(cache / (game["game_id"] + "_evidence.json"), evidence)
        records.append({**game, **quality, "artifact": str((cache / (game["game_id"] + ".json")).relative_to(ROOT))})
        for p in result.get("possessions", []):
            possession_rows.append({"game_id": game["game_id"], "season": game["season"],
                **{k: p.get(k) for k in ["possession_id", "period", "offense", "start_seconds", "end_seconds", "start_reason", "end_reason", "duration_seconds", "event_ids"]},
                "home": result["home"], "away": result["away"], "home_points": p["points"][result["home"]], "away_points": p["points"][result["away"]],
                "diagnostic_only": result.get("ordering_status") in ["unresolved", "count_certified"],
                "game_eligible_for_pace": quality["eligible_for_pace"],
                "eligible_for_pace": quality["eligible_for_pace"] and not result.get("diagnostic_possession_rows", False), "eligible_for_possession_features": quality.get("eligible_for_possession_features", False)})
        if i % 25 == 0 or i == len(games):
            print(f"v3.2 {label}: {i}/{len(games)} checked", flush=True)
    game_rows = [{k: g.get(k) for k in ["game_id", "season", "eligible_for_pace", "pace_per_40", "eligible_for_possession_features", "ordering_status", "uncertain_event_clocks", "special_foul_game", "blockers", "artifact"]} for g in records]
    for name, rows in [("game", game_rows), ("possession", possession_rows)]:
        validate.save(cache / (name + "_export.json"), rows)
        source = str(cache / (name + "_export.json")).replace("'", "''")
        target = str(cache / (name + "s.parquet")).replace("'", "''")
        c.execute(f"COPY (SELECT * FROM read_json_auto('{source}', format='array')) TO '{target}' (FORMAT PARQUET)")
    c.close()
    verify_unchanged(hashes, args.manifest)
    report = {"version": reconstruct.VERSION, "cohort": label, "created_at_utc": datetime.now(timezone.utc).isoformat(), **hashes,
              "inventory_path": manifest["inventory_path"],
              "inputs": [{k: f[k] for k in ["path", "sha256", "dataset", "season", "url"]} for f in files],
              "summary": summarize(records), "games": records}
    validate.save(HERE / ("v3_2_" + label + "_results.json"), report)
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
