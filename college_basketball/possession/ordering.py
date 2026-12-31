"""Evidence-preserving same-clock ordering and possession-count consistency.

Every scored/live action must be consumed. No events are invented, dropped, or
changed to match a box score. Enumerate feasible control paths; accept counts only
when every surviving path agrees. Administrative ordering is not inferred.
"""

from collections import defaultdict

CORE = {"fg", "ft", "oreb", "dreb", "to", "held", "jump_win", "own_basket"}


def prepare(events, issue, repair):
    groups = defaultdict(list)
    for e in events:
        if e["kind"] == "ft":
            groups[(e["period"], e["time"], e["team"], e["player"], e["attempts"])].append(e)
    trips = []
    from penalties import split_ft_groups, classify_trips, merge_numbered_partials, repair_numbered_penalty_groups
    repaired_groups = repair_numbered_penalty_groups(list(groups.values()), events, repair)
    split_groups = [part for shots in repaired_groups for part in split_ft_groups(shots, events, issue, repair)]
    for shots in split_groups:
        numbers = [x["attempt"] for x in shots]
        if None in numbers or len(set(numbers)) != len(numbers):
            issue("ambiguous_numbered_ft_group", [x["id"] for x in shots])
        shots = sorted(shots, key=lambda x: (x["attempt"] or 0, x["id"]))
        trips.append({**shots[0], "kind": "ft_trip", "events": shots, "result": shots[-1]["result"]})
        if numbers != sorted(numbers, key=lambda n: n or 0):
            repair("ft_attempt_number_order", shots, "Unique same-clock numbered FT attempts are ordered by their explicit attempt number.")
    trips.sort(key=lambda x: (x["period"], x["time"], x["id"]))
    consumed = set()
    for i, trip in enumerate(trips):
        if i in consumed:
            continue
        last = trip["events"][-1]
        if last["attempt"] is not None and last["attempts"] is not None and last["attempt"] < last["attempts"]:
            for j in range(i + 1, len(trips)):
                nxt = trips[j]
                if nxt["period"] != trip["period"] or nxt["time"] - trip["time"] > 15:
                    break
                if (nxt["team"], nxt["player"], nxt["attempts"], nxt["attempt"]) != (trip["team"], trip["player"], trip["attempts"], last["attempt"] + 1):
                    continue
                intervening = [x for x in events if x["period"] == trip["period"] and last["time"] < x["time"] < nxt["time"] and x["kind"] in CORE]
                if intervening:
                    break
                trip["events"] += nxt["events"]
                consumed.add(j)
                last = trip["events"][-1]
                trip["result"] = last["result"]
                repair("ft_clock_drift_grouped", trip["events"], "Consecutive numbered attempts, same shooter/team, no live action at an intervening clock; retain raw timestamps.")
                if last["attempt"] == last["attempts"]:
                    break
    trips = [t for i, t in enumerate(trips) if i not in consumed]
    trips = merge_numbered_partials(trips, events, repair)
    for trip in trips:
        numbers = [x["attempt"] for x in trip["events"]]
        expected = list(range(1, (trip["attempts"] or 0) + 1))
        one_and_one_miss = numbers == [1] and trip["attempts"] == 2 and trip["result"] == "missed"
        if one_and_one_miss and any(e["period"] == trip["period"] and e["team"] != trip["team"]
                                   and e["type"] == "Commits Foul" and e["award"] == 2
                                   and abs(e["time"] - trip["time"]) <= 2 for e in events):
            one_and_one_miss = False  # An explicit two-shot award is not a bonus front end.
        if numbers != expected and not one_and_one_miss:
            issue("incomplete_ft_trip", [x["id"] for x in trip["events"]])

    field_goals = [e for e in events if e["kind"] == "fg"]
    merged_fg = set()
    for trip in trips:
        if trip["attempts"] != 1 or len(trip["events"]) != 1:
            continue
        candidates = []
        for fg in field_goals:
            if fg["result"] != "made" or (fg["team"], fg["player"], fg["period"]) != (trip["team"], trip["player"], trip["period"]) or abs(fg["time"] - trip["time"]) > 15:
                continue
            fouls = [x for x in events if x["type"] == "Commits Foul" and x["period"] == fg["period"]
                     and x["team"] != fg["team"] and not x["special"] and "shooting" in x["text"].lower()
                     and (abs(x["time"] - fg["time"]) <= 2 or
                          (x["award"] == 1 and abs(x["time"] - trip["time"]) <= 2)) and x["award"] in [None, 1]
                     and (x["award"] == 1 or abs(fg["time"] - trip["time"]) <= 2)]
            low, high = sorted([fg["time"], trip["time"]])
            intervening = any(x["period"] == fg["period"] and low < x["time"] < high and x["kind"] in CORE for x in events)
            if fouls and not intervening:
                candidates.append(fg)
        if len(candidates) == 1 and candidates[0]["id"] not in merged_fg:
            fg = candidates[0]
            merged_fg.add(fg["id"])
            trip["kind"] = "and_one"
            trip["events"] = [fg] + trip["events"]
            trip["time"] = max(fg["time"], trip["time"])
            repair("and_one_grouped", trip["events"], "Single FT, matching made basket/shooter, and shooting-foul evidence; no intervening clock with live action.")
        elif len(candidates) > 1:
            issue("ambiguous_and_one", [trip["id"]])

    statistical_turnovers = classify_trips(events, trips, issue, repair)

    # An offensive lane violation can nullify the only and-one FT, so the
    # source correctly contains no FTA. Associate only with unique nearby FGM,
    # explicit one-shot shooting foul and no intervening live event.
    lane_actions, merged_lane = [], set()
    for lane in [e for e in events if e["kind"] == "to" and "laneviolation" in e["text"].lower()]:
        fouls = [e for e in events if e["period"] == lane["period"] and e["type"] == "Commits Foul"
                 and e["team"] != lane["team"] and e["award"] == 1 and not e["special"]
                 and abs(e["time"] - lane["time"]) <= 2]
        candidates = [e for e in field_goals if e["period"] == lane["period"] and e["team"] == lane["team"]
                      and e["result"] == "made" and 0 <= lane["time"] - e["time"] <= 5
                      and e["id"] not in merged_fg]
        if len(fouls) == len(candidates) == 1:
            fg = candidates[0]
            intervening = [e for e in events if e["period"] == lane["period"] and fg["time"] <= e["time"] <= lane["time"]
                           and e["kind"] in CORE and e["id"] not in [fg["id"], lane["id"]]]
            if not intervening:
                merged_fg.add(fg["id"])
                merged_lane.add(lane["id"])
                lane_actions.append({**lane, "kind": "and_one_violation", "events": [fg, lane]})
                repair("and_one_nullified_ft", [fg, lane] + fouls,
                       "Explicit one-shot shooting foul and offensive lane violation nullify the FT; made basket and violation end one possession, no FTA invented.")

    # Steals corroborate turnovers; a unique player-to-event pairing is not
    # needed for counts, but every steal needs a distinct opposite-team TO.
    steals = [e for e in events if e["kind"] == "steal"]
    turnovers = [e for e in events if e["kind"] == "to"]
    steal_candidates = {e["id"]: [t for t in turnovers if t["team"] != e["team"] and t["period"] == e["period"] and abs(t["time"] - e["time"]) <= 2] for e in steals}
    assigned = {}
    def assign_steal(sid, seen):
        for t in steal_candidates[sid]:
            tid = t["id"]
            if tid in seen:
                continue
            seen.add(tid)
            if tid not in assigned or assign_steal(assigned[tid], seen):
                assigned[tid] = sid
                return True
        return False
    matched_steals = set()
    for e in steals:
        if assign_steal(e["id"], set()):
            matched_steals.add(e["id"])

    actions = list(lane_actions)
    for e in events:
        if e["kind"] == "ft" or e["id"] in merged_fg or e["id"] in merged_lane:
            continue
        if e["id"] in statistical_turnovers:
            actions.append({**e, "kind": "statistical_to", "events": [e]})
            continue
        if e["kind"] == "steal":
            candidates = [x for x in events if x["kind"] == "to" and x["team"] != e["team"] and x["period"] == e["period"] and abs(x["time"] - e["time"]) <= 2]
            if e["id"] not in matched_steals:
                issue("steal_without_unique_turnover", [e["id"]])
            elif len(candidates) > 1:
                repair("steal_turnover_count_invariant_pairing", [e] + candidates, "A distinct opposite-team turnover can be matched to every steal; player-level association is ambiguous but each recorded turnover still contributes its own control action.")
            elif candidates[0]["id"] > e["id"]:
                repair("steal_turnover_pair_order", [e, candidates[0]], "Unique opposite-team turnover within two seconds; steal is corroboration, not a second transfer.")
            continue
        if e["kind"] in ["admin", "unknown"]:
            # A foul can resolve a loose ball without inventing a rebound. It
            # cannot invent an extra possession or erase a recorded rebound.
            if e["type"] == "Commits Foul" and not e["special"]:
                actions.append({**e, "kind": "foul", "events": [e]})
            continue
        if e["kind"] == "held":
            tos = [x for x in events if x["kind"] == "to" and x["period"] == e["period"] and x["time"] == e["time"]]
            paired = len(tos) == 1 and (any(word in tos[0]["text"].lower() for word in ["heldball", "jumpball"]) or
                     (tos[0]["team"] != e["team"] and any(x["kind"] == "steal" and x["team"] == e["team"]
                      and x["period"] == e["period"] and x["time"] == e["time"] for x in events)))
            if paired and e.get("held_awarded_team") != tos[0]["team"]:
                repair("held_ball_turnover_correspondence", [e] + tos,
                       "Held-ball transfer is already represented by unique same-clock turnover and matching steal or explicit held-ball turnover.")
                continue
        actions.append({**e, "events": [e]})
    # A retained-ball penalty explicitly awards the beneficiary control even
    # when the feed contains no separate statistical turnover. Keep the foul
    # as its own action before its proven FT administration, with no invented
    # source statistic. Raw clocks remain on the original event.
    retained_awards = {}
    for trip in trips:
        if trip["kind"] != "retained_ft" or not trip.get("penalty_id"):
            continue
        foul = next(e for e in events if e["id"] == trip["penalty_id"])
        retained_awards.setdefault(foul["id"], {**foul, "kind": "foul", "time": trip["time"],
            "events": [foul], "observed_foul_award": True, "retained_ball_award": True,
            "foul_award_beneficiary": trip["team"],
            "foul_award_evidence": [foul["id"]] + [e["id"] for e in trip["events"]],
            "uncertain_control_start": True})
        trip.setdefault("must_follow_ids", []).append(foul["id"])
    actions = [a for a in actions if a["id"] not in retained_awards]
    actions.extend(retained_awards.values())
    actions.extend(trips)
    return sorted(actions, key=lambda a: (a["period"], a["time"], min(x["id"] for x in a["events"])))


