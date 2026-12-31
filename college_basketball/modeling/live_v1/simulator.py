"""Explicit event-level Monte Carlo; no default model registration."""
from common import *
from rules import *
from behavior import time_bin, lead_bin, shot_bin
from numba import njit
from dataclasses import fields


@njit(cache=True)
def adjusted_probability(p, offset):
    p = min(0.999, max(0.001, p))
    return 1 / (1 + np.exp(-(np.log(p / (1 - p)) + offset)))


@njit(cache=True)
def run_paths(
    initial,
    draws,
    seed,
    hazards,
    make_prob,
    and_one,
    base_ppp,
    pace,
    ppp,
    ftprob,
    oreb,
    rebdelay,
    pace_ref,
    latent_sd,
    shot_uncertain,
    arrow_uncertain,
    logit_intercept=0.0,
    shot_options=np.array([20.0, 30.0]),
    ft_queue=np.empty((0, 7)),
    early_scale=1.0,
    late_scale=1.0,
):
    np.random.seed(seed)
    reg = np.full((draws, 2), np.nan)
    final = np.zeros((draws, 2))
    stats = np.zeros((draws, 7))
    for n in range(draws):
        s = initial.copy()
        if shot_uncertain:
            # Unknown court/reset is a discrete alternative, not invented
            # precision such as a 24.37-second reset immediately after a whistle.
            s[SC] = shot_options[np.random.randint(len(shot_options))]
        if arrow_uncertain:
            s[AR] = int(np.random.random() < 0.5)
        offset = np.random.normal(logit_intercept, latent_sd, 2)
        steps = 0
        queue_index = 0
        while s[PH] != FINAL and steps < 20000:
            steps += 1
            phase = int(s[PH])
            period = int(s[P])
            if s[R] <= 0 and phase != FREE_THROW:
                if period == 2:
                    reg[n, 0] = s[H]
                    reg[n, 1] = s[A]
                end_period(s, int(np.random.random() < 0.5))
                continue
            if phase == FREE_THROW:
                free_throw(s, np.random.random() < s[FTPROB])
                if s[PH] != FREE_THROW and queue_index < len(ft_queue):
                    q = ft_queue[queue_index]
                    queue_index += 1
                    award_ft(
                        s,
                        int(q[0]),
                        int(q[1]),
                        bool(q[2]),
                        int(q[3]),
                        q[4],
                        INBOUND,
                        q[5],
                    )
                continue
            if phase == INBOUND:
                if s[RUN]:
                    s[R] = max(0, s[R] - np.random.uniform(0.5, 2.5))
                s[PH] = LIVE
                s[RUN] = 1
                s[TIPONLY] = s[R] < 0.3
                continue
            if phase == REBOUND:
                offense = int(s[MISS])
                from_ft = s[RUN] == 0
                delay = 0.3 if from_ft else np.random.uniform(0, 2 * rebdelay[0])
                s[R] = max(0, s[R] - delay)
                if s[R] <= 0:
                    continue
                team = (
                    offense if np.random.random() < oreb[int(from_ft)] else 1 - offense
                )
                rebound(s, team, True)
                continue
            offense = int(s[O])
            defense = 1 - offense
            if s[SC] <= 0:
                change_owner(s, defense, INBOUND)
                s[RUN] = 0
                continue
            lead = s[H + offense] - s[H + defense]
            tb = time_bin(s[R], period)
            mb = lead_bin(lead)
            sb = shot_bin(s[SC])
            row = hazards[tb, mb, sb]
            dt = min(1.0, s[R], s[SC])
            # Discrete competing hazards converted to a fractional-second risk.
            blend = 1.0 if period == 1 else min(1.0, max(0.0, (s[R] - 120.0) / 180.0))
            scale = late_scale + (early_scale - late_scale) * blend
            chance = 1 - (max(0.001, row[0])) ** (dt * pace / pace_ref * scale)
            event = np.random.random() < chance
            s[R] = max(0, s[R] - dt)
            s[SC] = max(0, s[SC] - dt)
            if not event:
                continue
            u = np.random.random() * (1 - row[0])
            cum = 0.0
            action = TURNOVER
            for k in range(8):
                cum += row[k + 1]
                if u <= cum:
                    action = k
                    break
            if action == SHOT2 or action == SHOT3:
                if s[TIPONLY]:
                    action = SHOT2
                value = 2 if action == SHOT2 else 3
                i = value - 2
                logshift = (
                    2 * np.log(max(0.2, ppp[offense]) / base_ppp[tb, mb, i])
                    + offset[offense]
                )
                prob = adjusted_probability(make_prob[tb, mb, i], logshift)
                if s[TIPONLY]:
                    prob = min(prob, 0.2)
                made = np.random.random() < prob
                ao = made and np.random.random() < and_one[tb, mb, i]
                shot(s, value, made, np.random.random() < 0.92, ao, ftprob[offense])
            elif action == TURNOVER:
                change_owner(s, defense, INBOUND)
                s[RUN] = 0
            elif action == COMMON:
                foul(s, defense, COMMON, 2, True, ftprob[offense])
            elif action == SHOOT2 or action == SHOOT3:
                foul(
                    s,
                    defense,
                    action,
                    2 if action == SHOOT2 else 3,
                    True,
                    ftprob[offense],
                )
            elif action == OFFENSIVE:
                foul(s, offense, OFFENSIVE, 2, False, ftprob[defense])
            elif action == HELD:
                held_ball(s, False)
        if s[PH] != FINAL:
            final[n, :] = np.nan
        else:
            final[n, 0] = s[H]
            final[n, 1] = s[A]
        stats[n, 0] = s[NH]
        stats[n, 1] = s[NA]
        stats[n, 2] = s[FTH]
        stats[n, 3] = s[FTA]
        stats[n, 4] = s[OTH]
        stats[n, 5] = steps
        stats[n, 6] = s[P]
    return reg, final, stats


