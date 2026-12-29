"""Fact-preserving control repairs independent of boxes/provider possessions.

These helpers do not invent a rebound statistic or select a count to match a
reference. They expose additional event evidence to the constrained search.
"""

from copy import deepcopy
from itertools import combinations

LIVE = {"fg", "ft_trip", "and_one", "to", "oreb", "dreb", "held", "jump_win", "own_basket", "retained_ft"}


def _explicit_stopped_awards(shots, events, attempts):
    """Identify one ordinary award through an uninterrupted source stoppage.

    Substitutions/deadball entries may have advanced displayed clocks. Exact
    attempt numbers, one shooter, a matched Draw Foul, and no intervening live
    action or second foul establish association without a larger clock guess.
    """
    if len({(e['period'],e['team'],e['player']) for e in shots})!=1:return []
    first=min(shots,key=lambda e:e['id']);last=max(shots,key=lambda e:e['id'])
    ids={e['id'] for e in shots};candidates=[]
    for foul in events:
        if (foul['period']!=first['period'] or foul['type']!='Commits Foul' or foul.get('special')
                or foul['team']==first['team'] or foul.get('award')!=attempts or foul['id']>=first['id']
                or foul['time']>min(e['time'] for e in shots)):
            continue
        phase=[e for e in events if e['period']==foul['period'] and foul['id']<e['id']<=last['id']]
        if any(e['type']=='Commits Foul' or e.get('special') or
               (e['kind'] in ['fg','ft','oreb','dreb','to','held','jump_win','own_basket'] and e['id'] not in ids) for e in phase):continue
        drawn=[e for e in events if e['type']=='Draw Foul' and e['period']==foul['period']
               and (e['team'],e['player'])==(first['team'],first['player'])
               and abs(e['id']-foul['id'])<=4 and abs(e['time']-foul['time'])<=2]
        if len(drawn)==1:candidates.append(foul)
    return candidates


