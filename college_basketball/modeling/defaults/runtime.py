"""Verified portable defaults; importing this module does not load legacy modules."""
from pathlib import Path
import hashlib
import json
import numpy as np

HERE = Path(__file__).resolve().parent


def load_registry(root=HERE):
    root = Path(root)
    registry = json.loads((root / "registry.json").read_text())
    if registry["schema_version"] != 1:
        raise ValueError("Unsupported release schema")
    for relative, expected in registry["assets"].items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Release asset escapes its directory")
        with path.open("rb") as f:
            observed = hashlib.file_digest(f, "sha256").hexdigest()
        if observed != expected:
            raise ValueError("Release asset changed: " + relative)
    return registry


def pregame(game_id, draws=0, seed=20261230):
    if type(draws) is not int or draws < 0:
        raise ValueError("Draw count must be a nonnegative integer")
    registry = load_registry()
    metadata = json.loads((HERE / "weights/pregame.json").read_text())
    with np.load(HERE / "weights/pregame.npz", allow_pickle=False) as z:
        ix = np.flatnonzero(z["game_ids"] == str(game_id))
        if len(ix) != 1:
            raise ValueError(
                "No archived forecast for this game; current-game pregame ingestion is not implemented"
            )
        i = int(ix[0])
        g = metadata[i]
        if g["game_id"] != str(game_id):
            raise ValueError("Forecast identity mismatch")
        mean, cov = z["mean"][i], z["cov"][i]
        out = dict(
            **g,
            model=registry["pregame"]["model"],
            variant=registry["pregame"]["variant"],
            model_status="default",
            default_release=registry["release_id"],
            mean_scores=mean.tolist(),
            score_covariance=cov.tolist(),
            pace_prior=float(z["pace"][i]),
            ppp_prior=z["ppp"][i].tolist(),
            efficiency_correction_applied=bool(z["route"][i]),
            regulation_total=float(mean.sum()),
            regulation_home_margin=float(mean[0] - mean[1]),
            regulation_total_sd=float(np.sqrt(cov.sum())),
            regulation_margin_sd=float(np.sqrt(cov[0, 0] + cov[1, 1] - 2 * cov[0, 1])),
            latest_allowed_outcome_start_day=g["day"] - 2,
            scope=registry["pregame"]["scope"]
        )
        if draws:
            scores = np.random.default_rng(seed).multivariate_normal(
                mean, cov, size=draws
            )
            out["simulation"] = dict(
                draws=draws, seed=seed, sample_mean_scores=scores.mean(axis=0).tolist()
            )
        return out
