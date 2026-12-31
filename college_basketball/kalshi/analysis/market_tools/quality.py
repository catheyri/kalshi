"""Identity, paired-price and nested-line checks with explicit failure reasons."""
import math
import re
from .storage import timestamp


def winner_pair(home, away, bounds=(.9, 1.1)):
    reasons = []
    if home["checkpoint"] != away["checkpoint"] or timestamp(home["cutoff"]) != timestamp(away["cutoff"]):
        reasons.append("different_checkpoints")
    if home["ticker"] == away["ticker"]:
        reasons.append("same_contract_both_sides")
    if not home["usable"] or not away["usable"]:
        reasons.append("missing_stale_or_invalid_price")
    total = None if home["price"] is None or away["price"] is None else home["price"] + away["price"]
    if total is not None and (not math.isfinite(total) or not bounds[0] <= total <= bounds[1]):
        reasons.append("incoherent_price_sum")
    return dict(usable=not reasons, reasons=reasons, price_sum=total,
        normalized_home_probability=home["price"]/total if not reasons else None)


def spread_side(ticker, home_market, away_market, team_uuid=None, home_uuid=None, away_uuid=None):
    """Prefer corroborated team UUIDs; refuse conflicting or ambiguous mappings."""
    suffix = ticker.rsplit("-", 1)[-1]
    codes = [m.rsplit("-", 1)[-1] for m in [home_market, away_market]]
    coded = [side for side,code in enumerate(codes) if suffix.startswith(code) and
             re.fullmatch(r"\d+", suffix[len(code):])]
    uuids = [side for side,u in enumerate([home_uuid,away_uuid]) if team_uuid and u and team_uuid == u]
    if team_uuid:
        if len(uuids) != 1:
            return None, "unknown_or_ambiguous_team_uuid"
        if len(coded) == 1 and coded[0] != uuids[0]:
            return None, "uuid_ticker_conflict"
        return uuids[0], "team_uuid"
    if len(coded) != 1:
        return None, "ambiguous_or_unknown_ticker_side"
    return coded[0], "winner_ticker_code"


def settlement_check(family, strike, side, home_score, away_score, result):
    """Retrospective label audit only; never used to select a forecast or snapshot."""
    if result not in ["yes", "no"] or home_score is None or away_score is None:
        return dict(expected=None, matches=None, reason="unsettled_or_missing_score")
    if family == "total":
        value = home_score + away_score
    elif family in ["spread", "winner"] and side in [0,1]:
        value = (home_score-away_score)*(1 if side == 0 else -1)
    else:
        return dict(expected=None, matches=None, reason="unmapped_market")
    if family == "winner":
        if value == 0:
            return dict(expected=None, matches=None, reason="tied_final_score")
        strike = 0
    if strike is None or not math.isfinite(float(strike)):
        return dict(expected=None, matches=None, reason="missing_strike")
    expected = "yes" if value > strike else "no"
    return dict(expected=expected, matches=expected == result,
        reason=None if expected == result else "score_settlement_disagreement")


def curve_center(points, max_age=300., max_gap=120., max_width=10., inversion_tolerance=.02):
    """A descriptive 50% line from synchronized tail prices, not a trading signal.

    points require ticker, threshold, tail, trade_ts, cutoff, prefix_quantity_units.
    Caller must supply one game/target curve; callers with group keys are checked.
    """
    if not points:
        return None, "empty_curve"
    for key in ["game_id", "target", "event_ticker"]:
        if len({p.get(key) for p in points}) > 1:
            return None, "mixed_curve_identity"
    cutoffs = {timestamp(p["cutoff"]) for p in points}
    if len(cutoffs) != 1:
        return None, "mixed_checkpoints"
    bystrike = {}
    for p in points:
        age = (timestamp(p["cutoff"])-timestamp(p["trade_ts"])).total_seconds()
        if not 0 < age <= max_age:
            return None, "stale_or_future_curve_point"
        if not math.isfinite(float(p["tail"])) or not 0 <= p["tail"] <= 1 or not math.isfinite(float(p["threshold"])):
            return None, "invalid_curve_point"
        old = bystrike.get(p["threshold"])
        if old is None or (p["prefix_quantity_units"],p["ticker"]) > (old["prefix_quantity_units"],old["ticker"]):
            bystrike[p["threshold"]] = p
    ordered = sorted(bystrike.values(), key=lambda p:p["threshold"])
    if any(b["tail"]-a["tail"] > inversion_tolerance+1e-9 for a,b in zip(ordered,ordered[1:])):
        return None, "curve_inversion"
    exact = [p for p in ordered if abs(p["tail"]-.5) < 1e-10]
    if exact:
        p = max(exact,key=lambda p:(p["prefix_quantity_units"],p["ticker"]))
        return dict(line=p["threshold"],left_ticker=p["ticker"],right_ticker=p["ticker"],width=0.,time_gap_seconds=0.), None
    choices = []
    for a,b in zip(ordered,ordered[1:]):
        width = b["threshold"]-a["threshold"]
        gap = abs((timestamp(a["trade_ts"])-timestamp(b["trade_ts"])).total_seconds())
        if a["tail"] > .5 > b["tail"] and width <= max_width and gap <= max_gap:
            choices.append(dict(line=a["threshold"]+(.5-a["tail"])/(b["tail"]-a["tail"])*width,
                left_ticker=a["ticker"],right_ticker=b["ticker"],width=width,time_gap_seconds=gap))
    if not choices:
        return None, "no_synchronous_center_bracket"
    return min(choices,key=lambda p:(p["width"],p["time_gap_seconds"],p["left_ticker"])), None