def distribution(scores):
    from scipy.stats import skew

    out = {}
    for label, v in [
        ("total", scores.sum(axis=1)),
        ("home_margin", scores[:, 0] - scores[:, 1]),
    ]:
        out[label] = dict(
            mean=float(v.mean()),
            sd=float(v.std()),
            skew=float(skew(v)) if v.std() > 0 else 0.0,
            quantiles=dict(
                zip(
                    ["05", "25", "50", "75", "95"],
                    np.quantile(v, [0.05, 0.25, 0.5, 0.75, 0.95]).tolist(),
                )
            ),
        )
    out["home_win_probability"] = float(np.mean(scores[:, 0] > scores[:, 1]))
    out["tie_probability"] = float(np.mean(scores[:, 0] == scores[:, 1]))
    return out


def market_probabilities(scores, total_line=None, home_handicap=None):
    """Home -3 is home_handicap=-3; pushes are separate probability mass."""
    out = {}
    if total_line is not None:
        x = scores.sum(axis=1) - float(total_line)
        out["total"] = dict(
            line=float(total_line),
            over=float(np.mean(x > 0)),
            push=float(np.mean(x == 0)),
            under=float(np.mean(x < 0)),
        )
    if home_handicap is not None:
        x = scores[:, 0] - scores[:, 1] + float(home_handicap)
        out["spread"] = dict(
            home_handicap=float(home_handicap),
            home_cover=float(np.mean(x > 0)),
            push=float(np.mean(x == 0)),
            away_cover=float(np.mean(x < 0)),
        )
    return out


