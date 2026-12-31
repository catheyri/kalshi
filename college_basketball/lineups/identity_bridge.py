"""Unique cross-feed event matches can corroborate a roster-name alias.

Require two distinct clocks, unique matching events in each feed and agreement
on one native ESPN athlete ID. Box minutes and provider lineups are not inputs.
"""
from collections import defaultdict
import re
from reconstruct import key, actor, elapsed


def _ncaa(r, team_id):
    typ = r.get("event_type")
    text = (r.get("event_description") or "").lower()
    if typ in {
        "Three Point Jumper",
        "Two Point Jumper",
        "Layup",
        "Dunk",
        "Hook",
        "Tip In",
    }:
        detail = ("fg", r.get("event_result"), r.get("shot_value"))
    elif typ in {"Offensive Rebound", "Defensive Rebound"} and "deadball" not in text:
        detail = ("oreb" if typ == "Offensive Rebound" else "dreb", None, None)
    elif typ == "Steal":
        detail = ("steal", None, None)
    elif typ == "Turnover" and "technical" not in text:
        detail = ("to", None, None)
    else:
        return None
    t = elapsed(r.get("period"), r.get("clock"))
    if t is None:
        return None
    return (r["period"], t, str(team_id), *detail)


def _espn(r):
    text = (r.get("text") or "").lower()
    typ = (r.get("type_text") or "").lower().replace(" ", "")
    if "free throw" in text or "free_throw" in typ:
        return None
    match = re.search(r"\b(made|makes|missed|misses)\b", text)
    if match and any(
        w in text
        for w in ["jumper", "jump shot", "layup", "dunk", "tip", "hook", "shot"]
    ):
        detail = (
            "fg",
            "made" if match[1] in {"made", "makes"} else "missed",
            3 if "three point" in text or "3-point" in text else 2,
        )
    elif "offensive rebound" in text:
        detail = ("oreb", None, None)
    elif "defensive rebound" in text:
        detail = ("dreb", None, None)
    elif "turnover" in typ and "technical" not in text:
        detail = ("to", None, None)
    elif "steal" in typ:
        detail = ("steal", None, None)
    else:
        return None
    t = elapsed(r.get("period_number"), r.get("clock_display_value"))
    if t is None or r.get("team_id") is None:
        return None
    return (r["period_number"], t, str(r["team_id"]), *detail)


def infer_aliases(raw, refs, boxes, team, team_id):
    roster = {str(b["athlete_id"]): b for b in boxes}
    left = defaultdict(list)
    right = defaultdict(list)
    for r in raw:
        if r.get("event_team") == team:
            signature = _ncaa(r, team_id)
            if signature:
                left[signature].append(r)
    for r in refs:
        signature = _espn(r)
        if signature and signature[2] == str(team_id):
            right[signature].append(r)
    evidence = defaultdict(list)
    for signature, nn in left.items():
        ee = right.get(signature, [])
        if len(nn) != 1 or len(ee) != 1:
            continue
        n, e = nn[0], ee[0]
        pid = str(e.get("athlete_id_1"))
        box = roster.get(pid)
        if not box:
            continue
        # A native ID alone is insufficient when the event text names a
        # different player; this catches misattached lower-division rosters.
        text = key(e.get("text"))
        names = [box["athlete_display_name"], box.get("athlete_short_name")]
        if not any(name and text.startswith(key(name)) for name in names):
            continue
        name = actor(n)
        if not name:
            continue
        evidence[key(name)].append(
            {
                "name": name,
                "player_id": pid,
                "period": signature[0],
                "elapsed": signature[1],
                "ncaa_event_id": n["game_play_number"],
                "ncaa_player_id": n.get("player_1_id"),
                "espn_event_id": e.get("id"),
            }
        )
    result = []
    for name, ee in evidence.items():
        if (
            len({x["player_id"] for x in ee}) != 1
            or len({(x["period"], x["elapsed"]) for x in ee}) < 2
        ):
            continue
        pid = ee[0]["player_id"]
        source_ids = {
            x["ncaa_player_id"]
            for other in evidence.values()
            for x in other
            if x["player_id"] == pid and x["ncaa_player_id"] is not None
        }
        if len(source_ids) > 1:
            continue
        result.append(
            {
                "name": ee[0]["name"],
                "player_id": pid,
                "method": "two_unique_raw_event_clocks",
                "evidence": ee,
            }
        )
    return result
