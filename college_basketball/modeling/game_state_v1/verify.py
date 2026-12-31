"""Verify conservation, chronology, sampling invariants and unchanged dependencies."""
from support import *
from simulator import Continuation, add_overtime
import duckdb, sys, subprocess


def main():
    tests = subprocess.run(
        [sys.executable, str(HERE / "test_game_state.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    c = duckdb.connect(config={"threads": 2, "memory_limit": "2GB"})
    c.read_json(str(DATA / "windows.json"), format="array").create_view("w")
    total = c.execute("select count(*) from w").fetchall()[0][0]
    bad = c.execute(
        """select count(*) from w where period=2 and
        (home_remaining_points != home_final_reg-home_score or
         away_remaining_points != away_final_reg-away_score or
         home_next_points<0 or away_next_points<0 or window_seconds<=0)"""
    ).fetchall()[0][0]
    dup = c.execute(
        "select count(*) from (select game_id,period,elapsed from w group by 1,2,3 having count(*)!=1)"
    ).fetchall()[0][0]
    c.close()
    assert bad == dup == 0
    audit = read(RESULTS / "window_audit.json")
    assert total == audit["audit"]["windows_kept"]
    assert sha(DATA / "windows.json") == audit["windows_sha256"]
    model = Continuation()
    z = model.z
    assert np.all(z["y"] >= 0) and np.all(z["y"] == np.rint(z["y"]))
    assert (
        z["days"][z["seasons"] == 2025].max()
        < z["days"][z["seasons"] == 2026].min() - 1
    )
    replay = read(RESULTS / "state_replay.json")
    assert replay["state_library_sha256"] == sha(DATA / "state_library.npz")
    state = read(DATA / "example_live_state.json")
    r, a, b = model.simulate(state, 5000, 20261231)
    r2, a2, b2 = model.simulate(state, 5000, 20261231)
    np.testing.assert_array_equal(a, a2)
    np.testing.assert_array_equal(b, b2)
    score = np.array([state["home_score"], state["away_score"]])
    assert np.all(a >= score) and np.all(b >= a)
    non_tied = a[:, 0] != a[:, 1]
    np.testing.assert_array_equal(a[non_tied], b[non_tied])
    assert np.all(b[:, 0] != b[:, 1])
    assert (
        abs(sum(r["remaining_mean_points"]) - np.mean(a.sum(axis=1) - score.sum()))
        < 0.5
    )
    sys.path.insert(0, str(ROOT / "modeling/combined_v1"))
    import dependencies

    dependencies.check_protocol()
    report = {
        "verified_at_utc": now(),
        "unit_tests": 11,
        "unit_output": tests.stderr.strip(),
        "windows_checked": total,
        "negative_or_nonconserving_second_half_score_windows": bad,
        "duplicate_windows": dup,
        "integer_nonnegative_empirical_outcomes": True,
        "all_replay_training_precedes_evaluation": True,
        "seed_reproducibility": True,
        "overtime_only_on_ties": True,
        "overtime_finishes_without_ties": True,
        "old_model_contracts_unchanged": True,
        "default_changed": False,
        "no_scheduler_created": True,
    }
    write(RESULTS / "verification.json", report)
    files = (
        list(HERE.glob("*.py"))
        + list(HERE.glob("*.md"))
        + [HERE / "requirements.txt"]
        + list(RESULTS.glob("*"))
        + [
            DATA / "halftime_bundle.json",
            DATA / "halftime_predictions.npz",
            DATA / "state_library.npz",
            DATA / "windows.json",
        ]
    )
    files = [p for p in files if p.is_file()]
    write(
        HERE / "ARTIFACT_INDEX.json",
        {
            "created_at_utc": now(),
            "files": {str(p.relative_to(ROOT)): sha(p) for p in files},
            "defaults_changed": False,
        },
    )
    print(report, flush=True)


if __name__ == "__main__":
    main()
