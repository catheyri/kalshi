"""Possession reconstruction from NCAA event facts with auditable exclusions.

No upstream possession numbers, ownership, durations, FT-trip IDs, running scores,
or derived and-one flags are inputs. Unknown sequences are diagnosed, not filled
with fabricated shots/rebounds. Box scores are used only by the validator.
V2 ordering lives in ordering.py; the legacy state machine supplies diagnostic
records only when V2 fails, never an approved fallback pace estimate.
"""

from collections import Counter, defaultdict
import re

VERSION = "3.2.0"
FIELD_GOALS = {"Three Point Jumper", "Two Point Jumper", "Layup", "Dunk", "Hook", "Tip In"}
ADMIN = {"Enters Game", "Leaves Game", "Draw Foul", "Commits Foul", "Blocked Shot",
         "Timeout", "Media Timeout", "Second Timeout", "Team Timeout", "media Timeout",
         "Challenge (Out of Bounds)", "Challenge (Interference)", "lost Jumpball"}


def clock_seconds(clock):
    try:
        minutes, seconds = str(clock).split(":")
        minutes, seconds = int(minutes), float(seconds)
        return 60 * minutes + seconds if minutes >= 0 and 0 <= seconds < 60 else None
    except (ValueError, TypeError):
        return None


def period_length(period):
    return 1200 if period <= 2 else 300


def normalize(rows, issue):
    events = []
    seen = set()
    previous = None
    for row in sorted(rows, key=lambda r: r.get("game_play_number") or 0):
        number, period = row.get("game_play_number"), row.get("period")
        raw_clock = clock_seconds(row.get("clock"))
        clock = clock_seconds(row.get("_canonical_clock", row.get("clock")))
        if number is None or number in seen:
            issue("invalid_or_duplicate_event_id", [number])
        seen.add(number)
        if not isinstance(period, int) or period < 1 or clock is None or clock > period_length(period):
            issue("invalid_clock_or_period", [number])
            continue
        time = period_length(period) - clock
        raw_time = period_length(period) - raw_clock if raw_clock is not None else time
        if previous and (period < previous[0] or (period == previous[0] and raw_time < previous[1])):
            issue("source_clock_regression", [number])
        previous = period, raw_time
        kind = row.get("event_type") or ""
        text = row.get("event_description") or ""
        lower = text.lower()
        actor = row.get("event_team")
        team = actor
        result = row.get("event_result")
        if result not in ["made", "missed"]:
            result = "missed" if re.search(r"\bmissed\b", lower) else "made" if re.search(r"\bmade\b", lower) else None
        value = row.get("shot_value")
        if "wrongbasket" in lower and re.search(r"\b2pt\b", lower) and re.search(r"\bmade\b", lower):
            # The archive sometimes misclassifies explicit own-basket text as a
            # turnover with null shot_value/result. Credit the opposing team;
            # do not manufacture a FGA/FGM or trust the possession boundary.
            action, result, value = "own_basket", "made", 2
            team = row["away"] if actor == row["home"] else row["home"] if actor == row["away"] else None
            issue("own_basket_boundary_requires_review", [number])
        elif kind in FIELD_GOALS:
            action = "fg"
            if value not in [2, 3] or result is None:
                issue("unparsed_shot", [number])
        elif kind == "Free Throw":
            action = "ft"
            if value != 1 or result is None:
                issue("unparsed_free_throw", [number])
        elif "deadball" in lower or kind == "Deadball Rebound":
            action = "deadball"
        elif kind == "Defensive Rebound":
            action = "dreb"
        elif kind == "Offensive Rebound":
            action = "oreb"
        elif kind == "Turnover":
            action = "to"
        elif kind == "Steal":
            action = "steal"
        elif kind == "won Jumpball":
            action = "jump_win"
        elif kind.startswith("Jumpball ("):
            action = "held"
        elif kind in ADMIN:
            action = "admin"
        else:
            action = "unknown"
            issue("unsupported_event", [number], detail=text)
        special = "technical" if "technical" in lower else "flagrant" if "flagrant" in lower else None
        if special:
            issue("special_foul_requires_review", [number], detail=special)
        match = re.search(r"free\s*throw\s+(\d)of(\d)", lower)
        attempt, attempts = (int(match[1]), int(match[2])) if match else (None, None)
        award = re.search(r"(\d)freethrow", lower)
        player = re.sub(r"\s+", " ", text.split(",", 1)[0].strip().lower()) if "," in text else row.get("player_1")
        points = value if result == "made" and value in [1, 2, 3] else 0
        events.append({"id": number, "period": period, "time": time, "clock": row.get("clock"),
                       "type": kind, "kind": action, "text": text, "team": team, "actor_team": actor,
                       "raw_time": raw_time, "canonical_clock": row.get("_canonical_clock"),
                       "held_awarded_team": row.get("_held_awarded_team"),
                       "must_follow_ids": list(row.get("_must_follow_ids") or []),
                       "player": player, "result": result, "value": value, "points": points,
                       "attempt": attempt, "attempts": attempts, "special": special,
                       "award": int(award[1]) if award else None})
    return events