def ft_stoppage_windows(actions, repair, tolerance=5):
    """Bounded timestamp uncertainty, used only after strict ordering fails.

    A live rebound stamped within five seconds of a FT stoppage can belong to
    the shot before the foul or the final missed FT. Keep every event, widen
    only the intervening clock interval, and still require count invariance.
    No shot/turnover-only interval is widened. Raw event clocks are untouched.
    """
    from endpoint_time import preserve_endpoint_times, record_horn_window
    actions = preserve_endpoint_times(actions, repair)
    intervals = []
    for a in actions:
        if a["kind"] not in ["ft_trip", "and_one", "retained_ft", "technical_ft"]:
            continue
        nearby = [b for b in actions if b["period"] == a["period"] and b["kind"] in ["oreb", "dreb"]
                  and 0 < abs(b["time"] - a["time"]) <= tolerance]
        if nearby:
            times = [a["time"]] + [b["time"] for b in nearby]
            intervals.append([a["period"], min(times), max(times)])
    merged = []
    for p, start, end in sorted(intervals):
        if merged and merged[-1][0] == p and start <= merged[-1][2]:
            merged[-1][2] = max(end, merged[-1][2])
        else:
            merged.append([p, start, end])
    # Do not create an arbitrarily long chain of overlapping windows.
    merged = [x for x in merged if x[2] - x[1] <= 2 * tolerance]
    result = [dict(a) for a in actions]
    changed = False
    for p, start, end in merged:
        members = [a for a in result if a["period"] == p and start <= a["time"] <= end]
        if len(members) > 12:
            continue  # No hidden pruning of an unmanageably large search.
        record_horn_window(members, end, repair)
        for a in members:
            a["time"] = end
        changed = True
        repair("ft_stoppage_clock_window", [e for a in members for e in a["events"]],
               f"FT/rebound timestamps treated as uncertain within [{start}, {end}] elapsed seconds, period {p}; all actions retained; canonical time is window end, raw clocks preserved. Counts must agree over every feasible order.")
    return result if changed else None


