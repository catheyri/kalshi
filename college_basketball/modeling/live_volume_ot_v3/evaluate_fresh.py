from settings import *
from simulator_v3 import TransitionSimulator
from volume_model import VolumeSimulator
from scoring import score, FIELDS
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
            "v3": TransitionSimulator(tag),
        }


def one(s):
    row = {
        k: s[k]
        for k in [
            "state_id",
            "game_id",
            "season",
            "scope",
            "checkpoint",
            "period",
            "remaining",
            "score",
            "sample_weight",
            "diagnostic_overlap",
        ]
    }
    names = ["v2", "v3"] + (["reference_only"] if s["checkpoint"] == "halftime" else [])
    row["models"] = {name: score(s, MODELS[s["season"]][name]) for name in names}
    return row


def values(rows, getter):
    bygame = defaultdict(list)
    weights = {}
    for r in rows:
        x = getter(r)
        if x is not None:
            bygame[r["game_id"]].append(x)
            weights[r["game_id"]] = r["sample_weight"]
    ids = sorted(bygame)
    return np.array([np.mean(bygame[g]) for g in ids]), np.array(
        [weights[g] for g in ids]
    )


def mean(rows, getter):
    v, w = values(rows, getter)
    return float(np.average(v, weights=w)) if len(v) else None


def interval(rows, getter):
    v, w = values(rows, getter)
    if not len(v):
        return None
    rng = np.random.default_rng(SEED)
    b = []
    for _ in range(1500):
        ix = rng.integers(0, len(v), len(v))
        b.append(np.average(v[ix], weights=w[ix]))
    return dict(
        mean=float(np.average(v, weights=w)),
        ci95=np.quantile(b, [0.025, 0.975]).tolist(),
        games=len(v),
    )


def aggregate(rows):
    out = dict(
        states=len(rows), games=len({r["game_id"] for r in rows}), models={}, paired={}
    )
    if not rows:
        return out
    for name in ["v2", "v3", "reference_only"]:
        rr = [r for r in rows if name in r["models"]]
        if len(rr) != len(rows):
            continue
        a = dict(scores={}, quantities={})
        for scope in ["final", "regulation"]:
            if scope not in rr[0]["models"][name]:
                continue
            a["scores"][scope] = {
                target: {
                    metric: mean(rr, lambda r: r["models"][name][scope][target][metric])
                    for metric in [
                        "bias",
                        "mae",
                        "crps",
                        "coverage90",
                        "brier",
                        "interval_width",
                    ]
                }
                for target in ["total", "margin"]
            }
        for scope in ["final", "regulation", "period"]:
            qs = [r for r in rr if scope in r["models"][name]["quantities"]]
            if not qs:
                continue
            a["quantities"][scope] = {
                field: {
                    metric: mean(
                        qs,
                        lambda r: r["models"][name]["quantities"][scope][field][metric],
                    )
                    for metric in ["predicted", "actual", "bias"]
                }
                for field in FIELDS
            }
        a["ot"] = {
            key: mean(rr, lambda r: r["models"][name][key])
            for key in ["ot_probability", "ot_actual", "ot_brier"]
        }
        a["total_bias_interval"] = interval(
            rr, lambda r: r["models"][name]["final"]["total"]["bias"]
        )
        a["ot_bias_interval"] = interval(
            rr,
            lambda r: r["models"][name]["ot_probability"]
            - r["models"][name]["ot_actual"],
        )
        out["models"][name] = a
    for target in ["total", "margin"]:
        out["paired"][target] = {
            metric: interval(
                rows,
                lambda r: r["models"]["v3"]["final"][target][metric]
                - r["models"]["v2"]["final"][target][metric],
            )
            for metric in ["mae", "crps", "bias"]
        }
    return out


def summarize(rows):
    sel = read(OUT / "selection.json")
    freshids = set(sel["fresh_2026"])
    out = dict(
        created_at_utc=now(),
        calibration_sha256=sha(OUT / "calibration.json"),
        groups={},
        defaults_changed=False,
    )
    for group, rr in [
        ("fresh_2026", [r for r in rows if r["scope"] == "fresh" and r["period"] <= 2]),
        ("fresh_ot_2025", [r for r in rows if r["scope"] == "ot_holdout"]),
        (
            "fresh_ot_2026",
            [r for r in rows if r["game_id"] in freshids and r["period"] == 3],
        ),
        (
            "diagnostic_ot_2026",
            [
                r
                for r in rows
                if r["period"] == 3
                and r["season"] == 2026
                and r["game_id"] not in freshids
            ],
        ),
    ]:
        slices = {
            k: [r for r in rr if r["checkpoint"] == k]
            for k in sorted({r["checkpoint"] for r in rr})
        }
        if group == "fresh_2026":
            slices["late_under2"] = [
                r for r in rr if r["period"] == 2 and r["remaining"] <= 120
            ]
            slices["late_close"] = [
                r
                for r in rr
                if r["period"] == 2
                and r["remaining"] <= 120
                and abs(r["score"][0] - r["score"][1]) <= 8
            ]
        out["groups"][group] = dict(
            overall=aggregate(rr), slices={k: aggregate(v) for k, v in slices.items()}
        )
    fresh = [r for r in rows if r["scope"] == "fresh" and r["period"] <= 2]
    unweighted = [dict(r, sample_weight=1.0) for r in fresh]
    out["unweighted_fresh_halftime"] = aggregate(
        [r for r in unweighted if r["checkpoint"] == "halftime"]
    )
    out["max_total_mcse"] = max(r["models"]["v3"]["total_mcse"] for r in rows)
    write(OUT / "evaluation.json", out)


def main():
    verify_frozen()
    lock = read(OUT / "calibration.json")
    for p, h in lock["files"].items():
        assert sha(ROOT / p) == h, p
    start = time.monotonic()
    sel = read(OUT / "selection.json")
    freshids = set(sel["fresh_2026"])
    states = [
        s
        for s in read(DATA / "states.json")
        if s["scope"] in ["fresh", "ot_holdout", "ot_diagnostic"]
    ]
    # These are evaluation weights only, including fresh games whose OT
    # checkpoints are also marked as previously seen diagnostics.
    states = [
        dict(s, sample_weight=sel["sampling_weights"].get(s["game_id"], 1.0))
        for s in states
    ]
    if (DATA / "evaluation_simulations.json").exists():
        rows = read(DATA / "evaluation_simulations.json")
    else:
        rows = []
        with ProcessPoolExecutor(
            max_workers=4,
            mp_context=multiprocessing.get_context("spawn"),
            initializer=init,
        ) as pool:
            jobs = [pool.submit(one, s) for s in states]
            for i, j in enumerate(as_completed(jobs)):
                rows.append(j.result())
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
        write(
            DATA / "evaluation_simulations.json",
            sorted(rows, key=lambda r: r["state_id"]),
        )
    summarize(rows)
    verify_frozen()
    print("evaluation finished", len(rows), round(time.monotonic() - start), flush=True)


if __name__ == "__main__":
    main()
