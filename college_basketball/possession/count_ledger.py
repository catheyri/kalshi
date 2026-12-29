"""Order-independent possession certificate from two event-accounting identities.

This is intentionally conservative. It never supplies a representative event
path, invents a rebound/transfer, or uses a box/provider count to select a result.
The caller must independently verify scores, all core counts AND live OREB/DREB
against boxes before accepting this certificate for game-level pace.
It must never override multiple supported counts from a complete event graph.
"""

from itertools import product

ATTEMPT = {"fg", "ft_trip", "and_one", "and_one_violation", "to"}
NEUTRAL = {"deadball_ft", "technical_ft", "statistical_to", "foul", "deadball", "jump_win"}


def _unmodeled_made_basket_foul_phases(actions, events):
    """Identify unrepresented retained-basket versus ordinary-ending phases.

    Positively observed nonshooting contact does not establish a FG endpoint:
    the basket can count during retained offense, or end the offense in an
    ordinary phase. Until both source-supported phases are represented,
    arithmetic agreement cannot supply an invariant scalar certificate.
    """
    evidence = []
    for made in actions:
        if made["kind"] != "fg" or made["result"] != "made" or made.get("retention_candidate"):
            continue
        for foul in events:
            text = foul["text"].casefold()
            if (foul["type"] != "Commits Foul" or foul.get("special")
                    or (foul["period"], foul["time"]) != (made["period"], made["time"])
                    or foul["team"] == made["team"]
                    or any(word in text for word in ["offensive", "double", "simultaneous", "challenge"])
                    or ("shooting" in text and "nonshooting" not in text)):
                continue
            drawn = [e for e in events if e["type"] == "Draw Foul"
                     and (e["period"], e["time"], e["team"]) ==
                     (made["period"], made["time"], made["team"])]
            if drawn:
                evidence.append({"made_fg_event_id": made["id"], "foul_event_id": foul["id"],
                                 "drawn_event_ids": [e["id"] for e in drawn],
                                 "unmodeled_phases": ["basket_with_retained_control", "ordinary_basket_ending"]})
    return evidence


def _incoming_control_for_ledger_guard(actions, target, teams):
    """Keep all already proved awards between the last live bucket and foul."""
    from ordering import solve_bucket
    live = ATTEMPT | {"oreb", "dreb", "held", "jump_win", "retained_ft"}
    earlier = [a for a in actions if a["period"] == target["period"] and a["time"] < target["time"]]
    times = [a["time"] for a in earlier if a["kind"] in live]
    if not times:
        return {}
    suffix = [a for a in earlier if a["time"] >= max(times)]
    if any(e["time"] >= target["time"] for a in suffix for e in a["events"]):
        return {}  # A grouped future constituent cannot establish prior control.
    states = {(-1, -1), (0, -1), (0, 0), (1, -1), (1, 1)}
    for time in sorted({a["time"] for a in suffix}):
        bucket = [a for a in suffix if a["time"] == time]
        next_states = set()
        for state in states:
            outcomes = solve_bucket(state, bucket, teams, 1200 if target["period"] <= 2 else 300)
            if outcomes is None:
                return {}
            next_states.update(key[:2] for key in outcomes)
        states = next_states
    return {"states": [list(state) for state in sorted(states)],
            "event_ids": [e["id"] for a in suffix for e in a["events"]]}


