"""NCAA men's legal state transitions shared by replay tests and Monte Carlo.

Numeric arrays are an implementation detail; use LiveState at the public boundary.
All transition arguments are observed events or simulated events, never future facts.
"""
from dataclasses import dataclass, field, asdict
import numpy as np
from numba import njit

# Scores, fouls and statistics are home (0), away (1).
(
    P,
    R,
    H,
    A,
    O,
    SC,
    FH,
    FA,
    AR,
    PH,
    FTN,
    FTONE,
    FTTEAM,
    FTPROB,
    POSTO,
    POSTSC,
    POSTPH,
    RUN,
    MISS,
    RIM,
    TOH,
    TOA,
    NH,
    NA,
    FTH,
    FTA,
    FGH,
    FGA,
    OTH,
) = range(29)
TIPONLY = 29
SIZE = 30
LIVE, INBOUND, FREE_THROW, REBOUND, FINAL = range(5)
SHOT2, SHOT3, TURNOVER, COMMON, SHOOT2, SHOOT3, OFFENSIVE, HELD = range(8)


@njit(cache=True)
def change_owner(s, owner, phase=LIVE, shot_clock=30.0):
    old = int(s[O])
    if old in (0, 1) and old != owner:
        s[NH + old] += 1
    s[O] = owner
    s[SC] = shot_clock
    s[PH] = phase
    s[TIPONLY] = 0


@njit(cache=True)
def award_ft(
    s,
    team,
    attempts,
    one_and_one=False,
    post_owner=-1,
    post_clock=30.0,
    post_phase=INBOUND,
    probability=0.72,
):
    s[FTTEAM] = team
    s[FTN] = attempts
    s[FTONE] = one_and_one
    s[FTPROB] = probability
    s[POSTO] = post_owner
    s[POSTSC] = post_clock
    s[POSTPH] = post_phase
    s[PH] = FREE_THROW
    s[RUN] = 0


@njit(cache=True)
def free_throw(s, made):
    t = int(s[FTTEAM])
    s[FTH + t] += 1
    if made:
        s[H + t] += 1
    s[FTN] -= 1
    if s[FTONE] and not made:
        s[FTN] = 0
    s[FTONE] = 0
    if s[FTN] > 0:
        return
    if s[POSTO] >= 0:  # retained ball or point-of-interruption penalty
        change_owner(s, int(s[POSTO]), int(s[POSTPH]), s[POSTSC])
        s[RUN] = 0
    elif made:
        change_owner(s, 1 - t, INBOUND)
        s[RUN] = 0
    else:
        s[PH] = REBOUND
        s[MISS] = t
        s[RIM] = 1
        s[RUN] = 0


@njit(cache=True)
def rebound(s, team, frontcourt=True):
    offense = int(s[MISS])
    if team != offense:
        change_owner(s, team, LIVE, 30.0)
    else:
        # A missed FT that remains live counts as rim contact for this reset.
        reset = (20.0 if frontcourt else 30.0) if s[RIM] else max(0.0, s[SC])
        change_owner(s, team, LIVE, reset)
    s[RUN] = 1


@njit(cache=True)
def shot(s, value, made, rim=True, and_one=False, ft_probability=0.72):
    t = int(s[O])
    s[FGH + t] += 1
    if made:
        s[H + t] += value
        if and_one:
            s[FH + 1 - t] += 1
            award_ft(s, t, 1, False, -1, 30, INBOUND, ft_probability)
        else:
            change_owner(s, 1 - t, INBOUND)
            s[RUN] = not (s[P] >= 2 and s[R] < 60)
    else:
        s[PH] = REBOUND
        s[MISS] = t
        s[RIM] = rim
        s[RUN] = 1


@njit(cache=True)
def foul(s, offender, kind=COMMON, value=2, frontcourt=True, probability=0.72):
    offense = int(s[O])
    defense = 1 - offense
    s[FH + offender] += 1
    if kind == OFFENSIVE:
        change_owner(s, 1 - offender, INBOUND, 20.0 if frontcourt else 30.0)
        s[RUN] = 0
    elif kind in (SHOOT2, SHOOT3):
        award_ft(s, 1 - offender, value, False, -1, 30, INBOUND, probability)
    elif s[FH + offender] >= 7:
        award_ft(
            s, 1 - offender, 2, s[FH + offender] < 10, -1, 30, INBOUND, probability
        )
    else:
        s[SC] = max(20.0, s[SC]) if frontcourt else 30.0
        s[PH] = INBOUND
        s[RUN] = 0


@njit(cache=True)
def special_foul(
    s, offender, attempts, counts_for_bonus, retained, probability=0.72, frontcourt=True
):
    # Explicit penalty facts distinguish technical from flagrant/contact-deadball.
    if s[PH] == FREE_THROW:
        raise ValueError(
            "Use an explicit ordered penalty queue for an interrupted FT trip"
        )
    if counts_for_bonus:
        s[FH + offender] += 1
    owner = int(s[O])
    clock = s[SC]
    if retained:
        owner = 1 - offender
        clock = (
            max(20.0, clock)
            if owner == s[O] and frontcourt
            else (20.0 if frontcourt else 30.0)
        )
    elif offender != owner:
        clock = max(20.0, clock) if frontcourt else 30.0
    award_ft(s, 1 - offender, attempts, False, owner, clock, INBOUND, probability)