def build_actions(events, issue, repair):
    """Compress FT trips and and-ones without relying on upstream trip labels."""
    events = list(events)
    buckets = defaultdict(list)
    for i, e in enumerate(events):
        if e["kind"] == "ft":
            buckets[(e["period"], e["time"], e["team"], e["player"], e["attempts"])].append(i)
    for indices in buckets.values():
        shots = [events[i] for i in indices]
        numbers = [x["attempt"] for x in shots]
        if None not in numbers and len(set(numbers)) == len(numbers) and numbers != sorted(numbers):
            ordered = sorted(shots, key=lambda x: x["attempt"])
            # Never move attempts past an intervening live shot/turnover.
            if all(x["kind"] in ["ft", "admin", "deadball", "oreb", "dreb"] for x in events[min(indices):max(indices) + 1]):
                for i, shot in zip(indices, ordered):
                    events[i] = shot
                repair("same_clock_free_throw_number_order", shots, "Unique numbered attempts by one shooter at one clock, sorted by attempt number.")
    used = set()
    actions = []
    for i, event in enumerate(events):
        if event["id"] in used:
            continue
        action = {**event, "events": [event]}
        if event["kind"] == "ft":
            action["kind"] = "ft_trip"
            if event["attempt"] is None:
                issue("unnumbered_free_throw", [event["id"]])
            elif event["attempt"] != 1:
                issue("orphan_free_throw", [event["id"]])
            else:
                current = event
                for candidate in events[i + 1:]:
                    if candidate["period"] != event["period"] or candidate["time"] - event["time"] > 10:
                        break
                    if candidate["kind"] in ["admin", "deadball"]:
                        continue
                    # Same-clock rebound/FT ordering is common; check the relation
                    # again below rather than allowing clock-spanning rebounds.
                    if candidate["kind"] in ["oreb", "dreb"] and candidate["time"] == event["time"]:
                        continue
                    if (candidate["kind"] == "ft" and candidate["team"] == event["team"]
                            and candidate["player"] == event["player"]
                            and candidate["attempts"] == event["attempts"]
                            and candidate["attempt"] == current["attempt"] + 1):
                        action["events"].append(candidate)
                        used.add(candidate["id"])
                        current = candidate
                        if current["attempt"] == current["attempts"]:
                            break
                    else:
                        break
                if current["attempt"] != current["attempts"]:
                    # A missed first attempt in a one-and-one can be the last FT.
                    if not (current["attempt"] == 1 and current["attempts"] == 2 and current["result"] == "missed"):
                        issue("incomplete_free_throw_trip", [x["id"] for x in action["events"]])
                if len({x["time"] for x in action["events"]}) > 1:
                    repair("free_throw_clock_drift_grouped", action["events"],
                           "Numbered same-shooter trip with no intervening live action; canonical action anchored to first FT. Raw clocks retained.")
            nearby = [x for x in events if x["period"] == event["period"] and x["type"] == "Commits Foul"
                      and abs(x["time"] - event["time"]) <= 2 and x["team"] != event["team"] and x["award"]]
            action["supplemental"] = any(x["special"] for x in nearby)
            action["result"] = action["events"][-1]["result"]
            # A terminal rebound accidentally ordered before its final FT must
            # follow the compressed trip, not precede it.
        actions.append(action)

    # An actual same-clock rebound immediately before a terminal FT can be
    # moved after it only when its direction agrees with the terminal miss.
    for i in range(1, len(actions)):
        action = actions[i]
        if action["kind"] != "ft_trip" or action["result"] != "missed":
            continue
        j = i - 1
        while j >= 0 and actions[j]["kind"] in ["admin", "deadball"]:
            j -= 1
        if j >= 0:
            rebound = actions[j]
            before = j - 1
            while before >= 0 and actions[before]["kind"] in ["admin", "deadball"]:
                before -= 1
            # A rebound already resolving a preceding miss belongs there; do
            # not steal it for a later missed FT at the same clock.
            if before >= 0 and actions[before]["kind"] in ["fg", "ft_trip", "and_one"] and actions[before]["result"] == "missed":
                continue
            agrees = (rebound["kind"] == "dreb" and rebound["team"] != action["team"]) or (rebound["kind"] == "oreb" and rebound["team"] == action["team"])
            if agrees and rebound["period"] == action["period"] and rebound["time"] == action["time"]:
                actions[j], actions[i] = action, rebound
                repair("same_clock_rebound_after_free_throw", action["events"] + rebound["events"], "Move rebound after its terminal missed FT in derived action order.")

    # Match a made FG and numbered single FT by shooter, period, tight clock
    # window, and an explicit one-FT shooting foul. Either source order allowed.
    consumed = set()
    for i, action in enumerate(actions):
        if action["kind"] != "ft_trip" or action.get("supplemental") or len(action["events"]) != 1 or action["attempts"] != 1:
            continue
        candidates = []
        for direction in [-1, 1]:
            j = i + direction
            while 0 <= j < len(actions) and actions[j]["kind"] in ["admin", "deadball"]:
                j += direction
            if not 0 <= j < len(actions):
                continue
            fg = actions[j]
            if (fg["kind"] == "fg" and fg["result"] == "made" and fg["team"] == action["team"]
                    and fg["player"] == action["player"] and fg["period"] == action["period"]
                    and abs(fg["time"] - action["time"]) <= 15):
                fouls = [x for x in events if x["period"] == fg["period"] and x["type"] == "Commits Foul"
                         and x["team"] != fg["team"] and x["award"] in [None, 1] and "shooting" in x["text"].lower()
                         and abs(x["time"] - fg["time"]) <= 2 and not x["special"]
                         and (x["award"] == 1 or abs(fg["time"] - action["time"]) <= 2)]
                if fouls:
                    candidates.append(j)
        if len(candidates) == 1 and candidates[0] not in consumed:
            j = candidates[0]
            fg = actions[j]
            first, last = min(i, j), max(i, j)
            merged = {**fg, "kind": "and_one", "events": fg["events"] + action["events"],
                      "time": max(fg["time"], action["time"]), "result": action["result"]}
            actions[first] = merged
            consumed.add(last)
            if i < j:
                repair("and_one_free_throw_before_basket", merged["events"], "Same shooter, adjacent live actions, explicit one-FT shooting foul; keep one possession and original events.")
            elif action["time"] != fg["time"]:
                repair("and_one_clock_drift_grouped", merged["events"], "Same shooter and explicit one-FT shooting foul with no intervening live action; raw clocks retained.")
    actions = [x for i, x in enumerate(actions) if i not in consumed]
    for i, action in enumerate(actions):
        if action["kind"] not in ["oreb", "dreb"]:
            continue
        before = i - 1
        while before >= 0 and actions[before]["kind"] in ["admin", "deadball"]:
            before -= 1
        if before >= 0 and actions[before]["kind"] in ["fg", "ft_trip", "and_one"] and actions[before]["result"] == "missed":
            continue
        after = i + 1
        while after < len(actions) and actions[after]["kind"] in ["admin", "deadball"]:
            after += 1
        if after < len(actions):
            shot = actions[after]
            direction = (action["kind"] == "oreb") == (action["team"] == shot["team"])
            if shot["kind"] == "fg" and shot["result"] == "missed" and direction and (shot["period"], shot["time"]) == (action["period"], action["time"]):
                actions[i], actions[after] = shot, action
                repair("same_clock_rebound_after_field_goal", shot["events"] + action["events"], "Rebound preceded its adjacent same-clock miss without an earlier unresolved miss.")
    return actions


