from settings import *
from volume_model import VolumeSimulator
from scoring import quantities


def main():
    verify_frozen()
    states = read(DATA / "states.json")
    par = read(V2 / "results/calibration.json")["parameters"]
    checks = []
    for year, scope in [(2025, "train"), (2026, "diagnostic")]:
        tag = "development" if year == 2025 else "frozen"
        base = Baseline(tag)
        instrumented = VolumeSimulator(tag, par, False)
        for checkpoint in ["halftime"] + (["h1_10min"] if year == 2025 else []):
            s = next(
                s
                for s in states
                if s["season"] == year
                and s["scope"] == scope
                and s["checkpoint"] == checkpoint
            )
            a = base.draws(features(s), 1024, 12345)
            b = instrumented.draws(features(s), 1024, 12345)
            np.testing.assert_array_equal(a[0], b[0])
            np.testing.assert_array_equal(a[1], b[1])
            np.testing.assert_array_equal(a[2], b[2][:, :27])
            reg, final, st = b
            np.testing.assert_array_equal(
                final.sum(axis=1) - sum(s["score"]),
                2 * st[:, 29] + 3 * st[:, 30] + st[:, 31],
            )
            np.testing.assert_array_equal(
                reg.sum(axis=1) - sum(s["score"]), st[:, 39] + st[:, 40]
            )
            assert np.all(st[:, 35] <= st[:, 7:9].sum(axis=1)) and np.all(
                st[:, 36] <= st[:, 2:4].sum(axis=1)
            )
            checks.append(
                "exact v2 replay and score/statistic conservation "
                + str(year)
                + " "
                + checkpoint
            )
    for scope in ["ot_train", "ot_diagnostic"]:
        s = next(s for s in states if s["scope"] == scope)
        tag = "development" if s["season"] == 2025 else "frozen"
        base = Baseline(tag)
        m = VolumeSimulator(tag, par, False)
        a = base.draws(features(s), 1024, 42)
        b = m.draws(features(s), 1024, 42)
        np.testing.assert_array_equal(a[1], b[1])
        np.testing.assert_array_equal(a[2], b[2][:, :27])
        st = b[2]
        np.testing.assert_array_equal(
            st[:, 42] - sum(s["score"]), st[:, 48] + st[:, 49]
        )
        checks.append("exact OT replay and current-period conservation " + scope)
    s = next(
        s for s in states if s["scope"] == "train" and s["checkpoint"] == "halftime"
    )
    base = VolumeSimulator("development", par, False)
    m = VolumeSimulator("development", par, True)
    a = base.draws(features(s), 1024, 7)
    b = m.draws(features(s), 1024, 7)
    np.testing.assert_array_equal(a[1], b[1])
    checks.append("observed reference conversion preserves development forecast units")
    f = features(s)
    q = dict(f)
    q.pop("observed_box")
    np.testing.assert_array_equal(m.inputs(f)[2], m.inputs(q)[2])
    checks.append("efficiency updating remains disabled")
    assert all(s["period"] == 3 for s in states if s["checkpoint"].startswith("ot1_"))
    assert all(
        0 <= s["target_remaining"] - s["remaining"] <= 20
        for s in states
        if "target_remaining" in s
    )
    checks.append(
        "OT checkpoints fixed to first overtime and causal forward clock rule"
    )
    sel = read(OUT / "selection.json")
    assert (
        not set(sel["training_games"]) & set(sel["fresh_ot_2025"])
        and not sel["prior_random_overlap"]
    )
    checks.append("heldout games absent from fitting and prior primary samples")
    verify_frozen()
    write(
        OUT / "verification.json",
        dict(created_at_utc=now(), checks=checks, defaults_changed=False),
    )
    print("PASS", len(checks), "verification groups")


if __name__ == "__main__":
    main()
