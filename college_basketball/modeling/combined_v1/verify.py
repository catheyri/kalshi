"""Read-only reproduction, chronology, route and archive checks for the combination."""
from dependencies import *
from core import predict

runner = module("combined_verification_runner", HERE / "run.py")
load, groups, score = runner.load, runner.groups, runner.score


def main():
    p, rows, z = load()
    result = read(RESULTS / "comparison.json")
    run = read(RESULTS / "run_manifest.json")
    assert (
        sha(HERE / "protocol.json")
        == result["protocol_sha256"]
        == run["protocol_sha256"]
    )
    assert sha(RESULTS / "preparation.json") == run["preparation_sha256"]
    assert sha(DATA / "predictions.npz") == result["prediction_sha256"]
    saved = np.load(DATA / "predictions.npz")
    np.testing.assert_array_equal(z["game_ids"], saved["game_ids"])
    route = z["route"]
    np.testing.assert_array_equal(route, [routing.correction_applies(g) for g in rows])
    for kind in ["ppp", "rating"]:
        np.testing.assert_array_equal(
            z[kind + "_hybrid"][~route], z[kind + "_baseline"][~route]
        )
        np.testing.assert_array_equal(
            z[kind + "_hybrid"][route], z[kind + "_corrected"][route]
        )
    rng = np.random.default_rng(20261230)
    samples = sorted(
        set([0, len(rows) - 1] + rng.choice(len(rows), 32, replace=False).tolist())
    )
    strict = np.array(
        [
            g["tier"] == "strict" and g["eff_eligible"] and g["score_eligible"]
            for g in rows
        ]
    )
    days = z["days"]
    models = 0
    calibration_checks = 0
    for richer in [0, 1]:
        for hybrid in [0, 1]:
            fz = np.load(DATA / f"calibration_p{richer}e{hybrid}.npz")
            f = {k: fz[k] for k in fz.files}
            np.testing.assert_array_equal(f["game_ids"], z["game_ids"])
            pace = z["pace_richer" if richer else "pace_baseline"]
            ppp = z["ppp_hybrid" if hybrid else "ppp_baseline"]
            np.testing.assert_array_equal(f["score_mean"], pace[:, None] * ppp)
            error = np.zeros((len(rows), 3))
            for i, g in enumerate(rows):
                if strict[i]:
                    error[i] = [g["target"] - pace[i]] + [
                        g["points"][j] / g["own_poss"][j] - ppp[i, j] for j in [0, 1]
                    ]
            for i in samples:
                keep = strict & (days <= days[i] - 2)
                count = int(keep.sum())
                expected = (
                    error[keep].T @ error[keep] + 100 * np.diag([16, 0.0196, 0.0196])
                ) / (count + 100)
                np.testing.assert_allclose(
                    f["global_total_cov"][i], expected, rtol=0, atol=1e-10
                )
                np.testing.assert_allclose(
                    f["global_rating_past"][i],
                    f["rating_cov"][keep].sum(axis=0) / (count + 100),
                    rtol=0,
                    atol=1e-12,
                )
                assert f["joint_training_games"][i] == count
                calibration_checks += 1
            assert np.all(f["latest_calibration_day"] <= days - 2)
            for selected in [0, 1]:
                key = f"p{richer}e{hybrid}u{selected}"
                mean, cov, details = predict(f, bool(selected))
                models += 1
                np.testing.assert_array_equal(mean, saved[key + "_mean"])
                np.testing.assert_allclose(cov, saved[key + "_cov"], rtol=0, atol=1e-10)
                np.testing.assert_allclose(
                    cov,
                    details["score_background_linear"]
                    + details["score_rating_linear"]
                    + details["score_product_quadratic"],
                    rtol=0,
                    atol=1e-10,
                )
                assert (np.linalg.eigvalsh(cov) > 0).all()
                for season in [2025, 2026]:
                    take = z["seasons"] == season
                    sg = [g for g, ok in zip(rows, take) if ok]
                    metrics, _ = score(
                        sg, mean[take], cov[take], groups(sg)["all_scores"]
                    )
                    expected = result["seasons"][str(season)]["models"][key]["scores"][
                        "all_scores"
                    ]
                    for metric in ["mean_nll", "mean_crps", "bivariate_nll"]:
                        assert abs(metrics[metric] - expected[metric]) < 1e-12
    original = np.load(ROOT / "data/modeling/joint_uncertainty_v1/comparison.npz")
    take = z["seasons"] == 2026
    np.testing.assert_array_equal(saved["game_ids"][take], original["game_ids"])
    for key, cfg in [
        ("research_original", "ctx0_p0_e0"),
        ("research_selected_uncertainty", "ctx0_p0_e2"),
    ]:
        np.testing.assert_array_equal(
            saved[key + "_mean"][take], original["score_mean"]
        )
        np.testing.assert_allclose(
            saved[key + "_cov"][take], original[cfg + "_cov"], rtol=0, atol=1e-10
        )
    prep = read(RESULTS / "preparation.json")
    differences = prep["preserved_conference_definition_differences"]
    assert len(differences) == 6 and sum(bool(g["neutral"]) for g in differences) == 5
    for difference in differences:
        i = np.flatnonzero(z["game_ids"] == difference["game_id"])[0]
        assert bool(route[i]) == (not bool(difference["neutral"]))
    check_protocol()
    print(
        json.dumps(
            {
                "verified_at_utc": now(),
                "games": len(rows),
                "models_reproduced": models,
                "independent_past_residual_checks": calibration_checks,
                "all_forecast_covariances_positive_definite": True,
                "conference_definition_differences": {
                    "total": 6,
                    "neutral_unrouted": 5,
                    "home_routed": 1,
                },
                "unrouted_efficiency_means_and_covariances_exactly_v0": True,
                "released_score_means_preserved": True,
                "two_archived_research_distributions_reproduced": True,
                "original_sources_artifacts_and_protocols_unchanged": True,
                "default_changed": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