def _unmodeled_ordinary_award_phases(actions, events):
    """Reject an observed FT award whose possible outgoing control is omitted.

    An earlier ordinary endpoint may establish the fouler's incoming offense.
    Multiple fouls or a later turnover can prevent the preparer from attaching
    an award flag; that does not prove this earlier award was neutral. The
    ledger cannot silently select the neutral phase to make identities agree.
    This is only an exclusion, never an invented turnover or a preferred path.
    """
    evidence = []
    for foul in actions:
        if foul["kind"] != "foul" or foul.get("observed_foul_award") or foul.get("special"):
            continue
        text = foul["text"].casefold()
        if any(word in text for word in ["offensive", "double", "simultaneous", "technical", "flagrant", "challenge"]):
            continue
        drawn = [e for e in events if e["type"] == "Draw Foul"
                 and e["period"] == foul["period"] and e["team"] != foul["team"]
                 and abs(e["time"] - foul["time"]) <= 2 and abs(e["id"] - foul["id"]) <= 4]
        beneficiaries = {e["team"] for e in drawn}
        if len(beneficiaries) != 1:
            continue
        beneficiary = next(iter(beneficiaries))
        trips = [a for a in actions if a["kind"] == "ft_trip" and a["team"] == beneficiary
                 and a["period"] == foul["period"] and abs(a["time"] - foul["time"]) <= 2]
        if not trips:
            continue
        proof = _incoming_control_for_ledger_guard(actions, foul, [foul["team"], beneficiary])
        if proof.get("states") != [[0, -1]]:
            continue
        bucket = [a for a in actions if (a["period"], a["time"]) == (foul["period"], foul["time"])]
        turnovers = [a for a in bucket if a["kind"] == "to" and a["team"] == foul["team"]]
        bucket_trips = [a for a in bucket if a["kind"] in {"ft_trip", "and_one", "retained_ft", "technical_ft", "deadball_ft"}]
        steals = [e for e in events if e["kind"] == "steal" and e["team"] == beneficiary
                  and (e["period"], e["time"]) == (foul["period"], foul["time"])
                  and e["player"].strip().casefold() not in {"", "team"}]
        if len(turnovers) == len(bucket_trips) == len(steals) == 1:
            trip = bucket_trips[0]
            other_live = [a for a in bucket if a["kind"] in ATTEMPT | {"oreb", "dreb", "held", "retained_ft"}
                          and a is not turnovers[0] and a is not trip]
            other_fouls = [a for a in bucket if a["kind"] == "foul" and a is not foul]
            if (trip["kind"] == "ft_trip" and trip["team"] == beneficiary
                    and foul["id"] in trip.get("must_follow_ids", [])
                    and trip["events"] and all(e["kind"] == "ft" and "fromturnover" in e["text"].casefold()
                                               for e in trip["events"])
                    and not other_live and not other_fouls):
                # Positive incoming opposing control rules out an earlier
                # beneficiary turnover origin. The unique actual TO/steal is
                # therefore before this explicitly tagged trip. Its matched
                # foul must also precede the trip; placing the foul's award
                # before the TO leaves the recorded TO with the wrong owner.
                # The actual TO already supplies the sole outgoing ending.
                continue
        evidence.append({"foul_event_id": foul["id"], "drawn_event_ids": [e["id"] for e in drawn],
                         "ft_event_ids": [e["id"] for a in trips for e in a["events"]],
                         "incoming_control_proof": proof})
    return evidence


def _replay_rebound_conflicts(actions, events):
    """An accepted out-of-bounds review may invalidate a recorded team rebound.

    The event does not identify the final recipient, so do not reassign or
    delete the rebound. Require a complete control graph rather than treating
    every recorded rebound as an independently valid arithmetic endpoint.
    """
    evidence = []
    for event in events:
        text = event["text"].casefold()
        if "headcoachchallenge" not in text or "outofbounds" not in text or "accepted" not in text:
            continue
        rebounds = [a for a in actions if a["kind"] in {"oreb", "dreb"}
                    and a["period"] == event["period"] and abs(a["time"] - event["time"]) <= 2
                    and a["player"].strip().casefold() == "team"]
        if rebounds:
            evidence.append({"challenge_event_id": event["id"],
                             "rebound_event_ids": [e["id"] for a in rebounds for e in a["events"]]})
    return evidence


def _first_owners(actions, teams):
    jumps = [a for a in actions if a["kind"] == "jump_win" and a["team"] in teams]
    if jumps:
        first = min(jumps, key=lambda a: a["time"])
        if first["time"] <= 10:
            return {teams.index(first["team"])}
    offense = [a for a in actions if a["kind"] in ATTEMPT | {"retained_ft"}]
    if not offense:
        return set()
    time = min(a["time"] for a in offense)
    return {teams.index(a["team"]) for a in offense if a["time"] == time and a["team"] in teams}


def _definite_deadball(action, actions):
    if action["kind"] != "deadball" or action["time"] >= (1200 if action["period"] <= 2 else 300):
        return False
    if action.get("definite_deadball_award"):
        return True  # The source helper ruled out intermediate-FT credit.
    for a in actions:
        if abs(a["time"] - action["time"]) > 2:
            continue
        if a["kind"] in ["technical_ft", "deadball_ft", "retained_ft"]:
            return False
        if a["kind"] in ["ft_trip", "and_one"]:
            # At a mixed foul/FT stoppage an offensive deadball annotation can
            # account for the preceding shot statistically without awarding
            # the shooter another possession. Only the positive source helper
            # above may make such an award mandatory near ordinary FTs.
            return False
    return True


