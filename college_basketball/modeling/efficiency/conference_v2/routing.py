"""Conference home routing; other games retain the exact independent v0 output."""
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from predict import predict as predict_v0

sys.path.insert(0, str(HERE.parent / "bias_v1"))
from predict_v1 import predict as predict_corrected


def correction_applies(game):
    """Use the already studied definition: matching conference IDs, nonneutral.

    The upstream conference field is season-specific ID equality, not a claim
    of official league-game status. Unknown context never enables correction.
    """
    conference, neutral = game.get("conference"), game.get("neutral")
    if conference is None or neutral is None:
        return False
    if conference not in (0, 1, False, True) or neutral not in (0, 1, False, True):
        raise ValueError("Routing requires boolean conference and neutral values")
    return bool(conference) and not bool(neutral)


def combine(games, baseline, corrected):
    baseline = np.asarray(baseline)
    corrected = np.asarray(corrected)
    if baseline.shape != (len(games), 2) or corrected.shape != baseline.shape:
        raise ValueError("Expected one aligned two-team forecast per game")
    if len({g["game_id"] for g in games}) != len(games):
        raise ValueError("Duplicate forecast game identity")
    if not np.isfinite(baseline).all() or not np.isfinite(corrected).all():
        raise ValueError("Nonfinite model forecast")
    route = np.array([correction_applies(g) for g in games], dtype=bool)
    result = baseline.copy()
    result[route] = corrected[route]
    if not np.array_equal(result[~route], baseline[~route]):
        raise AssertionError("Unrouted forecasts changed")
    return result, route


def validate_bundle(bundle):
    if bundle.get("version") != "efficiency_conference_v2":
        raise ValueError("Expected a conference_v2 bundle")
    a, b = bundle["baseline"], bundle["corrected"]
    for key in ["season", "as_of_day", "config"]:
        if a[key] != b[key]:
            raise ValueError("Component model mismatch: " + key)
    if (
        b.get("version") != "efficiency_bias_v1"
        or b.get("mode") != "paired_plus_nonconference"
    ):
        raise ValueError("Unexpected correction component")
    if set(a["team_effects"]) != set(b["team_effects"]):
        raise ValueError("Component identity vocabularies differ")
    if a.get("version") == "efficiency_bias_v1":
        raise ValueError("Baseline must be the unchanged v0 model")


def predict(
    bundle,
    home_id,
    away_id,
    *,
    neutral,
    conference,
    season_progress,
    forecast_possessions=None,
    as_of_day=None
):
    validate_bundle(bundle)
    route = correction_applies({"neutral": neutral, "conference": conference})
    fn, model = (
        (predict_corrected, bundle["corrected"])
        if route
        else (predict_v0, bundle["baseline"])
    )
    output = fn(
        model,
        home_id,
        away_id,
        neutral=neutral,
        conference=conference,
        season_progress=season_progress,
        forecast_possessions=forecast_possessions,
        as_of_day=as_of_day,
    )
    # Numeric outputs are passed through, not recomputed or calibrated here.
    output["model_route"] = "conference_correction" if route else "v0"
    output[
        "candidate_status"
    ] = "Conference-only candidate; default remains v0 pending the locked fresh-period confirmation."
    return output