def transitions(state, action, teams, length, *, bucket_initial_owner=None, prior_endings=0):
    endpoint_options = action.get("endpoint_time_options", [])
    if len(endpoint_options) > 1:
        outcomes = []
        for endpoint_time in endpoint_options:
            variant = {**action, "endpoint_time": endpoint_time, "endpoint_time_options": []}
            for outcome in transitions(state, variant, teams, length,
                                       bucket_initial_owner=bucket_initial_owner, prior_endings=prior_endings):
                if outcome not in outcomes:
                    outcomes.append(outcome)
        return outcomes
    owner, miss = state
    kind, team = action["kind"], action["team"]
    who = teams.index(team) if team in teams else -1
    # At 00:00 a transfer grants entitlement but does not automatically count
    # another possession. Rounded timestamps can still contain a real ensuing
    # steal/shot: -2/-3 remember home/away entitlement until such an action.
    after = lambda t: 1 - t if action.get("endpoint_time", action["time"]) < length else -2 - (1 - t)
    entitled = -owner - 2 if owner <= -2 else owner
    # Outcome: (new owner, new miss), terminal offense or -1, initial owner or -1.
    if kind == "statistical_to":
        out = [(state, -1, -1)]
        if action.get("technical_to_control_uncertain") and owner == who and who >= 0 and miss < 0:
            out.append(((after(owner), -1), owner, -1))
        return out
    if kind in ["technical_ft", "deadball_ft"]:
        return [(state, -1, -1)]
    if kind == "retained_ft":
        # The explicit retained-ball award is a separate predecessor action.
        # FT scoring itself does not end the beneficiary's possession.
        return [(state, -1, -1)] if who >= 0 and entitled == who and miss < 0 else []
    if kind == "jump_win":
        return [((who, -1), -1, who if owner == -1 else -1)] if owner in [-1, who] else []
    if kind == "foul":
        if action.get("retained_ball_award"):
            beneficiary = teams.index(action["foul_award_beneficiary"])
            if owner >= 0:
                return [((owner, -1), -1, -1)] if owner == beneficiary else [((after(owner), -1), owner, -1)]
            if owner <= -2 or action["time"] == length:
                return [((-2 - beneficiary, -1), -1, -1)]
            return [((beneficiary, -1), -1, beneficiary)]
        out = [] if owner >= 0 and who == owner and action.get("observed_foul_award") else [(state, -1, -1)]
        if owner >= 0 and who == 1 - owner and miss == owner:
            out.append(((owner, -1), -1, -1))
        if owner >= 0 and who == owner and miss < 0 and action.get("observed_foul_award"):
            # Ordinary awards can establish a missing pre-stoppage transfer,
            # not an extra transfer invented within a same-clock permutation.
            supported = action.get("retained_ball_award") or action.get("observed_rebound_control") or bucket_initial_owner is None or (bucket_initial_owner == who and prior_endings == 0)
            if supported:
                out.append(((after(owner), -1), owner, -1))
        if owner >= 0 and who == owner and miss == owner:
            # Team control ended on the shot. A subsequent loose-ball foul can
            # award the opponent the ball/bonus without a statistical turnover
            # or a live defensive rebound. Subsequent actions resolve whether
            # this foul transfers control; the no-op path is retained as well.
            out.append(((after(owner), -1), owner, -1))
        return out
    if kind == "deadball":
        out = [(state, -1, -1)]
        text = action["text"].lower()
        if action.get("definite_deadball_award"):
            if owner >= 0 and miss == owner:
                if "offensive" in text and who == owner:
                    return [((owner, -1), -1, -1)]
                if "defensive" in text and who == 1 - owner:
                    return [((after(owner), -1), owner, -1)]
            return []
        if owner >= 0 and miss == owner:
            if "offensive" in text and who == owner:
                out.append(((owner, -1), -1, -1))
            elif "defensive" in text and who == 1 - owner:
                out.append(((after(owner), -1), owner, -1))
        return out
    if kind == "held":
        if action.get("held_retention_proven"):
            beneficiary = action.get("held_retention_team")
            if action.get("held_awarded_team") not in [None, beneficiary]:
                return []
            return [((owner, -1), -1, -1)] if owner >= 0 and teams[owner] == beneficiary else []
        if action.get("held_awarded_team") in teams:
            beneficiary = teams.index(action["held_awarded_team"])
            if owner < 0:
                return [((-2 - beneficiary, -1), -1, -1)] if action["time"] == length else [((beneficiary, -1), -1, beneficiary)]
            return [((owner, -1), -1, -1)] if owner == beneficiary else [((after(owner), -1), owner, -1)]
        if owner < 0:
            return [(state, -1, -1)]
        return [((owner, -1), -1, -1), ((after(owner), -1), owner, -1)]
    if kind in ["fg", "ft_trip", "and_one", "and_one_violation", "to"]:
        if who < 0 or entitled not in [-1, who]:
            return []
        initial = who if owner < 0 else -1
        if kind in ["fg", "and_one", "and_one_violation"] and miss >= 0 and not (action.get("allow_pending_miss") and who == owner == miss):
            return []
        if kind in ["to", "and_one_violation"] or action["result"] == "made":
            out = [((after(who), -1), who, initial)]
            if kind == "fg" and action.get("retention_candidate"):
                out.append(((who, -1), -1, initial))
            return out
        return [((who, who), -1, initial)]
    if kind == "oreb":
        return [((owner, -1), -1, -1)] if who == owner == miss and owner >= 0 else []
    if kind == "dreb":
        return [((after(owner), -1), owner, -1)] if owner >= 0 and owner == miss and who == 1 - owner else []
    if kind == "own_basket":
        return [((after(owner), -1), owner, -1)] if owner >= 0 and who == owner and miss in [-1, owner] else []
    return []


