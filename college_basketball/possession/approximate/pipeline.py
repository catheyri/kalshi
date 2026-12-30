"""Model-ready labels with separate strict/estimated/unavailable provenance."""
from statistics import mean
from .preparation import prepare_game
from .solver import recover

SOFT_BLOCKERS = {
    "no_consistent_event_order",
    "ambiguous_possession_count",
    "ambiguous_and_one",
    "unresolved_penalty_assignment",
    "ambiguous_penalty_assignment",
    "ambiguous_numbered_ft_group",
    "incomplete_ft_trip",
    "deadball_foul_award_conflict",
    "large_provider_count_gap",
    "large_box_estimate_gap",
    "native_rebound_interval_requires_complete_graph",
    "penalty_assignment_no_consistent_variant",
    "penalty_assignment_variant_unresolved",
    "ambiguous_penalty_possession_count",
    "period_possession_imbalance",
    "held_rebound_box_mismatch",
    "held_control_box_mismatch",
    "native_rebound_box_mismatch",
    "rebound_foul_box_mismatch",
    "ledger_rebound_box_mismatch",
    "steal_without_unique_turnover",
    "unadministered_ordinary_technical_marker",
    "unadministered_technical_turnover_control_unproven",
    "technical_turnover_requires_complete_graph",
    "own_basket_boundary_requires_review",
}


def label_game(raw, references, strict_artifact, *, uncertainty_floor=1.0):
    """Strict fields never change; an estimate is an additional measurement.

    Weights are explicitly heuristic reliability weights, not calibrated posterior
    probabilities. The error interval adds a calibration floor to candidate support;
    it is not called a guaranteed bound. References are checks, never fitted targets."""
    quality = strict_artifact["quality"]
    strict = strict_artifact["reconstruction"]
    base = {
        "strict_eligible": bool(quality["eligible_for_pace"]),
        "strict_pace_per_40": quality.get("pace_per_40"),
        "strict_blockers": quality.get("blockers", []),
        "tier": "unavailable",
        "usable_for_pace": False,
        "pace_per_40": None,
        "counts": None,
        "pace_interval": None,
        "reliability_weight": 0.0,
        "weight_is_heuristic": True,
        "eligible_for_possession_features": False,
        "strict_ordering_status": quality.get("ordering_status"),
    }
    if base["strict_eligible"]:
        base.update(
            tier="strict",
            usable_for_pace=True,
            pace_per_40=quality["pace_per_40"],
            counts=strict["counts"],
            reliability_weight=1.0,
            period_counts=strict.get("period_count_proof"),
            strict_label_is_ground_truth=False,
        )
        return base, None
    hard = set(base["strict_blockers"]) - SOFT_BLOCKERS
    if hard:
        base["reason"] = "hard_source_or_unmodeled_failure"
        base["hard_blockers"] = sorted(hard)
        return base, None
    if len(quality.get("teams", {})) != 2 or not all(
        t["score_match"] and not t["box_stat_errors"] for t in quality["teams"].values()
    ):
        base["reason"] = "score_or_core_statistics_not_reconciled"
        return base, None
    prepared = prepare_game(raw, references)
    estimate = recover(prepared)
    if not estimate["available"]:
        base["reason"] = estimate["reason"]
        return base, estimate
    if estimate["scoring"] != strict["scoring"]:
        base["reason"] = "source_scoring_changed"
        return base, estimate
    pace = estimate["pace_per_40"]
    lo, hi = estimate["pace_support"]
    unknown_fraction = estimate["uncertain_events"] / max(1, estimate["source_events"])
    prep_penalty = len(
        {
            (a["period"], a["time"])
            for a in estimate["assumptions"]
            if a["kind"] == "uncertain_ft_role"
        }
    )
    # Localized errors only. Failures remain present with reasons and raw data.
    if hi - lo > 4 or unknown_fraction > 0.25:
        base["reason"] = "uncertainty_too_wide_or_not_local"
        return base, estimate
    reference_means = []
    for field in [
        "box_estimate",
        "ncaa_provider_possessions",
        "espn_provider_possessions",
    ]:
        values = [t.get(field) for t in quality["teams"].values()]
        if all(v is not None for v in values):
            reference_means.append((field, mean(values) * 40 / strict["game_minutes"]))
    if reference_means and all(
        abs(pace - value) > 5 for field, value in reference_means
    ):
        base["reason"] = "all_available_reference_estimates_disagree"
        return base, estimate
    # Extra uncertainty for a box-control contradiction even when core stats match.
    source_conflict = any(
        "mismatch" in b or "conflict" in b for b in base["strict_blockers"]
    )
    pad = max(
        float(uncertainty_floor),
        0.5 * (estimate["minimum_repairs"] + prep_penalty + int(source_conflict)),
    )
    low, high = lo - pad, hi + pad
    weight = 1 / (
        1
        + estimate["minimum_repairs"]
        + prep_penalty
        + int(source_conflict)
        + ((high - low) / 2) ** 2
    )
    base.update(
        tier="estimated",
        usable_for_pace=True,
        pace_per_40=pace,
        counts=estimate["counts"],
        count_support=estimate["count_support"],
        pace_support=[lo, hi],
        pace_interval=[max(0, low), high],
        interval_is_calibrated_probability=False,
        uncertainty_floor=uncertainty_floor,
        reliability_weight=weight,
        minimum_repairs=estimate["minimum_repairs"],
        uncertain_event_fraction=unknown_fraction,
        source_conflict=source_conflict,
        period_counts=[p["estimate"] for p in estimate["periods"]],
        assumptions_count=len(estimate["assumptions"]),
        reference_checks=dict(reference_means),
        label_is_ground_truth=False,
    )
    return base, estimate
