from config import *
from candidate import FoulSimulator
from evaluate import metrics
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import multiprocessing
import time

MODELS = {}


def init():
    global MODELS
    for year, tag in [(2025, "development"), (2026, "frozen")]:
        candidate = FoulSimulator(tag)
        none = FoulSimulator(tag, IDENTITY, repaired=False)
        current = FoulSimulator(tag, IDENTITY, repaired=False)
        current.bundle["in_game_efficiency_prior_possessions"] = 100
        MODELS[year] = dict(candidate=candidate, none=none, current100=current)


def score(s, name):
    fraction = (s["remaining"] + (1200 if s["period"] == 1 else 0)) / 2400
    center = np.array(s["score"]) + np.array(s["mean_prior"]) * fraction
    thresholds = (
        np.floor(center.sum()) + 0.5 + np.array([-6, -3, 0, 3, 6]),
        np.floor(center[0] - center[1]) + 0.5 + np.array([-6, -3, 0, 3, 6]),
    )
    seed = (int(s["game_id"]) + int(s["anchor_id"]) * 31 + 20270101) % (2**31 - 1)
    reg, final, st = MODELS[s["season"]][name].draws(features(s), 2048, seed)
    p = float(np.mean(st[:, 4] > 0))
    result = dict(
        final=metrics(final, s["actual_final"], thresholds),
        regulation=metrics(reg, s["actual_reg"], thresholds),
        mean_final=final.mean(axis=0).tolist(),
        mean_reg=reg.mean(axis=0).tolist(),
        total_mcse=float(final.sum(axis=1).std(ddof=1) / np.sqrt(len(final))),
        ot_probability=p,
        ot_brier=(p - s["actual_ot"]) ** 2,
        remaining_fta_mean=float(st[:, 2:4].sum(axis=1).mean()),
    )
    for target, cols in [("fta", [2, 3]), ("fga", [7, 8]), ("fouls", [9, 10])]:
        actual = s.get("actual_remaining_" + target)
        if actual is None:
            continue
        actual = sum(actual)
        values = st[:, cols].sum(axis=1)
        q = np.quantile(values, [0.05, 0.95])
        result[target] = dict(
            actual=actual,
            mean=float(values.mean()),
            bias=float(values.mean() - actual),
            mae=float(abs(values.mean() - actual)),
            coverage90=float(q[0] <= actual <= q[1]),
        )
    result["generated"] = dict(
        zip(
            [
                "bonus_fta",
                "shooting_fta",
                "and_one_fta",
                "common_fouls",
                "shooting_fouls",
                "offensive_fouls",
                "and_one_fouls",
                "seventh_foul_entries",
                "tenth_foul_entries",
            ],
            st[:, 13:22].mean(axis=0).tolist(),
        )
    )
    return result


def one(task):
    s, row = task
    if row is None:
        row = {
            k: s[k]
            for k in [
                "state_id",
                "game_id",
                "season",
                "day",
                "period",
                "remaining",
                "score",
                "snapshot_kind",
                "scope",
                "time_bucket",
                "phase_centered_surprise",
                "team_fouls",
                "actual_ot",
            ]
        }
        row["models"] = {}
    row["models"] = {
        k: v for k, v in row["models"].items() if k in ["current100", "none"]
    }
    row["models"]["candidate"] = score(s, "candidate")
    for name in ["current100", "none"]:
        if name not in row["models"] or (
            name == "none" and s["time_bucket"] == "halftime"
        ):
            result = score(s, name)
            if name in row["models"]:
                # Instrumentation must exactly reproduce the archived baseline draw distribution.
                assert result["mean_final"] == row["models"][name]["mean_final"]
                assert result["final"] == row["models"][name]["final"]
            row["models"][name] = result
    return row


def game_values(rows, getter):
    groups = defaultdict(list)
    for r in rows:
        v = getter(r)
        if v is not None:
            groups[r["game_id"]].append(v)
    return np.array([np.mean(v) for v in groups.values()])


def ci(values):
    if not len(values):
        return None
    rng = np.random.default_rng(SEED)
    res = np.array(
        [values[rng.integers(0, len(values), len(values))].mean() for _ in range(2000)]
    )
    return dict(
        mean=float(values.mean()),
        ci95=np.quantile(res, [0.025, 0.975]).tolist(),
        games=len(values),
    )


