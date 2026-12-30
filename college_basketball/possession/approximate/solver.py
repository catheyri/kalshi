"""Local minimum-assumption control recovery, never a strict certificate.

Keep every observed action. When no incoming state can consume a clock bucket,
allow explicit control-state resets or quarantine an inconsistent non-scoring
boundary annotation. Search every local permutation within configured limits.
The resulting range is conditional model support, NOT a bound on source error.
"""
from collections import defaultdict
from copy import deepcopy
from statistics import mean
from ordering import solve_bucket, transitions

VERSION = "approximate-1.0.0"
FATAL = {
    "invalid_or_duplicate_event_id",
    "invalid_clock_or_period",
    "unsupported_event",
    "unknown_event_team",
    "inconsistent_game_identity",
    "missing_events",
    "unparsed_shot",
    "unparsed_free_throw",
    "missing_period",
    "scoring_not_conserved",
}
FT_ISSUES = {
    "ambiguous_penalty_assignment",
    "unresolved_penalty_assignment",
    "incomplete_ft_trip",
    "ambiguous_numbered_ft_group",
    "ambiguous_and_one",
    "unadministered_ordinary_technical_marker",
}
FT_KINDS = {"ft_trip", "technical_ft", "retained_ft", "deadball_ft", "and_one"}
CONTROL = ((0, -1), (1, -1), (0, 0), (1, 1))


def _options(state, action, teams, length, initial, endings, uncertain, relax):
    variants = [(action, None)]
    if uncertain and action["kind"] in FT_KINDS:
        # A merged basket must never be turned into a neutral FT action.
        if action["kind"] != "and_one":
            variants = [
                (
                    {**action, "kind": kind},
                    {
                        "kind": "uncertain_ft_role",
                        "event_ids": [e["id"] for e in action["events"]],
                        "source_role": action["kind"],
                        "assumed_role": kind,
                    },
                )
                for kind in sorted(
                    {action["kind"], "ft_trip", "technical_ft", "retained_ft"}
                )
            ]
    for variant, role in variants:
        normal = transitions(
            state,
            variant,
            teams,
            length,
            bucket_initial_owner=initial,
            prior_endings=endings,
        )
        for after, ended, started in normal:
            yield after, (int(ended == 0), int(ended == 1)), dict(
                action=variant,
                before=state,
                after=after,
                ended=ended,
                started=started,
                assumptions=[role] if role else [],
            ), 0
        if normal or not relax:
            continue
        ids = [e["id"] for e in action["events"]]
        if action["kind"] in {
            "oreb",
            "dreb",
            "deadball",
            "held",
            "jump_win",
            "foul",
            "statistical_to",
        }:
            assumption = {
                "kind": "quarantined_boundary_effect",
                "event_ids": ids,
                "source_kind": action["kind"],
            }
            yield state, (0, 0), dict(
                action=variant,
                before=state,
                after=state,
                ended=-1,
                started=-1,
                assumptions=([role] if role else []) + [assumption],
            ), 1
        for replacement in CONTROL:
            if replacement == state:
                continue
            for after, ended, started in transitions(
                replacement,
                variant,
                teams,
                length,
                bucket_initial_owner=replacement[0],
                prior_endings=0,
            ):
                # This is a latent control hypothesis, not an inserted TO/REB/FGA.
                extra = state[0] if state[0] >= 0 and replacement[0] != state[0] else -1
                assumption = {
                    "kind": "control_state_reset",
                    "event_ids": ids,
                    "before": list(state),
                    "assumed_before": list(replacement),
                    "unobserved_boundary_team": teams[extra] if extra >= 0 else None,
                }
                delta = (
                    int(extra == 0) + int(ended == 0),
                    int(extra == 1) + int(ended == 1),
                )
                yield after, delta, dict(
                    action=variant,
                    before=state,
                    after=after,
                    ended=ended,
                    started=started,
                    assumptions=([role] if role else []) + [assumption],
                ), 1


def _bucket(initial, actions, teams, length, uncertain_ids, relax, limit=30000):
    if len(actions) > 12:
        return None
    states = {(0, *initial, 0, 0): (0, [])}
    for _ in actions:
        nxt = {}
        for (mask, owner, miss, h, a), (cost, path) in states.items():
            for i, action in enumerate(actions):
                if mask & (1 << i):
                    continue
                if any(
                    not mask & (1 << j)
                    for j, prior in enumerate(actions)
                    if prior["id"] in action.get("must_follow_ids", [])
                ):
                    continue
                uncertain = bool(uncertain_ids & {e["id"] for e in action["events"]})
                for after, delta, step, edit in _options(
                    (owner, miss),
                    action,
                    teams,
                    length,
                    initial[0],
                    h + a,
                    uncertain,
                    relax,
                ):
                    nc = cost + edit
                    if nc > 2:
                        continue  # At most two latent repairs inside one stoppage.
                    key = (mask | (1 << i), *after, h + delta[0], a + delta[1])
                    if key not in nxt or nc < nxt[key][0]:
                        nxt[key] = (nc, path + [step])
        if len(nxt) > limit:
            return None
        states = nxt
        if not states:
            break
    return {
        (owner, miss, h, a): v
        for (mask, owner, miss, h, a), v in states.items()
        if mask == (1 << len(actions)) - 1
    }


