"""Retrospective, set-valued five-player reconstruction from raw substitutions.

Player-box minutes never enter this module. Box starters/identities seed game
starts; P2/OT starts are inferred from event/substitution constraints. Upstream
five-player columns are diagnostic comparisons only, never solving inputs.
"""
from collections import defaultdict, Counter
from itertools import combinations
import math, re, unicodedata

VERSION = "lineups-1.0.0"
LIVE_TYPES = {
    "Three Point Jumper",
    "Two Point Jumper",
    "Layup",
    "Dunk",
    "Hook",
    "Tip In",
    "Free Throw",
    "Offensive Rebound",
    "Defensive Rebound",
    "Steal",
    "Blocked Shot",
    "Turnover",
    "won Jumpball",
}
IGNORED_NAMES = {"", "team", "coach", "bench", "none", "nan", "null", "unknown"}


def key(name):
    text = unicodedata.normalize("NFKD", str(name or "")).casefold()
    return "".join(c for c in text if c.isalnum())


def base_key(name):
    text = re.sub(r"\b(jr|sr|ii|iii|iv)\.?$", "", str(name or "").strip(), flags=re.I)
    return key(text)


def initial_last(name):
    tokens = re.findall(
        r"[\w'-]+", unicodedata.normalize("NFKD", str(name or "")).casefold()
    )
    while tokens and tokens[-1] in {"jr", "sr", "ii", "iii", "iv"}:
        tokens.pop()
    return tokens[0][0] + key(tokens[-1]) if len(tokens) >= 2 else None


def actor(row):
    text = row.get("event_description") or ""
    return (
        text.split(",", 1)[0].strip()
        if "," in text
        else row.get("player_1_clean_name") or row.get("player_1")
    )


def elapsed(period, clock):
    try:
        m, s = str(clock).split(":")
        remaining = 60 * int(m) + float(s)
        length = 1200 if period <= 2 else 300
        if (
            not isinstance(period, int)
            or period < 1
            or not 0 <= float(s) < 60
            or not 0 <= remaining <= length
        ):
            return None
        return length - remaining
    except (ValueError, TypeError):
        return None


class Identity:
    def __init__(self, box_rows, raw, team, aliases=()):
        self.players = {}
        self.aliases = defaultdict(set)
        self.bases = defaultdict(set)
        self.short = defaultdict(set)
        self.match_methods = Counter()
        self.unresolved = []
        for box in box_rows:
            pid = str(box["athlete_id"])
            if pid in self.players:
                raise ValueError("Duplicate player box identity")
            self.players[pid] = {
                "player_id": pid,
                "name": box["athlete_display_name"],
                "box_player": True,
                "starter": box.get("starter") is True,
                "did_not_play": box.get("did_not_play") is True,
            }
            for name in [box["athlete_display_name"], box.get("athlete_short_name")]:
                if not name:
                    continue
                self.aliases[key(name)].add(pid)
                self.bases[base_key(name)].add(pid)
                if initial_last(name):
                    self.short[initial_last(name)].add(pid)
        self.bridge_keys = set()
        for bridge in aliases:
            if bridge["player_id"] in self.players:
                self.aliases[key(bridge["name"])].add(bridge["player_id"])
                self.bridge_keys.add(key(bridge["name"]))
        # Team-scoped exact/unique aliases; never equate NCAA and ESPN ID namespaces.
        for r in raw:
            if r.get("event_team") != team:
                continue
            name = actor(r)
            if key(name) in IGNORED_NAMES:
                continue
            if r["event_type"] not in LIVE_TYPES | {"Enters Game", "Leaves Game"}:
                continue
            if (
                r["event_type"] == "Turnover"
                and "technical" in (r.get("event_description") or "").lower()
            ):
                continue
            pid, method = self.resolve(name)
            if pid is None:
                pid = "unmapped:" + key(name)
                self.players.setdefault(
                    pid,
                    {
                        "player_id": pid,
                        "name": name,
                        "box_player": False,
                        "starter": False,
                        "did_not_play": False,
                    },
                )
                self.aliases[key(name)].add(pid)
                self.unresolved.append(
                    {"name": name, "event_id": r["game_play_number"]}
                )
            self.match_methods[method] += 1
        observed = {
            self.resolve(actor(r))[0]
            for r in raw
            if r.get("event_team") == team
            and r["event_type"] in LIVE_TYPES | {"Enters Game", "Leaves Game"}
        }
        self.active = sorted(
            pid
            for pid, p in self.players.items()
            if not p["did_not_play"] or pid in observed
        )

    def resolve(self, name):
        if key(name) in IGNORED_NAMES:
            return None, "team_or_missing"
        for values, method in [
            (self.aliases.get(key(name), set()), "exact_name"),
            (self.bases.get(base_key(name), set()), "unique_suffix_normalization"),
            (self.short.get(initial_last(name), set()), "unique_initial_surname"),
        ]:
            if len(values) == 1:
                return next(iter(values)), (
                    "cross_source_event_identity"
                    if key(name) in self.bridge_keys
                    else method
                )
            if len(values) > 1:
                return None, "ambiguous_name"
        return None, "unmapped_name"