@njit(cache=True)
def held_ball(s, frontcourt=True):
    team = int(s[AR])
    old = int(s[O])
    s[AR] = 1 - team
    reset = s[SC] if old == team else (20.0 if frontcourt else 30.0)
    change_owner(s, team, INBOUND, reset)
    s[RUN] = 0


@njit(cache=True)
def timeout(s, team):
    if s[TOH + team] <= 0:
        raise ValueError("No timeout remaining")
    s[TOH + team] -= 1
    s[RUN] = 0
    if s[PH] == LIVE:
        s[PH] = INBOUND


@njit(cache=True)
def end_period(s, jump_winner=0):
    if s[PH] == FREE_THROW and s[FTN] > 0:
        return
    if s[P] == 1:
        s[P] = 2
        s[R] = 1200
        s[FH] = 0
        s[FA] = 0
        owner = int(s[AR])
        s[AR] = 1 - owner
        change_owner(s, owner, INBOUND)
        s[RUN] = 0
        # At most three unused regulation timeouts carry to the second half.
        s[TOH] = min(3, s[TOH])
        s[TOA] = min(3, s[TOA])
    elif s[H] == s[A]:
        s[P] += 1
        s[R] = 300
        s[OTH] += 1
        change_owner(s, jump_winner, LIVE)
        s[AR] = 1 - jump_winner
        s[TOH] += 1
        s[TOA] += 1
        s[RUN] = 1
        # Team fouls carry from the second half through every overtime.
    else:
        s[R] = 0
        s[PH] = FINAL


@dataclass
class LiveState:
    period: int
    remaining: float
    score: list
    possession: int
    shot_clock: float
    team_fouls: list
    phase: str = "live"
    arrow: int = 0
    timeouts: list = field(default_factory=lambda: [3, 3])
    clock_running: bool = True
    pending_ft: dict | None = None
    rebound_offense: int | None = None
    rim_contact: bool = True
    season: int = 2026

    def array(self):
        if self.season not in [2024, 2025, 2026, 2027]:
            raise ValueError("Unsupported rules season")
        if type(self.period) is not int or self.period < 1:
            raise ValueError("Invalid period")
        if not np.isfinite(self.remaining) or not 0 <= self.remaining <= (
            1200 if self.period <= 2 else 300
        ):
            raise ValueError("Invalid game clock")
        if self.possession not in [0, 1] or self.arrow not in [0, 1]:
            raise ValueError(
                "Resolve possession/arrow explicitly or supply weighted state hypotheses"
            )
        if not np.isfinite(self.shot_clock) or not 0 <= self.shot_clock <= 30:
            raise ValueError("Invalid shot clock")
        for pair in [self.score, self.team_fouls, self.timeouts]:
            if len(pair) != 2 or any(
                not np.isfinite(v) or v < 0 or int(v) != v for v in pair
            ):
                raise ValueError(
                    "Scores, fouls and timeouts must be nonnegative integer pairs"
                )
        phases = {
            "live": LIVE,
            "inbound": INBOUND,
            "free_throw": FREE_THROW,
            "rebound": REBOUND,
            "final": FINAL,
        }
        if self.phase not in phases:
            raise ValueError("Invalid phase")
        s = np.zeros(SIZE, dtype=float)
        s[P] = self.period
        s[R] = self.remaining
        s[H : A + 1] = self.score
        s[O] = self.possession
        s[SC] = self.shot_clock
        s[FH : FA + 1] = self.team_fouls
        s[AR] = self.arrow
        s[PH] = phases[self.phase]
        s[RUN] = self.clock_running
        s[TOH : TOA + 1] = self.timeouts
        s[MISS] = (
            self.possession if self.rebound_offense is None else self.rebound_offense
        )
        s[RIM] = self.rim_contact
        if self.phase == "free_throw":
            f = self.pending_ft
            if (
                not f
                or f.get("team") not in [0, 1]
                or f.get("remaining") not in [1, 2, 3]
                or not 0 <= f.get("probability", 0.72) <= 1
            ):
                raise ValueError("Explicit valid pending FT trip required")
            if f.get("one_and_one", False) and f["remaining"] != 2:
                raise ValueError(
                    "One-and-one flag applies only before its first attempt"
                )
            if (
                f.get("post_owner", -1) not in [-1, 0, 1]
                or not np.isfinite(f.get("post_shot_clock", 30))
                or not 0 <= f.get("post_shot_clock", 30) <= 30
            ):
                raise ValueError("Invalid post-penalty resumption")
            award_ft(
                s,
                f["team"],
                f["remaining"],
                f.get("one_and_one", False),
                f.get("post_owner", -1),
                f.get("post_shot_clock", 30),
                INBOUND,
                f.get("probability", 0.72),
            )
        elif self.pending_ft:
            raise ValueError("Pending FT requires free_throw phase")
        if self.rebound_offense is not None and self.rebound_offense not in [0, 1]:
            raise ValueError("Invalid rebound offense")
        return s

    def to_dict(self):
        return asdict(self)