def _end_options(actions, teams, length, retained_ids, control_proof=None):
    """Resolve the final clock bucket causally before adding silent control.

    Treating every event sharing the final clock as a possible *last* event is
    unsafe: a defensive rebound necessarily follows its matching missed FT.
    Enumerate that small bucket from all possible incoming control/miss states.
    """
    from ordering import solve_bucket
    relevant = [a for a in actions if a["kind"] in ATTEMPT | {"oreb", "dreb", "retained_ft"}]
    if not relevant:
        return []
    last = max(a["time"] for a in relevant)
    suffix = [a for a in actions if a["time"] >= last]
    bucket_times = sorted({a["time"] for a in suffix})
    options = []
    zero = (0, 0)
    unit = lambda who: (int(who == 0), int(who == 1))
    states = {(-1, -1), (0, -1), (0, 0), (1, -1), (1, 1)}
    final_bucket = []
    if control_proof and control_proof["time"] is not None and control_proof["time"] >= last:
        states = {tuple(control_proof["state"])}
        final_bucket = [a for a in suffix if a["time"] == control_proof["time"]]
        bucket_times = [t for t in bucket_times if t > control_proof["time"]]
    for time in bucket_times:
        bucket = [a for a in suffix if a["time"] == time]
        next_states = set()
        for initial in states:
            outcomes = solve_bucket(initial, bucket, teams, length)
            if outcomes is None:
                return []
            for (owner, miss, hc, ac), (path, multiple) in outcomes.items():
                if any(step["action"].get("retention_candidate") and
                       ((step["action"]["id"] in retained_ids) != (step["ended"] < 0)) for step in path):
                    continue
                invalid = False
                for step in path:
                    a = step["action"]
                    before_owner, before_miss = step["before"]
                    if before_owner < 0 or before_miss != before_owner or not _definite_deadball(a, actions):
                        continue
                    text = a["text"].lower()
                    if "defensive" in text and a["team"] != teams[before_owner] and step["ended"] != before_owner:
                        invalid = True
                    if "offensive" in text and a["team"] == teams[before_owner] and step["after"][1] >= 0:
                        invalid = True
                if not invalid:
                    next_states.add((owner, miss))
        states = next_states
        final_bucket = bucket
    for owner, miss in states:
        if owner <= -2:
            ended = 1 - (-owner - 2)
            options.append((ended, zero, (zero,)))
        elif owner >= 0:
            if miss == owner:
                corrections = (zero,)
            else:
                corrections = (unit(owner),)
            options.append((owner, unit(owner), corrections))
    return options


