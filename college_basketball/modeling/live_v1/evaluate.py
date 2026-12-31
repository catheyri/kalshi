"""Chronological, paired historical replay. Never changes model defaults."""
from common import *
from simulator import LiveSimulator
from collections import Counter, defaultdict
from scipy.special import ndtr
import argparse, time


def crps(draws, actual):
    x = np.sort(draws)
    n = len(x)
    return float(
        np.mean(abs(x - actual)) - np.sum((2 * np.arange(n) - n + 1) * x) / (n * n)
    )


def metrics(scores, actual, thresholds):
    out = {}
    for label, x, y, lines in [
        ("total", scores.sum(axis=1), sum(actual), thresholds[0]),
        ("margin", scores[:, 0] - scores[:, 1], actual[0] - actual[1], thresholds[1]),
    ]:
        q = np.quantile(x, [0.05, 0.95])
        probs = np.mean(x[:, None] > lines, axis=0)
        out[label] = dict(
            mae=float(abs(x.mean() - y)),
            bias=float(x.mean() - y),
            crps=crps(x, y),
            coverage90=float(q[0] <= y <= q[1]),
            brier=float(np.mean((probs - (y > lines)) ** 2)),
            interval_width=float(q[1] - q[0]),
        )
    out["win_brier"] = float(
        (np.mean(scores[:, 0] > scores[:, 1]) - (actual[0] > actual[1])) ** 2
    )
    return out


def prices(scores, actual, thresholds):
    return {
        k: {
            "probability": np.mean(x[:, None] > lines, axis=0).tolist(),
            "outcome": (y > lines).astype(int).tolist(),
        }
        for k, x, y, lines in [
            ("total", scores.sum(axis=1), sum(actual), thresholds[0]),
            (
                "margin",
                scores[:, 0] - scores[:, 1],
                actual[0] - actual[1],
                thresholds[1],
            ),
        ]
    }


def reliability(rows):
    result = {}
    for model in ["state", "pooled"]:
        result[model] = {}
        for target in ["total", "margin"]:
            p = np.array(
                [r["metrics"][model]["pricing"][target]["probability"] for r in rows]
            ).ravel()
            y = np.array(
                [r["metrics"][model]["pricing"][target]["outcome"] for r in rows]
            ).ravel()
            result[model][target] = []
            for b in range(10):
                ix = (p >= b / 10) & ((p < (b + 1) / 10) if b < 9 else (p <= 1))
                if ix.any():
                    result[model][target].append(
                        dict(
                            n=int(ix.sum()),
                            predicted=float(p[ix].mean()),
                            observed=float(y[ix].mean()),
                        )
                    )
    return result


def average(rows):
    out = {"n": len(rows), "games": len(set(r["game_id"] for r in rows))}
    if not rows:
        return out
    for model in rows[0]["metrics"]:
        out[model] = {}
        for scope in ["final", "regulation"]:
            valid = [
                r["metrics"][model][scope] for r in rows if scope in r["metrics"][model]
            ]
            if not valid:
                continue
            out[model][scope] = {
                k: {
                    metric: float(np.mean([v[k][metric] for v in valid]))
                    for metric in valid[0][k]
                }
                for k in ["total", "margin"]
            }
            out[model][scope]["win_brier"] = float(
                np.mean([v["win_brier"] for v in valid])
            )
    return out


def paired_interval(rows, scope, target, metric, seed=20261231):
    groups = defaultdict(list)
    for r in rows:
        a = r["metrics"]["state"]
        b = r["metrics"]["pooled"]
        if scope in a and scope in b:
            groups[r["game_id"]].append(
                a[scope][target][metric] - b[scope][target][metric]
            )
    sums = np.array([sum(v) for v in groups.values()])
    ns = np.array([len(v) for v in groups.values()])
    if not len(sums):
        return None
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(1000):
        ix = rng.integers(len(sums), size=len(sums))
        boots.append(sums[ix].sum() / ns[ix].sum())
    return dict(
        change=float(sums.sum() / ns.sum()),
        ci95=np.quantile(boots, [0.025, 0.975]).tolist(),
        games=len(groups),
    )


def bucket(s):
    if s["period"] > 2:
        return "overtime"
    r = s["remaining"]
    return next(str(v) for v in [15, 30, 60, 120, 300, 1200] if r <= v)


