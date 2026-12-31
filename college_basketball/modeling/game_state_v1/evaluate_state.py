"""2026 checkpoint replay against 2025-only conditional-continuation donors."""
from support import *
from simulator import Continuation


def batch_metrics(values, weights, actual):
    mean = (values * weights).sum(axis=1)
    order = np.argsort(values, axis=1)
    v = np.take_along_axis(values, order, axis=1)
    w = np.take_along_axis(weights, order, axis=1)
    cdf = np.cumsum(w, axis=1)
    q05 = np.take_along_axis(v, np.argmax(cdf >= 0.05, axis=1)[:, None], axis=1)[:, 0]
    q95 = np.take_along_axis(v, np.argmax(cdf >= 0.95, axis=1)[:, None], axis=1)[:, 0]
    crps = np.sum(w * abs(v - actual[:, None]), axis=1) - np.sum(
        w * v * (2 * (cdf - w) + w - 1), axis=1
    )
    err = mean - actual
    return (
        {
            "games": len(actual),
            "mae": float(abs(err).mean()),
            "bias": float(err.mean()),
            "crps": float(crps.mean()),
            "coverage90": float(np.mean((actual >= q05) & (actual <= q95))),
            "mean_interval_width90": float(np.mean(q95 - q05)),
        },
        crps,
        err,
    )


def interval(delta, days):
    weeks = (days + 3) // 7
    keys = np.unique(weeks)
    sums = np.array([delta[weeks == k].sum() for k in keys])
    sizes = np.array([(weeks == k).sum() for k in keys])
    ii = np.random.default_rng(20261231).integers(len(keys), size=(2000, len(keys)))
    a = sums[ii].sum(axis=1) / sizes[ii].sum(axis=1)
    return {
        "difference": float(delta.mean()),
        "low": float(np.quantile(a, 0.025)),
        "high": float(np.quantile(a, 0.975)),
        "weeks": len(keys),
    }


def main():
    lib = Continuation()
    z = lib.z
    report = {
        "created_at_utc": now(),
        "training": 2025,
        "evaluation": 2026,
        "neighbors": 200,
        "historical_development_only": True,
        "evaluations": {},
        "default_changed": False,
    }
    for remaining in [1200, 300, 120, 60, 30, 15]:
        ix = np.flatnonzero((z["seasons"] == 2026) & (z["remaining"] == remaining))
        actual = z["y"][ix, :2]
        out = {}
        losses = {}
        for state in [False, True]:
            field = "x" if state else "x_static"
            ids, w, d = lib.neighbors(remaining, z[field][ix], state)
            if np.any(z["days"][ids] >= z["days"][ix, None] - 1):
                raise ValueError("Future donor entered replay")
            values = z["y"][ids, :2]
            metrics = {}
            raw = {}
            for name, v in [("total", np.array([1, 1])), ("margin", np.array([1, -1]))]:
                metrics[name], crps, err = batch_metrics(values @ v, w, actual @ v)
                raw[name] = crps
            metrics["effective_neighbors_median"] = float(
                np.median(1 / (w * w).sum(axis=1))
            )
            name = "state_aware" if state else "pregame_context_only"
            out[name] = metrics
            losses[name] = raw
        out["paired_crps_change"] = {
            name: interval(
                losses["state_aware"][name] - losses["pregame_context_only"][name],
                z["days"][ix],
            )
            for name in ["total", "margin"]
        }
        report["evaluations"][str(remaining)] = out
        print(remaining, out, flush=True)
    report[
        "notes"
    ] = "Both resample actual integer remaining outcomes at the same clock. The ablation removes score margin, first-half pace surprise, current scoring surprise and observed foul/FT counts. No current possession, shot clock, pending FT state or timeout state is certified. Therefore this is a benchmark, not a deployed live engine."
    report["state_library_sha256"] = sha(DATA / "state_library.npz")
    write(RESULTS / "state_replay.json", report)


if __name__ == "__main__":
    main()