def repair_actions(actions, events, issue, repair):
    """Return repaired actions and narrowly resolved (code, event-id) pairs.

    The caller can remove a prior preparatory issue only when all of its event
    IDs occur in the returned per-code set. No search/control issue is waived.
    FG actions marked allow_pending_miss require transition support: only the
    same current offense may continue, and the event text must say 2ndchance.
    """
    result = deepcopy(actions)
    resolved = {}
    used = set()
    def resolve(code, ids):
        resolved.setdefault(code, set()).update(ids)

    # Explicit complementary attempt numbers identify a stopped-clock award
    # even when the clocks run backward between fragments. A longer drift needs
    # one explicit ordinary foul award. Neither points nor attempt numbers are
    # changed, and every other live action blocks the grouping.
    proposals = []
    partials = [a for a in result if a["kind"] == "ft_trip" and a["attempts"] in [2, 3]
                and len(a["events"]) < a["attempts"] and all(e["attempt"] is not None for e in a["events"])]
    for size in [2, 3]:
        for group in combinations(partials, size):
            first = group[0]
            if any((a["period"], a["team"], a["attempts"]) != (first["period"], first["team"], first["attempts"]) for a in group):
                continue
            shots = [e for a in group for e in a["events"]]
            if sorted(e["attempt"] for e in shots) != list(range(1, first["attempts"] + 1)):
                continue
            low, high = min(a["time"] for a in group), max(a["time"] for a in group)
            if high == low or high - low > 60:
                continue
            member_ids = {a["id"] for a in group}
            terminal = max(shots, key=lambda e: e["attempt"])
            def terminal_rebound(a):
                return (a["kind"] in ["oreb", "dreb"] and terminal["result"] == "missed"
                        and 0 <= a["time"] - terminal["time"] <= 5
                        and ((a["kind"] == "oreb" and a["team"] == first["team"])
                             or (a["kind"] == "dreb" and a["team"] != first["team"])))
            other_live = [a for a in result if a["id"] not in member_ids and a["period"] == first["period"]
                          and a["kind"] in LIVE and low < a["time"] < high and not terminal_rebound(a)]
            special = [e for e in events if e["period"] == first["period"] and e["special"] and low - 2 <= e["time"] <= high + 2]
            awards = [e for e in events if e["period"] == first["period"] and e["team"] != first["team"]
                      and e["type"] == "Commits Foul" and not e["special"] and low - 30 <= e["time"] <= high + 2
                      and (e["award"] == first["attempts"] or (first["attempts"] == 2 and "oneandone" in e["text"].lower()))]
            same_player = len({e["player"] for e in shots}) == 1
            if same_player:
                from penalties import _drawn
                if any(_drawn(f, events) == shots[0]['player'] for f in awards):
                    awards = [f for f in awards if _drawn(f, events) in [None, shots[0]['player']]]
            stopped_awards=_explicit_stopped_awards(shots,events,first['attempts']) if same_player and not other_live else []
            if len(stopped_awards)==1 and (not awards or high-low>15):awards=stopped_awards
            if other_live or special or ((not same_player or high - low > 15) and len(awards) != 1):
                continue
            proposals.append((member_ids, shots, low, awards, [e['id'] for e in stopped_awards] if len(stopped_awards)==1 else []))
    # Conflicting possible fragment groupings are left unresolved.
    consumed = set()
    replacements = []
    for member_ids, shots, low, awards, stopped_ids in proposals:
        if any(member_ids & other[0] and member_ids != other[0] for other in proposals):
            continue
        if member_ids & consumed:
            continue
        consumed.update(member_ids)
        shots = sorted(shots, key=lambda e: e["attempt"])
        replacement = {**shots[0], "kind": "ft_trip", "events": shots,
                       "result": shots[-1]["result"], "time": low}
        if stopped_ids:replacement['stoppage_award_ids']=stopped_ids
        replacements.append(replacement)
        award_drawn = [e for e in events if e['type'] == 'Draw Foul' and
                       (e['period'], e['team'], e['player']) == (shots[0]['period'], shots[0]['team'], shots[0]['player'])
                       and any(abs(e['id'] - foul['id']) <= 4 and abs(e['time'] - foul['time']) <= 2 for foul in awards)]
        repair("complementary_ft_numbers_across_clocks", shots + awards + award_drawn,
               "Unique complete attempt-number sequence, same team/period, no intervening live action except a direction-consistent rebound within5s after the explicitly final missed FT, and no special penalty. Drift beyond15s or shooter change needs one explicit ordinary award; an explicit different drawn shooter distinguishes a separate award. Retain original clocks/players and anchor to earliest FT.")
        if stopped_ids and any(low-e['time']>30 for e in awards):
            repair('explicit_ordinary_stoppage_with_clock_drift',shots+awards,
                   'Exact complementary attempt numbers, one shooter, explicit ordinary award and matching Draw Foul identify one source stoppage; only administrative/deadball rows intervene from the foul through its final FT. Displayed clock drift is retained as source uncertainty; no live event is crossed or removed.')
        resolve("incomplete_ft_trip", [e["id"] for e in shots])
    result = [a for a in result if a["id"] not in consumed] + replacements

    # A recorded non-shooting foul can itself award the opponent the ball.
    # Preserve its statistical-TO omission; do not fabricate a turnover row.
    for action in result:
        if action["kind"] != "foul" or action["award"] or any(word in action["text"].lower() for word in ["shooting", "oneandone", "double"]):
            continue
        drawn = [e for e in events if e["type"] == "Draw Foul" and e["period"] == action["period"]
                 and e["team"] != action["team"] and abs(e["time"] - action["time"]) <= 2
                 and abs(e["id"] - action["id"]) <= 4]
        other_fouls = [e for e in events if e["type"] == "Commits Foul" and e["id"] != action["id"]
                       and e["period"] == action["period"] and abs(e["time"] - action["time"]) <= 2]
        associated = [e for e in events if e["period"] == action["period"] and abs(e["time"] - action["time"]) <= 5
                      and ((e["kind"] == "to" and e["team"] == action["team"]) or e["kind"] == "ft")]
        if len(drawn) == 1 and not other_fouls and not associated:
            action["observed_foul_award"] = True
            action["foul_award_evidence"] = [action["id"], drawn[0]["id"]]

    # A separately recorded OREB can be absent even though the next shot's
    # source description explicitly identifies it as second-chance offense.
    # This establishes same-team continuation; it cannot create a transfer.
    for action in result:
        if action["kind"] == "fg" and "2ndchance" in action["text"].lower():
            action["allow_pending_miss"] = True

    # Explicit one-shot foul evidence may lie between the basket and FT clocks,
    # rather than within two seconds of either. Require unique same-shooter FG,
    # bounded interval, and no intervening live action. This also handles raw
    # 'foul personal 1freethrow' without the redundant word 'shooting'.
    for trip in result:
        if trip["kind"] != "ft_trip" or len(trip["events"]) != 1 or trip["attempts"] != 1:
            continue
        candidates = []
        for fg in result:
            if fg["kind"] != "fg" or fg["result"] != "made" or fg["id"] in used:
                continue
            if (fg["period"], fg["team"], fg["player"]) != (trip["period"], trip["team"], trip["player"]):
                continue
            low, high = sorted([fg["time"], trip["time"]])
            if high - low > 15:
                continue
            fouls = [e for e in events if e["period"] == trip["period"] and e["team"] != trip["team"]
                     and e["type"] == "Commits Foul" and not e["special"] and e["award"] == 1
                     and low - 2 <= e["time"] <= high + 2]
            blockers = [a for a in result if a is not trip and a is not fg and a["period"] == trip["period"]
                        and a["kind"] in LIVE and low < a["time"] < high]
            if fouls and not blockers:
                candidates.append((fg, fouls))
        if len(candidates) == 1:
            fg, fouls = candidates[0]
            used.add(fg["id"])
            for key in list(trip):
                if key.startswith("endpoint_"):
                    trip.pop(key)
            trip["kind"] = "and_one"
            trip["events"] = fg["events"] + trip["events"]
            trip["time"] = max(trip["time"], fg["time"])
            trip["allow_pending_miss"] = fg.get("allow_pending_miss", False)
            repair("and_one_foul_clock_between_shots", trip["events"] + fouls,
                   "Unique matching shooter basket and one-shot FT within 15 seconds, explicit one-shot foul within that interval, no intervening live clock; keep raw timestamps.")
            resolve("ambiguous_and_one", [trip["id"]])
    result = [a for a in result if a["id"] not in used or a["kind"] == "and_one"]
    used = set()

    # A lane-violation turnover can terminate an otherwise incomplete FT award.
    # Nullified attempts have no FTA record (NCAA statistics Section 4 A.R. 7).
    # In some feed rows '1of1' describes the one valid attempt, not the award.
    # Do not add a shot; preserve points and combine the existing FT + violation.
    for trip in result:
        if trip["kind"] != "ft_trip":
            continue
        last = trip["events"][-1]
        partial = last["attempt"] is not None and last["attempts"] is not None and last["attempt"] < last["attempts"]
        if trip["result"] != "made" and not partial:
            continue
        candidates = [a for a in result if a["kind"] == "to" and "laneviolation" in a["text"].lower()
                      and (a["period"], a["team"]) == (trip["period"], trip["team"])
                      and abs(a["time"] - trip["time"]) <= 5 and a["id"] not in used]
        if len(candidates) != 1:
            continue
        lane = candidates[0]
        low, high = sorted([trip["time"], lane["time"]])
        blockers = [a for a in result if a is not trip and a is not lane and a["period"] == trip["period"]
                    and a["kind"] in LIVE and low < a["time"] < high]
        fouls = [e for e in events if e["period"] == trip["period"] and e["team"] != trip["team"]
                 and e["type"] == "Commits Foul" and not e["special"]
                 and abs(e["time"] - trip["time"]) <= 2 and (e["award"] is not None or "oneandone" in e["text"].lower())]
        if blockers or not fouls:
            continue
        # Never assign the same violation to multiple nearby FT trips.
        drawn=[e for e in events if e['type']=='Draw Foul' and (e['period'],e['team'],e['player'])==
               (trip['period'],trip['team'],trip['player']) and abs(e['time']-trip['time'])<=2]
        def separate_complete_technical(a):
            return (a['kind']=='technical_ft' and len(fouls)==len(drawn)==1 and a['player']!=trip['player']
                    and a.get('attempts') in [1,2,3]
                    and sorted(e['attempt'] for e in a['events'] if e['attempt'] is not None)==list(range(1,a['attempts']+1))
                    and len(a['events'])==a['attempts'])
        exact_awards=[e for e in fouls if e.get('award')==last.get('attempts')
                      and e['time']==trip['time']==lane['time']]
        exact_drawn=[e for e in drawn if e['time']==trip['time'] and
                     any(abs(e['id']-f['id'])<=4 for f in exact_awards)]
        explicit_final_violation=(partial and len(exact_awards)==len(exact_drawn)==1
                                  and [e.get('attempt') for e in trip['events']]==list(range(1,last['attempts']))
                                  and all(e.get('attempts')==last['attempts'] for e in trip['events']))
        def separate_completed_ordinary(a):
            if not explicit_final_violation or a['kind']!='ft_trip' or a['time']>=trip['time']:return False
            n=a.get('attempts') or 0
            if n<1 or [e.get('attempt') for e in a['events']]!=list(range(1,n+1)):return False
            if max(e['id'] for e in a['events'])>=min(e['id'] for e in trip['events']):return False
            return any(x['period']==trip['period'] and x['kind'] in LIVE
                       and a['time']<x['time']<trip['time'] for x in result)
        competing = [a for a in result if a is not trip and a["kind"] in ["ft_trip", "and_one", "technical_ft", "retained_ft"]
                     and (a["period"], a["team"]) == (trip["period"], trip["team"])
                     and abs(a["time"] - lane["time"]) <= 5 and not separate_complete_technical(a)
                     and not separate_completed_ordinary(a)]
        if competing:
            continue
        used.add(lane["id"])
        trip["kind"] = "to"  # One terminal award; original FT/TO records retained.
        trip["events"] += lane["events"]
        trip["time"] = high
        trip["ft_violation"] = True
        if explicit_final_violation:
            trip['must_follow_ids']=sorted(set(trip.get('must_follow_ids',[])+[exact_awards[0]['id']]))
            repair('explicit_final_ft_lane_violation_after_separate_award',trip['events']+exact_awards+exact_drawn,
                   'Actual numbered attempts form the complete prefix of one explicit same-clock ordinary award, with a matching drawn shooter and offensive lane violation instead of its final attempt. A previous complete FT award separated by recorded live play does not compete for this violation. Preserve actual FTA/points and the TO; add no nullified FTA.')
        repair("ft_award_ended_by_lane_violation", trip["events"] + fouls,
               "Unique offensive lane violation terminates the same FT award; nullified final attempt has no FTA. Existing FTs and turnover are retained, with one possession ending.")
        resolve("incomplete_ft_trip", [e["id"] for e in trip["events"]])
    result = [a for a in result if a["id"] not in used]

    # A defender can foul a different offensive player while a made shot is
    # in flight. The basket counts, but the offended offense retains its award
    # (throw-in or bonus FTs). Keep BOTH ordinary-ending and retained-control
    # interpretations until subsequent events prove a unique count. Do not use
    # this for generic same-shooter fouls or unexplained consecutive baskets.
    # The clock stops at the whistle. Different elapsed clocks establish a
    # restarted live phase, not an in-flight basket at the same whistle. A
    # separately corroborated clock correction may put records in one bucket.
    for foul in events:
        if foul["type"] != "Commits Foul" or foul["special"] or any(
                word in foul["text"].lower() for word in ["shooting", "offensive"]):
            continue
        drawn = [e for e in events if e["period"] == foul["period"] and e["type"] == "Draw Foul"
                 and e["team"] != foul["team"] and abs(e["time"] - foul["time"]) <= 1]
        if len(drawn) != 1:
            continue
        candidates = []
        for fg in result:
            if fg["kind"] != "fg" or fg["result"] != "made" or fg["period"] != foul["period"]:
                continue
            if fg["team"] != drawn[0]["team"] or fg["player"] == drawn[0]["player"]:
                continue
            if fg["time"] != foul["time"]:
                continue
            low, high = sorted([fg["time"], foul["time"]])
            blockers = [a for a in result if a is not fg and a["period"] == fg["period"]
                        and a["kind"] in LIVE and low < a["time"] < high]
            offensive_tos = [a for a in result if a["kind"] == "to" and a["period"] == foul["period"]
                             and a["team"] == foul["team"] and abs(a["time"] - foul["time"]) <= 2]
            if not blockers and not offensive_tos:
                candidates.append(fg)
        if len(candidates) == 1:
            candidates[0]["retention_candidate"] = True
            candidates[0]["retention_evidence_ids"] = [foul["id"], drawn[0]["id"]]

    # Opening jump records are occasionally delayed behind the first shot.
    for period in sorted({a["period"] for a in result}):
        candidates = [a for a in result if a["period"] == period and a["kind"] == "jump_win" and a["time"] <= 10]
        if len(candidates) != 1 or period == 2:
            continue
        jump = candidates[0]
        earlier = [a for a in result if a["period"] == period and a["time"] < jump["time"] and a["kind"] in LIVE]
        if earlier and len(earlier) == 1 and earlier[0]["kind"] == "fg" and earlier[0]["team"] == jump["team"]:
            jump["time"] = 0
            repair("opening_jump_clock_drift", jump["events"] + earlier[0]["events"],
                   "Unique opening jump within first ten seconds is stamped after the winner's first shot; anchor jump to period start, retain raw clock.")
    from defensive_lane_violation import classify_defensive_lane_credits
    result = classify_defensive_lane_credits(result, events, repair)
    return sorted(result, key=lambda a: (a["period"], a["time"], a["id"])), resolved


