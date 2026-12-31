"""Generated for isolated clock sensitivity; no production changes."""
from simulator import *

@njit(cache=True)
def run_paths_clock20(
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
                foul(s, offense, OFFENSIVE, 2, True, ftprob[defense])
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
