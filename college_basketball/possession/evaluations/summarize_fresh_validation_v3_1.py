"""Summarize the completed, unchanged v3.1 holdout; never reconstruct games."""

from collections import Counter
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from evaluate_v3_1 import state_hashes
from validate import sha


def wilson(accepted, games):
    z = 1.959963984540054
    p = accepted / games
    divisor = 1 + z * z / games
    center = (p + z * z / (2 * games)) / divisor
    radius = z * math.sqrt(p * (1 - p) / games + z * z / (4 * games * games)) / divisor
    return [center - radius, center + radius]


def main():
    frozen = json.loads((HERE / "freeze_v3_1.json").read_text())
    hashes = state_hashes()
    assert all(frozen.get(k) == v for k, v in hashes.items())
    report = json.loads((HERE / "v3_1_holdout_results.json").read_text())
    assert report["cohort"] == "holdout"
    assert all(report.get(k) == v for k, v in hashes.items())
    assert len(report["inputs"]) == len({f["path"] for f in report["inputs"]}) == 18
    assert all(sha(HERE.parent / f["path"]) == f["sha256"] for f in report["inputs"])
    games = report["games"]
    selection = json.loads((HERE / "selection_v3_1.json").read_text())
    assert len(games) == len({g["game_id"] for g in games}) == 1000
    assert {g["game_id"] for g in games} == {g["game_id"] for g in selection["holdout"]}
    accepted = [g for g in games if g["eligible_for_pace"]]
    for g in accepted:
        assert not g["blockers"] and len(g["teams"]) == 2
        assert g["event_score_conserved"] and g["pace_per_40"] is not None
        assert all(t["score_match"] and not t["box_stat_errors"] for t in g["teams"].values())
    assert all(g.get("pace_per_40") is None for g in games if not g["eligible_for_pace"])

    # Counterfactual only: the older policy rejected any available provider gap.
    # This uses the current completeness-filtered diagnostics, not a rerun of v2.
    provider_gap = [g for g in accepted if any(
        key != "box_estimate" and abs(value["difference_per_40"]) > 2
        for key, value in g["comparisons"].items())]
    box_gap = [g for g in accepted if abs(g["comparisons"].get(
        "box_estimate", {}).get("difference_per_40", 0)) > 5]
    old_gate_failures = {g["game_id"] for g in provider_gap + box_gap}
    overrides = [g for g in accepted if g.get("reference_override_certificate")]
    corrections = [g for g in accepted if g.get("box_reference_corrections")]
    marker_qualified = [g for g in accepted if
        "ordinary_technical_marker_administration_unknown_counts_reconciled" in g["warnings"]]
    isolated_qualified = [g for g in accepted if
        "isolated_ft_numbering_unresolved_terminal_count_qualified" in g["warnings"]]

    result = {
        "frozen_bundle": hashes,
        "games": len(games), "accepted": len(accepted),
        "coverage": len(accepted) / len(games),
        "coverage_wilson_95_interval": wilson(len(accepted), len(games)),
        "interval_scope": "Approximate binomial interval for acceptance coverage in the sampled frame; not count accuracy or video ground truth.",
        "all_accepted_score_core_stats_and_null_exclusion_gates_pass": True,
        "all_18_source_file_hashes_match_after_evaluation": True,
        "accepted_ordering_status": dict(Counter(g["ordering_status"] for g in accepted)),
        "accepted_corrected_reference_games": [g["game_id"] for g in corrections],
        "accepted_reference_estimate_overrides": [g["game_id"] for g in overrides],
        "accepted_administration_unknown_technical_games": [g["game_id"] for g in marker_qualified],
        "accepted_isolated_ft_numbering_qualified_games": [g["game_id"] for g in isolated_qualified],
        "accepted_uncertain_event_clocks": sum(g["uncertain_event_clocks"] for g in accepted),
        "accepted_detailed_possession_features": sum(g["eligible_for_possession_features"] for g in accepted),
        "older_reference_gate_counterfactual": {
            "accepted_with_any_provider_gap_above_two_per_40": len(provider_gap),
            "accepted_with_box_estimate_gap_above_five_per_40": len(box_gap),
            "accepted_failing_either": len(old_gate_failures),
            "accepted_if_those_diagnostic_gaps_blocked": len(accepted) - len(old_gate_failures),
            "game_ids": sorted(old_gate_failures),
            "qualification": "Sensitivity of current accepted games to the older any-provider-gap policy using current complete-source diagnostics. Not a paired rerun of the complete v2 engine or its original provider completeness rules. V3 changed the reference gate; v3.1 did not change its numerical thresholds."
        },
        "additional_games_needed_for_98_percent": max(0, 980 - len(accepted)),
    }
    output = HERE / "fresh_summary_audit_v3_1.json"
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