def named_rebound_foul_stoppage_windows(actions, repair, max_delay=15):
    """Align a delayed named rebound using a fully observed foul stoppage.

    The 15s cap applies only to an exact-clock drawn-player/rebounder identity
    and one compatible preceding miss. It does not expand generic rebound
    proximity. Optional FTs must be a complete numbered same-clock award for
    that player ending made. No live action or second foul may intervene.
    All members remain, without imposed ordering or a chosen possession count.
    """
    from endpoint_time import preserve_endpoint_times, record_horn_window
    result=preserve_endpoint_times(actions, repair);changed=False
    phase_kinds=LIVE|{'foul','technical_ft','deadball_ft','and_one_violation','statistical_to'}
    for foul in result:
        if foul['kind']!='foul' or foul.get('special'):continue
        drawn=foul.get('exact_clock_drawn_events',[])
        if len(drawn)!=1:continue
        draw=drawn[0];player=(draw.get('player') or '').strip().casefold()
        if player in ['', 'team', 'coach'] or draw['team']==foul['team']:continue
        rebounds=[a for a in result if a['kind']=='dreb' and
                  (a['period'],a['team'],a['player'])==(foul['period'],draw['team'],draw['player'])
                  and a['id']>foul['id'] and 0<a['time']-foul['time']<=max_delay]
        if len(rebounds)!=1:continue
        rebound=rebounds[0]
        prior=[a for a in result if a['period']==foul['period'] and a['kind'] in LIVE
               and a['id']<foul['id'] and 0<=foul['time']-a['time']<=5]
        latest=max((a['time'] for a in prior),default=None)
        prior=[a for a in prior if a['time']==latest]
        misses=[a for a in prior if a['kind']=='fg' and a['result']=='missed' and a['team']==foul['team']]
        if len(misses)!=1:continue
        miss=misses[0]
        if len(prior)>2 or any(a is not miss and
                (a['kind']!='oreb' or a['team']!=miss['team'] or a['id']>miss['id']) for a in prior):continue
        lo,hi=foul['time'],rebound['time']
        members=[a for a in result if a['period']==foul['period'] and lo<=a['time']<=hi]
        others=[a for a in members if a not in prior+[rebound,foul] and a['kind'] in phase_kinds]
        if others:
            if len(others)!=1:continue
            trip=others[0]
            if (trip['kind']!='ft_trip' or (trip['team'],trip['player'],trip['time'])!=
                    (rebound['team'],rebound['player'],foul['time']) or trip['result']!='made'
                    or foul['id'] not in trip.get('must_follow_ids',[])):continue
            attempts=trip.get('attempts') or 0
            if attempts<1 or sorted(e.get('attempt') or 0 for e in trip['events'])!=list(range(1,attempts+1)):continue
            if any(e.get('attempts')!=attempts or not foul['id']<e['id']<rebound['id'] for e in trip['events']):continue
        evidence=[e for a in prior+members for e in a['events']]+drawn
        record_horn_window(members, hi, repair)
        for action in members:action['time']=hi
        changed=True
        repair('named_rebound_foul_stoppage_window',evidence,
               'Unique preceding opposing FG miss and exact-clock Draw Foul naming the sole delayed defensive rebounder identify one foul stoppage. Delay is capped15s and the miss precedes the foul by at most5s; optional actual FTs are a complete same-player numbered ordinary award ending made. No competing live event or foul intervenes. Preserve raw clocks and every action, including a possible earlier same-clock OREB; enumerate all local orders without forcing a boundary or count.')
    return result,changed