def _local_accounting_options(actions, teams, events, excluded_action_ids=frozenset()):
    """Explicit local miss resolutions missing from the two simple identities.

    A dead-ball award or loose-ball foul can resolve a miss without a live
    rebound. A missed shot followed by a shot-clock violation is one possession.
    Each adjustment needs a nearby unresolved live miss, with no intervening live
    rebound, and each source miss can support at most one adjustment.
    """
    misses = [a for a in actions if a["kind"] in ["fg", "ft_trip", "and_one"] and a["result"] == "missed"]
    rebounds = [a for a in actions if a["kind"] in ["oreb", "dreb"]]
    choices = []
    for action in actions:
        if action["id"] in excluded_action_ids:
            continue
        kind, text = action["kind"], action["text"].lower()
        if kind not in ["deadball", "foul", "to", "fg"]:
            continue
        if kind == "to" and "shotclock" not in text:
            continue
        if kind == "fg" and not action.get("allow_pending_miss"):
            continue
        candidates = []
        for miss in misses:
            if miss["id"] == action["id"] or miss["team"] not in teams:
                continue
            gap = action["time"] - miss["time"]
            if gap < 0:
                continue
            low, high = miss["time"], action["time"]
            if any(low <= r["time"] <= high + 2 for r in rebounds):
                continue
            if any(a["kind"] in ATTEMPT and a["id"] not in [miss["id"], action["id"]]
                   and low < a["time"] < high for a in actions):
                continue
            # A later rebound, before any new attempt, still needs this miss.
            # Resolving it now and also counting that rebound would use the
            # same miss twice. A fixed two-second proximity test misses delayed
            # rebound rows, including a live DREB after an own dead-ball row.
            if kind != "fg":
                following = [a for a in actions if a["time"] > high
                             and a["kind"] in ATTEMPT | {"oreb", "dreb"}]
                next_time = min((a["time"] for a in following), default=None)
                if next_time is not None:
                    next_bucket = [a for a in following if a["time"] == next_time]
                    next_rebounds = [a for a in next_bucket if a["kind"] in {"oreb", "dreb"}]
                    next_misses = [a for a in next_bucket if a["kind"] in {"fg", "ft_trip", "and_one"}
                                   and a["result"] == "missed"]
                    # A unique new miss and compatible rebound at the same
                    # future clock already account for each other; that is not
                    # a second use of the earlier miss (e.g. held throw-in,
                    # later missed layup and DREB sharing a display clock).
                    new_pair = (len(next_bucket) == 2 and len(next_rebounds) == len(next_misses) == 1
                                and ((next_rebounds[0]["kind"] == "oreb") ==
                                     (next_rebounds[0]["team"] == next_misses[0]["team"])))
                    if next_rebounds and not new_pair:
                        continue
            if gap > 5 and any(a["id"] not in [miss["id"], action["id"]] and low < a["time"] < high
                               and a["kind"] in ATTEMPT | {"oreb", "dreb", "technical_ft", "deadball_ft", "retained_ft"} for a in actions):
                continue
            if kind == "foul":
                if action.get("observed_foul_award"):
                    continue  # Accounted separately with explicit control proof.
                drawn = [e for e in events if e["period"] == action["period"] and e["type"] == "Draw Foul"
                         and e["team"] != action["team"] and abs(e["time"] - action["time"]) <= 2]
                if miss["kind"] in ["ft_trip", "and_one"] and any(e["player"] == miss["player"] for e in drawn):
                    continue  # The foul awarding this FT cannot resolve its miss.
                if len(drawn) != 1 and "looseball" not in text:
                    continue  # A nearby arbitrary foul is insufficient evidence.
            who = teams.index(miss["team"])
            da, de = [0, 0], [0, 0]
            if kind == "deadball":
                if "offensive" in text and action["team"] == miss["team"]:
                    da[who] = -1
                elif "defensive" in text and action["team"] != miss["team"]:
                    de[who] = 1
                else:
                    continue
            elif kind == "foul":
                if action["team"] == miss["team"]:
                    if any(a["kind"] == "to" and a["team"] == miss["team"] and abs(a["time"] - action["time"]) <= 2 for a in actions):
                        continue
                    de[who] = 1
                else:
                    da[who] = -1
            else:  # Explicit second chance or shot-clock violation continues the miss.
                if action["team"] != miss["team"]:
                    continue
                da[who] = -1
            candidates.append((tuple(da), tuple(de), miss["id"], action["id"]))
        if len(candidates) == 1:
            choices.append((candidates, kind == "deadball" and _definite_deadball(action, actions)))
    states = {(0, 0, 0, 0, frozenset()): []}
    for options, mandatory in choices:
        nxt = {} if mandatory else dict(states)
        for (a0, a1, e0, e1, used), evidence in states.items():
            for da, de, miss_id, action_id in options:
                if miss_id in used:
                    if mandatory and any(e["miss_action_id"] == miss_id and e["attempt_adjustment"] == da and e["endpoint_adjustment"] == de for e in evidence):
                        nxt.setdefault((a0,a1,e0,e1,used), evidence)
                    continue
                key = (a0 + da[0], a1 + da[1], e0 + de[0], e1 + de[1], used | {miss_id})
                nxt.setdefault(key, evidence + [{"miss_action_id": miss_id, "resolution_action_id": action_id,
                                                "attempt_adjustment": da, "endpoint_adjustment": de}])
        if len(nxt) > 10000:
            return None
        states = nxt
    # Once processing is complete, only count deltas matter, not which equally
    # supported event association produced them. Retain one evidence witness.
    unique = {}
    for key, evidence in states.items():
        unique.setdefault(key[:4], evidence)
    return [(key[:2], key[2:], evidence) for key, evidence in unique.items()]


