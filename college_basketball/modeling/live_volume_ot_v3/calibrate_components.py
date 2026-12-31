"""Joint component calibration on 2025 only; no fresh evaluation until locked."""
from settings import *
from simulator_v3 import TransitionSimulator, old_parameters, PARAMETER_NAMES
from scoring import quantities
from concurrent.futures import ProcessPoolExecutor
import multiprocessing, time

STATES = {}
MODEL = None


def init():
    global STATES, MODEL
    s = read(DATA / "states.json")
    STATES = {
        0: [
            x
            for x in s
            if x["scope"] == "train"
            and x["checkpoint"] == "h1_10min"
            and x["actual_stats_period"] is not None
        ],
        1: [
            x
            for x in s
            if x["scope"] == "train"
            and x["checkpoint"] == "halftime"
            and x["actual_stats_reg"] is not None
        ],
        2: [
            x
            for x in s
            if x["scope"] == "ot_train"
            and x["checkpoint"] == "ot1_240"
            and x["actual_stats_period"] is not None
        ],
    }
    MODEL = TransitionSimulator("development", old_parameters())


def evaluate(task):
    phase, par, draws = task[:3]
    shard = task[3] if len(task) > 3 else None
    MODEL.calibration = np.asarray(par, float)
    pred = []
    actual = []
    for s in STATES[phase]:
        if shard is not None and int(s["game_id"]) % 4 != shard:
            continue
        reg, final, st = MODEL.draws(
            features(s),
            draws,
            (int(s["game_id"]) + 31 * int(s["anchor_id"]) + SEED) % (2**31 - 1),
        )
        values, a = quantities(
            s, reg, final, st, "regulation" if phase == 1 else "period"
        )
        pred.append(values[:, :7].mean(axis=0))
        actual.append(a[:7])
    pred, actual = np.array(pred), np.array(actual)
    return dict(
        predicted=pred.mean(axis=0).tolist(),
        actual=actual.mean(axis=0).tolist(),
        residual=(pred - actual).mean(axis=0).tolist(),
        games=len(pred),
    )


def main():
    verify_frozen()
    if (OUT / "calibration.json").exists() or (
        DATA / "evaluation_simulations.json"
    ).exists():
        raise RuntimeError("Candidate already locked/evaluated")
    par = old_parameters()
    history = []
    start = time.monotonic()
    lo = np.array([0.4, 0.4, 0.5, -0.5, 0.25, -1.0, -0.6])
    hi = np.array([4.0, 4.0, 1.8, 0.5, 2.0, 1.0, 0.6])
    steps = np.array([0.12, 0.12, 0.06, 0.04, 0.12, 0.12, 0.08])
    with ProcessPoolExecutor(
        max_workers=4, mp_context=multiprocessing.get_context("spawn"), initializer=init
    ) as pool:
        for phase in [1, 0, 2]:
            for iteration in range(5):
                base = pool.submit(evaluate, (phase, par.tolist(), 512)).result()
                r = np.array(base["residual"])
                record = dict(
                    phase=phase, iteration=iteration, parameters=par.tolist(), **base
                )
                history.append(record)
                write(OUT / "calibration_progress.json", history)
                print(
                    "fit",
                    phase,
                    iteration,
                    "parameters",
                    np.round(par[phase], 4).tolist(),
                    "residual points/FTA/FGA/fouls/TO/OREB/FTM",
                    np.round(r, 3).tolist(),
                    "seconds",
                    round(time.monotonic() - start),
                    flush=True,
                )
                if np.max(abs(r)) < 0.15:
                    break
                tasks = []
                for k in range(7):
                    p = par.copy()
                    p[phase, k] += steps[k]
                    tasks.append((phase, p.tolist(), 512))
                vals = list(pool.map(evaluate, tasks))
                jac = np.column_stack(
                    [
                        (np.array(v["predicted"]) - np.array(base["predicted"]))
                        / steps[k]
                        for k, v in enumerate(vals)
                    ]
                )
                delta = np.linalg.lstsq(jac, -r, rcond=0.002)[0]
                delta = np.clip(
                    delta,
                    [-0.5, -0.5, -0.2, -0.15, -0.3, -0.5, -0.3],
                    [0.5, 0.5, 0.2, 0.15, 0.3, 0.5, 0.3],
                )
                par[phase] = np.clip(par[phase] + delta, lo, hi)
                record["jacobian"] = jac.tolist()
                record["step"] = delta.tolist()
        vals = list(
            pool.map(
                evaluate,
                [
                    (phase, par.tolist(), 2048, shard)
                    for phase in range(3)
                    for shard in range(4)
                ],
            )
        )
        final = {}
        for phase in range(3):
            v = vals[4 * phase : 4 * phase + 4]
            w = np.array([x["games"] for x in v])
            final[str(phase)] = {
                k: np.average([x[k] for x in v], axis=0, weights=w).tolist()
                for k in ["predicted", "actual", "residual"]
            }
            final[str(phase)]["games"] = int(w.sum())
    paths = [
        HERE / "protocol.json",
        OUT / "selection.json",
        OUT / "pace_reference.json",
        HERE / "simulator_v3.py",
        HERE / "transition_kernel.py",
        HERE / "calibrate_components.py",
        DATA / "states.json",
    ]
    write(
        OUT / "calibration.json",
        dict(
            created_at_utc=now(),
            training_season=2025,
            event_training_seasons=[2024],
            parameters=par.tolist(),
            parameter_names=PARAMETER_NAMES,
            phase_order=["first_half", "second_half", "overtime"],
            moment_order=["points", "FTA", "FGA", "fouls", "turnovers", "OREB", "FTM"],
            history=history,
            final_moments=final,
            efficiency_update=False,
            defaults_changed=False,
            files={str(p.relative_to(ROOT)): sha(p) for p in paths},
        ),
    )
    verify_frozen()
    print(
        "LOCKED",
        par.tolist(),
        "final",
        final,
        "seconds",
        round(time.monotonic() - start),
        flush=True,
    )


if __name__ == "__main__":
    main()
