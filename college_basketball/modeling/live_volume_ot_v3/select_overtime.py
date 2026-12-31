"""Constrain the poorly identified OT foul split before any fresh evaluation."""
from settings import *
from simulator_v3 import old_parameters
from calibrate_components import init, evaluate
from concurrent.futures import ProcessPoolExecutor
import multiprocessing, time


def bind(x, base):
    par = np.array(base, float).copy()
    old = old_parameters()[2]
    par[2] = [
        old[0] * np.exp(x[0]),
        old[1] * np.exp(x[0]),
        x[1],
        old[3],
        x[2],
        x[3],
        x[4],
    ]
    return par


def main():
    verify_frozen()
    if (DATA / "evaluation_simulations.json").exists():
        raise RuntimeError("Fresh evaluation already started")
    path = OUT / "unconstrained_ot_calibration.json"
    if path.exists():
        raise RuntimeError("OT selection already performed")
    draft = read(OUT / "calibration.json")
    write(path, draft)
    old = old_parameters()[2]
    x = np.array([0.0, old[2], 1.0, 0.0, 0.0])
    steps = np.array([0.1, 0.06, 0.1, 0.1, 0.08])
    indices = [1, 2, 4, 5, 6]
    lo = np.array([-0.6, 0.6, 0.5, -0.6, -0.4])
    hi = np.array([0.6, 1.5, 1.5, 0.6, 0.4])
    history = []
    start = time.monotonic()
    with ProcessPoolExecutor(
        max_workers=4, mp_context=multiprocessing.get_context("spawn"), initializer=init
    ) as pool:
        for iteration in range(5):
            par = bind(x, draft["parameters"])
            base = pool.submit(evaluate, (2, par.tolist(), 1024)).result()
            r = np.array(base["residual"])[indices]
            record = dict(
                iteration=iteration,
                free_parameters=x.tolist(),
                parameters=par[2].tolist(),
                **base
            )
            history.append(record)
            print(
                "constrained OT",
                iteration,
                "parameters",
                np.round(par[2], 4).tolist(),
                "all residuals",
                np.round(base["residual"], 3).tolist(),
                flush=True,
            )
            if np.max(abs(r)) < 0.1:
                break
            tasks = []
            for j in range(5):
                xx = x.copy()
                xx[j] += steps[j]
                tasks.append((2, bind(xx, draft["parameters"]).tolist(), 1024))
            vals = list(pool.map(evaluate, tasks))
            jac = np.column_stack(
                [
                    (
                        np.array(v["predicted"])[indices]
                        - np.array(base["predicted"])[indices]
                    )
                    / steps[j]
                    for j, v in enumerate(vals)
                ]
            )
            delta = np.linalg.lstsq(jac, -r, rcond=0.01)[0]
            delta = np.clip(delta, -0.25, 0.25)
            x = np.clip(x + delta, lo, hi)
            record["jacobian"] = jac.tolist()
            record["condition_number"] = float(np.linalg.cond(jac))
            record["step"] = delta.tolist()
        par = bind(x, draft["parameters"])
        vals = list(pool.map(evaluate, [(2, par.tolist(), 4096, k) for k in range(4)]))
        w = np.array([v["games"] for v in vals])
        final = {
            k: np.average([v[k] for v in vals], axis=0, weights=w).tolist()
            for k in ["predicted", "actual", "residual"]
        }
        final["games"] = int(w.sum())
    selected = {
        **draft,
        "created_at_utc": now(),
        "parameters": par.tolist(),
        "history": [r for r in draft["history"] if r["phase"] != 2],
        "ot_constrained_history": history,
        "ot_constraint": "Shared multiplier on common/shooting foul intensity; field-goal logit stays at v2. Fit FTA, FGA, turnovers, OREB, FTM only. Point and foul-count errors remain checks, not extra unstable OT fitting equations.",
        "unconstrained_development_sha256": sha(path),
    }
    selected["final_moments"]["2"] = final
    selected["files"].update(
        {
            str(p.relative_to(ROOT)): sha(p)
            for p in [
                HERE / "select_overtime.py",
                HERE / "settings.py",
                HERE / "volume_model.py",
                HERE / "volume_kernel.py",
                HERE / "scoring.py",
                HERE / "prepare_states.py",
                path,
            ]
        }
    )
    write(OUT / "calibration.json", selected)
    verify_frozen()
    print(
        "LOCKED selected OT",
        par[2].tolist(),
        "moments",
        final,
        "seconds",
        round(time.monotonic() - start),
        flush=True,
    )


if __name__ == "__main__":
    main()
