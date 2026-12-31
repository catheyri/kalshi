"""Matched-seed, fixed-parameter comparison; never calibrates on this sample."""
from context import *
import sys

sys.path.insert(0, str(PREVIOUS))
import study as frozen

VolumeSimulator = frozen.VolumeSimulator
V2 = frozen.V2
verify_frozen = frozen.verify_frozen
from scoring import score
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import multiprocessing
import time

MODELS = {}


def init():
    par = read(V2 / "results/calibration.json")["parameters"]
    MODELS.update(
        default=VolumeSimulator("frozen", par, False),
        tempo=VolumeSimulator("frozen", par, True),
    )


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
            "phase",
        ]
    }
    n = 4096 if s["period"] == 3 else 2048
    row["models"] = {name: score(s, model, n) for name, model in MODELS.items()}
    return row


def values(rows, getter):
    grouped, weights = defaultdict(list), {}
    for r in rows:
        v = getter(r)
        if v is not None:
            grouped[r["game_id"]].append(v)
            weights[r["game_id"]] = r["sample_weight"]
    ids = sorted(grouped)
    return np.array([np.mean(grouped[g]) for g in ids]), np.array(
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
    samples = []
    for _ in range(25):
        ix = rng.integers(0, len(v), (100, len(v)))
        samples.extend(np.sum(v[ix] * w[ix], axis=1) / np.sum(w[ix], axis=1))
    return dict(
        mean=float(np.average(v, weights=w)),
        ci95=np.quantile(samples, [0.025, 0.975]).tolist(),
        games=len(v),
    )


def aggregate(rows):
    out = dict(
        states=len(rows), games=len({r["game_id"] for r in rows}), models={}, paired={}
    )
    if not rows:
        return out
    for name in MODELS:
        scores = {
            target: {
                m: mean(rows, lambda r: r["models"][name]["final"][target][m])
                for m in [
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
        quantities = {}
        for scope in ["regulation", "final"]:
            rr = [r for r in rows if scope in r["models"][name]["quantities"]]
            if rr:
                quantities[scope] = {
                    field: mean(
                        rr,
                        lambda r: r["models"][name]["quantities"][scope][field]["bias"],
                    )
                    for field in ["points", "fta", "fga", "fouls", "turnovers", "oreb"]
                }
        out["models"][name] = dict(
            scores=scores,
            quantities_bias=quantities,
            ot={
                k: mean(rows, lambda r: r["models"][name][k])
                for k in ["ot_probability", "ot_actual", "ot_brier"]
            },
        )
    for target in ["total", "margin"]:
        out["paired"][target] = {
            m: interval(
                rows,
                lambda r: r["models"]["tempo"]["final"][target][m]
                - r["models"]["default"]["final"][target][m],
            )
            for m in ["bias", "mae", "crps"]
        }
    out["paired"]["ot_brier"] = interval(
        rows,
        lambda r: r["models"]["tempo"]["ot_brier"] - r["models"]["default"]["ot_brier"],
    )
    return out


def summarize(rows):
    groups = {}
    for name, rr in [
        ("fresh_2027", [r for r in rows if r["scope"] == "fresh"]),
        ("repeat_2027", [r for r in rows if r["scope"] == "repeat"]),
        (
            "overtime_2026",
            [r for r in rows if r["scope"] == "overtime" and r["season"] == 2026],
        ),
        (
            "overtime_2027",
            [r for r in rows if r["scope"] == "overtime" and r["season"] == 2027],
        ),
        ("pending_free_throws", [r for r in rows if r["scope"].startswith("pending_")]),
    ]:
        slices = {
            k: [r for r in rr if r["checkpoint"] == k]
            for k in sorted({r["checkpoint"] for r in rr})
        }
        if name in ["fresh_2027", "repeat_2027"]:
            slices["late_under2"] = [
                r for r in rr if r["period"] == 2 and r["remaining"] <= 120
            ]
            slices["late_close"] = [
                r
                for r in slices["late_under2"]
                if abs(r["score"][0] - r["score"][1]) <= 8
            ]
            slices["unweighted"] = [dict(r, sample_weight=1.0) for r in rr]
        groups[name] = dict(
            overall=aggregate(rr), slices={k: aggregate(v) for k, v in slices.items()}
        )
    write(
        OUT / "evaluation.json",
        dict(
            created_at_utc=now(),
            groups=groups,
            lock_sha256=sha(OUT / "execution_lock.json"),
            rows_sha256=sha(DATA / "evaluation_rows.json"),
            defaults_changed=False,
        ),
    )


def main():
    verify_frozen()
    lock = read(OUT / "execution_lock.json")
    for path, digest in lock["files"].items():
        assert sha(ROOT / path) == digest, path
    init()
    start = time.monotonic()
    states = read(DATA / "states.json")
    path = DATA / "evaluation_rows.json"
    if path.exists():
        rows = read(path)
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
        write(path, sorted(rows, key=lambda r: r["state_id"]))
    summarize(rows)
    verify_frozen()
    print("finished", len(rows), round(time.monotonic() - start), flush=True)


if __name__ == "__main__":
    main()
