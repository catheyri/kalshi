"""Fixed-period acceptance rules, with tiny/partial snapshots kept as pilots."""
from datetime import date, timedelta


def decision(
    protocol, through_utc, games, route, baseline_margin, hybrid_margin, comparison
):
    corrected = [g for g, selected in zip(games, route) if selected]
    weeks = {(g["day"] + 3) // 7 for g in corrected}
    sufficient = (
        date.fromisoformat(through_utc)
        >= date.fromisoformat(protocol["confirmation_end_utc"])
        and len(corrected) >= protocol["minimum_corrected_games"]
        and len(weeks) >= protocol["minimum_corrected_weeks"]
    )
    abs_bias_improved = abs(hybrid_margin["bias"]) < abs(baseline_margin["bias"])
    mae_improved = hybrid_margin["mae"] <= baseline_margin["mae"]
    supported = comparison is not None and comparison["mae_change"]["high"] < 0
    return {
        "status": "confirmation" if sufficient else "pilot_insufficient_evidence",
        "confirmation_period_complete": date.fromisoformat(through_utc)
        >= date.fromisoformat(protocol["confirmation_end_utc"]),
        "corrected_games": len(corrected),
        "corrected_weeks": len(weeks),
        "corrected_absolute_bias_reduced": abs_bias_improved,
        "corrected_mae_not_increased": mae_improved,
        "corrected_mae_interval_below_zero": supported,
        "eligible_for_promotion": bool(
            sufficient and abs_bias_improved and mae_improved and supported
        ),
        "default_model": "v0",
        "default_changed": False,
        "meaning": "Promotion evidence is assessed once on the complete fixed period. Pilot results cannot change the default or tune the locked router.",
    }