def solve_bucket(initial, actions, teams, length, limit=60000):
    """All reachable states/counts, memoized by consumed-action set."""
    # Counts belong in the key: collapsing paths just by final owner can conceal
    # extra held-ball possessions. Alternative paths cannot be silently pruned.
    states = {(0, initial[0], initial[1], 0, 0): ([], False)}
    n = len(actions)
    if n > 12:
        return None
    for _ in range(n):
        nxt = {}
        for (mask, owner, miss, ha, aa), (path, ambiguous) in states.items():
            for i, action in enumerate(actions):
                if mask & (1 << i):
                    continue
                if any(not (mask & (1 << j)) for j, prior in enumerate(actions)
                       if prior["id"] in action.get("must_follow_ids", [])):
                    continue
                for state, ended, started in transitions((owner, miss), action, teams, length, bucket_initial_owner=initial[0], prior_endings=ha + aa):
                    key = (mask | (1 << i), *state, ha + (ended == 0), aa + (ended == 1))
                    step = {"action": action, "before": (owner, miss), "after": state, "ended": ended, "started": started}
                    if key in nxt:
                        old_path, old_ambiguous = nxt[key]
                        nxt[key] = (old_path, True)
                    else:
                        nxt[key] = (path + [step], ambiguous)
        if len(nxt) > limit:
            return None
        states = nxt
        if not states:
            break
    return {(owner, miss, ha, aa): value for (mask, owner, miss, ha, aa), value in states.items() if mask == (1 << n) - 1}


