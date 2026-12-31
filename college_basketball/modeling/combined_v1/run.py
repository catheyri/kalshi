"""Evaluate the fixed eight combinations against released and research baselines."""
from dependencies import *
from core import distribution_features, predict
from combined_statistics import paired
import itertools


def load():
    p = check_protocol()
    prepared = read(RESULTS / "preparation.json")
    if prepared["protocol_sha256"] != sha(HERE / "protocol.json"):
        raise ValueError("Preparation protocol changed")
    for path, digest in prepared["files"].items():
        if sha(ROOT / path) != digest:
            raise ValueError("Prepared artifact changed: " + path)
    rows = read(DATA / "panel.json")
    arrays = np.load(DATA / "inputs.npz")
    np.testing.assert_array_equal(arrays["game_ids"], [g["game_id"] for g in rows])
    return p, rows, arrays


def groups(rows):
    valid = np.array([g["score_eligible"] for g in rows])
    history = np.array(
        [min(g["home_prior_games"], g["away_prior_games"]) for g in rows]
    )
    route = np.array([routing.correction_applies(g) for g in rows])
    masks = dict(
        all_scores=valid,
        conference_home=valid & route,
        nonconference_home=valid
        & np.array([not g["conference"] and not g["neutral"] for g in rows]),
        neutral=valid & np.array([bool(g["neutral"]) for g in rows]),
        first_five=valid & (history < 5),
        established=valid & (history >= 15),
        strict=valid
        & np.array([g["tier"] == "strict" and g["eff_eligible"] for g in rows]),
        estimated=valid
        & np.array([g["tier"] == "estimated" and g["eff_eligible"] for g in rows]),
        unavailable_exposure=valid & np.array([not g["eff_eligible"] for g in rows]),
    )
    for month in sorted({g["date"][:7] for g in rows}):
        masks[month] = valid & np.array([g["date"][:7] == month for g in rows])
    return masks


def score(rows, mean, cov, mask):
    m, nll, crps = evaluation.evaluate(rows, mean, cov, mask)
    truth = np.array(
        [[v if v is not None else np.nan for v in g["points"]] for g in rows]
    )
    errors = mean - truth
    total, margin = errors.sum(axis=1), (errors[:, 0] - errors[:, 1])
    if mask.any():
        m["total"]["mae"] = float(np.mean(abs(total[mask])))
        m["margin"]["mae"] = float(np.mean(abs(margin[mask])))
    return m, dict(
        nll=nll, crps=crps, total_error=total[mask], margin_error=margin[mask]
    )


def comparisons(rows, a, b, p):
    args = p["bootstrap"]
    kw = dict(replicates=args["replicates"], seed=args["seed"])
    out = {key: paired(rows, a[key], b[key], **kw) for key in ["nll", "crps"]}
    for key in ["total", "margin"]:
        out[key + "_mae"] = paired(
            rows, abs(a[key + "_error"]), abs(b[key + "_error"]), **kw
        )
        out[key + "_bias"] = paired(rows, a[key + "_error"], b[key + "_error"], **kw)
        out[key + "_absolute_bias"] = paired(
            rows, a[key + "_error"], b[key + "_error"], absolute_bias=True, **kw
        )
    return out