def evaluate(season, tag, games, draws, output):
    model = LiveSimulator(tag)
    allstates = read(DATA / "snapshots.json")
    if (DATA / "mid_snapshots.json").exists():
        allstates += read(DATA / "mid_snapshots.json")
    states = [s for s in allstates if s["season"] == season]
    rng = np.random.default_rng(20261231)
    ids = sorted(set(s["game_id"] for s in states))
    chosen = set(rng.choice(ids, min(games, len(ids)), replace=False))
    # Additional OT games are reported separately from random-population totals.
    states = [s for s in states if s["game_id"] in chosen or s["period"] > 2]
    rows = []
    rejections = Counter()
    start = time.monotonic()
    for i, s in enumerate(states):
        try:
            model.inputs(s)
        except ValueError as e:
            rejections[str(e)] += 1
            continue
        if s["day"] <= model.bundle["training_latest_day"] + 1:
            raise ValueError("Chronology violation")
        fraction = (s["remaining"] + (1200 if s["period"] == 1 else 0)) / 2400
        center = np.asarray(s["score"]) + np.asarray(s["mean_prior"]) * fraction
        if s["period"] > 2:
            center = (
                np.asarray(s["score"])
                + np.asarray(s["mean_prior"]) * s["remaining"] / 2400
            )
        thresholds = (
            np.floor(center.sum()) + 0.5 + np.array([-6, -3, 0, 3, 6]),
            np.floor(center[0] - center[1]) + 0.5 + np.array([-6, -3, 0, 3, 6]),
        )
        seed = (int(s["game_id"]) + s["anchor_id"] * 31 + 20261231) % (2**31 - 1)
        row = dict(
            game_id=s["game_id"],
            day=s["day"],
            period=s["period"],
            remaining=s["remaining"],
            score=s["score"],
            kind=s["snapshot_kind"],
            time_bucket=bucket(s),
            absolute_margin=abs(s["score"][0] - s["score"][1]),
            bonus=max(s["team_fouls"]) >= 7,
            shot_clock_uncertain=s["shot_clock_uncertain"],
            random_population=s["game_id"] in chosen,
            shot_clock=s["shot_clock"],
            metrics={},
        )
        for name, aware in [("state", True), ("pooled", False)]:
            reg, final, stats = model.draws(s, draws, seed, aware)
            m = dict(final=metrics(final, s["actual_final"], thresholds))
            m["pricing"] = prices(final, s["actual_final"], thresholds)
            if s["period"] == 2:
                m["regulation"] = metrics(reg, s["actual_reg"], thresholds)
                m["overtime_brier"] = float(
                    (np.mean(stats[:, 4] > 0) - s["actual_ot"]) ** 2
                )
            row["metrics"][name] = m
        # Archived normal extrapolation is regulation-only, not an OT comparator.
        if s["period"] == 2:
            gen = np.random.default_rng(seed)
            cov = np.asarray(s["cov_prior"]) * fraction
            normal = gen.multivariate_normal(center, cov, size=draws)
            row["metrics"]["pregame_normal"] = {
                "regulation": metrics(normal, s["actual_reg"], thresholds)
            }
        else:
            row["metrics"]["pregame_normal"] = {}
        rows.append(row)
        if (i + 1) % 100 == 0:
            print(
                output,
                i + 1,
                "/",
                len(states),
                "seconds",
                round(time.monotonic() - start, 1),
                flush=True,
            )
    population = [r for r in rows if r["random_population"] and r["period"] == 2]
    report = dict(
        created_at_utc=now(),
        season=season,
        training_seasons=model.bundle["training_seasons"],
        games_requested=games,
        random_games_selected=len(chosen),
        draws=draws,
        model_json_sha256=sha(DATA / f"{tag}.json"),
        model_npz_sha256=sha(DATA / f"{tag}.npz"),
        snapshots_sha256=sha(DATA / "snapshots.json"),
        rejections=dict(rejections),
        overall=average(population),
        strata={},
        mid_snapshots_sha256=sha(DATA / "mid_snapshots.json")
        if (DATA / "mid_snapshots.json").exists()
        else None,
        elapsed_seconds=time.monotonic() - start,
        default_changed=False,
    )
    report["pricing_calibration"] = reliability(
        [r for r in population if r["remaining"] <= 120]
    )
    for label in ["15", "30", "60", "120", "300", "1200", "overtime"]:
        subset = [
            r
            for r in rows
            if r["time_bucket"] == label
            and (r["random_population"] or label == "overtime")
        ]
        report["strata"]["clock_" + label] = average(subset)
        for target in ["total", "margin"]:
            report["strata"]["clock_" + label][
                target + "_crps_change"
            ] = paired_interval(subset, "final", target, "crps")
    for label, subset in [
        ("pending_ft", [r for r in population if r["kind"] == "pending_ft"]),
        ("bonus", [r for r in population if r["bonus"]]),
        ("no_bonus", [r for r in population if not r["bonus"]]),
        ("known_shot_clock", [r for r in population if not r["shot_clock_uncertain"]]),
        ("uncertain_shot_clock", [r for r in population if r["shot_clock_uncertain"]]),
        (
            "close_late",
            [
                r
                for r in population
                if r["remaining"] <= 120 and r["absolute_margin"] <= 8
            ],
        ),
        ("blowout", [r for r in population if r["absolute_margin"] >= 20]),
        ("mid_possession", [r for r in population if r["kind"] == "mid_possession"]),
        (
            "shot_clock_le_10",
            [
                r
                for r in population
                if r["kind"] == "mid_possession" and r["shot_clock"] <= 10
            ],
        ),
    ]:
        report["strata"][label] = average(subset)
    write(RESULTS / f"{output}.json", report)
    write(DATA / f"{output}_rows.json", rows)
    print(
        json.dumps(
            {
                "overall": report["overall"],
                "rejections": dict(rejections),
                "elapsed_seconds": report["elapsed_seconds"],
            },
            indent=2,
        ),
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", type=int, default=2025)
    ap.add_argument("--tag", default="development")
    ap.add_argument("--games", type=int, default=180)
    ap.add_argument("--draws", type=int, default=512)
    ap.add_argument("--output", default="development_replay")
    a = ap.parse_args()
    evaluate(a.season, a.tag, a.games, a.draws, a.output)