def recover(prepared, *, max_repairs=4, max_states=1024):
    """Estimate counts, expose assumptions, and partition all source events."""
    p = deepcopy(prepared)
    issues = p["issues"]
    codes = {i["code"] for i in issues}
    if codes & FATAL:
        return {
            "available": False,
            "reason": "structural_source_problem",
            "issues": issues,
        }
    teams, periods, events, actions = (
        p["teams"],
        p["periods"],
        p["events"],
        p["actions"],
    )
    if len(teams) != 2 or not periods or periods != list(range(1, max(periods) + 1)):
        return {"available": False, "reason": "missing_period_or_identity"}
    ids = [e["id"] for e in events]
    if len(ids) != len(set(ids)):
        return {"available": False, "reason": "duplicate_event_id"}
    used = [e["id"] for a in actions for e in a["events"]]
    if len(used) != len(set(used)):
        return {"available": False, "reason": "duplicate_prepared_action_event"}
    if any(e["points"] and e["id"] not in used for e in events):
        return {"available": False, "reason": "unconsumed_scoring_event"}
    uncertain_ids = set()
    for issue in issues:
        if issue["code"] in FT_ISSUES:
            affected = {e["id"] for e in events if e["id"] in issue["event_ids"]}
            clocks = {(e["period"], e["time"]) for e in events if e["id"] in affected}
            uncertain_ids.update(
                e["id"]
                for a in actions
                if a["kind"] in FT_KINDS
                and (
                    any(e["id"] in affected for e in a["events"])
                    or (a["period"], a["time"]) in clocks
                )
                for e in a["events"]
            )
    all_periods = []
    assumptions = []
    bucket_records = []
    total_cost = 0
    for period in periods:
        length = 1200 if period <= 2 else 300
        buckets = defaultdict(list)
        for a in actions:
            if a["period"] == period:
                buckets[a["time"]].append(a)
        states = {(-1, -1, 0, 0): (0, [])}
        for time, bucket in sorted(buckets.items()):

            def advance(relax):
                nxt = {}
                cache = {}
                for (owner, miss, h, a), (cost, path) in states.items():
                    pair = (owner, miss)
                    if pair not in cache:
                        flagged = bool(
                            uncertain_ids
                            & {e["id"] for x in bucket for e in x["events"]}
                        )
                        if relax or flagged:
                            out = _bucket(
                                pair, bucket, teams, length, uncertain_ids, relax
                            )
                        else:
                            strict = solve_bucket(pair, bucket, teams, length)
                            out = (
                                None
                                if strict is None
                                else {
                                    k: (
                                        0,
                                        [
                                            {**step, "assumptions": []}
                                            for step in val[0]
                                        ],
                                    )
                                    for k, val in strict.items()
                                }
                            )
                        cache[pair] = out
                    if cache[pair] is None:
                        return None
                    for (new_owner, new_miss, dh, da), (extra, steps) in cache[
                        pair
                    ].items():
                        nc = cost + extra
                        if nc > max_repairs:
                            continue
                        key = (new_owner, new_miss, h + dh, a + da)
                        record = {
                            "period": period,
                            "time": time,
                            "steps": steps,
                            "repair_cost": extra,
                            "event_ids": [e["id"] for x in bucket for e in x["events"]],
                            "local_ambiguity": len(cache[pair]) > 1,
                        }
                        if key not in nxt or nc < nxt[key][0]:
                            nxt[key] = (nc, path + [record])
                return nxt

            nxt = advance(False)
            if nxt is None:
                return {"available": False, "reason": "bucket_search_limit"}
            if not nxt:
                nxt = advance(True)
            if nxt is None:
                return {"available": False, "reason": "repair_search_limit"}
            if not nxt:
                return {
                    "available": False,
                    "reason": "local_repair_budget_or_no_path",
                    "period": period,
                    "time": time,
                }
            # Explicit policy: retain all count states within one edit of the
            # cheapest local continuation; this is not an exhaustive bound.
            cheapest = min(v[0] for v in nxt.values())
            states = {k: v for k, v in nxt.items() if v[0] <= cheapest + 1}
            if len(states) > max_states:
                return {"available": False, "reason": "period_search_limit"}
        if not states:
            return {"available": False, "reason": "empty_period"}
        cost = min(v[0] for v in states.values())
        total_cost += cost
        best = {k: v for k, v in states.items() if v[0] == cost}
        support = sorted(
            {(h + int(owner == 0), a + int(owner == 1)) for (owner, miss, h, a) in best}
        )
        if not support:
            return {"available": False, "reason": "no_count_support"}
        # Average distinct minimum-edit count vectors, not permutation counts.
        estimate = [mean(v[i] for v in support) for i in range(2)]
        witness_key = min(
            best,
            key=lambda k: sum(
                (k[i + 2] + int(k[0] == i) - estimate[i]) ** 2 for i in range(2)
            ),
        )
        records = best[witness_key][1]
        uncertain_times = {
            rec["time"]
            for _, path in best.values()
            for rec in path
            if rec.get("local_ambiguity")
            or any(step["assumptions"] for step in rec["steps"])
        }
        for rec in records:
            rec["local_ambiguity"] = rec["time"] in uncertain_times
        for rec in records:
            for step in rec["steps"]:
                assumptions.extend(
                    {"period": period, "time": rec["time"], **x}
                    for x in step["assumptions"]
                )
        bucket_records.extend(records)
        all_periods.append(
            {
                "period": period,
                "candidate_counts": [list(v) for v in support],
                "estimate": dict(zip(teams, estimate)),
                "minimum_repairs": cost,
                "range": {
                    t: [min(v[i] for v in support), max(v[i] for v in support)]
                    for i, t in enumerate(teams)
                },
            }
        )
    if total_cost > max_repairs:
        return {
            "available": False,
            "reason": "game_repair_budget",
            "minimum_repairs": total_cost,
        }
    counts = {t: sum(p["estimate"][t] for p in all_periods) for t in teams}
    support_range = {
        t: [sum(p["range"][t][i] for p in all_periods) for i in range(2)] for t in teams
    }
    minutes = sum(20 if p <= 2 else 5 for p in periods)
    factor = 40 / minutes
    pace = sum(counts.values()) / 2 * factor
    # Joint team vectors preserve correlation; marginal team extrema may not co-occur.
    pace_range = [
        sum(
            min(sum(c) / 2 for c in p["candidate_counts"])
            if i == 0
            else max(sum(c) / 2 for c in p["candidate_counts"])
            for p in all_periods
        )
        * factor
        for i in range(2)
    ]
    segments = _segments(events, bucket_records, issues, p["repairs"], teams)
    points = {t: sum(e["points"] for e in events if e["team"] == t) for t in teams}
    allocated = {t: sum(s["points"][t] for s in segments) for t in teams}
    assert points == allocated and sorted(
        e for s in segments for e in s["event_ids"]
    ) == sorted(ids)
    return dict(
        available=True,
        version=VERSION,
        method="local_minimum_assumption",
        counts=counts,
        count_support=support_range,
        pace_per_40=pace,
        pace_support=pace_range,
        periods=all_periods,
        minimum_repairs=total_cost,
        assumptions=assumptions,
        preparation_issues=issues,
        source_repairs=p["repairs"],
        segments=segments,
        scoring=points,
        allocated_scoring=allocated,
        source_events=len(events),
        uncertain_events=sum(
            len(s["event_ids"]) for s in segments if not s["local_control_consistent"]
        ),
        candidate_range_is_error_bound=False,
        eligible_for_possession_features=False,
    )