def reconstruct_legacy(rows):
    issues, repairs, possessions, supplemental = [], [], [], []

    def issue(code, event_ids=None, detail=None):
        issues.append({"code": code, "event_ids": event_ids or [], "detail": detail})

    def repair(code, events, detail):
        repairs.append({"code": code, "event_ids": [x["id"] for x in events], "detail": detail})

    if not rows:
        return {"version": VERSION, "issues": [{"code": "missing_events", "event_ids": []}], "repairs": [],
                "possessions": [], "supplemental_scoring": [], "counts": {}, "scoring": {}, "boundary_eligible": False}
    home, away = rows[0]["home"], rows[0]["away"]
    teams = [home, away]
    if home == away or any(r["home"] != home or r["away"] != away for r in rows):
        issue("inconsistent_game_identity")
    events = normalize(rows, issue)
    actions = build_actions(events, issue, repair)
    for event in events:
        if event["kind"] == "own_basket":
            repair("own_basket_scoring_credit", [event], "Explicit made wrong-basket text credits two points to opponent of actor; raw source classification retained. Boundary quarantined.")
    periods = sorted({x["period"] for x in events})
    if not periods or periods != list(range(1, max(periods) + 1)) or max(periods) < 2:
        issue("missing_period")
    unknown_teams = [x["id"] for x in events if x["team"] not in teams and x["kind"] not in ["admin", "deadball", "held"]]
    if unknown_teams:
        issue("unknown_event_team", unknown_teams)
    scoring = {team: sum(x["points"] for x in events if x["team"] == team) for team in teams}
    event_assignments = {}

    def other(team):
        return away if team == home else home

    for period in periods:
        current = None
        pending_miss = None
        held = None
        last_transfer = None

        def start(team, time, reason):
            nonlocal current
            if team not in teams:
                return
            current = {"possession_id": len(possessions) + 1, "period": period, "offense": team,
                       "start_seconds": time, "start_reason": reason, "event_ids": [],
                       "points": {home: 0, away: 0}}
            possessions.append(current)

        def close(time, reason):
            nonlocal current, pending_miss
            if current:
                current.update(end_seconds=time, end_reason=reason, duration_seconds=time - current["start_seconds"])
                if time < current["start_seconds"]:
                    issue("negative_possession_duration", current["event_ids"])
            current = None
            pending_miss = None

        def transfer(team, time, reason):
            close(time, reason)
            if time < period_length(period):
                start(team, time, reason)

        def ensure(team, action):
            nonlocal held, pending_miss
            if not current:
                start(team, 0 if not any(p["period"] == period for p in possessions) else action["time"], "first_observed_control")
            elif current["offense"] != team:
                if held:
                    transfer(team, held["time"], "held_ball_change_inferred_from_next_control")
                else:
                    issue("unobserved_change_of_control", [action["id"]], f"Expected {current['offense']}; observed {team}")
                    transfer(team, action["time"], "unresolved_control_change")
                    if not current:  # A scoring action at the horn still belongs to a possession.
                        start(team, action["time"], "unresolved_control_at_horn")
            if held:
                pending_miss = None  # A held-ball award resolves the loose ball.
            held = None

        def attach(action):
            for event in action["events"]:
                if event["id"] in event_assignments:
                    issue("event_assigned_twice", [event["id"]])
                event_assignments[event["id"]] = current["possession_id"] if current else None
                if current:
                    current["event_ids"].append(event["id"])
                    if event["team"] in teams:
                        current["points"][event["team"]] += event["points"]
                elif event["points"]:
                    supplemental.append({"event_id": event["id"], "team": event["team"], "points": event["points"], "reason": "no_live_possession"})

        period_actions = [x for x in actions if x["period"] == period]
        for action_index, action in enumerate(period_actions):
            kind, team, time = action["kind"], action["team"], action["time"]
            if kind == "deadball":
                # Source 'defensivedeadball' also records out-of-bounds awards.
                # It resolves a live miss only with a matching next control
                # action; intermediate FT dead balls and actual rebounds do not.
                following = next((x for x in period_actions[action_index + 1:] if x["kind"] not in ["admin", "deadball"]), None)
                after_trip = pending_miss and action["id"] > max(x["id"] for x in pending_miss["events"])
                if after_trip and following and following["kind"] in ["fg", "and_one", "to"] and following["team"] == team:
                    attach(action)
                    if "defensive" in action["text"].lower() and current and current["offense"] != team:
                        transfer(team, time, "deadball_defensive_award")
                        repair("deadball_defensive_control_award", action["events"], "Defensive dead-ball award after live miss, confirmed by next offensive action.")
                    elif "offensive" in action["text"].lower() and current and current["offense"] == team:
                        pending_miss = None
                        repair("deadball_offensive_control_retained", action["events"], "Offensive dead-ball award after live miss, confirmed by next offensive action.")
                else:
                    attach(action)
                continue
            if kind in ["admin", "unknown"]:
                attach(action)
                continue
            if team not in teams and kind != "held":
                attach(action)
                continue
            if kind == "held":
                held = action
                attach(action)
                continue
            if kind == "jump_win":
                ensure(team, action)
                attach(action)
                continue
            if kind == "own_basket":
                attach(action)
                transfer(action["actor_team"], time, "own_basket_boundary_unresolved")
                continue
            if kind == "steal":
                paired = last_transfer and last_transfer["reason"] == "turnover" and last_transfer["team"] == team and abs(last_transfer["time"] - time) <= 2
                if not paired:
                    issue("steal_without_paired_turnover", [action["id"]])
                    if current and current["offense"] != team:
                        transfer(team, time, "unpaired_steal")
                attach(action)
                continue
            if kind == "ft_trip" and action.get("supplemental"):
                attach(action)  # Credit scorer, never charge opponent's FT points to offense.
                continue
            if kind in ["fg", "and_one", "ft_trip", "to"]:
                ensure(team, action)
                if pending_miss and kind in ["fg", "and_one"]:
                    issue("shot_without_rebound_after_miss", [pending_miss["id"], action["id"]])
                attach(action)
                if kind == "to" or action["result"] == "made":
                    reason = "turnover" if kind == "to" else kind + "_made"
                    transfer(other(team), time, reason)
                    last_transfer = {"reason": reason, "team": other(team), "time": time}
                else:
                    pending_miss = action
                continue
            if kind in ["oreb", "dreb"]:
                if not pending_miss:
                    issue("rebound_without_live_miss", [action["id"]])
                if kind == "oreb":
                    ensure(team, action)
                    attach(action)
                    pending_miss = None
                else:
                    if current and current["offense"] == team:
                        issue("defensive_rebound_by_offense", [action["id"]])
                        attach(action)
                    else:
                        attach(action)  # Rebound is the previous offense's terminal event.
                        transfer(team, time, "defensive_rebound")
                    pending_miss = None
                    held = None
        if held:
            issue("unresolved_period_end_held_ball", [held["id"]])
        if current:
            close(period_length(period), "period_end")

    allocated = {t: sum(p["points"][t] for p in possessions) + sum(x["points"] for x in supplemental if x["team"] == t) for t in teams}
    if allocated != scoring:
        issue("scoring_not_conserved", detail={"events": scoring, "allocated": allocated})
    if any(x["points"] and x["id"] not in event_assignments for x in events):
        issue("unassigned_scoring_event")
    if any(x["duration_seconds"] < 0 for x in possessions):
        issue("invalid_durations")
    # Any issue blocks pace. Repair logs alone do not: repairs have explicit,
    # narrow evidence requirements, and validation additionally checks boxes.
    return {"version": VERSION, "home": home, "away": away, "periods": periods,
            "game_minutes": sum(period_length(p) for p in periods) / 60,
            "counts": {t: sum(p["offense"] == t for p in possessions) for t in teams},
            "scoring": scoring, "allocated_scoring": allocated, "issues": issues, "repairs": repairs,
            "boundary_eligible": not issues, "possessions": possessions,
            "supplemental_scoring": supplemental,
            "event_assignments": event_assignments,
            "issue_counts": dict(Counter(x["code"] for x in issues))}


