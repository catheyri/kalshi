"""Development ablations on already observed 2025/2026; no fresh-period access."""
import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from data import ROOT, write_json
from model import Config
from evaluate import evaluate
from combine_pace import score_metrics
from model_v1 import DebiasedEfficiency


def main():
    data = ROOT / "data/modeling/efficiency_v0"
    all_games = json.loads((data / "games.json").read_text())
    games = [g for g in all_games if g["in_scope"] and g["day"] is not None]
    cfg = Config("log", "combined", None, 8, 0.5)
    out = {}
    pacekey = json.loads(
        (ROOT / "modeling/results/pace_v0/selection.json").read_text()
    )["selected"]["key"]
    for mode in ["paired_only", "interaction_only", "paired_plus_nonconference"]:
        exp = DebiasedEfficiency(games, mode)
        out[mode] = {}
        for season, stage in [(2025, "validation"), (2026, "test")]:
            pp, _ = exp.replay(season, cfg)
            gs = exp.prepared(season)["games"]
            records = json.loads(
                (ROOT / f"data/modeling/pace_v0/{stage}_predictions.json").read_text()
            )
            pace = {
                r["game_id"]: r["prediction"] for r in records if r["model"] == pacekey
            }
            predicted = pp * np.array([pace[g["game_id"]] for g in gs])[:, None]
            points = np.array(
                [[g[s + "_points"] for s in ["home", "away"]] for g in gs]
            )
            result = {
                "ppp": evaluate(gs, pp),
                "scores": score_metrics(points, predicted),
                "slices": {},
            }
            for name, fn in {
                "home": lambda g: not g["neutral"],
                "neutral": lambda g: g["neutral"],
                "conference_home": lambda g: g["conference"] and not g["neutral"],
                "nonconference_home": lambda g: not g["conference"]
                and not g["neutral"],
            }.items():
                ix = np.array([bool(fn(g)) for g in gs])
                result["slices"][name] = score_metrics(points[ix], predicted[ix])
            out[mode][str(season)] = result
            print(
                mode,
                season,
                "PPP",
                result["ppp"]["mae"],
                "margin",
                result["scores"]["regulation_home_margin"],
                flush=True,
            )
            np.savez_compressed(
                ROOT
                / f"data/modeling/efficiency_v0/bias_development_{mode}_{season}.npz",
                game_ids=np.array([g["game_id"] for g in gs]),
                ppp=pp,
            )
    write_json(HERE / "results/development.json", out)


if __name__ == "__main__":
    main()
