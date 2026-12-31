"""Causal clock-group replay from NCAA facts. No possession/intent labels.

Full-game scoring is used for retrospective eligibility and labels only. State
construction never receives outcomes, repaired possession paths, or future rows.
"""
from common import *
from rules import *
from collections import defaultdict, Counter
import re, duckdb

FG = {"Three Point Jumper", "Two Point Jumper", "Layup", "Dunk", "Hook", "Tip In"}
EP_FIELDS = [
    "season",
    "period",
    "remaining",
    "lead",
    "shot_clock",
    "duration",
    "action",
    "ppp",
    "pace",
    "made",
    "and_one",
    "inbound_running",
]
SHOT_FIELDS = [
    "season",
    "period",
    "remaining",
    "lead",
    "value",
    "made",
    "ppp",
    "and_one",
]


def clock(v):
    try:
        m, s = str(v).split(":")
        x = int(m) * 60 + float(s)
        return x if int(m) >= 0 and 0 <= float(s) < 60 else None
    except (ValueError, TypeError):
        return None


def foul_info(text):
    t = text.lower().replace(" ", "")
    award = re.search(r"(\d)freethrow", t)
    special = "technical" in t or "flagrant" in t or "contactdeadball" in t
    kind = (
        "offensive"
        if "offensive" in t or "offballoffense" in t
        else "shooting"
        if "shooting" in t
        else "common"
    )
    if special:
        kind = "retained" if "flagrant" in t or "contactdeadball" in t else "technical"
    attempts = int(award[1]) if award else None
    if kind == "technical" and attempts is None:
        attempts = 1 if "classb" in t or "administrative" in t else 2
    if kind == "retained" and attempts is None:
        attempts = 2
    return dict(
        kind=kind,
        attempts=attempts,
        one="oneandone" in t,
        counts=not ("classb" in t or "administrative" in t),
        special=special,
    )


def normalized(row, reverse=False):
    teams = [row["home"], row["away"]]
    if reverse:
        teams.reverse()
    side = teams.index(row["event_team"]) if row["event_team"] in teams else None
    txt = row["event_description"] or ""
    kind = row["event_type"]
    result = row["event_result"]
    v = row["shot_value"]
    if result not in ["made", "missed"]:
        result = (
            "missed"
            if re.search(r"\bmissed\b", txt.lower())
            else "made"
            if re.search(r"\bmade\b", txt.lower())
            else None
        )
    n = re.search(r"free\s*throw\s+(\d)of(\d)", txt.lower())
    return dict(
        id=row["game_play_number"],
        period=int(row["period"]),
        remaining=clock(row["clock"]),
        kind=kind,
        side=side,
        text=txt,
        result=result,
        value=v,
        points=int(v)
        if kind in FG | {"Free Throw"} and result == "made" and v in [1, 2, 3]
        else 0,
        attempt=int(n[1]) if n else None,
        attempts=int(n[2]) if n else None,
        player=str(
            row.get("player_1_id")
            or (str(side) + ":" + txt.split(",")[0].strip().lower())
        ),
        foul=foul_info(txt) if kind == "Commits Foul" else None,
    )


