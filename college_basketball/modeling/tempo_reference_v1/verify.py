"""Mechanical checks before evaluation; no accuracy metrics are computed here."""
from study import *


def main():
    verify_frozen()
    sel = read(OUT / "selection.json")
    assert not sel["prior_primary_overlap"]
    assert not set(sel["primary_2026"]) & set(sel["excluded_previous_primary"])
    assert sha(HERE / "protocol.json") == sel["protocol_sha256"]
    states = read(DATA / "states.json")
    assert all(s["period"] == 3 for s in states if "ot1_" in s["checkpoint"])
    assert all(
        0
        <= s["target_remaining"] - s["remaining"]
        <= min(20, s["target_remaining"] / 2)
        for s in states
        if "target_remaining" in s
    )
    keys = [(s["game_id"], s["scope"], s["checkpoint"]) for s in states]
    assert len(keys) == len(set(keys)), "Duplicate checkpoints"
    assert all(not any(k.startswith("actual_") for k in features(s)) for s in states)
    prep = read(OUT / "preparation.json")
    for year in [2026, 2027]:
        assert (
            prep["audit"][f"{year}_games"]
            == prep["audit"][f"{year}_fga_verified"]
            == prep["audit"][f"{year}_fta_verified"]
        )
    sys.path.insert(0, str(HERE.parent / "defaults"))
    from live_backend import DefaultLiveSimulator

    portable = DefaultLiveSimulator()
    par = read(V2 / "results/calibration.json")["parameters"]
    baseline = VolumeSimulator("frozen", par, False)
    candidate = VolumeSimulator("frozen", par, True)
    patched = DefaultLiveSimulator()
    for key in ["pace_reference", "hazard_scale", "hazard_late_scale"]:
        patched.bundle[key] = candidate.bundle[key]
    tested = []
    for year in [2026, 2027]:
        for kind, predicate in [
            ("early", lambda s: s["checkpoint"] == "p1_1200"),
            ("halftime", lambda s: s["checkpoint"] == "halftime"),
            ("late", lambda s: s["period"] == 2 and s["remaining"] <= 60),
            ("overtime", lambda s: s["period"] == 3),
            ("pending_ft", lambda s: s["phase"] == "free_throw"),
        ]:
            s = next(s for s in states if s["season"] == year and predicate(s))
            f = features(s)
            for source, target in [(portable, baseline), (patched, candidate)]:
                a = source.draws(f, 1024, 729)
                b = target.draws(f, 1024, 729)
                np.testing.assert_array_equal(a[0], b[0])
                np.testing.assert_array_equal(a[1], b[1])
                np.testing.assert_array_equal(a[2], b[2][:, :27])
                st = b[2]
                np.testing.assert_array_equal(
                    b[1].sum(axis=1) - sum(s["score"]),
                    2 * st[:, 29] + 3 * st[:, 30] + st[:, 31],
                )
            x = dict(f)
            x.pop("observed_box")
            np.testing.assert_array_equal(
                candidate.inputs(f)[2], candidate.inputs(x)[2]
            )
            tested.append(dict(season=year, kind=kind, state_id=s["state_id"]))
    # Normalization is exactly neutral in development; only transfer changes.
    a = VolumeSimulator("development", par, False)
    b = VolumeSimulator("development", par, True)
    np.testing.assert_array_equal(a.draws(f, 1024, 8)[1], b.draws(f, 1024, 8)[1])
    write(
        OUT / "verification.json",
        dict(
            created_at_utc=now(),
            passed=True,
            checks=[
                "disjoint primary sample",
                "protocol immutable",
                "fixed first-OT causal clocks",
                "unique game checkpoints",
                "no actual labels in model features",
                "FGA/FTA independently reconcile for every selected game",
                "exact portable baseline and patched candidate draws",
                "score conservation",
                "raw efficiency update off",
                "development reference identity",
            ],
            tested_states=tested,
            paths_per_pair=1024,
        ),
    )
    lockpath = OUT / "execution_lock.json"
    if not lockpath.exists():
        paths = list(HERE.glob("*.py")) + [
            HERE / "protocol.json",
            OUT / "selection.json",
            OUT / "preparation.json",
            OUT / "verification.json",
            DATA / "states.json",
            V3 / "results/pace_reference.json",
            V2 / "results/calibration.json",
            HERE.parent / "defaults/registry.json",
            HERE.parent / "defaults/weights/live.json",
        ]
        paths += [
            ROOT / "data/modeling/efficiency_bias_v1" / n
            for n in ["fresh_predictions.npz", "games.json", "schedule.json"]
        ]
        write(
            lockpath,
            dict(
                created_at_utc=now(),
                files={str(p.relative_to(ROOT)): sha(p) for p in paths},
                evaluated=False,
            ),
        )
    print("PASS mechanical checks; execution inputs locked", flush=True)


if __name__ == "__main__":
    main()