def _observed_foul_options(actions, teams, retained_ids):
    """Preserve all local control-accounting alternatives until period checking.

    Foul awards, held balls, retained-basket alternatives and shot-clock endings
    need causal context; all their source-supported outcomes remain in search.
    States include control, both ledger deltas and the exact source miss IDs.
    Equivalent final control alone cannot discard an alternative count. Limits
    fail closed, and no provider or box possession count selects a path.
    """
    from ordering import transitions
    from control_repairs import control_windows
    clock_repairs = []
    widened = control_windows(actions, lambda code, es, detail: clock_repairs.append(
        {"code": code, "event_ids": [e["id"] for e in es], "detail": detail}))
    if widened is not None:
        actions = widened
    live = ATTEMPT | {"oreb", "dreb", "retained_ft", "jump_win"}
    times = sorted({a["time"] for a in actions if a.get("observed_foul_award") or a.get("retention_candidate") or a.get("technical_to_control_uncertain") or a["kind"] == "held"
                    or a["kind"] == "to" and "shotclock" in a["text"].lower()})
    length = 1200 if not actions or actions[0]["period"] <= 2 else 300
    initial_unknown = {(-1, -1), (0, -1), (0, 0), (1, -1), (1, 1)}
    limit = 10000

    def bucket_options(initial, bucket, preceding_time, initial_miss_id=None):
        if len(bucket) > 12:
            return None
        required = {}
        for i, action in enumerate(bucket):
            ids = set(action.get("must_follow_ids", []))
            required[i] = {j for j, a in enumerate(bucket) if a["id"] in ids}
        for i, foul in enumerate(bucket):
            if not foul.get("observed_foul_award"):
                continue
            ids = set(foul.get("foul_award_evidence", [])) - {foul["id"]}
            trips = [j for j, a in enumerate(bucket) if a["kind"] in ["ft_trip", "and_one", "retained_ft"]
                     and a["team"] != foul["team"]
                     and (ids.intersection(e["id"] for e in a["events"])
                          or foul.get("award") is not None and foul.get("award") == a.get("attempts")
                          or "oneandone" in foul["text"].lower())]
            if len(trips) == 1:
                required[trips[0]].add(i)
        # mask, owner, miss owner, miss ID, attempt/endpoint deltas, resolved IDs.
        states = {(0, *initial, initial_miss_id, 0, 0, 0, 0, frozenset(), 0, 0): []}
        for _ in bucket:
            nxt = {}
            for (mask, owner, miss, miss_id, a0, a1, e0, e1, used, home_ended, away_ended), details in states.items():
                for i, action in enumerate(bucket):
                    if mask & (1 << i) or any(not mask & (1 << j) for j in required[i]):
                        continue
                    for after, ended, started in transitions((owner, miss), action, teams, length,
                            bucket_initial_owner=initial[0], prior_endings=home_ended + away_ended):
                        if action.get("retention_candidate") and ((action["id"] in retained_ids) != (ended < 0)):
                            continue
                        who = teams.index(action["team"]) if action["team"] in teams else -1
                        raw_a, raw_e = [0, 0], [0, 0]
                        if who >= 0:
                            if action["kind"] in ATTEMPT and action["id"] not in retained_ids:
                                raw_a[who] += 1
                            if action["kind"] == "oreb":
                                raw_a[who] -= 1
                            if action["kind"] in ["to", "and_one_violation"] or (action["kind"] in ["fg", "ft_trip", "and_one"]
                                    and action["result"] == "made" and action["id"] not in retained_ids):
                                raw_e[who] += 1
                            if action["kind"] == "dreb":
                                raw_e[1 - who] += 1
                        da = [int(ended == team) + int(after[1] == team) - int(miss == team) - raw_a[team] for team in [0, 1]]
                        de = [int(ended == team) - raw_e[team] for team in [0, 1]]
                        more, resolved = [], used
                        if action.get("observed_foul_award"):
                            beneficiary = 1 - who
                            if owner >= 0 and after[0] not in [beneficiary, -2 - beneficiary]:
                                continue
                        if owner >= 0 and miss == owner and _definite_deadball(action, actions):
                            text = action["text"].lower()
                            if "defensive" in text and who == 1 - owner and ended != owner:
                                continue
                            if "offensive" in text and who == owner and after[1] >= 0:
                                continue
                        changed = any(da) or any(de)
                        changes_miss = changed and miss >= 0 and (ended >= 0 or after[1] < 0 or action["kind"] in ATTEMPT)
                        if changes_miss:
                            if miss_id is None:
                                continue  # A count adjustment needs a recorded source miss.
                            resolved = used | {miss_id}
                        if changed or action.get("observed_foul_award"):
                            more = [{"foul_event_id": action["id"], "action_kind": action["kind"],
                                     "preceding_bucket_time": preceding_time, "before_state": (owner, miss),
                                     "after_state": after, "ended": ended,
                                     "attempt_adjustment": da, "endpoint_adjustment": de,
                                     "related_miss_ids": [miss_id] if changes_miss else []}]
                        next_miss = miss_id
                        if after[1] < 0:
                            next_miss = None
                        elif action["kind"] in ["fg", "ft_trip", "and_one"] and action["result"] == "missed":
                            next_miss = action["id"]
                        key = (mask | (1 << i), *after, next_miss,
                               a0 + da[0], a1 + da[1], e0 + de[0], e1 + de[1], resolved,
                               home_ended + int(ended == 0), away_ended + int(ended == 1))
                        nxt.setdefault(key, details + more)
            if len(nxt) > limit:
                return None
            states = nxt
        return [(key[1:3], key[3], key[4:6], key[6:8], key[8], details)
                for key, details in states.items()]

    # Each special control proof includes preceding and next live buckets. The
    # next action is essential: same-clock OREB/foul/FT/DREB can otherwise leave
    # locally possible control that the very next observed shot contradicts.
    live_times = sorted({a["time"] for a in actions if a["kind"] in live})
    regions = []
    for time in times:
        previous = [t for t in live_times if t < time]
        following = [t for t in live_times if t > time]
        start = previous[-1] if previous else min(a["time"] for a in actions)
        end = following[0] if following else max(a["time"] for a in actions)
        if regions and start <= regions[-1][1]:
            regions[-1] = (regions[-1][0], max(end, regions[-1][1]))
        else:
            regions.append((start, end))
    accounted_ids = {a["id"] for a in actions if any(start <= a["time"] <= end for start, end in regions)}
    totals = {(0, 0, 0, 0, frozenset(), None): []}
    for start, end in regions:
        region_actions = [a for a in actions if start <= a["time"] <= end]
        initial = {(-1, -1)} if start == min(a["time"] for a in actions) else initial_unknown
        states = {(control, None, 0, 0, 0, 0, frozenset()): [] for control in initial}
        for time in sorted({a["time"] for a in region_actions}):
            bucket = [a for a in region_actions if a["time"] == time]
            nxt = {}
            for (control, miss_id, a0, a1, e0, e1, used), details in states.items():
                options = bucket_options(control, bucket, start, miss_id)
                if options is None:
                    return None
                for final, final_miss, da, de, extra_used, more in options:
                    key = (final, final_miss, a0 + da[0], a1 + da[1], e0 + de[0], e1 + de[1], used | extra_used)
                    nxt.setdefault(key, details + more)
            if len(nxt) > limit:
                return None
            states = nxt
        nxt = {}
        for (a0, a1, e0, e1, used, _), details in totals.items():
            for (final, final_miss, da0, da1, de0, de1, extra_used), more in states.items():
                key = (a0 + da0, a1 + da1, e0 + de0, e1 + de1, used | extra_used, final)
                nxt.setdefault(key, details + more)
        if len(nxt) > limit:
            return None
        totals = nxt
    return [((a0, a1), (e0, e1), details,
             {"time": regions[-1][1] if regions else None, "state": control,
              "accounted_action_ids": sorted(accounted_ids), "clock_repairs": clock_repairs})
            for (a0, a1, e0, e1, used, control), details in totals.items()]