class Prefix:
    def __init__(self, season):
        self.season = season
        self.period = 0
        self.remaining = 1200.0
        self.score = [0, 0]
        self.fouls = [0, 0]
        self.foul_uncertain = [False, False]
        self.owner = None
        self.sc = 30.0
        self.phase = "live"
        self.running = True
        self.arrow = None
        self.pending = None
        self.shot_uncertain = False
        self.last = None
        self.miss = None
        self.sc_options = [30.0]
        self.stats = np.zeros((2, 6), dtype=int)  # FGA, FTA, OREB, TO, FTM, points
        self.counts = Counter()
        self.anchor = None

    def start_period(self, p):
        if p != self.period:
            if p <= 2:
                self.fouls = [0, 0]
                self.foul_uncertain = [False, False]
            self.period = p
            self.owner = None
            self.pending = None
            self.anchor = None
            self.miss = None
            self.remaining = 1200.0 if p <= 2 else 300.0
            self.phase = "live"
            self.last = None

    def state(self):
        if self.owner not in [0, 1]:
            return None
        return dict(
            period=self.period,
            remaining=self.remaining,
            score=list(self.score),
            possession=self.owner,
            shot_clock=float(max(0, min(30, self.sc))),
            team_fouls=list(self.fouls),
            phase=self.phase,
            arrow=self.arrow if self.arrow is not None else 0,
            timeouts=[3, 3],
            clock_running=bool(self.running),
            pending_ft=dict(self.pending) if self.pending else None,
            season=self.season,
            shot_clock_uncertain=self.shot_uncertain,
            arrow_uncertain=self.arrow is None,
            shot_clock_options=list(self.sc_options)
            if self.shot_uncertain
            else [float(self.sc)],
            bonus_uncertain=any(self.foul_uncertain),
            observed_box=self.stats.tolist(),
        )

    def consume(self, group):
        """Return prior-to-FT snapshots and a terminal anchor after one known group."""
        p = group[0]["period"]
        r = group[0]["remaining"]
        self.start_period(p)
        if r is None or not 0 <= r <= (1200 if p <= 2 else 300):
            self.owner = None
            self.anchor = None
            self.counts["bad_clock"] += 1
            return [], None
        dt = self.remaining - r
        if dt < 0:
            self.owner = None
            self.anchor = None
            self.counts["clock_regression"] += 1
        if self.owner is not None and self.phase in ["live", "inbound"]:
            self.sc = max(0.0, self.sc - max(0, dt))
            self.sc_options = [max(0.0, v - max(0, dt)) for v in self.sc_options]
        self.remaining = r
        prior = self.anchor
        live = [e for e in group if e["kind"] in FG | {"Turnover", "Commits Foul"}]
        shots = [e for e in group if e["kind"] in FG]
        fouls = [e for e in group if e["kind"] == "Commits Foul"]
        # Only an unambiguous terminal decision can train a waiting-time hazard.
        action = None
        actor = None
        made = 0
        andone = False
        if len(shots) == 1 and len([x for x in live if x["kind"] == "Turnover"]) == 0:
            e = shots[0]
            actor = e["side"]
            made = int(e["result"] == "made")
            action = SHOT3 if e["value"] == 3 else SHOT2
            andone = (
                made
                and len(fouls) == 1
                and fouls[0]["foul"]["kind"] == "shooting"
                and fouls[0]["foul"]["attempts"] == 1
            )
            if fouls and not andone:
                action = None
        elif len(live) == 1:
            e = live[0]
            if e["kind"] == "Turnover":
                action = TURNOVER
                actor = e["side"]
            else:
                f = e["foul"]
                actor = 1 - e["side"] if e["side"] in [0, 1] else None
                if f["kind"] == "common":
                    action = COMMON
                elif f["kind"] == "shooting" and f["attempts"] in [2, 3]:
                    action = SHOOT2 if f["attempts"] == 2 else SHOOT3
                elif f["kind"] == "offensive":
                    action = OFFENSIVE
                    actor = e["side"]
        episode = None
        if prior and action is not None and actor in [0, 1] and p == prior["period"]:
            window = "late" if p >= 2 and prior["remaining"] <= 120 else "other"
            self.counts[
                "next_actor_"
                + window
                + ("_agrees" if actor == prior["possession"] else "_disagrees")
            ] += 1
        if (
            prior
            and action is not None
            and actor == prior["possession"]
            and p == prior["period"]
        ):
            duration = prior["remaining"] - r
            inbound = prior["phase"] == "inbound" and prior["clock_running"]
            corrected = duration - (1.5 if inbound else 0)
            if (
                0.3 <= corrected <= prior["shot_clock"] + 1.5
                and not prior["shot_clock_uncertain"]
            ):
                episode = dict(
                    state=prior,
                    duration=max(0.3, corrected),
                    action=action,
                    made=made,
                    and_one=bool(andone),
                    inbound_running=inbound,
                )
            else:
                self.counts["unusable_transition_duration"] += 1
        if live:
            self.anchor = None
        pending_states = []
        # Score each primitive exactly once, independently of state acceptance.
        for e in group:
            side = e["side"]
            kind = e["kind"]
            f = e["foul"]
            if side is None:
                if kind in FG | {"Free Throw", "Commits Foul", "Turnover"}:
                    self.owner = None
                    self.anchor = None
                    self.counts["unknown_actor"] += 1
                continue
            if kind == "Commits Foul":
                if f["counts"]:
                    self.fouls[side] += 1
                if f["kind"] == "offensive":
                    self.owner = 1 - side
                    self.sc = 30.0
                    self.phase = "inbound"
                    self.running = False
                    self.shot_uncertain = True  # throw-in court location unobserved
                    self.sc_options = [20.0, 30.0]
                elif (
                    f["kind"] in ["shooting", "technical", "retained"]
                    or f["one"]
                    or f["attempts"]
                    or self.fouls[side] >= 7
                ):
                    n = f["attempts"] or (2 if f["kind"] != "shooting" else None)
                    one = f["one"] or (
                        f["kind"] == "common" and 7 <= self.fouls[side] < 10
                    )
                    if n is None:
                        self.owner = None
                        self.counts["unknown_ft_award"] += 1
                        continue
                    if f["one"] and not 7 <= self.fouls[side] < 10:
                        self.foul_uncertain[side] = True
                    if f["kind"] == "common" and n == 2 and self.fouls[side] < 7:
                        self.foul_uncertain[side] = True
                    post = -1
                    if f["kind"] == "technical":
                        post = self.owner
                    if f["kind"] == "retained":
                        post = 1 - side
                    if post is None:
                        self.owner = None
                        self.counts["unknown_technical_resumption"] += 1
                        continue
                    if self.pending:
                        self.owner = None
                        self.pending = None
                        self.counts["compound_ft_sequence"] += 1
                        continue
                    self.pending = dict(
                        team=1 - side,
                        remaining=n,
                        one_and_one=one,
                        post_owner=post,
                        post_shot_clock=max(20, self.sc)
                        if post == self.owner
                        else 20.0,
                        expected_attempt=1,
                        player=None,
                        total=n,
                    )
                    self.owner = post if f["kind"] == "technical" else 1 - side
                    self.phase = "free_throw"
                    self.running = False
                    self.shot_uncertain = False
                else:
                    # Frontcourt location is not supplied by the archive.
                    self.owner = 1 - side
                    self.sc = max(20.0, self.sc)
                    self.phase = "inbound"
                    self.running = False
                    self.shot_uncertain = True
                    self.sc_options = sorted(set([self.sc, 30.0]))
            elif kind == "Free Throw":
                f = self.pending
                if (
                    f
                    and f["team"] == side
                    and e["attempt"] == f["expected_attempt"]
                    and (f["player"] in [None, e["player"]])
                ):
                    f["player"] = e["player"]
                    before = self.state()
                    if before:
                        before["shooter"] = e["player"]
                        before["anchor_id"] = e["id"]
                        before["snapshot_kind"] = "pending_ft"
                        pending_states.append(before)
                    f["remaining"] -= 1
                    f["expected_attempt"] += 1
                    if f["one_and_one"] and e["result"] == "missed":
                        f["remaining"] = 0
                    f["one_and_one"] = False
                    if f["remaining"] == 0:
                        if f["post_owner"] >= 0:
                            self.owner = f["post_owner"]
                            self.sc = f["post_shot_clock"]
                            self.phase = "inbound"
                            self.running = False
                            self.miss = None
                        elif e["result"] == "made":
                            self.owner = 1 - side
                            self.sc = 30.0
                            self.phase = "inbound"
                            self.running = False
                            self.miss = None
                        else:
                            self.owner = None
                            self.miss = (side, r, True, "ft")
                            self.phase = "rebound"
                        self.pending = None
                        self.shot_uncertain = False
                else:
                    self.counts["ft_without_causal_award"] += 1
                    self.pending = None
                    self.anchor = None
                    # The explicit last attempt establishes subsequent control,
                    # even when the earlier award was unavailable in the prefix.
                    if (
                        e["attempt"] is not None
                        and e["attempt"] == e["attempts"]
                        and e["result"] == "made"
                    ):
                        self.owner = 1 - side
                        self.sc = 30.0
                        self.phase = "inbound"
                        self.running = False
                        self.shot_uncertain = False
                        self.miss = None
                    elif e["result"] == "missed":
                        self.owner = None
                        self.miss = (side, r, True, "ft")
                        self.phase = "rebound"
                    else:
                        self.owner = None
                self.stats[side, 1] += 1
                self.stats[side, 4] += int(e["result"] == "made")
            elif kind in FG:
                self.stats[side, 0] += 1
                self.pending = None
                if e["result"] == "made":
                    self.owner = 1 - side
                    self.sc = 30.0
                    self.phase = "inbound"
                    self.running = not (p >= 2 and r < 60)
                    self.miss = None
                    self.shot_uncertain = False
                elif e["result"] == "missed":
                    self.owner = None
                    self.miss = (side, r, "blocked" not in e["text"].lower(), "fg")
                    self.phase = "rebound"
                else:
                    self.owner = None
            elif kind == "Turnover":
                self.stats[side, 3] += 1
                self.pending = None
                self.miss = None
                self.owner = 1 - side
                self.sc = 30.0
                self.phase = "inbound"
                self.running = False
                self.shot_uncertain = True
                self.sc_options = [20.0, 30.0]
                if "steal" in e["text"].lower() or "badpass" in e["text"].lower():
                    self.phase = "live"
                    self.running = True
                    self.shot_uncertain = False
            elif kind in ["Defensive Rebound", "Offensive Rebound"]:
                if kind == "Offensive Rebound":
                    self.stats[side, 2] += 1
                self.pending = None
                self.owner = side
                self.phase = "live"
                self.running = True
                old_clock = self.sc
                self.sc = 30.0 if kind == "Defensive Rebound" else 20.0
                self.shot_uncertain = kind == "Offensive Rebound" and not (
                    self.miss and self.miss[3] == "ft"
                )
                self.sc_options = (
                    sorted(set([max(0.0, min(30.0, old_clock)), 20.0, 30.0]))
                    if self.shot_uncertain
                    else [self.sc]
                )
                # Rebound rates use only a preceding known miss, not a future shot.
                self.last_rebound = (self.miss, side, r) if self.miss else None
                self.miss = None
            elif kind == "won Jumpball":
                self.owner = side
                self.arrow = 1 - side
                self.sc = 30.0
                self.phase = "live"
                self.running = True
                self.shot_uncertain = False
            elif kind.startswith("Jumpball ("):
                if self.arrow is not None:
                    self.owner = self.arrow
                    self.arrow = 1 - self.arrow
                    self.phase = "inbound"
                    self.running = False
                    self.shot_uncertain = True
                else:
                    self.owner = None
            elif "Timeout" in kind or "timeout" in kind.lower():
                self.running = False
                if self.phase == "live":
                    self.phase = "inbound"
            if e["points"]:
                self.score[side] += e["points"]
                self.stats[side, 5] += e["points"]
        if (
            self.owner in [0, 1]
            and self.phase in ["live", "inbound"]
            and not self.pending
        ):
            out = self.state()
            out["anchor_id"] = group[-1]["id"]
            out["snapshot_kind"] = "anchor"
            # A group of substitutions/assists must not reset the action clock.
            if any(
                e["kind"]
                in FG
                | {
                    "Free Throw",
                    "Turnover",
                    "Defensive Rebound",
                    "Offensive Rebound",
                    "Commits Foul",
                    "won Jumpball",
                }
                for e in group
            ):
                self.anchor = out
                pending_states.append(out)
        self.last = r
        return pending_states, episode


