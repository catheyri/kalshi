"""Check the locked, fitted candidate and record checkpoint coverage."""
from collections import Counter, defaultdict

from settings import *
from simulator_v3 import TransitionSimulator


def main():
    verify_frozen()
    lock = read(OUT / "calibration.json")
    for path, digest in lock["files"].items():
        assert sha(ROOT / path) == digest, path
    evaluation = read(OUT / "evaluation.json")
    assert evaluation["calibration_sha256"] == sha(OUT / "calibration.json")
    assert lock["created_at_utc"] < evaluation["created_at_utc"]

    states = read(DATA / "states.json")
    grouped = defaultdict(list)
    for s in states:
        grouped[s["season"], s["scope"], s["checkpoint"]].append(s)
    rng = np.random.default_rng(SEED + 1)
    models = {
        2025: TransitionSimulator("development"),
        2026: TransitionSimulator("frozen"),
    }
    tested = []
    for key, rows in sorted(grouped.items()):
        s = rows[int(rng.integers(len(rows)))]
        f = features(s)
        reg, final, st = models[s["season"]].draws(f, 512, SEED)
        np.testing.assert_array_equal(
            final.sum(axis=1) - sum(s["score"]),
            2 * st[:, 29] + 3 * st[:, 30] + st[:, 31],
        )
        np.testing.assert_array_equal(
            st[:, 42] - sum(s["score"]), st[:, 48] + st[:, 49]
        )
        if s["period"] <= 2:
            np.testing.assert_array_equal(
                reg.sum(axis=1) - sum(s["score"]), st[:, 39] + st[:, 40]
            )
        assert np.all(st[:, 31] <= st[:, 2:4].sum(axis=1))
        assert np.all(st[:, 29:31].sum(axis=1) <= st[:, 7:9].sum(axis=1))
        assert np.all(st[:, 35] <= st[:, 7:9].sum(axis=1))
        assert np.all(st[:, 36] <= st[:, 2:4].sum(axis=1))
        assert np.all(final[:, 0] != final[:, 1])
        assert np.all(final >= np.asarray(s["score"]))
        assert not any(k.startswith("actual_") for k in f)
        q = dict(f)
        q.pop("observed_box", None)
        np.testing.assert_array_equal(
            models[s["season"]].inputs(f)[2], models[s["season"]].inputs(q)[2]
        )
        tested.append(
            dict(
                season=key[0],
                scope=key[1],
                checkpoint=key[2],
                game_id=s["game_id"],
                paths=512,
            )
        )

    example = next(s for s in states if s["scope"] == "fresh")
    result, _, _, _ = models[2026].simulate(features(example), draws=512, seed=17)
    assert result["model"] == "live_volume_ot_v3_candidate"
    assert not result["raw_efficiency_update"] and not result["defaults_changed"]
    selection = read(OUT / "selection.json")
    coverage = {}
    for name, ids in [
        ("fresh_2026", selection["fresh_2026"]),
        ("fresh_ot_2025", selection["fresh_ot_2025"]),
    ]:
        rows = [s for s in states if s["game_id"] in set(ids)]
        coverage[name] = dict(
            selected_games=len(ids),
            usable_games=len({s["game_id"] for s in rows}),
            missing_games=sorted(set(ids) - {s["game_id"] for s in rows}),
            checkpoints={},
        )
        for key in sorted({s["checkpoint"] for s in rows}):
            rr = [s for s in rows if s["checkpoint"] == key]
            coverage[name]["checkpoints"][key] = dict(
                games=len({s["game_id"] for s in rr}),
                states=len(rr),
                snapshot_kinds=dict(Counter(s["snapshot_kind"] for s in rr)),
                label_counts={
                    k: sum(s.get(k) is not None for s in rr)
                    for k in [
                        "actual_stats_reg",
                        "actual_stats_period",
                        "actual_stats_final",
                    ]
                },
                max_seconds_after_target=max(
                    (
                        s.get("target_remaining", s["remaining"]) - s["remaining"]
                        for s in rr
                    ),
                    default=0,
                ),
            )
    write(OUT / "coverage.json", coverage)
    verify_frozen()
    write(
        OUT / "final_verification.json",
        dict(
            created_at_utc=now(),
            calibration_sha256=sha(OUT / "calibration.json"),
            checked_states=tested,
            checked_paths=512 * len(tested),
            checks=[
                "v1 and v2 artifacts unchanged",
                "all pre-evaluation lock hashes unchanged",
                "official score and simulated scoring-component conservation",
                "field-goal and free-throw makes do not exceed attempts",
                "finite completed scores with no ties or lost observed points",
                "raw efficiency updating remains disabled",
                "public simulate API metadata",
            ],
            defaults_changed=False,
        ),
    )
    print(
        "PASS locked fitted candidate:",
        len(tested),
        "states,",
        512 * len(tested),
        "paths",
    )


if __name__ == "__main__":
    main()
