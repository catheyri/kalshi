"""Inspect or simulate one archived historical combined-model forecast."""
import argparse
from dependencies import *


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-id", required=True)
    parser.add_argument(
        "--variant", choices=["baseline", "combined"], default="combined"
    )
    parser.add_argument("--draws", type=int, default=0)
    parser.add_argument("--seed", type=int, default=20261230)
    a = parser.parse_args()
    check_protocol()
    report = read(RESULTS / "comparison.json")
    if sha(DATA / "predictions.npz") != report["prediction_sha256"]:
        raise ValueError("Archived predictions changed")
    z = np.load(DATA / "predictions.npz")
    indices = np.flatnonzero(z["game_ids"] == a.game_id)
    if len(indices) != 1:
        raise ValueError("Expected one archived game identity")
    i = int(indices[0])
    g = read(DATA / "panel.json")[i]
    if g["game_id"] != a.game_id:
        raise ValueError("Panel identity changed")
    key = "p1e1u1" if a.variant == "combined" else "p0e0u0"
    mean = z[key + "_mean"][i]
    cov = z[key + "_cov"][i]
    output = {
        "game_id": a.game_id,
        "date": g["date"],
        "home": g["home_name"],
        "away": g["away_name"],
        "variant": key,
        "efficiency_correction_applied": a.variant == "combined"
        and routing.correction_applies(g),
        "mean_scores": mean.tolist(),
        "score_covariance": cov.tolist(),
        "regulation_total": float(mean.sum()),
        "regulation_home_margin": float(mean[0] - mean[1]),
        "regulation_total_sd": float(np.sqrt(cov.sum())),
        "regulation_margin_sd": float(np.sqrt(cov[0, 0] + cov[1, 1] - 2 * cov[0, 1])),
        "latest_allowed_outcome_start_day": g["day"] - 2,
        "scope": "Saved historical pregame forecast, continuous regulation scores. No overtime, integer-score settlement or current-game pricing.",
        "default_changed": False,
    }
    if a.draws < 0:
        raise ValueError("Draw count must be nonnegative")
    if a.draws:
        draws = variance.sample_scores(mean, cov, a.draws, a.seed)
        output["simulation"] = {
            "draws": a.draws,
            "seed": a.seed,
            "sample_mean_scores": draws.mean(axis=0).tolist(),
            "sample_score_covariance": np.cov(draws.T).tolist(),
        }
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