def control_windows(actions, repair, tolerance=5):
    """Bounded FT/turnover/rebound timestamp windows for failed strict paths.

    A late rebound can be entered after a turnover that followed it. Enumerate
    all orders within the clock interval rather than deleting the rebound or
    inserting another transfer. Only the existing complete solver may approve
    the resulting count, and exact timings remain uncertain.
    """
    from endpoint_time import preserve_endpoint_times, record_horn_window
    actions = preserve_endpoint_times(actions, repair)
    from rebound_clock_windows import repair_delayed_rebound_windows
    actions, named_window = named_rebound_foul_stoppage_windows(actions, repair)
    actions, positive_window = repair_delayed_rebound_windows(actions, repair, tolerance)
    actions = preserve_endpoint_times(actions, repair)
    positive_window = positive_window or named_window
    intervals = []
    causal_edges = []
    teams = sorted({a['team'] for a in actions if a.get('team')})
    # A defensive rebound can be entered after the offense's ensuing shot or
    # held-ball award. The unique preceding opponent miss identifies its role.
    for anchor in actions:
        if anchor['kind'] not in ['fg','held']:continue
        before=[a for a in actions if a['period']==anchor['period'] and a['kind'] in LIVE and a['time']<anchor['time']]
        latest=max((a['time'] for a in before),default=None);previous=[a for a in before if a['time']==latest]
        pending_team = None
        if len(previous)==1 and previous[0]['kind'] in ['fg','ft_trip','and_one'] and previous[0]['result']=='missed':
            pending_team = previous[0]['team']
        elif previous and len(teams)==2:
            # A composite prior stoppage can still prove one final pending
            # miss; quantify every incoming state rather than source-row order.
            from ordering import solve_bucket
            bucket=[a for a in actions if a['period']==anchor['period'] and a['time']==latest]
            endings=set();limited=False
            for initial in [(-1,-1),(0,-1),(0,0),(1,-1),(1,1)]:
                solved=solve_bucket(initial,bucket,teams,1200 if anchor['period']<=2 else 300)
                if solved is None:limited=True;break
                endings.update(k[:2] for k in solved)
            if not limited and len(endings)==1:
                owner,miss=next(iter(endings))
                if owner==miss and owner>=0:pending_team=teams[owner]
        if pending_team is None:continue
        rebounds=[a for a in actions if a['kind']=='dreb' and a['period']==anchor['period']
                  and a['team']!=pending_team and (anchor['kind']=='held' or a['team']==anchor['team'])
                  and 0<a['time']-anchor['time']<=tolerance]
        if len(rebounds)!=1:continue
        related=list(rebounds)
        if anchor['kind']=='fg' and anchor['result']=='missed':
            offensive=[a for a in actions if a['kind']=='oreb' and (a['period'],a['team'])==(anchor['period'],anchor['team'])
                       and 0<a['time']-anchor['time']<=tolerance]
            if len(offensive)>1:continue
            related+=offensive
        end=max(a['time'] for a in related)
        blockers=[a for a in actions if a not in related and a['period']==anchor['period'] and a['kind'] in LIVE
                  and anchor['time']<a['time']<end]
        if not blockers:intervals.append([anchor['period'],anchor['time'],end])
    # Several explicitly second-chance misses may be entered together before
    # their delayed rebounds. Keep all actions and enumerate every local order.
    seen=set()
    for anchor in actions:
        key=(anchor['period'],anchor['team'],anchor['time'])
        if key in seen or anchor['kind']!='fg' or anchor['result']!='missed':continue
        seen.add(key)
        misses=[a for a in actions if (a['period'],a['team'],a['time'])==key and a['kind']=='fg' and a['result']=='missed']
        if not 2<=len(misses)<=3 or not all('2ndchance' in a['text'].lower() for a in misses):continue
        rebounds=[a for a in actions if a['kind']=='oreb' and (a['period'],a['team'])==key[:2]
                  and 0<a['time']-anchor['time']<=tolerance]
        if len(rebounds)!=len(misses):continue
        end=max(a['time'] for a in rebounds)
        blockers=[a for a in actions if a not in rebounds and a['period']==anchor['period'] and a['kind'] in LIVE
                  and anchor['time']<a['time']<end]
        if not blockers:intervals.append([anchor['period'],anchor['time'],end])
    # Two same-clock misses, the second explicitly second-chance, can have
    # their offensive/defensive rebounds entered together a few seconds late.
    for anchor in actions:
        if anchor['kind']!='fg' or anchor['result']!='missed' or '2ndchance' not in anchor['text'].lower():continue
        prior=[a for a in actions if (a['period'],a['time'])==(anchor['period'],anchor['time'])
               and a['kind'] in LIVE and a['id']<anchor['id']]
        if len(prior)!=1 or prior[0]['kind']!='fg' or prior[0]['result']!='missed' or prior[0]['team']!=anchor['team']:continue
        rebounds=[a for a in actions if a['period']==anchor['period'] and a['kind'] in ['oreb','dreb']
                  and 0<a['time']-anchor['time']<=tolerance]
        if len(rebounds)!=2 or sorted(a['kind'] for a in rebounds)!=['dreb','oreb']:continue
        if any((a['team']==anchor['team'])!=(a['kind']=='oreb') for a in rebounds):continue
        end=max(a['time'] for a in rebounds)
        blockers=[a for a in actions if a not in rebounds and a['period']==anchor['period'] and a['kind'] in LIVE
                  and anchor['time']<a['time']<=end]
        if not blockers:intervals.append([anchor['period'],anchor['time'],end])
    # A named defensive rebounder can be fouled before the late rebound entry.
    for trip in actions:
        if trip['kind']!='ft_trip' or trip['result']!='made':continue
        fouls=[a for a in actions if a['kind']=='foul' and a['period']==trip['period']
               and a['id'] in trip.get('must_follow_ids',[]) and not a.get('special')]
        if len(fouls)!=1:continue
        foul=fouls[0]
        rebounds=[a for a in actions if a['kind']=='dreb' and (a['period'],a['team'],a['player'])==(trip['period'],trip['team'],trip['player'])
                  and 0<a['time']-foul['time']<=tolerance and a['time']>trip['time']]
        if len(rebounds)!=1 or trip['player'] not in foul.get('foul_award_drawn_players',[]):continue
        rebound=rebounds[0]
        prior=[a for a in actions if a['period']==foul['period'] and a['kind'] in LIVE
               and (a['time']<foul['time'] or (a['time']==foul['time'] and a['id']<foul['id']))]
        latest=max((a['time'] for a in prior),default=None);previous=[a for a in prior if a['time']==latest]
        if len(previous)!=1 or previous[0]['kind']!='fg' or previous[0]['result']!='missed' or previous[0]['team']==trip['team']:continue
        blockers=[a for a in actions if a not in [trip,rebound,previous[0]] and a['period']==trip['period'] and a['kind'] in LIVE
                  and foul['time']<=a['time']<=rebound['time']]
        if not blockers:
            intervals.append([foul['period'],foul['time'],rebound['time']])
            causal_edges.extend([(foul['period'],previous[0]['id'],rebound['id']),
                                 (foul['period'],rebound['id'],foul['id'])])
    for foul in actions:
        if foul['kind']!='foul' or not foul.get('observed_foul_award') or foul.get('retained_ball_award'):continue
        drawn=foul.get('foul_award_drawn_players',[])
        if len(drawn)!=1 or drawn[0]=='team':continue
        rebounds=[a for a in actions if a['kind']=='dreb' and a['period']==foul['period']
                  and a['team']==foul.get('foul_award_beneficiary')
                  and 0<a['time']-foul['time']<=tolerance]
        if len(rebounds)!=1:continue
        rebound=rebounds[0]
        preceding=[a for a in actions if a['period']==foul['period'] and a['kind'] in LIVE
                   and (a['time']<foul['time'] or (a['time']==foul['time'] and a['id']<foul['id']))]
        latest=max((a['time'] for a in preceding),default=None)
        previous=[a for a in preceding if a['time']==latest]
        if len(previous)!=1 or previous[0]['kind'] not in ['fg','ft_trip','and_one'] or previous[0]['result']!='missed' or previous[0]['team']!=foul['team']:continue
        blockers=[a for a in actions if a is not rebound and a is not previous[0] and a['period']==foul['period'] and a['kind'] in LIVE
                  and foul['time']<=a['time']<rebound['time']]
        if not blockers:intervals.append([foul['period'],foul['time'],rebound['time']])
    for anchor in actions:
        if anchor["kind"] not in ["to", "ft_trip", "and_one", "retained_ft", "technical_ft"]:
            continue
        nearby = [a for a in actions if a["period"] == anchor["period"] and a["kind"] in ["oreb", "dreb"]
                  and 0 < abs(a["time"] - anchor["time"]) <= tolerance]
        if nearby:
            times = [anchor["time"]] + [a["time"] for a in nearby]
            intervals.append([anchor["period"], min(times), max(times)])
    # Explicit second-chance putback by the rebounder: data entry can stamp
    # the OREB after the resulting shot. Same-player/team identity and the
    # second-chance annotation justify a bounded local ordering uncertainty;
    # no unrelated live event at another clock may intervene.
    for anchor in actions:
        fg = next((e for e in anchor["events"] if e["kind"] == "fg" and "2ndchance" in e["text"].lower()), None)
        if fg is None:
            continue
        nearby = [a for a in actions if a["kind"] == "oreb" and a["period"] == anchor["period"]
                  and a["team"] == anchor["team"]
                  and 0 < a["time"] - anchor["time"] <= (10 if a["player"] == fg["player"] else tolerance)]
        if len(nearby) != 1:
            continue
        rebound = nearby[0]
        if rebound["player"] != fg["player"]:
            earlier = [a for a in actions if a["period"] == anchor["period"] and a["kind"] in LIVE
                       and 0 < anchor["time"] - a["time"] <= tolerance]
            if not earlier:
                continue
            prior_time = max(a["time"] for a in earlier)
            prior = [a for a in earlier if a["time"] == prior_time]
            if len(prior) != 1 or prior[0]["kind"] != "fg" or prior[0]["result"] != "missed" or prior[0]["team"] != anchor["team"]:
                continue
        blockers = [a for a in actions if a is not anchor and a is not rebound and a["period"] == anchor["period"]
                    and a["kind"] in LIVE and anchor["time"] < a["time"] < rebound["time"]]
        if blockers and rebound['player']==fg['player'] and fg['result']=='made' and rebound['time']-anchor['time']<=tolerance:
            # An opponent's complete, made final FT cannot explain this OREB.
            # A unique own miss before an explicit same-player putback does.
            earlier=[a for a in actions if a['period']==anchor['period'] and a['kind'] in LIVE
                     and 0<anchor['time']-a['time']<=tolerance]
            last=max((a['time'] for a in earlier),default=None)
            preceding=[a for a in earlier if a['time']==last]
            trip=blockers[0] if len(blockers)==1 else None
            if (len(preceding)==1 and preceding[0]['kind']=='fg' and preceding[0]['result']=='missed'
                    and preceding[0]['team']==anchor['team'] and trip is not None
                    and trip['kind']=='ft_trip' and trip['team']!=anchor['team'] and trip['result']=='made'
                    and [e['attempt'] for e in trip['events']]==list(range(1,(trip.get('attempts') or 0)+1))):
                blockers=[]
        if not blockers:
            intervals.append([anchor["period"], anchor["time"], rebound["time"]])
    merged = []
    for p, lo, hi in sorted(intervals):
        if merged and merged[-1][0] == p and lo <= merged[-1][2]:
            merged[-1][2] = max(hi, merged[-1][2])
        else:
            merged.append([p, lo, hi])
    result = deepcopy(actions)
    changed = positive_window
    for p, lo, hi in merged:
        if hi - lo > 2 * tolerance:
            continue
        members = [a for a in result if a["period"] == p and lo <= a["time"] <= hi]
        if len(members) > 12:
            continue
        by_id={a['id']:a for a in members}
        applied=[]
        for period,prior_id,next_id in causal_edges:
            if period==p and prior_id in by_id and next_id in by_id:
                target=by_id[next_id]
                target['must_follow_ids']=sorted(set(target.get('must_follow_ids',[])+[prior_id]))
                applied.extend(by_id[prior_id]['events']+target['events'])
        if applied:
            repair('named_rebound_before_made_ft_award',applied,
                   'Unique opposing FG miss and the named defensive rebounder matching the drawn player and complete made-FT shooter establish miss→DREB→foul→FT. A made final FT cannot generate that rebound. Preserve original clocks while imposing these causal predecessors within the bounded5s window.')
        record_horn_window(members, hi, repair)
        for a in members:
            a["time"] = hi
        changed = True
        repair("bounded_rebound_control_clock_window", [e for a in members for e in a["events"]],
               f"Rebound and FT/turnover/explicit second-chance clock uncertainty within [{lo}, {hi}], period {p}; different-player rebound requires unique same-team immediately preceding miss within5s and rebound delay<=5s. Retain all events and require invariant counts across all feasible orders. Canonical time is interval end.")
    return result if changed else None