def groups(rows, reverse):
    group = []
    key = None
    for row in rows:
        e = normalized(row, reverse)
        k = (e["period"], e["remaining"])
        if group and k != key:
            yield group
            group = []
        group.append(e)
        key = k
    if group:
        yield group


def stream(c, sql):
    q = c.execute(sql)
    names = [v[0] for v in q.description]
    prev = None
    out = []
    while True:
        batch = q.fetchmany(20000)
        if not batch:
            break
        for values in batch:
            d = dict(zip(names, values))
            gid = str(d.pop("gid"))
            if prev is not None and prev != gid:
                yield prev, out
                out = []
            prev = gid
            out.append(d)
    if prev is not None:
        yield prev, out


def select_snapshots(candidates, gid):
    rng = np.random.default_rng(int(gid) ^ 20261231)
    selected = []
    for lo, hi in [(0, 15), (15, 30), (30, 60), (60, 120), (120, 300), (300, 1200)]:
        pool = [
            s
            for s in candidates
            if s["period"] == 2
            and lo < s["remaining"] <= hi
            and s["snapshot_kind"] == "anchor"
        ]
        if pool:
            selected.append(pool[int(rng.integers(len(pool)))])
    for label in ["pending_ft", "overtime"]:
        pool = (
            [
                s
                for s in candidates
                if (
                    s["snapshot_kind"] == "pending_ft"
                    and s["period"] == 2
                    and s["remaining"] <= 120
                )
                if label == "pending_ft"
            ]
            if label == "pending_ft"
            else [s for s in candidates if s["period"] > 2 and s["remaining"] > 0]
        )
        if pool:
            selected.append(pool[int(rng.integers(len(pool)))])
    return selected


