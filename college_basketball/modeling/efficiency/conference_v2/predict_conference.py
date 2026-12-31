"""Explicit conference-only candidate prediction; the default CLI remains v0."""
import argparse
import json
from pathlib import Path

from routing import predict


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--home-id", required=True)
    p.add_argument("--away-id", required=True)
    p.add_argument("--conference", action="store_true")
    p.add_argument("--neutral", action="store_true")
    p.add_argument("--season-progress", type=float, required=True)
    p.add_argument("--forecast-possessions", type=float)
    a = p.parse_args()
    result = predict(
        json.loads(a.bundle.read_text()),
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