def _transitions(before, ins, outs, actors, universe, allow_incomplete=True):
    # IN/OUT at one clock are atomic. Same-player IN+OUT cycles consume no time;
    # live actors may be present before, after, or within that zero-clock cycle.
    overlap = ins & outs
    enter = ins & ~overlap
    leave = outs & ~overlap
    if before & leave != leave or before & enter:
        return []
    after = (before & ~leave) | enter
    count = after.bit_count()
    answers = []
    if count == 5:
        answers = [(after, False)]
    elif allow_incomplete and count == 4:
        choices = universe & ~after & ~leave
        answers = [(after | b, True) for b in _bits(choices)]
    elif allow_incomplete and count == 6:
        choices = after & ~enter
        answers = [(after & ~b, True) for b in _bits(choices)]
    return [
        (a, inferred)
        for a, inferred in answers
        if actors & ~(before | a | overlap) == 0
    ]


def _bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask -= bit


def solve_team(raw, box_rows, team, periods, *, max_states=30000, aliases=()):
    identity = Identity(box_rows, raw, team, aliases)
    players = identity.active
    if len(players) < 5:
        return {
            "available": False,
            "reason": "fewer_than_five_identified_players",
            "team": team,
        }
    index = {pid: i for i, pid in enumerate(players)}
    universe = (1 << len(players)) - 1

    def mask(ids):
        return sum(1 << index[p] for p in set(ids) if p in index)

    def ids(bits):
        return [p for p in players if bits & (1 << index[p])]

    all_states = None

    def candidates():
        nonlocal all_states
        if all_states is None:
            if math.comb(len(players), 5) > max_states:
                return None
            all_states = {
                sum(1 << i for i in cc) for cc in combinations(range(len(players)), 5)
            }
        return all_states

    starters = mask(p for p in players if identity.players[p]["starter"])
    buckets = defaultdict(lambda: defaultdict(list))
    issues = []
    invalid_sub_periods = set()
    for r in raw:
        if r.get("event_team") != team:
            continue
        t = elapsed(r.get("period"), r.get("clock"))
        if t is None:
            if r["event_type"] in {"Enters Game", "Leaves Game"}:
                invalid_sub_periods.update(
                    [r["period"]] if r.get("period") in periods else periods
                )
            issues.append(
                {
                    "code": "invalid_event_clock",
                    "event_ids": [r.get("game_play_number")],
                }
            )
            continue
        buckets[r["period"]][t].append(r)
    intervals = []
    diagnostics = []
    for period in periods:
        length = 1200 if period <= 2 else 300
        # State node i describes the interval after time i. Each edge retains
        # all possible lineups; no boxed-minute objective chooses a path.
        states = (
            {starters} if period == 1 and starters.bit_count() == 5 else candidates()
        )
        if states is None:
            return {"available": False, "reason": "roster_state_limit", "team": team}
        nodes = [
            {
                "time": 0.0,
                "states": set(states),
                "event_ids": [],
                "edge": None,
                "break": True,
            }
        ]
        quarantine = []
        last_sub_time = 0.0
        for t, rr in sorted(buckets[period].items()):
            ins = []
            outs = []
            actors = []
            unknown_sub = False
            unknown_live = False
            for row in rr:
                pid, method = identity.resolve(actor(row))
                typ = row["event_type"]
                text = (row.get("event_description") or "").lower()
                if typ in {"Enters Game", "Leaves Game"}:
                    if pid not in index:
                        unknown_sub = True
                    else:
                        (ins if typ == "Enters Game" else outs).append(pid)
                elif typ in LIVE_TYPES and not (
                    typ == "Turnover" and "technical" in text
                ):
                    if pid in index:
                        actors.append(pid)
                    elif key(actor(row)) not in IGNORED_NAMES:
                        unknown_live = True
            im, om, am = mask(ins), mask(outs), mask(actors)
            duplicate_sub = len(ins) != len(set(ins)) or len(outs) != len(set(outs))
            edges = defaultdict(set)
            inferred = False
            if not unknown_sub and not unknown_live:
                for before in nodes[-1]["states"]:
                    for after, guess in _transitions(before, im, om, am, universe):
                        edges[after].add(before)
                        inferred |= guess
            broken = not edges
            if broken:
                seeds = candidates()
                if seeds is None:
                    return {
                        "available": False,
                        "reason": "roster_state_limit",
                        "team": team,
                    }
                if unknown_sub or unknown_live:
                    # Unparsed substitutions invalidate only this local component.
                    edges = {s: set() for s in seeds if am & ~s == 0}
                else:
                    for before in seeds:
                        for after, guess in _transitions(before, im, om, am, universe):
                            edges[after].add(before)
                            inferred |= guess
                if not edges:
                    # Contradictory records within one stoppage: keep all possible
                    # post-clock sets containing known entering players. Do not
                    # turn a failed atomic transition into a fabricated record.
                    required = im & ~om
                    edges = {s: set() for s in seeds if required & ~s == 0}
                quarantine.append((last_sub_time, t))
                issues.append(
                    {
                        "code": "local_lineup_reset",
                        "period": period,
                        "time": t,
                        "event_ids": [r["game_play_number"] for r in rr],
                        "quarantined_from": last_sub_time,
                        "unknown_substitution": unknown_sub,
                        "unresolved_live_identity": unknown_live,
                    }
                )
            if len(edges) > max_states:
                return {
                    "available": False,
                    "reason": "lineup_state_limit",
                    "team": team,
                }
            if inferred:
                issues.append(
                    {
                        "code": "incomplete_substitution_pair",
                        "period": period,
                        "time": t,
                        "event_ids": [
                            r["game_play_number"]
                            for r in rr
                            if r["event_type"] in {"Enters Game", "Leaves Game"}
                        ],
                    }
                )
            if duplicate_sub:
                issues.append(
                    {
                        "code": "duplicate_same_clock_substitution",
                        "period": period,
                        "time": t,
                        "event_ids": [r["game_play_number"] for r in rr],
                    }
                )
            nodes.append(
                {
                    "time": t,
                    "states": set(edges),
                    "edge": dict(edges),
                    "break": broken,
                    "event_ids": [r["game_play_number"] for r in rr],
                    "inferred_transition": inferred,
                }
            )
            if ins or outs or broken:
                last_sub_time = t
        # Future observations constrain earlier candidates only across supported
        # transitions. Resets cut the graph, so evidence cannot cross a gap.
        for j in range(len(nodes) - 1, 0, -1):
            node = nodes[j]
            if not node["break"]:
                prior = (
                    set().union(*(node["edge"][s] for s in node["states"]))
                    if node["states"]
                    else set()
                )
                nodes[j - 1]["states"] &= prior
        for j, node in enumerate(nodes):
            start = node["time"]
            end = nodes[j + 1]["time"] if j + 1 < len(nodes) else length
            if end <= start:
                continue
            states = node["states"]
            blocked = period in invalid_sub_periods or any(
                start < hi and end > lo for lo, hi in quarantine
            )
            possibilities = set(candidates() or []) if blocked else states
            if not possibilities:
                certain = 0
                possible = universe
            else:
                certain = universe
                possible = 0
                for s in possibilities:
                    certain &= s
                    possible |= s
            unique = not blocked and len(states) == 1
            chosen = next(iter(states)) if unique else None
            intervals.append(
                {
                    "team": team,
                    "period": period,
                    "start_seconds": start,
                    "end_seconds": end,
                    "duration_seconds": end - start,
                    "player_ids": ids(chosen) if chosen is not None else None,
                    "candidate_count": len(states),
                    "certain_player_ids": ids(certain),
                    "possible_player_ids": ids(possible),
                    "lineup_unique": unique,
                    "quarantined": blocked,
                    "identity_complete": unique
                    and all(identity.players[p]["box_player"] for p in ids(chosen)),
                    "event_ids": node["event_ids"],
                    "retrospective_future_evidence": True,
                    "start_transition_inferred": node.get("inferred_transition", False),
                }
            )
        diagnostics.append(
            {
                "period": period,
                "starting_candidates": len(nodes[0]["states"]),
                "initial_anchor": "box_starters"
                if period == 1 and starters.bit_count() == 5
                else "event_and_substitution_constraints",
                "quarantines": [list(x) for x in quarantine],
            }
        )
    # Aggregate lower/upper exposure per player. Unknown stretches remain unknown;
    # they never become zero minutes or a convenient best-fit lineup.
    minute_rows = []
    for pid in players:
        lo = sum(
            s["duration_seconds"] for s in intervals if pid in s["certain_player_ids"]
        )
        hi = sum(
            s["duration_seconds"] for s in intervals if pid in s["possible_player_ids"]
        )
        runs = 0
        previous = False
        previous_period = None
        for interval in intervals:
            present = pid in interval["certain_player_ids"]
            if present and (not previous or interval["period"] != previous_period):
                runs += 1
            previous = present
            previous_period = interval["period"]
        minute_rows.append(
            {
                **identity.players[pid],
                "lower_seconds": lo,
                "upper_seconds": hi,
                "identified_stint_count": runs,
                "identified_seconds": sum(
                    s["duration_seconds"]
                    for s in intervals
                    if s["lineup_unique"] and pid in s["player_ids"]
                ),
            }
        )
    return {
        "available": True,
        "team": team,
        "players": minute_rows,
        "intervals": intervals,
        "issues": issues,
        "periods": diagnostics,
        "identity_match_counts": dict(identity.match_methods),
        "unmapped_names": identity.unresolved,
        "provider_lineups_used_as_constraints": False,
        "box_minutes_used_as_constraints": False,
    }
