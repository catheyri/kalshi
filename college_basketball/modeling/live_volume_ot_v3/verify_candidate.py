from settings import *
from simulator_v3 import TransitionSimulator, old_parameters
from volume_model import VolumeSimulator


def main():
    verify_frozen()
    ss = read(DATA / "states.json")
    p = old_parameters()
    old = read(V2 / "results/calibration.json")["parameters"]
    checks = []
    for scope, key in [
        ("train", "halftime"),
        ("train", "h1_10min"),
        ("ot_train", "ot1_240"),
    ]:
        s = next(x for x in ss if x["scope"] == scope and x["checkpoint"] == key)
        a = VolumeSimulator("development", old, False).draws(features(s), 1024, 17)
        m = TransitionSimulator("development", p, False)
        b = m.draws(features(s), 1024, 17)
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        checks.append("exact v2 reproduction with identity added controls " + key)
    s = next(x for x in ss if x["scope"] == "ot_train" and x["checkpoint"] == "ot1_240")
    m = TransitionSimulator("development", p, True)
    a = m.draws(features(s), 1024, 11)
    q = p.copy()
    q[0, :4] *= [1.5, 1.2, 0.8, 1.1]
    q[1, :4] *= [1.7, 1.4, 0.9, 1.2]
    m.calibration = q
    b = m.draws(features(s), 1024, 11)
    np.testing.assert_array_equal(a[1], b[1])
    checks.append("ordinary-half recalibration cannot alter an already-OT forecast")
    x = features(
        next(x for x in ss if x["scope"] == "train" and x["checkpoint"] == "halftime")
    )
    x.update(
        period=2,
        remaining=0.0,
        score=[80, 70],
        possession=0,
        phase="free_throw",
        pending_ft=dict(
            team=0,
            remaining=2,
            one_and_one=False,
            post_owner=-1,
            post_shot_clock=30.0,
            probability=0.8,
        ),
    )
    m.calibration = p
    a = m.draws(x, 1024, 19)
    q = p.copy()
    q[:, 6] = 0.6
    m.calibration = q
    b = m.draws(x, 1024, 19)
    np.testing.assert_array_equal(a[1], b[1])
    checks.append("observed pending shooter probability is preserved")
    assert all(
        x["actual_stats_final"] is None
        or x["actual_stats_final"][5] == sum(x["actual_final"]) - sum(x["score"])
        for x in ss
    )
    checks.append(
        "official final score labels independent of missing primitive point values"
    )
    verify_frozen()
    write(
        OUT / "candidate_verification.json",
        dict(created_at_utc=now(), checks=checks, defaults_changed=False),
    )
    print("PASS", len(checks), "candidate checks")


if __name__ == "__main__":
    main()
