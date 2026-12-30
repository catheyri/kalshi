"""Tune efficiency on 2025, lock finalists, then replay 2026 exactly once."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["VECLIB_MAXIMUM_THREADS"] = "1"

import argparse
from datetime import datetime, timezone
import itertools
import json
from pathlib import Path
import platform
import time

import duckdb
import numpy as np
import scipy

from data import DEFAULT_DATA, HERE, ROOT, load, sha, write_json
from evaluate import baselines, evaluate, paired_interval, residual_diagnostics, slices
from model import (
    Config,
    EfficiencyExperiment,
    EXPOSURE_SCALE,
    FEATURES,
    OBSERVATION_LAG_DAYS,
)


def source_hashes():
    return {
        name: sha(HERE / name)
        for name in ["data.py", "model.py", "evaluate.py", "predict.py", "run.py"]
    }


def lock_key(row):
    c = row["config"]
    return (
        row["mae"],
        c["half_life"] is not None,
        -c["shrinkage"],
        c["carryover"],
        c["family"] != "additive",
        row["key"],
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=["tune", "test"], required=True)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--output", type=Path, default=HERE / "results/v0")
    ap.add_argument(
        "--artifacts", type=Path, default=ROOT / "data/modeling/efficiency_v0"
    )
    ap.add_argument("--config", type=Path, default=HERE / "config.json")
    a = ap.parse_args()
    spec = json.loads(a.config.read_text())
    if (
        spec["features"] != FEATURES
        or spec["observation_lag_days"] != OBSERVATION_LAG_DAYS
        or spec["exposure_scale"] != EXPOSURE_SCALE
    ):
        raise ValueError("Config and implementation contract disagree")
    if not spec["warmup_season"] < spec["validation_season"] < spec["test_season"]:
        raise ValueError("Seasons must be strictly chronological")
    all_games, audit = load(a.data)
    all_games = [g for g in all_games if g["season"] in spec["seasons"]]
    games = [g for g in all_games if g["in_scope"] and g["day"] is not None]
    a.output.mkdir(parents=True, exist_ok=True)
    a.artifacts.mkdir(parents=True, exist_ok=True)
    manifest_path = a.output / "run_manifest.json"
    signature = {
        "source_hashes": source_hashes(),
        "config_sha256": sha(a.config),
        "table_sha256": audit["table_sha256"],
    }
    if a.stage == "tune":
        if manifest_path.exists():
            raise ValueError(
                "Experiment already exists; choose a new output and artifact directory"
            )
        write_json(
            manifest_path,
            {
                **signature,
                "config": spec,
                "started_at_utc": datetime.now(timezone.utc).isoformat(),
                "runtime": {
                    "python": platform.python_version(),
                    "numpy": np.__version__,
                    "scipy": scipy.__version__,
                    "duckdb": duckdb.__version__,
                },
            },
        )
        write_json(a.output / "data_audit.json", audit)
        write_json(a.artifacts / "games.json", all_games)
    else:
        previous = json.loads(manifest_path.read_text())
        for k, v in signature.items():
            if previous[k] != v:
                raise ValueError("Inputs or implementation changed after tuning: " + k)
        if (a.output / "test_results.json").exists():
            raise ValueError("Test already evaluated; refusing to overwrite")
    exp = EfficiencyExperiment(
        games,
        spec["baseline_prior_ppp"],
        spec["baseline_penalty"],
        spec["context_penalty"],
    )
    if a.stage == "tune":
        year = spec["validation_season"]
        vg = exp.prepared(year)["games"]
        grid, predictions = [], {}
        start = time.monotonic()
        for family, lane, half_life, shrinkage, carryover in itertools.product(
            spec["families"],
            spec["training_lanes"],
            spec["half_lives_days"],
            spec["shrinkages"],
            spec["carryovers"],
        ):
            cfg = Config(family, lane, half_life, shrinkage, carryover)
            pred, audit_prediction = exp.replay(year, cfg)
            predictions[cfg.key] = pred
            row = {
                "key": cfg.key,
                "config": cfg.to_dict(),
                **evaluate(vg, pred),
                **audit_prediction,
            }
            grid.append(row)
            print(
                f"{len(grid)}: {cfg.key}: MAE {row['mae']:.4f}; {time.monotonic() - start:.1f}s",
                flush=True,
            )
        finalists = [
            min(
                [
                    r
                    for r in grid
                    if r["config"]["family"] == family and r["config"]["lane"] == lane
                ],
                key=lock_key,
            )
            for family, lane in itertools.product(
                spec["families"], spec["training_lanes"]
            )
        ]
        selected = min(finalists, key=lock_key)
        selection = {
            "locked_at_utc": datetime.now(timezone.utc).isoformat(),
            "selected": selected,
            "finalists": finalists,
            "selection_rule": spec["selection"],
            "evaluation_status": spec["evaluation_status"],
            "configurations_compared": len(grid),
        }
        write_json(a.output / "validation_grid.json", grid)
        write_json(a.output / "selection.json", selection)
        bp = baselines(vg, games)
        write_json(
            a.output / "validation_results.json",
            {
                "models": {
                    r["key"]: {
                        "strict": evaluate(vg, predictions[r["key"]]),
                        "estimated": evaluate(vg, predictions[r["key"]], "estimated"),
                        "diagnostics": residual_diagnostics(vg, predictions[r["key"]]),
                    }
                    for r in finalists
                },
                "baselines": {k: evaluate(vg, p) for k, p in bp.items()},
                "selection_sha256": sha(a.output / "selection.json"),
            },
        )
        np.savez_compressed(
            a.artifacts / "validation_predictions.npz",
            game_ids=np.array([g["game_id"] for g in vg]),
            **{r["key"]: predictions[r["key"]] for r in finalists},
            **bp,
        )
        print("LOCKED", json.dumps(selected), flush=True)
    else:
        selection = json.loads((a.output / "selection.json").read_text())
        # Selection hash saved before test; editing the selection invalidates the run.
        validation = json.loads((a.output / "validation_results.json").read_text())
        if validation["selection_sha256"] != sha(a.output / "selection.json"):
            raise ValueError("Locked selection changed")
        year = spec["test_season"]
        tg = exp.prepared(year)["games"]
        predictions, results = {}, {}
        for row in selection["finalists"]:
            cfg = Config(**row["config"])
            p, pa = exp.replay(year, cfg)
            predictions[cfg.key] = p
            results[cfg.key] = {
                "config": cfg.to_dict(),
                "strict": evaluate(tg, p),
                "estimated": evaluate(tg, p, "estimated"),
                "slices": slices(tg, p),
                "diagnostics": residual_diagnostics(tg, p),
                **pa,
            }
        selected = selection["selected"]["key"]
        bp = baselines(tg, games)
        interval_args = {
            "replicates": spec["bootstrap_replicates"],
            "seed": spec["bootstrap_seed"],
        }
        report = {
            "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
            "evaluation_status": spec["evaluation_status"],
            "selection_sha256": sha(a.output / "selection.json"),
            "selected_key": selected,
            "models": results,
            "baselines": {k: evaluate(tg, p) for k, p in bp.items()},
            "selected_minus_baselines": {
                k: paired_interval(tg, predictions[selected], p, **interval_args)
                for k, p in bp.items()
            },
            "selected_minus_finalists": {
                k: paired_interval(tg, predictions[selected], p, **interval_args)
                for k, p in predictions.items()
            },
            "coverage": audit["coverage"],
        }
        cfg = Config(**selection["selected"]["config"])
        model = exp.export(year, max(g["day"] for g in tg) + OBSERVATION_LAG_DAYS, cfg)
        model["selection_sha256"] = report["selection_sha256"]
        write_json(a.output / "model.json", model)
        np.savez_compressed(
            a.artifacts / "test_predictions.npz",
            game_ids=np.array([g["game_id"] for g in tg]),
            **predictions,
            **bp,
        )
        write_json(a.output / "test_results.json", report)
        print(
            json.dumps(
                {
                    "selected": selected,
                    "test": results[selected]["strict"],
                    "baselines": report["baselines"],
                    "diagnostics": results[selected]["diagnostics"],
                },
                indent=2,
            ),
            flush=True,
        )
    if signature["source_hashes"] != source_hashes():
        raise ValueError("Implementation changed while experiment was running")
    predictions_file = a.artifacts / (
        "validation_predictions.npz" if a.stage == "tune" else "test_predictions.npz"
    )
    write_json(
        a.output / (a.stage + "_completed.json"),
        {
            "finished_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_hashes": source_hashes(),
            "predictions_path": str(predictions_file.relative_to(ROOT)),
            "predictions_sha256": sha(predictions_file),
            "games_path": str((a.artifacts / "games.json").relative_to(ROOT)),
            "games_sha256": sha(a.artifacts / "games.json"),
        },
    )


if __name__ == "__main__":
    main()