def solve(actions, teams, periods, issue, repair):
    solution = []
    order_ambiguous = False
    per_period_counts = []
    for period in periods:
        length = 1200 if period <= 2 else 300
        buckets = defaultdict(list)
        for action in actions:
            if action["period"] == period:
                buckets[action["time"]].append(action)
        states = {(-1, -1, 0, 0): ([], False)}
        for time, bucket in sorted(buckets.items()):
            nxt, local_cache = {}, {}
            for (owner, miss, hc, ac), (path, ambiguous) in states.items():
                pair = owner, miss
                if pair not in local_cache:
                    local_cache[pair] = solve_bucket(pair, bucket, teams, length)
                outcomes = local_cache[pair]
                if outcomes is None:
                    issue("ordering_search_limit", [e["id"] for a in bucket for e in a["events"]], detail={"period": period, "time": time, "actions": len(bucket)})
                    return None
                for (new_owner, new_miss, dh, da), (steps, multiple) in outcomes.items():
                    key = new_owner, new_miss, hc + dh, ac + da
                    if key in nxt:
                        prev, _ = nxt[key]
                        nxt[key] = (prev, True)
                    else:
                        nxt[key] = (path + steps, ambiguous or multiple)
            if not nxt:
                issue("no_consistent_event_order", [e["id"] for a in bucket for e in a["events"]],
                      detail={"period": period, "time": time, "incoming_states": [list(k[:2]) for k in states],
                              "actions": [{"kind": a["kind"], "team": a["team"], "event_ids": [e["id"] for e in a["events"]]} for a in bucket]})
                return None
            if len(nxt) > 512:
                issue("ordering_state_limit", detail={"period": period, "time": time})
                return None
            states = nxt
        counts = {(hc + (owner == 0), ac + (owner == 1)) for owner, miss, hc, ac in states}
        if len(counts) != 1:
            issue("ambiguous_possession_count", detail={"period": period, "possible_counts": sorted(counts)})
            return None
        key = next(iter(states))
        path, ambiguous = states[key]
        solution.append({"period": period, "path": path, "final_owner": key[0]})
        order_ambiguous |= ambiguous or len(states) > 1
        per_period_counts.append(next(iter(counts)))
        for step in path:
            if step["action"].get("observed_foul_award") and step["ended"] >= 0 and step["before"][1] < 0:
                repair("retained_penalty_control_award" if step["action"].get("retained_ball_award") else "observed_foul_award_without_turnover_row", step["action"]["events"], "Explicit foul award establishes opponent control at or before the award; no statistical turnover or exact change-of-control time is invented. Evidence IDs: " + str(step["action"].get("foul_award_evidence")))
            if step["action"].get("retention_candidate") and step["ended"] < 0:
                repair("off_ball_foul_basket_retention", step["action"]["events"], "Ordinary nonshooting foul during made basket; this complete path retains offense and every surviving path has identical counts. Evidence IDs: " + str(step["action"].get("retention_evidence_ids")))
            if step["action"].get("allow_pending_miss") and step["before"][0] == step["before"][1] and step["before"][0] >= 0:
                repair("explicit_second_chance_continuation", step["action"]["events"], "Source explicitly marks second-chance offense; same team continues its pending miss without inventing a rebound statistic.")
        for time, bucket in sorted(buckets.items()):
            selected = [s["action"] for s in path if s["action"]["time"] == time]
            ids = lambda seq: [e["id"] for a in seq for e in a["events"]]
            if ids(selected) != ids(bucket):
                repair("same_clock_constraint_order", [e for a in selected for e in a["events"]],
                       "Reordered only this clock bucket. All retained actions satisfy control/miss/FT rules; every surviving path has identical per-team period counts.")
    return {"periods": solution, "order_ambiguous": order_ambiguous, "period_counts": per_period_counts}


