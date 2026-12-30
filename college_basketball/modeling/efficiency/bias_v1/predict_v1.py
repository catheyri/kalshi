"""Explicit research-candidate interface; v0 remains the default model."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from predict import predict as predict_v0


def predict(
    model,
    home_id,
    away_id,
    *,
    neutral,
    conference,
    season_progress,
    forecast_possessions=None,
    as_of_day=None
):
    if model.get("version") != "efficiency_bias_v1":
        raise ValueError("Expected an efficiency_bias_v1 artifact")
    if conference not in [False, True, 0, 1]:
        raise ValueError("Conference must be boolean")
    adapted = deepcopy(model)
    context = adapted["context_coefficients"]
    extra = context.pop("nonconference_venue", 0.0)
    context["venue"] += extra * (1 - conference)
    result = predict_v0(
        adapted,
        home_id,
        away_id,
        neutral=neutral,
        conference=conference,
        season_progress=season_progress,
        forecast_possessions=forecast_possessions,
        as_of_day=as_of_day,
    )
    result[
        "candidate_status"
    ] = "Not promoted: fresh aggregate margin MAE did not improve. Use for research comparison."
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--home-id", required=True)
    ap.add_argument("--away-id", required=True)
    ap.add_argument("--neutral", action="store_true")
    ap.add_argument("--conference", action="store_true")
    ap.add_argument("--season-progress", type=float, required=True)
    ap.add_argument("--forecast-possessions", type=float)
    a = ap.parse_args()
    print(
        json.dumps(
            predict(
                json.loads(a.model.read_text()),
                a.home_id,
                a.away_id,
                neutral=a.neutral,
                conference=a.conference,
                season_progress=a.season_progress,
                forecast_possessions=a.forecast_possessions,
            ),
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