def espn_prefix(rows, home, away):
    events = []
    for row in rows:
        if not row["scoring_play"]:
            continue
        r = clock(row["clock_display_value"])
        p = row["period_number"]
        v = row["score_value"]
        text = (row["text"] or "").lower()
        if v == 0 and "made" in text and "missed" not in text:
            if "free throw" in text:
                v = 1
            elif re.search(r"(three[ -]point|3[ -]point)", text):
                v = 3
            elif any(
                k in text
                for k in [
                    "jumper",
                    "jump shot",
                    "layup",
                    "hook shot",
                    "dunk",
                    "tip shot",
                    "tip-in",
                ]
            ):
                v = 2
        if r is None or row["team_id"] not in [home, away] or v not in [1, 2, 3]:
            return None
        events.append((p, r, [home, away].index(row["team_id"]), v))

    def score(p, r, inclusive):
        out = [0, 0]
        for ep, er, side, v in events:
            if ep < p or (ep == p and (er > r or (inclusive and er == r))):
                out[side] += v
        return out

    return score


def main():
    prior = priors()
    files = read(ROOT / "data/bulk/manifest.json")["files"]
    episodes = []
    shots = []
    ft = []
    reb = []
    snapshots = []
    audit = Counter()
    meta = duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True)
    md = {
        str(gid): (reverse, hs, as_)
        for gid, reverse, hs, as_ in meta.execute(
            "select game_id,source_home_away_reversed,home_period_scores,away_period_scores from games"
        ).fetchall()
    }
    # The archived combined model starts in 2025. The earlier training season
    # uses a fixed, outcome-independent league prior, not backfilled forecasts.
    q = meta.execute(
        "select game_id,season,start_time_utc,home_team_id,away_team_id,home_score,away_score,home_regulation_score,away_regulation_score,status_period from games where season=2024 and pace_tier in ('strict','estimated') and score_labels_usable and home_conference_id is not null and away_conference_id is not null"
    )
    for gid, season, date, home, away, hs, ass, hr, ar, period in q.fetchall():
        prior[gid] = dict(
            game_id=gid,
            season=season,
            day=int(date.timestamp() // 86400),
            home_id=int(home),
            away_id=int(away),
            home_score=hs,
            away_score=ass,
            points=[hr, ar],
            status_period=period,
            pace_prior=70.0,
            ppp_prior=[1.05, 1.05],
            mean_prior=[73.5, 73.5],
            cov_prior=[[100.0, 0.0], [0.0, 100.0]],
            prior_source="fixed league prior for transition training only",
        )
    meta.close()
    for season in [2024, 2025, 2026]:
        c = duckdb.connect(config={"threads": 2})
        path = ROOT / next(
            f["path"]
            for f in files
            if f["dataset"] == "ncaa_pbp" and f["season"] == season
        )
        c.read_parquet(str(path)).create_view("src")
        ce = duckdb.connect(config={"threads": 2})
        pe = ROOT / next(
            f["path"]
            for f in files
            if f["dataset"] == "espn_pbp" and f["season"] == season
        )
        ce.read_parquet(str(pe)).create_view("src")
        es = iter(
            stream(
                ce,
                "select cast(game_id as varchar) gid,period_number,clock_display_value,team_id,scoring_play,score_value,text from src order by cast(game_id as varchar),game_play_number",
            )
        )
        current = next(es, None)
        sql = "select cast(espn_game_id as varchar) gid, game_play_number, period,clock,home,away,event_team,event_type,event_description,event_result,shot_value,player_1_id from src order by cast(espn_game_id as varchar),game_play_number"
        for gid, rows in stream(c, sql):
            if gid not in prior or gid not in md:
                continue
            g = prior[gid]
            reverse, hs, ass = md[gid]
            audit[f"{season}_games"] += 1
            while current and current[0] < gid:
                current = next(es, None)
            cross = (
                espn_prefix(current[1], g["home_id"], g["away_id"])
                if current and current[0] == gid
                else None
            )
            machine = Prefix(season)
            candidates = []
            ge = []
            gs = []
            gf = []
            gr = []
            periodpoints = defaultdict(lambda: [0, 0])
            bad = set()
            for group in groups(rows, reverse):
                before = machine.state()
                group_start = list(machine.score)
                if machine.anchor and group[0]["period"] != machine.period:
                    s = machine.anchor
                    o = s["possession"]
                    duration = min(s["remaining"], s["shot_clock"])
                    if duration > 0 and not s["shot_clock_uncertain"]:
                        ge.append(
                            [
                                season,
                                s["period"],
                                s["remaining"],
                                s["score"][o] - s["score"][1 - o],
                                s["shot_clock"],
                                duration,
                                -1,
                                g["ppp_prior"][o],
                                g["pace_prior"],
                                0,
                                0,
                                0,
                            ]
                        )
                for e in group:
                    if e["side"] is not None:
                        periodpoints[e["period"]][e["side"]] += e["points"]
                    elif e["points"]:
                        bad.add(e["period"])
                    if "wrongbasket" in e["text"].lower():
                        bad.add(e["period"])
                    if (
                        e["kind"] in FG
                        and e["side"] in [0, 1]
                        and e["result"] in ["made", "missed"]
                        and e["remaining"] is not None
                    ):
                        lead = machine.score[e["side"]] - machine.score[1 - e["side"]]
                        andone = any(
                            x["foul"]
                            and x["foul"]["kind"] == "shooting"
                            and x["foul"]["attempts"] == 1
                            for x in group
                        )
                        gs.append(
                            [
                                season,
                                e["period"],
                                e["remaining"],
                                lead,
                                e["value"],
                                int(e["result"] == "made"),
                                g["ppp_prior"][e["side"]],
                                int(andone),
                            ]
                        )
                    if (
                        e["kind"] == "Free Throw"
                        and e["side"] in [0, 1]
                        and e["result"] in ["made", "missed"]
                    ):
                        gf.append(
                            dict(
                                season=season,
                                day=g["day"],
                                player=str([g["home_id"], g["away_id"]][e["side"]])
                                + ":"
                                + e["player"],
                                made=int(e["result"] == "made"),
                            )
                        )
                found, ep = machine.consume(group)
                if ep:
                    s = ep["state"]
                    o = s["possession"]
                    ge.append(
                        [
                            season,
                            s["period"],
                            s["remaining"],
                            s["score"][o] - s["score"][1 - o],
                            s["shot_clock"],
                            ep["duration"],
                            ep["action"],
                            g["ppp_prior"][o],
                            g["pace_prior"],
                            ep["made"],
                            int(ep["and_one"]),
                            int(ep["inbound_running"]),
                        ]
                    )
                rr = getattr(machine, "last_rebound", None)
                if rr:
                    miss, side, r = rr
                    if miss and 0 <= miss[1] - r <= 8:
                        gr.append(
                            [
                                season,
                                int(side == miss[0]),
                                miss[1] - r,
                                int(miss[3] == "ft"),
                            ]
                        )
                    machine.last_rebound = None
                for s in found:
                    expected = (
                        cross(
                            s["period"], s["remaining"], s["snapshot_kind"] == "anchor"
                        )
                        if cross
                        else None
                    )
                    observed = (
                        s["score"] if s["snapshot_kind"] == "anchor" else group_start
                    )
                    if expected != observed:
                        audit["cross_source_snapshot_disagreement"] += 1
                        continue
                    s["score_crosschecked"] = True
                    s.update(
                        game_id=gid,
                        season=season,
                        day=g["day"],
                        pace_prior=g["pace_prior"],
                        ppp_prior=g["ppp_prior"],
                        team_ids=[g["home_id"], g["away_id"]],
                    )
                    if s.get("shooter"):
                        s["shooter"] = (
                            str([g["home_id"], g["away_id"]][s["pending_ft"]["team"]])
                            + ":"
                            + s["shooter"]
                        )
                    candidates.append(s)
            if machine.anchor:
                s = machine.anchor
                o = s["possession"]
                duration = min(s["remaining"], s["shot_clock"])
                if duration > 0 and not s["shot_clock_uncertain"]:
                    ge.append(
                        [
                            season,
                            s["period"],
                            s["remaining"],
                            s["score"][o] - s["score"][1 - o],
                            s["shot_clock"],
                            duration,
                            -1,
                            g["ppp_prior"][o],
                            g["pace_prior"],
                            0,
                            0,
                            0,
                        ]
                    )
            audit.update(machine.counts)
            for p in periodpoints:
                if (
                    p > len(hs or [])
                    or p > len(ass or [])
                    or periodpoints[p] != [hs[p - 1], ass[p - 1]]
                ):
                    bad.add(p)
            # Whole-game final score defines the label, never a state feature.
            # A later corrupted event must not erase an earlier cross-checked
            # state. Official final labels are independent of that later gap.
            candidates = [
                s
                for s in candidates
                if s["remaining"] > 0
                and all(
                    a <= b
                    for a, b in zip(s["score"], [g["home_score"], g["away_score"]])
                )
            ]
            audit[f"{season}_candidate_states"] += len(candidates)
            keep = select_snapshots(candidates, gid)
            for s in keep:
                s["actual_reg"] = g["points"]
                s["actual_final"] = [g["home_score"], g["away_score"]]
                s["actual_ot"] = int(g["status_period"] > 2)
                s["mean_prior"] = g["mean_prior"]
                s["cov_prior"] = g["cov_prior"]
            snapshots.extend(keep)
            audit[f"{season}_selected_states"] += len(keep)
            audit[f"{season}_games_with_states"] += int(bool(keep))
            audit["bad_scoring_periods"] += len(bad)
            episodes.extend(e for e in ge if int(e[1]) not in bad)
            shots.extend(e for e in gs if int(e[1]) not in bad)
            ft.extend(gf)
            reb.extend(gr)
        c.close()
        ce.close()
        print(
            season, "episodes", len(episodes), "snapshots", len(snapshots), flush=True
        )
    np.savez_compressed(
        DATA / "training_rows.npz",
        episodes=np.asarray(episodes, float),
        shots=np.asarray(shots, float),
        rebounds=np.asarray(reb, float),
    )
    write(DATA / "snapshots.json", snapshots)
    write(DATA / "free_throws.json", ft)
    write(
        RESULTS / "replay_audit.json",
        {
            "created_at_utc": now(),
            "counts": dict(audit),
            "episode_fields": EP_FIELDS,
            "shot_fields": SHOT_FIELDS,
            "snapshots_sha256": sha(DATA / "snapshots.json"),
            "training_rows_sha256": sha(DATA / "training_rows.npz"),
            "causal_scope": "NCAA raw primitive prefixes, same-clock atomic anchors; pending FT prefixes use only earlier numbered attempts and explicit observed awards. Archived timestamps are not a latency certificate.",
            "source_manifest_sha256": sha(ROOT / "data/bulk/manifest.json"),
        },
    )
    print(dict(audit), flush=True)


if __name__ == "__main__":
    main()
