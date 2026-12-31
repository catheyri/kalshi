"""Retrospective estimated-label benchmark and held-out corruption experiment.

No new strict coverage claim. Existing frozen 1,000-game selection stays intact.
Synthetic references are strict counts, not video truth; paired raw-feed corruption rebuilds all preparation before local recovery.
"""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import hashlib, json, math, random, sys
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
STRICT = HERE.parent
ROOT = STRICT.parent
sys.path.insert(0, str(STRICT))
import duckdb
from approximate.preparation import prepare_game
from approximate.solver import recover, VERSION
from approximate.raw_corruption import corrupt_raw
from approximate.pipeline import label_game
from evaluate_v3_2 import state_hashes
from validate import read_rows, save, sha


def percentile(values, q):
    if not values:
        return None
    return sorted(values)[min(len(values) - 1, max(0, math.ceil(q * len(values)) - 1))]


def fingerprint():
    d = hashlib.sha256()
    for p in sorted(list(HERE.glob("*.py")) + [HERE / "development_selection.json"]):
        if not p.name.startswith("test_"):
            d.update(p.name.encode() + b"\0" + p.read_bytes())
    return d.hexdigest()


def source_connection(games):
    c = duckdb.connect(
        str(ROOT / "data/bulk/basketball.duckdb"), read_only=True, config={"threads": 2}
    )
    c.execute("CREATE TEMP TABLE selected_approx(game_id VARCHAR)")
    c.executemany(
        "INSERT INTO selected_approx VALUES (?)", [(g["game_id"],) for g in games]
    )
    for table, key in [("ncaa_pbp", "espn_game_id"), ("espn_pbp", "game_id")]:
        c.execute(
            f"CREATE TEMP TABLE approx_{table} AS SELECT s.* FROM {table} s JOIN selected_approx g ON cast(s.{key} AS VARCHAR)=g.game_id"
        )
    return c


def sources(c, gid):
    return (
        read_rows(
            c,
            "SELECT * FROM approx_ncaa_pbp WHERE cast(espn_game_id AS VARCHAR)=?",
            [gid],
        ),
        read_rows(
            c, "SELECT * FROM approx_espn_pbp WHERE cast(game_id AS VARCHAR)=?", [gid]
        ),
    )


def corrupt(prepared, kind, rng):
    p = deepcopy(prepared)
    aa = p["actions"]
    ids = []
    if kind in {"missing_rebound", "three_missing_rebounds", "delayed_rebound"}:
        choices = [
            a
            for a in aa
            if a["kind"] in {"oreb", "dreb"}
            and 30 < a["time"] < (1170 if a["period"] <= 2 else 270)
        ]
        count = 3 if kind == "three_missing_rebounds" else 1
        if len(choices) < count:
            return None, None
        chosen = rng.sample(choices, count)
        ids = [e["id"] for a in chosen for e in a["events"]]
        if kind == "delayed_rebound":
            for a in chosen:
                a["time"] += 7
            for e in p["events"]:
                if e["id"] in ids:
                    e["time"] += 7
        else:
            p["actions"] = [
                a for a in aa if not set(ids) & {e["id"] for e in a["events"]}
            ]
            p["events"] = [e for e in p["events"] if e["id"] not in ids]
    elif kind == "unknown_ft_role":
        choices = [
            a
            for a in aa
            if a["kind"] in {"ft_trip", "technical_ft", "retained_ft"} and a["events"]
        ]
        if not choices:
            return None, None
        chosen = rng.choice(choices)
        ids = [e["id"] for e in chosen["events"]]
        p["issues"].append(
            {
                "code": "ambiguous_penalty_assignment",
                "event_ids": ids,
                "detail": "Synthetic removal of administration-role certainty; observed attempts/results remain.",
            }
        )
    else:
        raise ValueError(kind)
    return p, {"kind": kind, "event_ids": ids}


def metrics(rows, floor):
    available = [r for r in rows if r.get("available")]
    errors = [r["error"] for r in available]
    hits = [
        r["low"] - max(floor, 0.5 * r["repairs"])
        <= r["truth"]
        <= r["high"] + max(floor, 0.5 * r["repairs"])
        for r in available
    ]
    return {
        "attempts": len(rows),
        "available": len(available),
        "unavailable_reasons": dict(
            Counter(r.get("reason") for r in rows if not r.get("available"))
        ),
        "mae": mean(abs(e) for e in errors) if errors else None,
        "bias": mean(errors) if errors else None,
        "rmse": math.sqrt(mean(e * e for e in errors)) if errors else None,
        "p95_absolute_error": percentile([abs(e) for e in errors], 0.95),
        "max_absolute_error": max(map(abs, errors), default=None),
        "padded_interval_coverage": mean(hits) if hits else None,
        "uncertainty_floor": floor,
    }


