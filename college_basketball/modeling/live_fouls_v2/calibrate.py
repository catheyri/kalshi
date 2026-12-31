"""Fit 2025 structural moments only; lock before evaluating 2026."""
from config import *
from candidate import FoulSimulator
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from collections import defaultdict
import time
import argparse

STATES = None
MODEL = None
DRAWS = 512


def init():
    global STATES, MODEL
    STATES = [
        s
        for s in read(DATA / "states.json")
        if s["season"] == 2025
        and s["scope"] == "random"
        and (s["time_bucket"] == "halftime" or s.get("actual_h1_moments"))
    ]
    MODEL = FoulSimulator("development", IDENTITY)


def evaluate(task):
    phase, par, draws = task[:3]
    shard = task[3] if len(task) > 3 else None
    MODEL.calibration = np.asarray(par)
    grouped = defaultdict(list)
    for s in STATES:
        if shard is not None and int(s["game_id"]) % 4 != shard:
            continue
        if (phase == 1 and not s.get("actual_h1_moments")) or (
            phase == 2 and s["time_bucket"] != "halftime"
        ):
            continue
        if (
            s.get("actual_remaining_fga") is None
            or s.get("actual_remaining_fta") is None
        ):
            continue
        _, final, stats = MODEL.draws(
            features(s),
            draws,
            (int(s["game_id"]) + 31 * int(s["anchor_id"]) + SEED) % (2**31 - 1),
        )
        if phase == 1:
            pred = stats[:, 22:26].mean(axis=0)
            pred[0] -= sum(s["score"])
            actual = s["actual_h1_moments"]
        else:
            pred = np.array(
                [
                    (final.sum(axis=1) - sum(s["score"])).mean(),
                    stats[:, 2:4].sum(axis=1).mean(),
                    stats[:, 7:9].sum(axis=1).mean(),
                    stats[:, 9:11].sum(axis=1).mean(),
                ]
            )
            actual = [
                sum(s["actual_final"]) - sum(s["score"]),
                sum(s["actual_remaining_fta"]),
                sum(s["actual_remaining_fga"]),
                sum(s["actual_remaining_fouls"]),
            ]
        grouped[s["game_id"]].append([pred, actual])
    pergame = np.array([np.mean(v, axis=0) for v in grouped.values()])
    return dict(
        predicted=pergame[:, 0].mean(axis=0).tolist(),
        actual=pergame[:, 1].mean(axis=0).tolist(),
        residual=(pergame[:, 0] - pergame[:, 1]).mean(axis=0).tolist(),
        games=len(grouped),
        states=sum(map(len, grouped.values())),
    )


def main():
    verify_frozen()
    ap = argparse.ArgumentParser()
    ap.add_argument("--warm-start", type=Path)
    args = ap.parse_args()
    if (DATA / "simulations.json").exists() or (OUT / "evaluation.json").exists():
        raise RuntimeError("Evaluation has begun; calibration is immutable")
    if (OUT / "calibration.json").exists() and not args.warm_start:
        raise RuntimeError("Calibration already locked; do not refit after evaluation")
    start = time.monotonic()
    par = IDENTITY.copy()
    warm = None
    if args.warm_start:
        warm = read(args.warm_start)
        assert warm["selected_on_season"] == 2025
        par = np.asarray(warm["parameters"], float)
    history = []
    lower = np.array([0.4, 0.4, 0.6, -0.5])
    upper = np.array([4.0, 4.0, 1.8, 0.5])
    with ProcessPoolExecutor(
        max_workers=4, mp_context=multiprocessing.get_context("spawn"), initializer=init
    ) as pool:
        for phase in [2, 1]:
            off = 0 if phase == 1 else 4
            for iteration in range(4):
                base = pool.submit(evaluate, (phase, par.tolist(), DRAWS)).result()
                residual = np.array(base["residual"])
                record = dict(
                    phase=phase, iteration=iteration, parameters=par.tolist(), **base
                )
                history.append(record)
                write(OUT / "calibration_progress.json", history)
                print(
                    "calibration",
                    phase,
                    iteration,
                    np.round(par, 4).tolist(),
                    "residual points/FTA/FGA/fouls",
                    np.round(residual, 3).tolist(),
                    "seconds",
                    round(time.monotonic() - start),
                    flush=True,
                )
                if np.max(np.abs(residual)) < 0.2:
                    break
                steps = np.array([0.12, 0.12, 0.06, 0.04])
                tasks = []
                for k in range(4):
                    p = par.copy()
                    p[off + k] += steps[k]
                    tasks.append((phase, p.tolist(), DRAWS))
                vals = list(pool.map(evaluate, tasks))
                jac = np.column_stack(
                    [
                        (np.array(v["predicted"]) - np.array(base["predicted"]))
                        / steps[k]
                        for k, v in enumerate(vals)
                    ]
                )
                # Newton update on four observable aggregate moments; bounded to avoid a large noisy step.
                delta = np.linalg.lstsq(jac, -residual, rcond=0.03)[0]
                delta = np.clip(delta, [-0.6, -0.6, -0.25, -0.2], [0.6, 0.6, 0.25, 0.2])
                par[off : off + 4] = np.clip(par[off : off + 4] + delta, lower, upper)
                record["jacobian"] = jac.tolist()
                record["step"] = delta.tolist()
        final = {}
        tasks = [
            (phase, par.tolist(), 2048, shard) for phase in [1, 2] for shard in range(4)
        ]
        values = list(pool.map(evaluate, tasks))
        for phase in [1, 2]:
            subset = values[(phase - 1) * 4 : phase * 4]
            weights = np.array([v["games"] for v in subset])
            final[str(phase)] = {
                key: np.average(
                    [v[key] for v in subset], axis=0, weights=weights
                ).tolist()
                for key in ["predicted", "actual", "residual"]
            }
            final[str(phase)].update(
                games=int(weights.sum()), states=sum(v["states"] for v in subset)
            )
    result = dict(
        created_at_utc=now(),
        selected_on_season=2025,
        event_training_seasons=[2024],
        parameter_names=PARAMETERS,
        parameters=par.tolist(),
        warm_start=None
        if warm is None
        else dict(
            path=str(args.warm_start.resolve().relative_to(ROOT)),
            sha256=sha(args.warm_start),
            reason="Correct halftime boundary labels before any 2026 evaluation; recheck convergence on corrected 2025 targets.",
        ),
        history=history,
        final_development_moments=final,
        moment_order=[
            "remaining_points",
            "remaining_fta",
            "remaining_fga",
            "remaining_counted_fouls",
        ],
        efficiency_update=False,
        defaults_changed=False,
        files={
            str(p.relative_to(ROOT)): sha(p)
            for p in [
                HERE / "protocol.json",
                HERE / "candidate.py",
                HERE / "kernel.py",
                HERE / "calibrate.py",
                DATA / "development.npz",
                DATA / "frozen.npz",
                DATA / "states.json",
                OUT / "fresh_selection.json",
            ]
        },
    )
    write(OUT / "calibration.json", result)
    verify_frozen()
    print(
        "LOCKED calibration",
        par.tolist(),
        final,
        "seconds",
        round(time.monotonic() - start),
        flush=True,
    )


if __name__ == "__main__":
    main()