def _reconstruct_once(rows, reference_events=None):
    """V2: require a feasible complete event path and unique period counts."""
    from ordering import prepare, solve, materialize, ft_stoppage_windows
    if not rows:
        return reconstruct_legacy(rows)
    from source_normalization import canonicalize
    rows, source_repairs = canonicalize(rows)
    issues, repairs = [], list(source_repairs)
    def issue(code, event_ids=None, detail=None):
        if code != "special_foul_requires_review":
            issues.append({"code": code, "event_ids": event_ids or [], "detail": detail})
    def repair(code, events, detail):
        repairs.append({"code": code, "event_ids": [e["id"] for e in events], "detail": detail})
    teams = [rows[0]["home"], rows[0]["away"]]
    if teams[0] == teams[1] or any([r["home"], r["away"]] != teams for r in rows):
        issue("inconsistent_game_identity")
    events = normalize(rows, issue)
    periods = sorted({e["period"] for e in events})
    if not periods or periods != list(range(1, max(periods) + 1)) or max(periods) < 2:
        issue("missing_period")
    for e in events:
        if e["team"] not in teams and e["kind"] not in ["admin", "deadball", "held"]:
            issue("unknown_event_team", [e["id"]])
        if e["kind"] == "own_basket":
            repair("own_basket_scoring_credit", [e], "Explicit own-basket scoring credited to the opposite team; boundary remains under review.")
    actions = prepare(events, issue, repair)
    from control_repairs import repair_actions, control_windows
    actions, resolved = repair_actions(actions, events, issue, repair)
    from additional_control import ordinary_award_evidence, resolved_one_shot_ambiguities
    actions = ordinary_award_evidence(actions, events, issue, repair)
    resolved.setdefault('ambiguous_and_one', set()).update(resolved_one_shot_ambiguities(actions))
    from basket_foul_phases import model_basket_foul_phases
    actions = model_basket_foul_phases(actions, events, repair)
    from rebound_foul_awards import constrain_rebound_foul_awards
    actions = constrain_rebound_foul_awards(actions, events, issue, repair)
    from penalty_control_repairs import constrain_technical_turnover_alternatives
    actions = constrain_technical_turnover_alternatives(actions, events, issue, repair)
    from deadball_awards import constrain_deadball_awards
    actions = constrain_deadball_awards(actions, events, issue, repair)
    from held_rebound_awards import infer_held_rebound_awards
    actions = infer_held_rebound_awards(actions, events, issue, repair)
    from held_control_evidence import infer_held_control_retention
    actions = infer_held_control_retention(actions, events, issue, repair)
    from additional_control import refresh_ordinary_foul_awards
    actions = refresh_ordinary_foul_awards(actions, events, issue, repair)
    from isolated_ft import mark_isolated_made_ft_counts
    actions = mark_isolated_made_ft_counts(actions, events, repair)
    from ordinary_ft_phase_order import constrain_ordinary_ft_phases
    actions = constrain_ordinary_ft_phases(actions, rows, reference_events, repair)
    from source_control_dependencies import constrain_from_turnover_shots
    actions = constrain_from_turnover_shots(actions, events, repair)
    from endpoint_time import preserve_endpoint_times
    actions = preserve_endpoint_times(actions, repair)
    issues = [x for x in issues if not (x["event_ids"] and set(x["event_ids"]) <= resolved.get(x["code"], set()))]
    ordering_issues, ordering_repairs = [], []
    def ordering_issue(code, event_ids=None, detail=None):
        ordering_issues.append({"code": code, "event_ids": event_ids or [], "detail": detail})
    def ordering_repair(code, events, detail):
        ordering_repairs.append({"code": code, "event_ids": [e["id"] for e in events], "detail": detail})
    solution = solve(actions, teams, periods, ordering_issue, ordering_repair)
    strict_diagnostics = list(ordering_issues)
    uncertain_clocks = any(a.get("rebound_foul_uncertain_clocks") or a.get("held_rebound_clock_window")
                           or len(a.get("endpoint_time_options", [])) > 1
                           or a.get("endpoint_time", a["time"]) != a["time"] for a in actions)
    if solution is None and {x["code"] for x in ordering_issues} == {"no_consistent_event_order"}:
        window_repairs = []
        widened = control_windows(actions, lambda code, es, detail: window_repairs.append(
            {"code": code, "event_ids": [e["id"] for e in es], "detail": detail}))
        if widened is not None:
            ordering_issues, ordering_repairs = [], []
            solution = solve(widened, teams, periods, ordering_issue, ordering_repair)
            if solution is not None:
                uncertain_clocks = True
                repairs.extend(window_repairs)
    if any(x["code"] == "ambiguous_and_one" for x in issues):
        from control_repairs import and_one_variants
        variants = and_one_variants(actions, events)
        if variants is None:
            issue("and_one_association_search_limit")
        elif variants:
            feasible, unresolved_variant = [], False
            for variant in variants:
                vi, vr = [], []
                def vif(code, event_ids=None, detail=None):
                    vi.append({"code": code, "event_ids": event_ids or [], "detail": detail})
                def vrf(code, es, detail):
                    vr.append({"code": code, "event_ids": [e["id"] for e in es], "detail": detail})
                vs = solve(variant["actions"], teams, periods, vif, vrf)
                vw = False
                if vs is None and {x["code"] for x in vi} == {"no_consistent_event_order"}:
                    widened = control_windows(variant["actions"], vrf)
                    if widened is not None:
                        vi = []
                        vs = solve(widened, teams, periods, vif, vrf)
                        vw = vs is not None
                if vs is not None:
                    feasible.append((vs, vr, vw, variant))
                elif any(x["code"] != "no_consistent_event_order" for x in vi):
                    unresolved_variant = True
            vectors = {tuple(tuple(p) for p in v[0]["period_counts"]) for v in feasible}
            if feasible and len(vectors) == 1 and not unresolved_variant:
                solution, ordering_repairs, uncertain_clocks, chosen = feasible[0]
                uncertain_clocks = uncertain_clocks or any(
                    len(a.get("endpoint_time_options", [])) > 1 or a.get("endpoint_time", a["time"]) != a["time"]
                    for a in chosen["actions"])
                solution["order_ambiguous"] = True
                ordering_issues = []
                repairs.extend(chosen["repairs"])
                issues = [x for x in issues if not (x["event_ids"] and set(x["event_ids"]) <= chosen["resolved"].get(x["code"], set()))]
    preparation_issues = list(issues)
    issues.extend(ordering_issues)
    repairs.extend(ordering_repairs)
    if solution is None:
        result = reconstruct_legacy(rows)
        result["legacy_issues"] = result["issues"]
        from penalty_variants import full_graph_required
        if not preparation_issues and not full_graph_required():
            from hybrid_counts import certify_periods
            certificate = certify_periods(actions, events, teams, periods)
            result["count_certificate"] = certificate
            if certificate["eligible"] and result["scoring"] == result["allocated_scoring"]:
                result.update(counts=certificate["counts"], period_count_proof=certificate["period_counts"],
                              issues=issues, repairs=repairs, boundary_eligible=False, ordering_status="count_certified",
                              chronology_issues=issues, exact_event_order=False, diagnostic_possession_rows=True,
                              uncertain_event_clocks=uncertain_clocks or any(
                                  any(r["code"] in {"non_rebound_endpoint_clock_preserved", "endpoint_clock_uncertainty_at_horn",
                                                    "bounded_rebound_control_clock_window", "ft_stoppage_clock_window"}
                                      for r in proof.get("repairs", [])) for proof in certificate.get("proofs", [])),
                              issue_counts=dict(Counter(x["code"] for x in issues)))
                return result
        result.update(issues=issues, repairs=repairs, boundary_eligible=False,
                      ordering_status="unresolved", exact_event_order=False,
                      issue_counts=dict(Counter(x["code"] for x in issues)))
        return result
    own_basket_steps = [step for period in solution["periods"] for step in period["path"] if step["action"]["kind"] == "own_basket"]
    if own_basket_steps and all(step["before"][0] >= 0 and step["ended"] == step["before"][0] for step in own_basket_steps):
        issues = [x for x in issues if x["code"] != "own_basket_boundary_requires_review"]
        for step in own_basket_steps:
            repair("own_basket_observed_control", step["action"]["events"], "Defensive own-basket points go to opponent of actor; independently established current offense is also the credited team, so this is a normal terminal basket. Offensive own-baskets remain unresolved.")
    if any(a.get("uncertain_control_start") or a.get("held_rebound_award_requires_box_match") or a.get("held_control_requires_stat_match") for a in actions) or any(r["code"] in ["observed_foul_award_without_turnover_row", "explicit_second_chance_continuation", "retained_penalty_control_award"] for r in repairs):
        solution["order_ambiguous"] = True  # Count evidence does not locate an omitted boundary exactly.
    possessions, assignments, supplemental = materialize(solution, events, teams)
    scoring = {t: sum(e["points"] for e in events if e["team"] == t) for t in teams}
    allocated = {t: sum(p["points"][t] for p in possessions) + sum(e["points"] for e in supplemental if e["team"] == t) for t in teams}
    if scoring != allocated:
        issue("scoring_not_conserved", detail={"events": scoring, "allocated": allocated})
    counts = {t: sum(p["offense"] == t for p in possessions) for t in teams}
    if [counts[t] for t in teams] != [sum(p[i] for p in solution["period_counts"]) for i in range(2)]:
        issue("count_materialization_mismatch")
    if any(p["duration_seconds"] < 0 for p in possessions):
        issue("invalid_durations")
    return {"version": VERSION, "home": teams[0], "away": teams[1], "periods": periods,
            "game_minutes": sum(period_length(p) for p in periods) / 60,
            "counts": counts, "scoring": scoring, "allocated_scoring": allocated,
            "issues": issues, "repairs": repairs, "boundary_eligible": not issues,
            "ordering_status": "count_invariant" if solution["order_ambiguous"] or uncertain_clocks else "unique",
            "uncertain_event_clocks": uncertain_clocks, "strict_order_diagnostics": strict_diagnostics,
            "exact_event_order": not solution["order_ambiguous"] and not uncertain_clocks, "period_count_proof": solution["period_counts"],
            "possessions": possessions, "event_assignments": assignments, "supplemental_scoring": supplemental,
            "issue_counts": dict(Counter(x["code"] for x in issues))}


def reconstruct(rows, reference_events=None):
    """Require count invariance over all complete source penalty assignments."""
    from penalty_variants import reconstruct_variants
    return reconstruct_variants(_reconstruct_once, rows, reference_events)
