"""Independent checks of completed estimated-label and fragment exports."""
import argparse, json, sys
from collections import Counter
from pathlib import Path
import duckdb

HERE = Path(__file__).resolve().parents[1]
STRICT = HERE.parent
ROOT = STRICT.parent
sys.path.insert(0, str(STRICT))
from evaluate_v3_2 import state_hashes
from validate import sha, save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    labels = json.loads((out / "game_labels.json").read_text())
    summary = json.loads((out / "summary.json").read_text())
    report = json.loads((STRICT / "v3_2_holdout_results.json").read_text())
    lookup = {g["game_id"]: g for g in report["games"]}
    freeze = json.loads((STRICT / "freeze_v3_2.json").read_text())
    manifest = json.loads((out / "run_manifest.json").read_text())
    checks = Counter()
    errors = []
    points = 0
    raw_events = 0
    fragment_events = 0

    def check(name, ok, gid=None):
        checks[name] += 1
        if not ok:
            errors.append({"check": name, "game_id": gid})

    check(
        "all1000_unique_ids",
        len(labels) == 1000 and set(g["game_id"] for g in labels) == set(lookup),
    )
    check(
        "frozen_inputs_unchanged",
        all(freeze[k] == v for k, v in state_hashes().items()),
    )
    check(
        "strict_result_sha",
        sha(STRICT / "v3_2_holdout_results.json") == manifest["benchmark_sha256"],
    )
    for item in report["inputs"]:
        if item["dataset"] in {"ncaa_pbp", "espn_pbp"}:
            check("raw_source_file_hash", sha(ROOT / item["path"]) == item["sha256"])
    selection = manifest["synthetic_selection"]
    cal = set(selection["calibration"])
    test = set(selection["test"])
    check(
        "disjoint_synthetic_splits",
        not cal & test
        and not (cal | test) & set(manifest["excluded_development_game_ids"]),
    )
    fragments = json.loads((out / "event_fragments.json").read_text())
    groups = {}
    for s in fragments:
        groups.setdefault(s["game_id"], []).append(s)
    for g in labels:
        gid = g["game_id"]
        old = lookup[gid]
        check(
            "strict_eligibility_unchanged",
            g["strict_eligible"] == old["eligible_for_pace"],
            gid,
        )
        check(
            "strict_pace_unchanged",
            g["strict_pace_per_40"] == old.get("pace_per_40"),
            gid,
        )
        check(
            "no_possession_feature_promotion",
            g["eligible_for_possession_features"] is False,
            gid,
        )
        check("weight_domain", 0 <= g["reliability_weight"] <= 1, gid)
        if g["usable_for_pace"]:
            check(
                "stable_team_columns",
                g["home_possessions"] == g["counts"][g["home_team"]]
                and g["away_possessions"] == g["counts"][g["away_team"]],
                gid,
            )
            check(
                "period_counts_reconcile",
                abs(
                    sum(p["home_possessions"] for p in g["period_counts"])
                    - g["home_possessions"]
                )
                < 1e-9
                and abs(
                    sum(p["away_possessions"] for p in g["period_counts"])
                    - g["away_possessions"]
                )
                < 1e-9,
                gid,
            )
            regulation = (
                sum(
                    p["home_possessions"] + p["away_possessions"]
                    for p in g["period_counts"]
                    if p["period"] <= 2
                )
                / 2
            )
            check(
                "regulation_label", abs(g["regulation_pace"] - regulation) < 1e-9, gid
            )
            check(
                "overtime_normalization",
                abs(
                    g["pace_per_40"]
                    - (g["home_possessions"] + g["away_possessions"])
                    / 2
                    * 40
                    / g["game_minutes"]
                )
                < 1e-9,
                gid,
            )
        if g["tier"] == "strict":
            check(
                "strict_output_unchanged",
                g["pace_per_40"] == old["pace_per_40"] and g["reliability_weight"] == 1,
                gid,
            )
        elif g["tier"] == "estimated":
            check("estimated_weight", 0 < g["reliability_weight"] < 1, gid)
            check(
                "interval_contains_estimate",
                g["pace_interval"][0] <= g["pace_per_40"] <= g["pace_interval"][1],
                gid,
            )
            check(
                "source_score_core_gates",
                all(
                    t["score_match"] and not t["box_stat_errors"]
                    for t in old["teams"].values()
                ),
                gid,
            )
            check(
                "uncertainty_label",
                g["interval_is_calibrated_probability"] is False,
                gid,
            )
        else:
            check(
                "unavailable_not_training",
                g["pace_per_40"] is None
                and g["reliability_weight"] == 0
                and not g["usable_for_pace"],
                gid,
            )
        path = out / "games" / f"{gid}.json"
        if path.exists():
            artifact = json.loads(path.read_text())
            estimate = artifact["estimate"]
            ss = groups.get(gid, [])
            source = json.loads((ROOT / old["artifact"]).read_text())["reconstruction"]
            check(
                "source_points_conserved",
                estimate["scoring"]
                == estimate["allocated_scoring"]
                == source["scoring"],
                gid,
            )
            ids = [i for s in ss for i in s["event_ids"]]
            check(
                "all_events_once",
                len(ids) == len(set(ids)) == estimate["source_events"] == old["rows"],
                gid,
            )
            allocated = {
                t: sum(s["points"][t] for s in ss) for t in estimate["scoring"]
            }
            check("fragment_points_conserved", allocated == estimate["scoring"], gid)
            check(
                "fragments_not_duration_labels",
                all(
                    not s["eligible_for_duration_features"]
                    and not s["eligible_for_possession_features"]
                    for s in ss
                ),
                gid,
            )
            points += sum(allocated.values())
            raw_events += old["rows"]
            fragment_events += len(ids)
    c = duckdb.connect()
    for name, rr in [("game_labels", labels), ("event_fragments", fragments)]:
        frame = c.execute(
            "SELECT * FROM read_parquet(?)", [str(out / (name + ".parquet"))]
        ).fetchall()
        check(name + "_parquet_row_count", len(frame) == len(rr))
    parquet_labels = c.execute(
        "SELECT game_id,tier,pace_per_40,reliability_weight FROM read_parquet(?) ORDER BY game_id",
        [str(out / "game_labels.parquet")],
    ).fetchall()
    expected = [
        (g["game_id"], g["tier"], g["pace_per_40"], g["reliability_weight"])
        for g in sorted(labels, key=lambda x: x["game_id"])
    ]
    check("parquet_label_values", parquet_labels == expected)
    result = {
        "summary": summary["summary"],
        "checks": dict(checks),
        "violations": errors,
        "fragment_raw_events": raw_events,
        "fragment_event_allocations": fragment_events,
        "fragment_points": points,
        "limitations": "No video-ground-truth count or timing certification. Synthetic corruption is separate from real-world source accuracy.",
    }
    save(out / "export_audit.json", result)
    print(json.dumps(result, indent=2))
    assert not errors


if __name__ == "__main__":
    main()
