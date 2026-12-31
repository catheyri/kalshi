"""Smoothed competing event hazards, learned on raw causal transitions."""
from common import *
from rules import *
from numba import njit
from collections import defaultdict
import argparse


@njit(cache=True)
def time_bin(r, period):
    if period == 1:
        return 6
    if r <= 15:
        return 0
    if r <= 30:
        return 1
    if r <= 60:
        return 2
    if r <= 120:
        return 3
    if r <= 300:
        return 4
    if r <= 600:
        return 5
    return 6


@njit(cache=True)
def lead_bin(m):
    if m < -15:
        return 0
    if m < -8:
        return 1
    if m < -3:
        return 2
    if m < 0:
        return 3
    if m == 0:
        return 4
    if m <= 3:
        return 5
    if m <= 8:
        return 6
    if m <= 15:
        return 7
    return 8


@njit(cache=True)
def shot_bin(sc):
    return max(0, min(5, int(np.ceil(sc / 5)) - 1))


@njit(cache=True)
def risk_counts(episodes):
    # Last dimension: no event followed by each of the eight action kinds.
    counts = np.zeros((7, 9, 6, 9))
    for e in episodes:
        season, period, r, lead, sc, duration, action, ppp, pace, made, ao, ib = e
        n = int(np.ceil(duration))
        mb = lead_bin(lead)
        for j in range(n):
            tb = time_bin(max(0, r - j), int(period))
            sb = shot_bin(max(0.1, sc - j))
            target = int(action) + 1 if j == n - 1 and action >= 0 else 0
            counts[tb, mb, sb, target] += min(1.0, max(0.0, duration - j))
    return counts


def fit(seasons, tag):
    z = np.load(DATA / "training_rows.npz")
    episodes = z["episodes"]
    shots = z["shots"]
    reb = z["rebounds"]
    episodes = episodes[np.isin(episodes[:, 0], seasons)]
    shots = shots[np.isin(shots[:, 0], seasons)]
    reb = reb[np.isin(reb[:, 0], seasons)]
    counts = risk_counts(episodes)
    # Hierarchical shrinkage prevents sparse late-margin cells becoming certain.
    pooled = counts.sum(axis=(0, 1))
    overall = pooled.sum(axis=0) + 0.01
    overall /= overall.sum()
    sc_prior = (pooled + 100 * overall) / (pooled.sum(axis=-1, keepdims=True) + 100)
    tc = counts.sum(axis=1)
    time_prior = (tc + 400 * sc_prior[None, :, :]) / (
        tc.sum(axis=-1, keepdims=True) + 400
    )
    rates = (counts + 120 * time_prior[:, None, :, :]) / (
        counts.sum(axis=-1, keepdims=True) + 120
    )
    static = np.broadcast_to(sc_prior, (7, 9, 6, 9)).copy()
    probs = np.zeros((7, 9, 2))
    ao = np.zeros((7, 9, 2))
    pppbase = np.zeros((7, 9, 2))
    staticprob = np.zeros_like(probs)
    staticao = np.zeros_like(probs)
    staticppp = np.zeros_like(probs)
    for value in [2, 3]:
        subset = shots[shots[:, 4] == value]
        base = subset[:, 5].mean()
        abase = subset[subset[:, 5] == 1, 7].mean()
        staticprob[:, :, value - 2] = base
        staticao[:, :, value - 2] = abase
        staticppp[:, :, value - 2] = subset[:, 6].mean()
        tbs = np.array([time_bin(e[2], int(e[1])) for e in subset])
        mbs = np.array([lead_bin(e[3]) for e in subset])
        for tb in range(7):
            for mb in range(9):
                mask = (tbs == tb) & (mbs == mb)
                s = subset[mask]
                made = s[:, 5].sum()
                i = value - 2
                probs[tb, mb, i] = (made + 200 * base) / (len(s) + 200)
                ao[tb, mb, i] = (s[s[:, 5] == 1, 7].sum() + 200 * abase) / (made + 200)
                pppbase[tb, mb, i] = (s[:, 6].sum() + 200 * subset[:, 6].mean()) / (
                    len(s) + 200
                )
    free = read(DATA / "free_throws.json")
    free = [f for f in free if f["season"] in seasons]
    ftbase = sum(f["made"] for f in free) / len(free)
    players = defaultdict(lambda: [0, 0])
    teams = defaultdict(lambda: [0, 0])
    for f in free:
        players[f["player"]][0] += f["made"]
        players[f["player"]][1] += 1
        teams[f["player"].split(":")[0]][0] += f["made"]
        teams[f["player"].split(":")[0]][1] += 1
    bundle = dict(
        training_seasons=seasons,
        training_latest_day=max(f["day"] for f in free),
        created_at_utc=now(),
        episodes=len(episodes),
        shots=len(shots),
        ft_probability=ftbase,
        player_ft={k: (v[0] + 30 * ftbase) / (v[1] + 30) for k, v in players.items()},
        team_ft={k: (v[0] + 100 * ftbase) / (v[1] + 100) for k, v in teams.items()},
        oreb_probability=[float(reb[reb[:, 3] == k, 1].mean()) for k in [0, 1]],
        rebound_delay=[
            float(np.clip(reb[reb[:, 3] == k, 2].mean(), 0.1, 3)) for k in [0, 1]
        ],
        input_sha256=sha(DATA / "training_rows.npz"),
        free_throw_sha256=sha(DATA / "free_throws.json"),
        hazard_shrinkage=[100, 400, 120],
        shot_shrinkage=200,
        ppp_logit_slope=2.0,
        pace_reference=float(episodes[:, 8].mean()),
        inbound_live_clock_seconds=1.5,
        in_game_efficiency_prior_possessions=100,
        in_game_pace_weight=0.0,
        latent_logit_sd=0.0,
        hazard_scale=1.0,
        hazard_late_scale=1.0,
        shot_logit_intercept=0.0,
        default_changed=False,
    )
    np.savez_compressed(
        DATA / f"{tag}.npz",
        hazards=rates,
        static_hazards=static,
        make_probability=probs,
        and_one=ao,
        pppbase=pppbase,
        risk_counts=counts,
        static_make_probability=staticprob,
        static_and_one=staticao,
        static_pppbase=staticppp,
    )
    write(DATA / f"{tag}.json", bundle)
    print(
        tag,
        {
            k: bundle[k]
            for k in [
                "training_seasons",
                "episodes",
                "shots",
                "ft_probability",
                "oreb_probability",
            ]
        },
        flush=True,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", type=int, default=[2024])
    ap.add_argument("--tag", default="development")
    args = ap.parse_args()
    fit(args.seasons, args.tag)