def _segments(events, records, issues, source_repairs, teams):
    """Quarantine through the next clear control anchor, retaining all raw facts.

    These are event fragments, not certified possessions/durations. Administration
    without a prepared action is attached by its normalized clock, exactly once."""
    issue_ids = {i for x in issues for i in x.get("event_ids", [])}
    repair_ids = {
        i
        for x in source_repairs
        if "clock" in x["code"] or "interval" in x["code"]
        for i in x.get("event_ids", [])
    }
    segments = []
    for period in sorted({e["period"] for e in events}):
        rr = [r for r in records if r["period"] == period]
        windows = []
        previous_anchor = 0
        start = None
        for rec in rr:
            affected = (
                bool(set(rec["event_ids"]) & (issue_ids | repair_ids))
                or rec.get("local_ambiguity", False)
                or any(s["assumptions"] for s in rec["steps"])
            )
            if affected and start is None:
                start = previous_anchor
            anchor = any(
                s["action"]["kind"] in {"fg", "ft_trip", "and_one", "to", "dreb"}
                and s["after"][1] < 0
                and not s["assumptions"]
                for s in rec["steps"]
            )
            if anchor:
                if start is not None and not affected:
                    windows.append((start, rec["time"]))
                    start = None
                previous_anchor = rec["time"]
        if start is not None:
            windows.append((start, 1200 if period <= 2 else 300))
        group = []
        last = None
        for event in sorted(
            (e for e in events if e["period"] == period),
            key=lambda e: (e["time"], e["id"]),
        ):
            clean = not any(lo <= event["time"] <= hi for lo, hi in windows)
            if last is not None and clean != last:
                segments.append(_segment(group, last, teams))
                group = []
            group.append(event)
            last = clean
        if group:
            segments.append(_segment(group, last, teams))
    for i, s in enumerate(segments):
        s["segment_id"] = i
    return segments


def _segment(events, clean, teams):
    return {
        "period": events[0]["period"],
        "start_seconds": min(e["time"] for e in events),
        "end_seconds": max(e["time"] for e in events),
        "event_ids": [e["id"] for e in events],
        "local_control_consistent": clean,
        "eligible_for_possession_features": False,
        "eligible_for_duration_features": False,
        "points": {
            t: sum(e["points"] for e in events if e["team"] == t) for t in teams
        },
    }
