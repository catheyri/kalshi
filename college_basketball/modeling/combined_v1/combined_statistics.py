"""Paired calendar-week summaries, including nonlinear absolute-bias changes."""
from dependencies import np


def paired(
    rows, candidate, baseline, replicates=5000, seed=20261230, absolute_bias=False
):
    candidate, baseline = np.asarray(candidate), np.asarray(baseline)
    if (
        candidate.shape != (len(rows),)
        or baseline.shape != candidate.shape
        or not len(rows)
    ):
        raise ValueError("Expected aligned nonempty scalar scores")
    blocks = {}
    for i, g in enumerate(rows):
        blocks.setdefault((g["day"] + 3) // 7, []).append(i)
    indices = list(blocks.values())
    n = np.array([len(ix) for ix in indices])
    a = np.array([candidate[ix].sum() for ix in indices])
    b = np.array([baseline[ix].sum() for ix in indices])
    transform = np.abs if absolute_bias else lambda x: x
    value = transform(candidate.mean()) - transform(baseline.mean())
    result = {"difference": float(value), "low": None, "high": None, "weeks": len(n)}
    if len(n) > 1:
        chosen = np.random.default_rng(seed).integers(len(n), size=(replicates, len(n)))
        count = n[chosen].sum(axis=1)
        draws = transform(a[chosen].sum(axis=1) / count) - transform(
            b[chosen].sum(axis=1) / count
        )
        result.update(
            low=float(np.quantile(draws, 0.025)), high=float(np.quantile(draws, 0.975))
        )
    return result
