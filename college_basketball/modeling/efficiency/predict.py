"""Predict matchup PPP, optionally combining it with a supplied pace forecast."""
import argparse
from datetime import timedelta
import json
import math
from pathlib import Path

from data import EPOCH, HERE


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
    a, b = str(home_id), str(away_id)
    if a == b:
        raise ValueError("A team cannot play itself")
    if as_of_day is not None and as_of_day < model["as_of_day"]:
        raise ValueError(
            "Season-end artifact cannot be used before its as-of date; use historical replay"
        )
    if neutral not in [False, True, 0, 1] or conference not in [False, True, 0, 1]:
        raise ValueError("Neutral and conference must be boolean")
    if not math.isfinite(season_progress) or not 0 <= season_progress <= 1.5:
        raise ValueError(
            "Season progress must be days since November 1 / 120, clipped to [0, 1.5]"
        )
    teams = model["team_effects"]
    zero = {"offense": 0.0, "defense": 0.0}
    coefs = model["context_coefficients"]
    shared = (
        model["baseline"]
        + coefs["neutral"] * neutral
        + coefs["conference"] * conference
        + coefs["season_progress"] * season_progress
    )
    values = []
    for team, opponent, sign in [(a, b, 1), (b, a, -1)]:
        eta = (
            shared
            + teams.get(team, zero)["offense"]
            + teams.get(opponent, zero)["defense"]
        )
        eta += coefs["venue"] * sign * (1 - neutral)
        values.append(
            math.exp(eta) if model["config"]["family"] == "log" else max(0.05, eta)
        )
    out = {
        "home_ppp": values[0],
        "away_ppp": values[1],
        "home_points_per_100": 100 * values[0],
        "away_points_per_100": 100 * values[1],
        "model_as_of_utc": str(EPOCH + timedelta(days=model["as_of_day"])),
        "unknown_teams": [t for t in [a, b] if t not in teams],
        "warning": model["warning"],
    }
    if forecast_possessions is not None:
        if isinstance(forecast_possessions, (float, int)):
            forecast_possessions = [forecast_possessions] * 2
        if len(forecast_possessions) != 2 or any(
            not math.isfinite(v) or v <= 0 for v in forecast_possessions
        ):
            raise ValueError(
                "Provide positive pregame forecast possessions for both teams"
            )
        home, away = [n * p for n, p in zip(forecast_possessions, values)]
        out.update(
            home_regulation_points=home,
            away_regulation_points=away,
            regulation_total=home + away,
            regulation_home_margin=home - away,
            score_mean_method="Plug-in pace times PPP; excludes pace/PPP covariance and overtime. No probabilities.",
        )
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", type=Path, default=HERE / "results/v0/model.json")
    ap.add_argument("--home-id", required=True)
    ap.add_argument("--away-id", required=True)
    ap.add_argument("--neutral", action="store_true")
    ap.add_argument("--conference", action="store_true")
    ap.add_argument("--season-progress", type=float, required=True)
    ap.add_argument("--forecast-possessions", type=float)
    a = ap.parse_args()
    result = predict(
        json.loads(a.model.read_text()),
        a.home_id,
        a.away_id,
        neutral=a.neutral,
        conference=a.conference,
        season_progress=a.season_progress,
        forecast_possessions=a.forecast_possessions,
    )
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
