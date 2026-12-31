"""Refine one-possession late behavior using training seasons only."""
from context import *
from behavior import time_bin, lead_bin, shot_bin
from numba import njit

# Fine bins: old extreme bins, -3,-2,-1,0,+1,+2,+3, old extreme bins.
PARENT = np.array([0, 1, 2, 3, 3, 3, 4, 5, 5, 5, 6, 7, 8])


@njit(cache=True)
def exact_margin_bin(m):
    if m < -3:
        return lead_bin(m)
    if m <= 3:
        return int(m) + 6
    return lead_bin(m) + 4


@njit(cache=True)
def counts(rows):
    out = np.zeros((7, 13, 6, 9))
    for e in rows:
        season, period, r, lead, sc, duration, action, ppp, pace, made, ao, ib, weight = e
        n = int(np.ceil(duration))
        mb = exact_margin_bin(lead)
        for j in range(n):
            tb = time_bin(max(0, r-j), int(period))
            sb = shot_bin(max(.1, sc-j))
            target = int(action)+1 if j == n-1 and action >= 0 else 0
            out[tb, mb, sb, target] += min(1., max(0., duration-j))*weight
    return out


def main():
    verify_archives()
    if (DATA / "fitted.npz").exists():
        raise RuntimeError("Fit already frozen")
    raw = np.load(ROOT / "data/modeling/live_v1/training_rows.npz")
    extra = np.load(ROOT / "data/modeling/live_fouls_v2/added_episodes.npz")["episodes"]
    e = raw["episodes"]
    train = np.isin(e[:, 0], [2024, 2025])
    e = np.c_[e[train], np.ones(train.sum())]
    extra = extra[np.isin(extra[:, 0], [2024, 2025])]
    c = counts(e) + counts(extra)
    base = VolumeSimulator("frozen", read(V2 / "results/calibration.json")["parameters"], True)
    a = base.arrays
    expanded = {k: a[k][:, PARENT].copy() for k in ["hazards", "make_probability", "and_one", "pppbase"]}
    h = expanded["hazards"].copy()
    prob = expanded["make_probability"].copy()
    ao = expanded["and_one"].copy()
    ppp = expanded["pppbase"].copy()
    shots = raw["shots"]
    shots = shots[np.isin(shots[:, 0], [2024, 2025])]
    tb = np.array([time_bin(x[2], int(x[1])) for x in shots])
    mb = np.array([exact_margin_bin(x[3]) for x in shots])
    diagnostics = []
    for t in range(4):
        for m in [3, 4, 5, 7, 8, 9]:
            h[t,m] = (c[t,m] + 120*expanded["hazards"][t,m]) / (c[t,m].sum(axis=-1,keepdims=True)+120)
            for i, value in enumerate([2,3]):
                s = shots[(tb==t)&(mb==m)&(shots[:,4]==value)]
                prob[t,m,i] = (s[:,5].sum()+200*prob[t,m,i])/(len(s)+200)
                made = s[s[:,5]==1]
                ao[t,m,i] = (made[:,7].sum()+200*ao[t,m,i])/(len(made)+200)
                ppp[t,m,i] = (s[:,6].sum()+200*ppp[t,m,i])/(len(s)+200)
            selected = shots[(tb==t)&(mb==m)]
            diagnostics.append(dict(time_bin=t, lead=m-6, shots=len(selected),
                                    three_share=float(np.mean(selected[:,4]==3))))
    DATA.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(DATA / "fitted.npz", hazards=h, make_probability=prob,
                        and_one=ao, pppbase=ppp, counts=c,
                        **{"parent_"+k:v for k,v in expanded.items()})
    # Held-out 2026 event likelihood; diagnostic only, never refit on it.
    held = raw["episodes"]
    held = held[held[:,0]==2026]
    hc = counts(np.c_[held, np.ones(len(held))])
    mask = np.zeros(hc.shape[:-1], bool)
    mask[:4,[3,4,5,7,8,9],:] = True
    likelihood = {}
    for name, hazards in [("parent",expanded["hazards"]),("exact",h)]:
        likelihood[name] = float(-(hc[mask]*np.log(hazards[mask])).sum()/hc[mask].sum())
    write(OUT / "fit.json", dict(created_at_utc=now(), training_seasons=[2024,2025],
          training_episodes=len(e), recovered_rows=len(extra), shot_diagnostics=diagnostics,
          heldout_2026_exposure=float(hc[mask].sum()), heldout_2026_hazard_logloss=likelihood,
          fitted_sha256=sha(DATA / "fitted.npz"), source_sha256=sha(HERE / "fit.py")))
    print("Held-out 2026 exact-margin hazard log loss", likelihood, flush=True)


if __name__ == "__main__":
    main()