def materialize(solution, events, teams):
    possessions, assignments, supplemental = [], {}, []
    for solved in solution["periods"]:
        period, current = solved["period"], None
        length = 1200 if period <= 2 else 300
        def start(owner, time, reason):
            nonlocal current
            current = {"possession_id": len(possessions) + 1, "period": period, "offense": teams[owner],
                       "start_seconds": time, "start_reason": reason, "event_ids": [], "points": dict.fromkeys(teams, 0)}
            possessions.append(current)
        def close(time, reason):
            nonlocal current
            if current:
                current.update(end_seconds=time, duration_seconds=time - current["start_seconds"], end_reason=reason)
            current = None
        for step in solved["path"]:
            a = step["action"]
            if step["started"] >= 0 and current is None:
                start(step["started"], 0 if not any(p["period"] == period for p in possessions) else a["time"], "first_observed_control")
            for e in a["events"]:
                if e["id"] in assignments:
                    raise ValueError("Event consumed twice")
                assignments[e["id"]] = current["possession_id"] if current else None
                if current:
                    current["event_ids"].append(e["id"])
                    if e["team"] in teams:
                        current["points"][e["team"]] += e["points"]
                elif e["points"]:
                    supplemental.append({"event_id": e["id"], "team": e["team"], "points": e["points"], "reason": "outside_live_possession"})
            if step["ended"] >= 0:
                close(a["time"], a["kind"])
                if step["after"][0] >= 0:
                    start(step["after"][0], a["time"], a["kind"])
        close(length, "period_end")
    for event in events:
        if event["id"] not in assignments:
            if event["points"]:
                raise ValueError("Scoring event missing from ordering proof")
            assignments[event["id"]] = None  # Administrative order is not asserted.
    return possessions, assignments, supplemental
