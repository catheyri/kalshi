from settings import *
from volume_model import VolumeSimulator
from scoring import score
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import multiprocessing, time

MODELS = {}


def init():
    par = read(V2 / "results/calibration.json")["parameters"]
    for year, tag in [(2025, "development"), (2026, "frozen")]:
        MODELS[year] = {
            "v2": VolumeSimulator(tag, par, False),
            "reference_only": VolumeSimulator(tag, par, True),
        }


def one(s):
    r = {
        k: s[k]
        for k in [
            "game_id",
            "state_id",
            "season",
            "scope",
            "checkpoint",
            "period",
            "remaining",
        ]
    }
    r["models"] = {"v2": score(s, MODELS[s["season"]]["v2"], 1024)}
    if s["season"] == 2026 and s["checkpoint"] == "halftime":
        r["models"]["reference_only"] = score(
            s, MODELS[s["season"]]["reference_only"], 1024
        )
    return r


def main():
    verify_frozen()
    fresh = set(read(OUT / "selection.json")["fresh_2026"])
    states = [
        s
        for s in read(DATA / "states.json")
        if s["scope"] in ["train", "diagnostic", "ot_train", "ot_diagnostic"]
        and s["game_id"] not in fresh
    ]
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(
        max_workers=4, mp_context=multiprocessing.get_context("spawn"), initializer=init
    ) as pool:
        jobs = [pool.submit(one, s) for s in states]
        for i, j in enumerate(as_completed(jobs)):
            rows.append(j.result())
            if (i + 1) % 500 == 0:
                print(
                    "diagnosed",
                    i + 1,
                    "/",
                    len(states),
                    "seconds",
                    round(time.monotonic() - start),
                    flush=True,
                )
    write(DATA / "diagnostic_simulations.json", rows)
    report = {}
    for key in sorted({(s["season"], s["scope"], s["checkpoint"]) for s in rows}):
        rr = [s for s in rows if (s["season"], s["scope"], s["checkpoint"]) == key]
        summary = dict(games=len({r["game_id"] for r in rr}), models={})
        for name in rr[0]["models"]:
            a = dict(
                final={
                    target: {
                        metric: float(
                            np.mean(
                                [r["models"][name]["final"][target][metric] for r in rr]
                            )
                        )
                        for metric in ["bias", "mae", "crps"]
                    }
                    for target in ["total", "margin"]
                },
                ot_predicted=float(
                    np.mean([r["models"][name]["ot_probability"] for r in rr])
                ),
                ot_actual=float(np.mean([r["models"][name]["ot_actual"] for r in rr])),
                quantities={},
            )
            for scope in ["final", "regulation", "period"]:
                valid = [
                    r["models"][name]["quantities"][scope]
                    for r in rr
                    if scope in r["models"][name]["quantities"]
                ]
                if valid:
                    a["quantities"][scope] = {
                        field: {
                            k: float(np.mean([v[field][k] for v in valid]))
                            for k in ["predicted", "actual", "bias"]
                        }
                        for field in valid[0]
                    }
            summary["models"][name] = a
        report["|".join(map(str, key))] = summary
    write(
        OUT / "diagnostics.json",
        dict(created_at_utc=now(), groups=report, defaults_changed=False),
    )
    verify_frozen()
    print("diagnostics complete", round(time.monotonic() - start), flush=True)


if __name__ == "__main__":
    main()