def experiment(c, report, selection, out):
    groups = {"calibration": [], "test": []}
    controls = []
    lookup = {g["game_id"]: g for g in report["games"]}
    for split, ids in selection.items():
        for i, gid in enumerate(ids):
            raw, refs = sources(c, gid)
            prep = prepare_game(raw, refs)
            baseline = recover(prep)
            artifact = json.loads((ROOT / lookup[gid]["artifact"]).read_text())
            truth = artifact["quality"]["pace_per_40"]
            agrees = baseline["available"] and all(
                baseline["counts"][t] == v
                for t, v in artifact["reconstruction"]["counts"].items()
            )
            controls.append(
                {
                    "game_id": gid,
                    "split": split,
                    "available": baseline["available"],
                    "agrees": agrees,
                    "reason": baseline.get("reason"),
                    "clean_error": baseline.get("pace_per_40", truth) - truth,
                }
            )
            for j, kind in enumerate(
                [
                    "missing_rebound",
                    "three_missing_rebounds",
                    "delayed_rebound",
                    "unknown_ft_role",
                ]
            ):
                changed = corrupt_raw(raw, refs, kind, random.Random(int(gid) * 17 + j))
                if changed is None:
                    groups[split].append(
                        {
                            "game_id": gid,
                            "kind": kind,
                            "available": False,
                            "reason": "no_matching_source_event",
                        }
                    )
                    continue
                changed_raw, changed_refs, forced, change = changed
                modified = prepare_game(changed_raw, changed_refs)
                modified["issues"].extend(forced)
                result = recover(modified)
                rec = {
                    "game_id": gid,
                    **change,
                    "available": result["available"],
                    "reason": result.get("reason"),
                }
                if result["available"]:
                    rec.update(
                        truth=truth,
                        estimate=result["pace_per_40"],
                        error=result["pace_per_40"] - truth,
                        low=result["pace_support"][0],
                        high=result["pace_support"][1],
                        repairs=result["minimum_repairs"],
                    )
                    assert (
                        result["scoring"]
                        == result["allocated_scoring"]
                        == artifact["reconstruction"]["scoring"]
                    )
                groups[split].append(rec)
            if (i + 1) % 20 == 0:
                print(f"synthetic {split} {i+1}/{len(ids)}", flush=True)
    # Calibrate on a game-level maximum across defects, then evaluate untouched
    # test games. This is a synthetic stress interval, not real-source coverage.
    scores = defaultdict(list)
    for rec in groups["calibration"]:
        if rec["available"]:
            scores[rec["game_id"]].append(
                max(0, rec["low"] - rec["truth"], rec["truth"] - rec["high"])
            )
    maxima = [max(v) for v in scores.values()]
    floor = max(
        1.0,
        percentile(maxima, min(1, 0.95 * (len(maxima) + 1) / max(1, len(maxima))))
        or 1.0,
    )
    result = {
        "seed": 20270107,
        "controls": controls,
        "control_summary": {
            "selected_games": len(controls),
            "baseline_exact_agreement": sum(r["agrees"] for r in controls),
            "baseline_disagreements": [r for r in controls if not r["agrees"]],
        },
        "calibration_floor": floor,
        "calibration_games_used": len(maxima),
        "summary": {s: metrics(rr, floor) for s, rr in groups.items()},
        "by_corruption": {
            s: {
                kind: metrics([r for r in rr if r["kind"] == kind], floor)
                for kind in sorted({r["kind"] for r in rr})
            }
            for s, rr in groups.items()
        },
        "records": groups,
        "limits": "Raw-feed synthetic defects; clean strict counts are references, not video ground truth. All selected clean games, including baseline disagreements, remain in corruption scoring. All applied-case failures remain in availability denominator. Synthetic interval coverage is not real-source coverage.",
    }
    save(out / "corruption_results.json", result)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic-games", type=int, default=240)
    ap.add_argument(
        "--output", type=Path, default=ROOT / "data/possession/approximate/v2"
    )
    ap.add_argument("--skip-synthetic", action="store_true")
    args = ap.parse_args()
    frozen = json.loads((STRICT / "freeze_v3_2.json").read_text())
    current = state_hashes()
    for k, v in current.items():
        assert frozen[k] == v, "Strict bundle changed: " + k
    engine = fingerprint()
    report = json.loads((STRICT / "v3_2_holdout_results.json").read_text())
    out = args.output.resolve()
    if (out / "run_manifest.json").exists():
        raise ValueError(
            "Output already has a run manifest; preserve it and use a new output directory"
        )
    config = {
        "version": VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "approximate_sha256": engine,
        "strict_freeze_sha256": sha(STRICT / "freeze_v3_2.json"),
        "benchmark_sha256": sha(STRICT / "v3_2_holdout_results.json"),
        "strict_engine_sha256": frozen["engine_sha256"],
        "seed": 20270107,
        "max_repairs": 4,
        "max_support_width": 4,
        "max_uncertain_event_fraction": 0.25,
        "weights": "heuristic; not calibrated probabilities",
        "scope": "Retrospective estimated-label benchmark on all1000 previously inspected games; no new strict holdout claim.",
    }
    choices = sorted(
        g["game_id"]
        for g in report["games"]
        if g["eligible_for_pace"]
        and g["ordering_status"] in {"unique", "count_invariant"}
    )
    prior = json.loads((HERE / "development_selection.json").read_text())
    development_ids = set(prior["game_ids"])
    config["development_selection_sha256"] = sha(HERE / "development_selection.json")
    choices = [gid for gid in choices if gid not in development_ids]
    config["excluded_development_game_ids"] = sorted(development_ids)
    selected = random.Random(config["seed"]).sample(
        choices, min(args.synthetic_games, len(choices))
    )
    cut = len(selected) // 3
    selection = {"calibration": selected[:cut], "test": selected[cut:]}
    # Persist sampling/config before any corruption or approximation outcomes.
    save(out / "run_manifest.json", {**config, "synthetic_selection": selection})
    c = source_connection(report["games"])
    floor = 1.0
    if not args.skip_synthetic:
        stress = experiment(c, report, selection, out)
        floor = stress["calibration_floor"]
    labels = []
    segments = []
    for i, g in enumerate(report["games"], 1):
        artifact = json.loads((ROOT / g["artifact"]).read_text())
        raw, refs = ([], []) if g["eligible_for_pace"] else sources(c, g["game_id"])
        label, estimate = label_game(raw, refs, artifact, uncertainty_floor=floor)
        label.update(
            game_id=g["game_id"],
            season=g["season"],
            special_foul_game=g["special_foul_game"],
            strict_artifact=g["artifact"],
        )
        source = artifact["reconstruction"]
        home, away = source["home"], source["away"]
        label.update(
            home_team=home,
            away_team=away,
            game_minutes=source["game_minutes"],
            home_possessions=label["counts"].get(home) if label["counts"] else None,
            away_possessions=label["counts"].get(away) if label["counts"] else None,
        )
        period_values = label.get("period_counts") or []
        label["period_counts"] = [
            {
                "period": period,
                "home_possessions": values.get(home)
                if isinstance(values, dict)
                else values[0],
                "away_possessions": values.get(away)
                if isinstance(values, dict)
                else values[1],
            }
            for period, values in zip(source["periods"], period_values)
        ]
        regulation = [v for v in label["period_counts"] if v["period"] <= 2]
        label["regulation_pace"] = (
            sum(v["home_possessions"] + v["away_possessions"] for v in regulation) / 2
            if len(regulation) == 2
            else None
        )
        if estimate and estimate["available"]:
            save(
                out / "games" / f"{g['game_id']}.json",
                {"label": label, "estimate": estimate},
            )
            segments.extend(
                {
                    "game_id": g["game_id"],
                    "game_usable_for_pace": label["usable_for_pace"],
                    "home_team": home,
                    "away_team": away,
                    "home_points": s["points"][home],
                    "away_points": s["points"][away],
                    **s,
                }
                for s in estimate["segments"]
            )
        labels.append(label)
        if i % 100 == 0:
            print(f"benchmark {i}/1000", flush=True)
    save(out / "game_labels.json", labels)
    save(out / "event_fragments.json", segments)
    for name in ["game_labels", "event_fragments"]:
        source = str(out / (name + ".json")).replace("'", "''")
        target = str(out / (name + ".parquet")).replace("'", "''")
        c.execute(
            f"COPY (SELECT * FROM read_json_auto('{source}',format='array',maximum_object_size=50000000)) TO '{target}' (FORMAT PARQUET)"
        )

    def summarize(rr):
        return {
            "games": len(rr),
            "strict": sum(r["tier"] == "strict" for r in rr),
            "estimated": sum(r["tier"] == "estimated" for r in rr),
            "usable": sum(r["usable_for_pace"] for r in rr),
            "unavailable": sum(not r["usable_for_pace"] for r in rr),
        }

    summary = {
        "version": VERSION,
        "engine_sha256": engine,
        "summary": summarize(labels),
        "special_foul": summarize([r for r in labels if r["special_foul_game"]]),
        "ordinary": summarize([r for r in labels if not r["special_foul_game"]]),
        "unavailable_reasons": dict(
            Counter(r.get("reason") for r in labels if not r["usable_for_pace"])
        ),
        "uncertainty_floor": floor,
        "strict_labels_unchanged": all(
            r["strict_eligible"] == g["eligible_for_pace"]
            and r["strict_pace_per_40"] == g.get("pace_per_40")
            for r, g in zip(labels, report["games"])
        ),
        "fragments": len(segments),
        "fragment_points": sum(sum(s["points"].values()) for s in segments),
        "artifact_directory": str(out.relative_to(ROOT)),
    }
    assert summary["strict_labels_unchanged"] and fingerprint() == engine
    assert state_hashes() == current
    save(out / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
