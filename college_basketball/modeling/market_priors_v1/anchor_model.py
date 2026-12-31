"""Market-informed PPPs with no outcomes or realized statistics in fitting jobs."""
from market_context import *

MODELS = {}


def initialize():
    MODELS["default"] = VolumeSimulator("frozen", read(V2 / "results/calibration.json")["parameters"], False)
    MODELS["repaired"] = ClockSimulator(True)
    assert all(m.bundle["in_game_efficiency_prior_possessions"] == 0 for m in MODELS.values())


def adjusted(state, differential=0., common=0.):
    s = inputs(state)
    a, b = s["ppp_prior"]
    s["ppp_prior"] = [a+common+differential, b+common-differential]
    if min(s["ppp_prior"]) < .2 - 1e-10:
        raise ValueError("PPP lower bound violated")
    return s


def project(state, d, c):
    a, b = state["ppp_prior"]
    c = float(np.clip(c, -.30, .30))
    d = float(np.clip(d, max(-.35, .20-a-c), min(.35, b+c-.20)))
    return d, c


def draw(model, state, n, seed, is_pregame=False):
    if not is_pregame:
        _, final, stats = model.draws(state, n, seed)
        return final, (stats[:,4]>0).astype(np.uint8)
    assert n % 2 == 0
    finals, ots = [], []
    for owner in [0, 1]:
        _, final, stats = model.draws({**state, "possession": owner, "arrow": 1-owner},
            n//2, (seed+19001*owner)%(2**31-1))
        finals.append(final); ots.append(stats[:,4]>0)
    return np.concatenate(finals), np.concatenate(ots).astype(np.uint8)


def fit(job):
    state, targets = job
    assert set(state) <= INPUT_FIELDS and set(targets) <= {"winner", "total"}
    model = MODELS["default"]
    seed = (int(state["game_id"])+SEED)%(2**31-1)
    target = targets["winner"]
    assert 0 < target < 1
    lo, _ = project(state, -.35, 0); hi, _ = project(state, .35, 0)
    trials = []
    def estimate(d):
        scores, _ = draw(model, adjusted(state,d), 1024, seed, True)
        p = float(np.mean(scores[:,0]>scores[:,1]))
        trials.append(dict(d=d, c=0., winner=p))
        return p
    plo, phi = estimate(lo), estimate(hi)
    for _ in range(9):
        mid = (lo+hi)/2; p = estimate(mid)
        if p < target:
            lo = mid
        else:
            hi = mid
    best = min(trials, key=lambda t: (abs(t["winner"]-target), abs(t["d"])))
    winner = {k: best[k] for k in ["d", "c"]}
    joint_trials = []
    d, c = best["d"], 0.
    if "total" in targets:
        t = targets["total"]
        assert set(t) == {"strike", "probability"}
        for _ in range(8):
            scores, _ = draw(model, adjusted(state,d,c), 2048, seed+713, True)
            margin, total = scores[:,0]-scores[:,1], scores.sum(axis=1)
            pw, pt = float(np.mean(margin>0)), float(np.mean(total>t["strike"]))
            joint_trials.append(dict(d=d,c=c,winner=pw,total=pt))
            dd = -float(np.quantile(margin,1-target))/(2*state["pace_prior"])
            dc = (t["strike"]-float(np.quantile(total,1-t["probability"]))) / (2*state["pace_prior"])
            d,c = project(state,d+float(np.clip(.65*dd,-.06,.06)), c+float(np.clip(.65*dc,-.08,.08)))
        joint_best = min(joint_trials, key=lambda q: ((q["winner"]-target)**2+(q["total"]-t["probability"])**2, abs(q["c"])+abs(q["d"])))
        joint = {k: joint_best[k] for k in ["d", "c"]}
    else:
        joint = winner.copy()
    order = sorted(trials, key=lambda t:t["d"])
    return dict(game_id=state["game_id"], winner=winner, joint=joint, targets=targets,
        trials=trials, joint_trials=joint_trials, has_total="total" in targets,
        outside_bracket=not min(plo,phi)<=target<=max(plo,phi),
        large_reversals=sum(a["winner"]>b["winner"]+.03 for a,b in zip(order,order[1:])))


def shift(record, variant):
    if variant == "model":
        return 0., 0.
    name, amount = variant.split("_")
    q = record["winner" if name == "winner" else "joint"]
    alpha = .5 if amount == "half" else 1.
    return alpha*q["d"], alpha*q["c"]


def simulate_game(job):
    gid, states, anchor, variants = job
    assert all(set(s) <= INPUT_FIELDS for cp,s in states)
    arrays = {}; descriptors = []
    for cp, s in states:
        # Identical seeds across priors/engines; independent of all fitting seeds.
        seed = (int(gid)+SEED+1000003+(CHECKPOINTS+DIAGNOSTICS).index(cp)*31013)%(2**31-1)
        for variant in variants:
            d,c = shift(anchor,variant)
            state = adjusted(s,d,c)
            for engine, model in MODELS.items():
                key = cp+"__"+engine+"__"+variant
                final, ot = draw(model,state,2048,seed,cp=="pregame")
                assert np.all(final>=np.asarray(s["score"])) and not np.any(final[:,0]==final[:,1])
                arrays[key] = final.astype(np.int16)
                arrays[key+"__ot"] = ot
                descriptors.append(key)
    path = DATA / "draws" / (gid+".npz")
    np.savez_compressed(path,**arrays)
    return dict(game_id=gid,keys=descriptors,draws=2048,sha256=sha(path))