def aggregate(rows):
    out = dict(
        states=len(rows),
        games=len({r["game_id"] for r in rows}),
        models={},
        comparisons={},
    )
    if not rows:
        return out
    for name in ["current100", "none", "candidate"]:
        model = {}
        for scope in ["final", "regulation"]:
            model[scope] = {
                target: {
                    metric: float(
                        game_values(
                            rows, lambda r: r["models"][name][scope][target][metric]
                        ).mean()
                    )
                    for metric in [
                        "mae",
                        "bias",
                        "crps",
                        "coverage90",
                        "brier",
                        "interval_width",
                    ]
                }
                for target in ["total", "margin"]
            }
        for label in ["fta", "fga", "fouls"]:
            model[label] = {}
            for metric in ["actual", "mean", "bias", "mae", "coverage90"]:
                a = game_values(
                    rows, lambda r: r["models"][name].get(label, {}).get(metric)
                )
                model[label][metric] = float(a.mean()) if len(a) else None
        model["generated"] = {}
        for key in rows[0]["models"]["candidate"]["generated"]:
            a = game_values(
                rows, lambda r: r["models"][name].get("generated", {}).get(key)
            )
            model["generated"][key] = float(a.mean()) if len(a) else None
        for metric in ["ot_probability", "ot_brier"]:
            model[metric] = float(
                game_values(rows, lambda r: r["models"][name][metric]).mean()
            )
        model["ot_observed"] = float(game_values(rows, lambda r: r["actual_ot"]).mean())
        model["total_bias_interval"] = ci(
            game_values(rows, lambda r: r["models"][name]["final"]["total"]["bias"])
        )
        model["fta_bias_interval"] = ci(
            game_values(rows, lambda r: r["models"][name].get("fta", {}).get("bias"))
        )
        out["models"][name] = model
    for base in ["current100", "none"]:
        out["comparisons"][base] = {
            target: {
                metric: ci(
                    game_values(
                        rows,
                        lambda r: r["models"]["candidate"]["final"][target][metric]
                        - r["models"][base]["final"][target][metric],
                    )
                )
                for metric in ["crps", "mae", "bias"]
            }
            for target in ["total", "margin"]
        }
    return out


def summarize(rows):
    result = dict(
        created_at_utc=now(),
        calibration_sha256=sha(OUT / "calibration.json"),
        groups={},
        defaults_changed=False,
    )
    for group, rr in [
        ("development", [r for r in rows if r["season"] == 2025]),
        (
            "previous_2026",
            [r for r in rows if r["season"] == 2026 and r["scope"] == "random"],
        ),
        ("fresh_2026", [r for r in rows if r["scope"] == "fresh"]),
    ]:
        slices = {
            key: [r for r in rr if r["time_bucket"] == key]
            for key in [
                "first_half",
                "halftime",
                "1200",
                "300",
                "120",
                "60",
                "30",
                "15",
            ]
        }
        slices.update(
            late_under2=[r for r in rr if r["period"] == 2 and r["remaining"] <= 120],
            late_close=[
                r
                for r in rr
                if r["period"] == 2
                and r["remaining"] <= 120
                and abs(r["score"][0] - r["score"][1]) <= 8
            ],
            bonus=[r for r in rr if r["period"] == 2 and max(r["team_fouls"]) >= 7],
            no_bonus=[r for r in rr if r["period"] == 2 and max(r["team_fouls"]) < 7],
        )
        if group != "fresh_2026":
            slices.update(
                cold_early=[
                    r
                    for r in rr
                    if r["time_bucket"] in ["first_half", "halftime", "1200"]
                    and r["phase_centered_surprise"] < -0.15
                ],
                hot_early=[
                    r
                    for r in rr
                    if r["time_bucket"] in ["first_half", "halftime", "1200"]
                    and r["phase_centered_surprise"] > 0.15
                ],
            )
        result["groups"][group] = dict(
            overall=aggregate(rr), slices={k: aggregate(v) for k, v in slices.items()}
        )
    ties = [r for r in rows if r["scope"] == "tied_late"]
    result["tied_late"] = aggregate(ties)
    result["maximum_candidate_total_mcse"] = max(
        r["models"]["candidate"]["total_mcse"] for r in rows
    )
    write(OUT / "evaluation.json", result)


def main():
    verify_frozen()
    locked = read(OUT / "calibration.json")
    for path, digest in locked["files"].items():
        assert sha(ROOT / path) == digest, path
    start = time.monotonic()
    if (DATA / "simulations.json").exists():
        rows = read(DATA / "simulations.json")
    else:
        states = read(DATA / "states.json")
        old = {r["state_id"]: r for r in read(OLD / "simulations.json")}
        rows = []
        with ProcessPoolExecutor(
            max_workers=4,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=init,
        ) as pool:
            tasks = [pool.submit(one, (s, old.get(s["state_id"]))) for s in states]
            for i, task in enumerate(as_completed(tasks)):
                rows.append(task.result())
                if (i + 1) % 500 == 0:
                    print(
                        "evaluated",
                        i + 1,
                        "/",
                        len(states),
                        "seconds",
                        round(time.monotonic() - start),
                        flush=True,
                    )
        rows.sort(key=lambda r: r["state_id"])
        write(DATA / "simulations.json", rows)
    summarize(rows)
    verify_frozen()
    print("evaluation complete", len(rows), round(time.monotonic() - start), flush=True)


if __name__ == "__main__":
    main()
