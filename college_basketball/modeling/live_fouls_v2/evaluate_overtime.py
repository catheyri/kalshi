"""Supplement: final-score forecasts from already-in-overtime states."""
from config import *
from candidate import FoulSimulator
from evaluate import metrics
from evaluate_candidate import ci


def main():
    verify_frozen()
    states = [
        s
        for s in read(LIVE_DATA / "snapshots.json")
        if s["season"] == 2026 and s["period"] > 2
    ]
    prior = priors()
    models = dict(
        none=FoulSimulator("frozen", IDENTITY, repaired=False),
        candidate=FoulSimulator("frozen"),
    )
    rows, rejected = [], 0
    for s in states:
        if s["game_id"] not in prior:
            rejected += 1
            continue
        try:
            models["candidate"].inputs(features(s))
        except ValueError:
            rejected += 1
            continue
        center = (
            np.array(s["score"]) + np.array(s["mean_prior"]) * s["remaining"] / 2400
        )
        thresholds = (
            np.floor(center.sum()) + 0.5 + np.array([-6, -3, 0, 3, 6]),
            np.floor(center[0] - center[1]) + 0.5 + np.array([-6, -3, 0, 3, 6]),
        )
        row = dict(
            game_id=s["game_id"],
            remaining=s["remaining"],
            period=s["period"],
            actual_additional_ot=int(
                prior[s["game_id"]]["status_period"] > s["period"]
            ),
            models={},
        )
        for name, model in models.items():
            _, final, st = model.draws(
                features(s),
                2048,
                (int(s["game_id"]) + 31 * int(s["anchor_id"]) + SEED) % (2**31 - 1),
            )
            p = float(np.mean(st[:, 4] > 0))
            row["models"][name] = dict(
                final=metrics(final, s["actual_final"], thresholds),
                additional_ot_probability=p,
                additional_ot_brier=(p - row["actual_additional_ot"]) ** 2,
            )
        rows.append(row)
    out = dict(
        created_at_utc=now(),
        states=len(rows),
        games=len({r["game_id"] for r in rows}),
        rejected=rejected,
        clock_range=[
            min(r["remaining"] for r in rows),
            max(r["remaining"] for r in rows),
        ],
        states_over_two_minutes=sum(r["remaining"] > 120 for r in rows),
        calibration_sha256=sha(OUT / "calibration.json"),
        models={},
        paired={},
        defaults_changed=False,
    )
    for name in models:
        out["models"][name] = {
            target: {
                key: float(
                    np.mean([r["models"][name]["final"][target][key] for r in rows])
                )
                for key in ["bias", "mae", "crps", "coverage90"]
            }
            for target in ["total", "margin"]
        }
        for key in ["additional_ot_probability", "additional_ot_brier"]:
            out["models"][name][key] = float(
                np.mean([r["models"][name][key] for r in rows])
            )
    out["actual_additional_ot_rate"] = float(
        np.mean([r["actual_additional_ot"] for r in rows])
    )
    for target in ["total", "margin"]:
        out["paired"][target] = ci(
            np.array(
                [
                    r["models"]["candidate"]["final"][target]["crps"]
                    - r["models"]["none"]["final"][target]["crps"]
                    for r in rows
                ]
            )
        )
    write(DATA / "overtime_simulations.json", rows)
    write(OUT / "overtime_validation.json", out)
    verify_frozen()
    print(out, flush=True)


if __name__ == "__main__":
    main()