def _observed_foul_adjustment(actions, teams, retained_ids):
    """Compatibility helper for callers requiring locally invariant deltas."""
    options = _observed_foul_options(actions, teams, retained_ids)
    if options is None or len({(*da, *de) for da, de, _, _ in options}) != 1:
        return None
    return options[0][:3]


def certify_counts(actions, events, teams, periods, *, accounted_held_awards=False):
    """Return a unique per-period count certificate, or a specific rejection.

    Counts must agree independently under both identities:
      A: ordinary attempts + live turnovers - offensive rebounds;
      E: ordinary made endings + live turnovers + opposing defensive rebounds.
    And-ones/lane violations are already compound actions. Retained-ball FTs
    and ordinary technical FTs contribute to neither ledger. Final unfinished
    control is determined only from source actions and period boundaries.
    accounted_held_awards permits a local causal proof for each held marker;
    matching box counts alone never make an unpaired held marker statistical.
    """
    def reject(reason, **detail):
        return {"eligible": False, "reason": reason, **detail}
    proof, all_evidence = [], []
    for period in periods:
        aa = [a for a in actions if a["period"] == period]
        unmodeled_baskets = _unmodeled_made_basket_foul_phases(aa, events)
        if unmodeled_baskets:
            return reject("unmodeled_made_basket_foul_phase", period=period, evidence=unmodeled_baskets)
        unmodeled_awards = _unmodeled_ordinary_award_phases(aa, events)
        if unmodeled_awards:
            return reject("unmodeled_ordinary_foul_award_phase", period=period, evidence=unmodeled_awards)
        replay_conflicts = _replay_rebound_conflicts(aa, events)
        if replay_conflicts:
            return reject("replay_rebound_control_requires_graph", period=period, evidence=replay_conflicts)
        if any(a.get("deadball_foul_award_conflict") for a in aa):
            return reject("deadball_foul_award_conflict", period=period)
        graph_only = [flag for flag in ["retained_technical_to_control_uncertain", "compound_ft_control_multiset",
                                        "isolated_made_ft_requires_reference", "rebound_technical_to_control_uncertain",
                                        "basket_foul_phase_requires_graph", "multiple_coach_technical_count_multiset",
                                        "penalty_assignment_requires_full_graph"]
                      if any(a.get(flag) for a in aa)]
        if graph_only:
            return reject("full_graph_control_required", period=period, flags=graph_only)
        if any(a.get("unadministered_technical_turnover") for a in aa):
            return reject("unadministered_technical_requires_full_graph", period=period)
        if not accounted_held_awards and any(a["kind"] == "held" for a in aa):
            return reject("unresolved_held_award", period=period)
        allowed = ATTEMPT | NEUTRAL | {"oreb", "dreb", "retained_ft"} | ({"held"} if accounted_held_awards else set())
        if any(a["kind"] not in allowed for a in aa):
            return reject("unsupported_ledger_action", period=period)
        if any(a["team"] not in teams for a in aa if a["kind"] not in NEUTRAL):
            return reject("unknown_ledger_team", period=period)
        # Every live/scoring event must be present exactly once in prepared
        # actions; administrative and paired steal/held evidence can be absent.
        consumed = [e["id"] for a in aa for e in a["events"]]
        if len(consumed) != len(set(consumed)):
            return reject("duplicate_ledger_event", period=period)
        mandatory = {e["id"] for e in events if e["period"] == period and e["kind"] in ["fg", "ft", "oreb", "dreb", "to", "own_basket"]}
        if not mandatory.issubset(set(consumed)):
            return reject("unconsumed_ledger_event", period=period, event_ids=sorted(mandatory - set(consumed)))
        # An ungrouped FGM + offensive lane-violation at an explicit one-shot
        # foul is a compound ending, not two endpoints. Until the preparer
        # establishes that association, a ledger must not certify both.
        for action in aa:
            if action["kind"] != "to" or "laneviolation" not in action["text"].lower() or len(action["events"]) != 1:
                continue
            made = [a for a in aa if a["kind"] == "fg" and a["result"] == "made" and a["team"] == action["team"] and abs(a["time"] - action["time"]) <= 5]
            single = [e for e in events if e["period"] == period and e["type"] == "Commits Foul" and e["team"] != action["team"] and e["award"] == 1 and abs(e["time"] - action["time"]) <= 2]
            if made and single:
                return reject("unresolved_nullified_and_one", period=period, event_ids=[action["id"]] + [a["id"] for a in made])
        for rebound in aa:
            if rebound["kind"] != "oreb" or "team;" not in rebound["text"].lower():
                continue
            same_fouls = [a for a in aa if a["kind"] == "foul" and a["team"] == rebound["team"] and a["time"] == rebound["time"]]
            opposite_fts = [a for a in aa if a["kind"] == "ft_trip" and a["team"] != rebound["team"] and a["time"] == rebound["time"]]
            recorded_to = [a for a in aa if a["kind"] == "to" and a["team"] == rebound["team"] and a["time"] == rebound["time"]]
            if same_fouls and opposite_fts and not recorded_to:
                return reject("ambiguous_team_rebound_foul_control", period=period, event_ids=[rebound["id"]] + [a["id"] for a in same_fouls + opposite_fts])
        first_attempt_time = min((a["time"] for a in aa if a["kind"] in ATTEMPT | {"retained_ft"}), default=None)
        opening_jump = any(a["kind"] == "jump_win" and a["team"] in teams and a["time"] <= 10
                           and (first_attempt_time is None or a["time"] <= first_attempt_time) for a in aa)
        if not opening_jump and first_attempt_time is not None and any(
                a.get("technical_to_control_uncertain") and a["time"] <= first_attempt_time for a in aa):
            return reject("uncertain_initial_technical_turnover", period=period)
        first = _first_owners(aa, teams)
        if not first:
            return reject("unknown_first_control", period=period)
        retained = [a for a in aa if a.get("retention_candidate")]
        if len(retained) > 8:
            return reject("ledger_combination_limit", period=period)
        candidates = set()
        evidence = []
        diagnostic_bases = []
        for flags in product([False, True], repeat=len(retained)):
            retained_ids = {a["id"] for a, flag in zip(retained, flags) if flag}
            foul_options = _observed_foul_options(aa, teams, retained_ids)
            if foul_options is None:
                return reject("unresolved_observed_foul_context", period=period)
            for foul_da, foul_de, foul_evidence, foul_control in foul_options:
                adjustments = _local_accounting_options(aa, teams, events, set(foul_control["accounted_action_ids"]))
                if adjustments is None:
                    return reject("ledger_adjustment_limit", period=period)
                attempts, endings = list(foul_da), list(foul_de)
                for a in aa:
                    if a["team"] not in teams:
                        continue
                    who = teams.index(a["team"])
                    kind = a["kind"]
                    if kind in ATTEMPT and a["id"] not in retained_ids:
                        attempts[who] += 1
                    if kind == "oreb":
                        attempts[who] -= 1
                    if kind in ["to", "and_one_violation"] or (kind in ["fg", "ft_trip", "and_one"] and a["result"] == "made" and a["id"] not in retained_ids):
                        endings[who] += 1
                    if kind == "dreb":
                        endings[1 - who] += 1
                boundary_options = _end_options(aa, teams, 1200 if period <= 2 else 300, retained_ids, foul_control)
                diagnostic_bases.append({"attempt_base": list(attempts), "endpoint_base": list(endings),
                                         "retained_fg_event_ids": sorted(retained_ids), "first_owners": sorted(first),
                                         "boundary_options": boundary_options,
                                         "adjustment_deltas": [{"attempt": da, "endpoint": de} for da,de,_ in adjustments]})
                forced_misses = {mid for e in foul_evidence for mid in e["related_miss_ids"]}
                for da, de, adjustment_evidence in adjustments:
                    if any(e["miss_action_id"] in forced_misses for e in adjustment_evidence):
                        continue
                    for last, end_add, attempt_additions in boundary_options:
                        endpoint_count = tuple(endings[i] + de[i] + end_add[i] for i in [0, 1])
                        for attempt_add in attempt_additions:
                            attempt_count = tuple(attempts[i] + da[i] + attempt_add[i] for i in [0, 1])
                            if attempt_count != endpoint_count or min(endpoint_count) < 0:
                                continue
                            # Alternation constrains first/last offense independently
                            # of timestamps in the middle of the period.
                            if not any(endpoint_count[0] - endpoint_count[1] == (1 if f == last == 0 else -1 if f == last == 1 else 0) for f in first):
                                continue
                            candidates.add(endpoint_count)
                            evidence.append({"attempt_base": attempts, "endpoint_base": endings, "attempt_correction": attempt_add,
                                             "endpoint_correction": end_add, "retained_fg_event_ids": sorted(retained_ids),
                                             "first_owner_candidates": sorted(first), "last_owner": last, "local_adjustments": adjustment_evidence,
                                             "observed_foul_awards": [e for e in foul_evidence if e.get("action_kind") == "foul"],
                                             "local_control_adjustments": foul_evidence, "local_control_regions": foul_control})
        if len(candidates) != 1:
            return reject("ledger_no_agreement" if not candidates else "ledger_count_ambiguity", period=period, possible_counts=sorted(candidates), accounting_diagnostics=diagnostic_bases)
        proof.append(next(iter(candidates)))
        all_evidence.append({"period": period, "counts": list(proof[-1]), "support": evidence})
    return {"eligible": True, "method": "independent_attempt_endpoint_ledgers", "period_counts": proof,
            "counts": {team: sum(p[i] for p in proof) for i, team in enumerate(teams)},
            "evidence": all_evidence, "requires_live_rebound_box_match": True,
            "held_awards_require_local_control_proof": accounted_held_awards,
            "exact_event_order": False, "eligible_for_possession_features": False}
