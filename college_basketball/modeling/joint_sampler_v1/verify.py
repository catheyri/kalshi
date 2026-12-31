from joint_support import *
from evaluate import panel_data, categorical


def main():
    for p, h in read(HERE / "protocol.json")["files"].items():
        assert sha(ROOT / p) == h, p
    for p, h in read(OUT / "execution_lock.json")["files"].items():
        assert sha(ROOT / p) == h, p
    rows, _, _, _, _ = panel_data()
    with np.load(DATA / "probabilities.npz") as z, np.load(
        DATA / "probabilities_initial.npz"
    ) as old:
        p = z["prob"]
        outcomes = z["outcomes"]
        m = z["marginal"]
        y = z["marginal_outcomes"]
        maxchange = float(np.max(abs(p - old["prob"])))
        assert maxchange < 1e-12
    np.testing.assert_allclose(p.sum(axis=-1), 1, atol=1e-12)
    assert np.all(p >= 0)
    for name in ["empirical_gaussian", "empirical_independent"]:
        np.testing.assert_array_equal(
            m[NAMES.index(name)], m[NAMES.index("empirical_95")]
        )
    _, py = categorical(p, outcomes[None, :, :])
    assert np.all(py > 1e-12)
    raw = p[NAMES.index("empirical_raw")] * 5708
    np.testing.assert_allclose(raw, np.rint(raw), atol=1e-10)
    boot = WeeklyBootstrap([g["day"] for g in rows])
    diagnostics = {}
    for label, events in [
        ("margin_both_0.1pct", y[:, 5, 2:].any(axis=1)),
        ("total_upper_1pct", y[:, 3, 1]),
    ]:
        s = boot.summary(events)
        diagnostics[label] = dict(
            events=int(events.sum()),
            rate=s,
            count_equivalent_ci95=(len(rows) * np.array(s["ci95"])).tolist(),
        )
    write(
        OUT / "verification.json",
        dict(
            created_at_utc=now(),
            passed=True,
            unit_tests=8,
            sampler_identity_max_error=read(OUT / "preparation.json")[
                "sampler_identity_max_error"
            ],
            numerical_correction_max_probability_change=maxchange,
            observed_categorical_probabilities_above_floor=True,
            empirical_counts_are_integer=True,
            controls_have_identical_marginals=True,
            rate_uncertainty=diagnostics,
            defaults_changed=False,
        ),
    )
    print(
        "PASS exact donor probabilities, coherent joint probabilities, identical marginal controls and frozen inputs",
        flush=True,
    )


if __name__ == "__main__":
    main()
