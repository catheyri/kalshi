"""Freeze this historical candidate before evaluating its later season."""
from common import *


def main():
    destination = HERE / "evaluation_freeze.json"
    if destination.exists():
        raise FileExistsError("Existing evaluation freeze is immutable")
    b = read(DATA / "frozen.json")
    cal = read(HERE / "calibration.json")
    for k in [
        "hazard_scale",
        "hazard_late_scale",
        "shot_logit_intercept",
        "latent_logit_sd",
        "in_game_efficiency_prior_possessions",
    ]:
        b[k] = cal[k]
    b["calibration_selection_season"] = cal["selected_on_season"]
    write(DATA / "frozen.json", b)
    source = [
        HERE / p
        for p in [
            "rules.py",
            "behavior.py",
            "simulator.py",
            "replay.py",
            "evaluate.py",
            "common.py",
            "live.py",
            "build_midstates.py",
            "protocol.json",
            "calibration.json",
        ]
    ]
    data = [
        DATA / p
        for p in [
            "frozen.json",
            "frozen.npz",
            "snapshots.json",
            "mid_snapshots.json",
            "training_rows.npz",
            "free_throws.json",
        ]
    ]
    write(
        destination,
        dict(
            frozen_at_utc=now(),
            training_seasons=b["training_seasons"],
            evaluation_season=2026,
            files={str(p.relative_to(ROOT)): sha(p) for p in source + data},
            defaults_changed=False,
        ),
    )
    print("Frozen candidate and evaluation inputs", flush=True)


if __name__ == "__main__":
    main()