def and_one_variants(actions, events, limit=16):
    """Enumerate uncertain same-shooter and-one associations without choosing.

    Return [] if no multi-candidate group, None if the search would exceed the
    limit, else [{actions, resolved, repairs, choices}, ...]. The caller MUST
    solve every variant and accept only if every feasible variant has the same
    per-period count vector. A count-ambiguous or search-limited variant blocks
    approval, even when some other variant is unique. A no-path variant may be
    discarded as infeasible. This never chooses using a provider or box count.
    """
    groups = []
    for trip in actions:
        if trip["kind"] != "ft_trip" or len(trip["events"]) != 1 or trip["attempts"] != 1:
            continue
        candidates = []
        for fg in actions:
            if fg["kind"] != "fg" or fg["result"] != "made":
                continue
            if (fg["period"], fg["team"], fg["player"]) != (trip["period"], trip["team"], trip["player"]):
                continue
            low, high = sorted([fg["time"], trip["time"]])
            if high - low > 15:
                continue
            fouls = [e for e in events if e["type"] == "Commits Foul" and e["period"] == fg["period"]
                     and e["team"] != fg["team"] and not e["special"] and e["award"] == 1
                     and low - 2 <= e["time"] <= high + 2]
            blockers = [a for a in actions if a is not fg and a is not trip and a["period"] == fg["period"]
                        and a["kind"] in LIVE and low < a["time"] < high]
            if fouls and not blockers:
                candidates.append(fg["id"])
        if len(candidates) > 1:
            groups.append((trip["id"], candidates))
    if not groups:
        return []
    assignments = [({}, set())]
    for trip_id, candidates in groups:
        new = []
        for chosen, used in assignments:
            for fg_id in candidates:
                if fg_id not in used:
                    new.append(({**chosen, trip_id: fg_id}, used | {fg_id}))
        if len(new) > limit:
            return None
        assignments = new
    variants = []
    for chosen, used in assignments:
        copied = deepcopy(actions)
        by_id = {a["id"]: a for a in copied}
        repairs = []
        for trip_id, fg_id in chosen.items():
            trip, fg = by_id[trip_id], by_id[fg_id]
            for key in list(trip):
                if key.startswith("endpoint_"):
                    trip.pop(key)
            trip["kind"] = "and_one"
            trip["events"] = fg["events"] + trip["events"]
            trip["time"] = max(fg["time"], trip["time"])
            trip["allow_pending_miss"] = fg.get("allow_pending_miss", False)
            repairs.append({"code": "and_one_association_count_invariant", "event_ids": [e["id"] for e in trip["events"]],
                            "detail": "Multiple plausible same-shooter baskets: this is one candidate association; accept only after all feasible associations prove identical per-period counts."})
        copied = [a for a in copied if a["id"] not in used]
        from endpoint_time import preserve_endpoint_times
        copied = preserve_endpoint_times(copied, lambda code, es, detail: repairs.append({
            "code": code, "event_ids": [e["id"] for e in es], "detail": detail}))
        variants.append({"actions": sorted(copied, key=lambda a: (a["period"], a["time"], a["id"])),
                         "resolved": {"ambiguous_and_one": set(chosen)}, "repairs": repairs, "choices": chosen})
    return variants
