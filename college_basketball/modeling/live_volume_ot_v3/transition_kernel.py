"""Separate regulation/OT component calibration; legal transitions unchanged."""
from common import np
from rules import *
from behavior import time_bin, lead_bin, shot_bin
from simulator import adjusted_probability
from numba import njit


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
    calibration=np.array(
        [
            [1.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0],
            [1.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0],
            [1.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0],
        ]
    ),
):
    np.random.seed(seed)
    reg = np.full((draws, 2), np.nan)
    final = np.zeros((draws, 2))
    stats = np.zeros((draws, 50))
    for n in range(draws):
        s = initial.copy()
        if shot_uncertain:
            # Unknown court/reset is a discrete alternative, not invented
            # precision such as a 24.37-second reset immediately after a whistle.
            s[SC] = shot_options[np.random.randint(len(shot_options))]
        if arrow_uncertain:
            s[AR] = int(np.random.random() < 0.5)
        offset = np.random.normal(logit_intercept, latent_sd, 2)
        generated_fouls = np.zeros(2)
        generated_turnovers = np.zeros(2)
        ft_origin = 0
        steps = 0
        queue_index = 0
        while s[PH] != FINAL and steps < 20000:
            steps += 1
            phase = int(s[PH])
            period = int(s[P])
            if s[R] <= 0 and phase != FREE_THROW:
                if period == 1:
                    stats[n, 22] = s[H] + s[A]
                    stats[n, 23] = s[FTH] + s[FTA]
                    stats[n, 24] = s[FGH] + s[FGA]
                    stats[n, 25] = generated_fouls.sum()
                    stats[n, 26] = generated_turnovers.sum()
                if period == int(initial[P]):
                    stats[n, 42] = s[H] + s[A]
                    stats[n, 43] = s[FGH] + s[FGA]
                    stats[n, 44] = s[FTH] + s[FTA]
                    stats[n, 45] = generated_fouls.sum()
                    stats[n, 46] = generated_turnovers.sum()
                    stats[n, 47] = stats[n, 27] + stats[n, 28]
                    stats[n, 48] = 2 * stats[n, 29] + 3 * stats[n, 30]
                    stats[n, 49] = stats[n, 31]
                if period == 2:
                    stats[n, 35] = s[FGH] + s[FGA]
                    stats[n, 36] = s[FTH] + s[FTA]
                    stats[n, 37] = generated_turnovers.sum()
                    stats[n, 38] = stats[n, 27] + stats[n, 28]
                    stats[n, 39] = 2 * stats[n, 29] + 3 * stats[n, 30]
                    stats[n, 40] = stats[n, 31]
                    stats[n, 41] = generated_fouls.sum()
                    reg[n, 0] = s[H]
                    reg[n, 1] = s[A]
                end_period(s, int(np.random.random() < 0.5))
                continue
            if phase == FREE_THROW:
                if ft_origin > 0:
                    stats[n, 12 + ft_origin] += 1
                made_ft = np.random.random() < s[FTPROB]
                stats[n, 31] += int(made_ft)
                free_throw(s, made_ft)
                if s[PH] != FREE_THROW and queue_index < len(ft_queue):
                    ft_origin = 0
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
                ri = 0 if period == 1 else 1 if period == 2 else 2
                rebound_probability = oreb[int(from_ft)]
                if 0 < rebound_probability < 1 and calibration[ri, 5] != 0:
                    rebound_probability = adjusted_probability(
                        rebound_probability, calibration[ri, 5]
                    )
                team = (
                    offense if np.random.random() < rebound_probability else 1 - offense
                )
                if team == offense:
                    stats[n, 27 + int(from_ft)] += 1
                rebound(s, team, True)
                continue
            offense = int(s[O])
            defense = 1 - offense
            if s[SC] <= 0:
                generated_turnovers[offense] += 1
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
            ci = 0 if period == 1 else 1 if period == 2 else 2
            turnover_multiplier = calibration[ci, 4]
            common_multiplier = calibration[ci, 0] ** blend
            shooting_multiplier = calibration[ci, 1] ** blend
            scale = late_scale + (early_scale * calibration[ci, 2] - late_scale) * blend
            mass = (
                (1 - row[0])
                + (turnover_multiplier - 1) * row[TURNOVER + 1]
                + (common_multiplier - 1) * row[COMMON + 1]
                + (shooting_multiplier - 1) * (row[SHOOT2 + 1] + row[SHOOT3 + 1])
            )
            intensity_multiplier = mass / max(1e-12, 1 - row[0])
            chance = 1 - (max(0.001, row[0])) ** (
                dt * pace / pace_ref * scale * intensity_multiplier
            )
            event = np.random.random() < chance
            s[R] = max(0, s[R] - dt)
            s[SC] = max(0, s[SC] - dt)
            if not event:
                continue
            u = np.random.random() * mass
            cum = 0.0
            action = TURNOVER
            for k in range(8):
                cum += row[k + 1] * (
                    common_multiplier
                    if k == COMMON
                    else shooting_multiplier
                    if k == SHOOT2 or k == SHOOT3
                    else turnover_multiplier
                    if k == TURNOVER
                    else 1.0
                )
                if u <= cum:
                    action = k
                    break
            future_ft = ftprob[offense]
            if 0 < future_ft < 1 and calibration[ci, 6] != 0:
                future_ft = adjusted_probability(future_ft, calibration[ci, 6])
            if action == SHOT2 or action == SHOT3:
                if s[TIPONLY]:
                    action = SHOT2
                value = 2 if action == SHOT2 else 3
                i = value - 2
                logshift = (
                    2 * np.log(max(0.2, ppp[offense]) / base_ppp[tb, mb, i])
                    + offset[offense]
                    + calibration[ci, 3] * blend
                )
                prob = adjusted_probability(make_prob[tb, mb, i], logshift)
                if s[TIPONLY]:
                    prob = min(prob, 0.2)
                stats[n, 32] += int(value == 3)
                made = np.random.random() < prob
                stats[n, 29 + int(value == 3)] += int(made)
                ao = made and np.random.random() < and_one[tb, mb, i]
                if ao:
                    generated_fouls[defense] += 1
                    stats[n, 19] += 1
                    ft_origin = 3
                    if s[FH + defense] == 6:
                        stats[n, 20] += 1
                    if s[FH + defense] == 9:
                        stats[n, 21] += 1
                shot(s, value, made, np.random.random() < 0.92, ao, future_ft)
            elif action == TURNOVER:
                generated_turnovers[offense] += 1
                change_owner(s, defense, INBOUND)
                s[RUN] = 0
            elif action == COMMON:
                ft_origin = 1
                generated_fouls[defense] += 1
                stats[n, 16] += 1
                if s[FH + defense] == 6:
                    stats[n, 20] += 1
                if s[FH + defense] == 9:
                    stats[n, 21] += 1
                foul(s, defense, COMMON, 2, True, future_ft)
            elif action == SHOOT2 or action == SHOOT3:
                ft_origin = 2
                generated_fouls[defense] += 1
                stats[n, 17] += 1
                if s[FH + defense] == 6:
                    stats[n, 20] += 1
                if s[FH + defense] == 9:
                    stats[n, 21] += 1
                foul(
                    s,
                    defense,
                    action,
                    2 if action == SHOOT2 else 3,
                    True,
                    future_ft,
                )
            elif action == OFFENSIVE:
                generated_fouls[offense] += 1
                generated_turnovers[offense] += 1
                stats[n, 18] += 1
                if s[FH + offense] == 6:
                    stats[n, 20] += 1
                if s[FH + offense] == 9:
                    stats[n, 21] += 1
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
        stats[n, 7:9] = s[FGH : FGA + 1]
        stats[n, 9:11] = generated_fouls
        stats[n, 11:13] = generated_turnovers
    return reg, final, stats
