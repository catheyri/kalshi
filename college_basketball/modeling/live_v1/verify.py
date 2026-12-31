"""Functional, chronology, artifact and default-preservation integration checks."""
from common import *
from simulator import LiveSimulator, market_probabilities
from live import LiveSession
import subprocess, sys


def main():
    frozen = read(HERE / "evaluation_freeze.json")
    for path, digest in frozen["files"].items():
        assert sha(ROOT / path) == digest, path
    tests = subprocess.run(
        [sys.executable, str(HERE / "test_live.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    report = read(RESULTS / "evaluation_2026.json")
    model = LiveSimulator("frozen")
    assert model.bundle["training_seasons"] == [2024, 2025]
    assert report["model_json_sha256"] == sha(DATA / "frozen.json")
    assert report["model_npz_sha256"] == sha(DATA / "frozen.npz")
    assert report["snapshots_sha256"] == sha(DATA / "snapshots.json")
    assert report["mid_snapshots_sha256"] == sha(DATA / "mid_snapshots.json")
    states = read(DATA / "snapshots.json") + read(DATA / "mid_snapshots.json")
    assert (
        model.bundle["training_latest_day"]
        < min(s["day"] for s in states if s["season"] == 2026) - 1
    )
    s = read(HERE / "examples/leader_ball.json")["state"]
    a, b, st = model.draws(s, 5000, 141)
    a2, b2, st2 = model.draws(s, 5000, 141)
    np.testing.assert_array_equal(b, b2)
    poisoned = {
        **s,
        "actual_reg": [-999, 9999],
        "actual_final": [5000, 4000],
        "actual_ot": 999,
        "future_events": [{"score": 99999}],
    }
    _, bp, _ = model.draws(poisoned, 5000, 141)
    np.testing.assert_array_equal(b, bp)
    assert (
        np.all(b >= s["score"])
        and np.all(b == np.rint(b))
        and np.all(b[:, 0] != b[:, 1])
    )
    extra = st[:, 4] > 0
    assert np.all(a[extra, 0] == a[extra, 1])
    np.testing.assert_array_equal(a[~extra], b[~extra])
    mp = market_probabilities(b, 155, -5)
    for field in mp.values():
        assert (
            abs(
                sum(v for k, v in field.items() if k not in ["line", "home_handicap"])
                - 1
            )
            < 1e-12
        )
    stale = {**s, "asof_day": model.bundle["training_latest_day"]}
    try:
        model.inputs(stale)
    except ValueError:
        pass
    else:
        raise AssertionError("Future training leakage accepted")
    full = {
        **s,
        "period": 1,
        "remaining": 1200.0,
        "score": [0, 0],
        "shot_clock": 30.0,
        "team_fouls": [0, 0],
    }
    _, whole, stats = model.draws(full, 1000, 142)
    assert np.isfinite(whole).all() and np.all(whole[:, 0] != whole[:, 1])
    session = LiveSession(model)
    r, *_ = session.forecast(
        {"state": s, "total_line": 155.5, "home_handicap": -5}, 1000, 143
    )
    assert r["defaults_changed"] is False
    # A new interpreter avoids short-module-name collisions with old research.
    old = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            "-c",
            "import sys;sys.path.insert(0,'college_basketball/modeling/combined_v1');import dependencies;dependencies.check_protocol();print('unchanged')",
        ],
        cwd=ROOT.parent,
        capture_output=True,
        text=True,
        check=True,
    )
    out = dict(
        verified_at_utc=now(),
        unit_tests=30,
        unit_output=tests.stderr.strip(),
        evaluation_freeze_unchanged=True,
        chronological_training=True,
        integer_scores=True,
        no_score_decreases=True,
        seed_reproducible=True,
        future_labels_ignored=True,
        ot_only_after_regulation_ties=True,
        no_final_ties=True,
        full_game_path_verified=True,
        market_probability_mass_conserved=True,
        old_models_unchanged=old.stdout.strip() == "unchanged",
        defaults_changed=False,
    )
    write(RESULTS / "verification.json", out)
    files = [
        p
        for p in HERE.rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.name != "ARTIFACT_INDEX.json"
    ]
    files += [
        DATA / p
        for p in [
            "frozen.json",
            "frozen.npz",
            "snapshots.json",
            "mid_snapshots.json",
            "training_rows.npz",
            "free_throws.json",
            "evaluation_2026_rows.json",
        ]
    ]
    write(
        HERE / "ARTIFACT_INDEX.json",
        dict(
            created_at_utc=now(),
            files={str(p.relative_to(ROOT)): sha(p) for p in files},
            defaults_changed=False,
        ),
    )
    print(out, flush=True)


if __name__ == "__main__":
    main()
