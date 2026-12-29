"""Prove incoming control from every feasible earlier source-event path.

This search supplies ownership evidence, never a preferred possession count.
It includes every prepared action strictly before the target clock and keeps
all reachable owner, pending-miss, and count-vector combinations.
"""
from collections import defaultdict


def causal_prefix_ownership(actions, target, teams, *, state_limit=512, bucket_limit=60000):
    from ordering import solve_bucket

    def reject(reason):
        return {"owners": [], "reason": reason}

    if len(teams) != 2 or len(set(teams)) != 2:
        return reject("prefix_unknown_teams")
    prefix = [a for a in actions if a["period"] == target["period"] and a["time"] < target["time"]]
    if not prefix:
        return reject("prefix_empty")
    # Earlier action timestamps are insufficient when a helper used a later
    # second-chance FT to prove an earlier held-ball outcome. Such future
    # evidence must not be recycled into an incoming-owner proof at its foul.
    source_times = {e["id"]: (e["period"], e["time"])
                    for a in actions for e in a["events"]}
    evidence_fields = ("retention_evidence_ids", "held_control_evidence_ids",
                       "held_rebound_award_evidence_ids", "foul_award_evidence")
    for action in prefix:
        support = [(e["period"], e["time"]) for e in action["events"]]
        support += [(e["period"], e["time"]) for e in action.get("held_retention_evidence", [])]
        support += [source_times[eid] for field in evidence_fields
                    for eid in action.get(field, []) if eid in source_times]
        technical = action.get("technical_to_control_evidence", {})
        if "next_offense_time" in technical:
            support.append((action["period"], technical["next_offense_time"]))
        if any(period != target["period"] or time >= target["time"] for period, time in support):
            return reject("prefix_forward_source_evidence")
    event_actions = {}
    for action in prefix:
        for eid in {action["id"]} | {e["id"] for e in action["events"]}:
            if eid in event_actions and event_actions[eid] is not action:
                return reject("prefix_duplicate_event")
            event_actions[eid] = action
    buckets = defaultdict(list)
    for action in prefix:
        dependencies = []
        for eid in action.get("must_follow_ids", []):
            prior = event_actions.get(eid)
            if prior is None or prior["time"] > action["time"] or prior is action:
                return reject("prefix_forward_or_missing_prerequisite")
            dependencies.append(prior["id"])
        item = dict(action)
        item["must_follow_ids"] = sorted(set(dependencies))
        buckets[item["time"]].append(item)

    states = {(-1, -1, 0, 0)}
    length = 1200 if target["period"] <= 2 else 300
    for time, bucket in sorted(buckets.items()):
        next_states, cache = set(), {}
        for owner, miss, home_count, away_count in states:
            pair = owner, miss
            if pair not in cache:
                cache[pair] = solve_bucket(pair, bucket, teams, length, limit=bucket_limit)
            outcomes = cache[pair]
            if outcomes is None:
                return reject("prefix_bucket_limit")
            next_states.update((no, nm, home_count + dh, away_count + da)
                               for no, nm, dh, da in outcomes)
            if len(next_states) > state_limit:
                return reject("prefix_state_limit")
        if not next_states:
            return reject("prefix_no_consistent_order")
        states = next_states
    controls = {(s[0], s[1]) for s in states}
    if controls != {(0, -1)}:
        return reject("prefix_owner_or_pending_miss_ambiguous")
    return {"owners": [0], "states": [[0, -1]], "reason": "complete_causal_prefix",
            "time": max(buckets),
            "event_ids": sorted({e["id"] for a in prefix for e in a["events"]}),
            "count_vectors": [list(c) for c in sorted({(s[2], s[3]) for s in states})]}