def main():
    p, rows, z = load()
    new(RESULTS / "comparison.json")
    new(RESULTS / "run_manifest.json")
    write(
        RESULTS / "run_manifest.json",
        {
            "started_at_utc": now(),
            "protocol_sha256": sha(HERE / "protocol.json"),
            "preparation_sha256": sha(RESULTS / "preparation.json"),
        },
    )
    results = {
        str(s): {"models": {}, "comparisons": {}, "subgroup_comparisons": {}}
        for s in [2025, 2026]
    }
    all_predictions = {}
    all_losses = {}
    feature_audits = {}
    seasons = z["seasons"]
    for richer, hybrid in itertools.product([False, True], repeat=2):
        pace = z["pace_richer" if richer else "pace_baseline"]
        ppp = z["ppp_hybrid" if hybrid else "ppp_baseline"]
        u = z["rating_hybrid" if hybrid else "rating_baseline"]
        f = distribution_features(rows, pace, ppp, u)
        feature_audits[f"p{int(richer)}e{int(hybrid)}"] = {
            "all_calibration_before_cutoff": bool(
                np.all(f["latest_calibration_day"] <= z["days"] - 2)
            ),
            "final_calibration_games": int(f["joint_training_games"][-1]),
        }
        np.savez_compressed(
            DATA / f"calibration_p{int(richer)}e{int(hybrid)}.npz",
            game_ids=z["game_ids"],
            **f,
        )
        for selected in [False, True]:
            key = f"p{int(richer)}e{int(hybrid)}u{int(selected)}"
            mean, cov, details = predict(f, selected)
            all_predictions[key + "_mean"] = mean
            all_predictions[key + "_cov"] = cov
            for season in [2025, 2026]:
                mask = seasons == season
                sg = [g for g, ok in zip(rows, mask) if ok]
                metrics = {}
                losses = {}
                for name, keep in groups(sg).items():
                    metrics[name], losses[name] = score(sg, mean[mask], cov[mask], keep)
                strict = np.array(
                    [g["tier"] == "strict" and g["eff_eligible"] for g in sg]
                )
                actual = np.array([g["target"] or 0 for g in sg])
                ppp_truth = np.array(
                    [
                        [
                            g["points"][j] / g["own_poss"][j]
                            if g["eff_eligible"]
                            else 0
                            for j in [0, 1]
                        ]
                        for g in sg
                    ]
                )
                result = {
                    "pace": "richer" if richer else "released_v0",
                    "efficiency": "conference_only" if hybrid else "v0",
                    "uncertainty": "selected_ctx0_p0_e2" if selected else "pooled",
                    "scores": metrics,
                    "pace_mae_strict": float(
                        np.mean(abs(pace[mask][strict] - actual[strict]))
                    ),
                    "ppp_mae_per100_strict": float(
                        np.mean(abs(ppp[mask][strict] - ppp_truth[strict])) * 100
                    ),
                    "background_projection_games": int(
                        details["background_projected"][mask].sum()
                    ),
                }
                results[str(season)]["models"][key] = result
                all_losses[(season, key)] = losses
                print(
                    season,
                    key,
                    "NLL",
                    round(metrics["all_scores"]["mean_nll"], 6),
                    "margin MAE",
                    round(metrics["all_scores"]["margin"]["mae"], 4),
                    flush=True,
                )
    # Preserve and report the earlier research center (which contains a small
    # covariance mean adjustment), rather than relabel it as the release mean.
    old = np.load(ROOT / "data/modeling/joint_uncertainty_v1/features.npz")
    for key, selected in [
        ("research_original", False),
        ("research_selected_uncertainty", True),
    ]:
        ff = {k: old[k] for k in old.files}
        mu, cov, _ = variance.predict_distribution(
            ff, variance.VarianceConfig(False, 0, 2 if selected else 0)
        )
        all_predictions[key + "_mean"] = mu
        all_predictions[key + "_cov"] = cov
        for season in [2025, 2026]:
            mask = seasons == season
            sg = [g for g, ok in zip(rows, mask) if ok]
            metrics = {}
            losses = {}
            for name, keep in groups(sg).items():
                metrics[name], losses[name] = score(sg, mu[mask], cov[mask], keep)
            results[str(season)]["models"][key] = {
                "scores": metrics,
                "archived_research_reference": True,
            }
            all_losses[(season, key)] = losses
    for season in [2025, 2026]:
        sg = [g for g in rows if g["season"] == season]
        gg = groups(sg)
        valid = [g for g, ok in zip(sg, gg["all_scores"]) if ok]
        result = results[str(season)]
        for key in result["models"]:
            result["comparisons"][key + "_vs_release"] = comparisons(
                valid,
                all_losses[(season, key)]["all_scores"],
                all_losses[(season, "p0e0u0")]["all_scores"],
                p,
            )
        for ref in [
            "research_original",
            "research_selected_uncertainty",
            "p1e1u0",
            "p1e0u1",
            "p0e1u1",
        ]:
            result["comparisons"]["combined_vs_" + ref] = comparisons(
                valid,
                all_losses[(season, "p1e1u1")]["all_scores"],
                all_losses[(season, ref)]["all_scores"],
                p,
            )
        for name, keep in gg.items():
            if not keep.any():
                continue
            selected_rows = [g for g, ok in zip(sg, keep) if ok]
            result["subgroup_comparisons"][name] = comparisons(
                selected_rows,
                all_losses[(season, "p1e1u1")][name],
                all_losses[(season, "p0e0u0")][name],
                p,
            )
    output_path = DATA / "predictions.npz"
    np.savez_compressed(
        output_path, game_ids=z["game_ids"], seasons=seasons, **all_predictions
    )
    check_protocol()
    write(
        RESULTS / "comparison.json",
        {
            "evaluated_at_utc": now(),
            "protocol_sha256": sha(HERE / "protocol.json"),
            "prediction_sha256": sha(output_path),
            "requested_candidate": "p1e1u1",
            "baseline": "p0e0u0",
            "seasons": results,
            "calibration_audit": feature_audits,
            "evaluation_status": p["evaluation"],
            "default_changed": False,
            "promotion_eligible": False,
            "promotion_reason": "Previously inspected development periods; a separately registered fresh combined-model comparison is still required.",
        },
    )


if __name__ == "__main__":
    main()