class LiveSimulator:
    def __init__(self, tag="frozen"):
        self.tag = tag
        self.bundle = read(DATA / f"{tag}.json")
        self.z = np.load(DATA / f"{tag}.npz")
        self.arrays = {k: self.z[k] for k in self.z.files}

    def inputs(self, snapshot):
        s = dict(snapshot)
        if "day" not in s and "asof_day" not in s:
            raise ValueError("Snapshot asof_day (UTC epoch day) is required")
        if s.get("day", s.get("asof_day", -1)) <= self.bundle["training_latest_day"]:
            raise ValueError("Model training must precede the snapshot date")
        if s.get("bonus_uncertain"):
            raise ValueError(
                "Bonus count is unresolved; supply weighted legal state hypotheses"
            )
        options = np.asarray(s.get("shot_clock_options", [20.0, 30.0]), float)
        if (
            options.ndim != 1
            or len(options) == 0
            or not np.isfinite(options).all()
            or np.any(options < 0)
            or np.any(options > 30)
        ):
            raise ValueError("Invalid shot-clock alternatives")
        allowed = {f.name for f in fields(LiveState)}
        state = LiveState(**{k: v for k, v in s.items() if k in allowed})
        if state.pending_ft:
            p = dict(state.pending_ft)
            p["probability"] = p.get(
                "probability",
                self.bundle["player_ft"].get(
                    s.get("shooter"), self.bundle["ft_probability"]
                ),
            )
            state.pending_ft = p
        array = state.array()
        pace = float(s["pace_prior"])
        ppp = np.asarray(s["ppp_prior"], float)
        if s.get("free_throw_queue"):
            if state.phase != "free_throw":
                raise ValueError("Queued penalties require an active FT trip")
            for f in s["free_throw_queue"]:
                LiveState(
                    period=state.period,
                    remaining=state.remaining,
                    score=state.score,
                    possession=state.possession,
                    shot_clock=state.shot_clock,
                    team_fouls=state.team_fouls,
                    phase="free_throw",
                    pending_ft=f,
                ).array()
        if (
            not np.isfinite(pace)
            or not 30 < pace < 130
            or ppp.shape != (2,)
            or not np.isfinite(ppp).all()
            or np.any(ppp <= 0)
        ):
            raise ValueError("Invalid pregame pace/PPP inputs")
        if s.get("observed_box") is not None:
            box = np.asarray(s["observed_box"], float)
            if box.shape != (2, 6) or not np.isfinite(box).all() or np.any(box < 0):
                raise ValueError("Invalid observed box counters")
            exposure = box[:, 0] + 0.44 * box[:, 1] - box[:, 2] + box[:, 3]
            strength = self.bundle["in_game_efficiency_prior_possessions"]
            if strength > 0:
                ppp = (strength * ppp + box[:, 5]) / (
                    strength + np.maximum(0, exposure)
                )
        ft = np.array(
            [
                self.bundle["team_ft"].get(str(t), self.bundle["ft_probability"])
                for t in s.get("team_ids", [-1, -1])
            ]
        )
        if s.get("team_ft_probability") is not None:
            ft = np.asarray(s["team_ft_probability"], float)
        if (
            ft.shape != (2,)
            or not np.isfinite(ft).all()
            or np.any(ft < 0)
            or np.any(ft > 1)
        ):
            raise ValueError("Invalid FT probabilities")
        return array, pace, ppp, ft

    def draws(self, state, draws=2000, seed=20261231, state_aware=True):
        if type(draws) is not int or draws < 1:
            raise ValueError("Positive integer draw count required")
        s, pace, ppp, ft = self.inputs(state)
        arrays = self.arrays
        b = self.bundle
        prefix = "" if state_aware else "static_"
        queue = np.array(
            [
                [
                    f["team"],
                    f["remaining"],
                    f.get("one_and_one", False),
                    f.get("post_owner", -1),
                    f.get("post_shot_clock", 30),
                    f.get("probability", b["ft_probability"]),
                    0,
                ]
                for f in state.get("free_throw_queue", [])
            ],
            float,
        ).reshape(-1, 7)
        reg, final, stats = run_paths(
            s,
            draws,
            seed,
            arrays["hazards" if state_aware else "static_hazards"],
            arrays[prefix + "make_probability"],
            arrays[prefix + "and_one"],
            arrays[prefix + "pppbase"],
            pace,
            ppp,
            ft,
            np.asarray(b["oreb_probability"]),
            np.asarray(b["rebound_delay"]),
            b["pace_reference"],
            b["latent_logit_sd"],
            bool(state.get("shot_clock_uncertain")),
            bool(state.get("arrow_uncertain")),
            b.get("shot_logit_intercept", 0.0),
            np.asarray(state.get("shot_clock_options", [20.0, 30.0]), float),
            queue,
            b.get("hazard_scale", 1.0),
            b.get("hazard_late_scale", b.get("hazard_scale", 1.0)),
        )
        if not np.isfinite(final).all():
            raise RuntimeError(
                "Nonterminating path; simulation rejected, no forced winner"
            )
        if int(s[P]) > 2:
            if state.get("regulation_score") is not None:
                reg[:] = state["regulation_score"]
        if np.any(final < np.asarray(state["score"])) or np.any(
            final[:, 0] == final[:, 1]
        ):
            raise AssertionError("Invalid completed score")
        return reg, final, stats

    def simulate(
        self, state, draws=20000, seed=20261231, total_line=None, home_handicap=None
    ):
        reg, final, stats = self.draws(state, draws, seed)
        result = dict(
            model="live_v1",
            training_seasons=self.bundle["training_seasons"],
            draws=draws,
            seed=seed,
            including_overtime=distribution(final),
            markets=market_probabilities(final, total_line, home_handicap),
            expected_remaining_possessions=stats[:, :2].mean(axis=0).tolist(),
            expected_remaining_fta=stats[:, 2:4].mean(axis=0).tolist(),
            probability_additional_overtime=float(np.mean(stats[:, 4] > 0)),
            state_uncertainty={
                k: bool(state.get(k))
                for k in ["shot_clock_uncertain", "arrow_uncertain"]
            },
            defaults_changed=False,
        )
        if np.isfinite(reg).all():
            result["regulation"] = distribution(reg)
        return result, reg, final, stats

    def simulate_mixture(self, hypotheses, draws=20000, seed=20261231, **lines):
        """Keep uncertainty local via explicit weighted legal-state alternatives."""
        weights = np.asarray([h["weight"] for h in hypotheses], float)
        if (
            not len(weights)
            or not np.isfinite(weights).all()
            or np.any(weights < 0)
            or weights.sum() <= 0
        ):
            raise ValueError("Invalid hypothesis weights")
        weights /= weights.sum()
        rng = np.random.default_rng(seed)
        counts = rng.multinomial(draws, weights)
        rows = []
        for i, (h, n) in enumerate(zip(hypotheses, counts)):
            if n:
                _, final, _ = self.draws(h["state"], int(n), seed + i)
                rows.append(final)
        final = np.vstack(rows)
        return (
            dict(
                including_overtime=distribution(final),
                markets=market_probabilities(final, **lines),
                hypothesis_weights=weights.tolist(),
                defaults_changed=False,
            ),
            final,
        )
