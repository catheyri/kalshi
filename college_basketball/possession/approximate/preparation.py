"""Prepare source facts using the pinned v3.2 helpers, without approving a count.

This adapter intentionally lives outside the frozen engine bundle. Its sequence
mirrors v3.2 preparation; tests pin that bundle and compare uncorrupted games.
"""
from reconstruct import normalize
from ordering import prepare


def prepare_game(raw, references=()):
    from source_type_repairs import corroborate_untyped_fouls
    from cross_source import cross_source_penalty_clocks
    from held_awards import cross_source_held_awards
    from event_alignment import cross_source_scoring_foul_phases
    from native_rebound_intervals import cross_source_rebound_intervals
    from source_normalization import canonicalize

    repairs, issues = [], []
    for fn in (
        corroborate_untyped_fouls,
        cross_source_penalty_clocks,
        cross_source_held_awards,
        cross_source_scoring_foul_phases,
        cross_source_rebound_intervals,
    ):
        raw, rr = fn(raw, references)
        repairs.extend(rr)
    raw, rr = canonicalize(raw)
    repairs.extend(rr)

    def issue(code, event_ids=None, detail=None):
        if code not in {"special_foul_requires_review", "source_clock_regression"}:
            issues.append(dict(code=code, event_ids=event_ids or [], detail=detail))

    def repair(code, events, detail):
        repairs.append(
            dict(code=code, event_ids=[e["id"] for e in events], detail=detail)
        )

    if not raw:
        return dict(
            events=[],
            actions=[],
            teams=[],
            periods=[],
            issues=[{"code": "missing_events", "event_ids": []}],
            repairs=[],
        )
    teams = [raw[0]["home"], raw[0]["away"]]
    if len(set(teams)) != 2 or any([r["home"], r["away"]] != teams for r in raw):
        issue("inconsistent_game_identity")
    events = normalize(raw, issue)
    if any(
        e["team"] not in teams and e["kind"] not in {"admin", "deadball", "held"}
        for e in events
    ):
        issue("unknown_event_team")
    actions = prepare(events, issue, repair)
    from control_repairs import repair_actions

    actions, resolved = repair_actions(actions, events, issue, repair)
    from additional_control import (
        ordinary_award_evidence,
        resolved_one_shot_ambiguities,
        refresh_ordinary_foul_awards,
    )

    actions = ordinary_award_evidence(actions, events, issue, repair)
    resolved.setdefault("ambiguous_and_one", set()).update(
        resolved_one_shot_ambiguities(actions)
    )
    from basket_foul_phases import model_basket_foul_phases

    actions = model_basket_foul_phases(actions, events, repair)
    from rebound_foul_awards import constrain_rebound_foul_awards
    from penalty_control_repairs import constrain_technical_turnover_alternatives
    from deadball_awards import constrain_deadball_awards
    from held_rebound_awards import infer_held_rebound_awards
    from held_control_evidence import infer_held_control_retention

    for fn in (
        constrain_rebound_foul_awards,
        constrain_technical_turnover_alternatives,
        constrain_deadball_awards,
        infer_held_rebound_awards,
        infer_held_control_retention,
    ):
        actions = fn(actions, events, issue, repair)
    actions = refresh_ordinary_foul_awards(actions, events, issue, repair)
    from isolated_ft import mark_isolated_made_ft_counts

    actions = mark_isolated_made_ft_counts(actions, events, repair)
    from ordinary_ft_phase_order import constrain_ordinary_ft_phases

    actions = constrain_ordinary_ft_phases(actions, raw, references, repair)
    from source_control_dependencies import constrain_from_turnover_shots

    actions = constrain_from_turnover_shots(actions, events, repair)
    from endpoint_time import preserve_endpoint_times

    actions = preserve_endpoint_times(actions, repair)
    issues = [
        i
        for i in issues
        if not (
            i["event_ids"] and set(i["event_ids"]) <= resolved.get(i["code"], set())
        )
    ]
    periods = sorted({e["period"] for e in events})
    # Reuse the frozen engine's successful clock-window proof before guessing.
    from ordering import solve
    from control_repairs import control_windows

    diagnostic = []
    graph = solve(
        actions,
        teams,
        periods,
        lambda code, *args, **kw: diagnostic.append(code),
        lambda *args: None,
    )
    if graph is None and set(diagnostic) == {"no_consistent_event_order"}:
        wr = []
        widened = control_windows(
            actions,
            lambda code, es, detail: wr.append(
                dict(code=code, event_ids=[e["id"] for e in es], detail=detail)
            ),
        )
        if (
            widened is not None
            and solve(
                widened, teams, periods, lambda *args, **kw: None, lambda *args: None
            )
            is not None
        ):
            actions = widened
            repairs.extend(wr)
    return dict(
        events=events,
        actions=actions,
        teams=teams,
        periods=periods,
        issues=issues,
        repairs=repairs,
    )
