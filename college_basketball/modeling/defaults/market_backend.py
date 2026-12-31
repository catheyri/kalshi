"""Target-specific market priors with portable V2 weights and supplied prices.

Winner, total and margin heads deliberately remain separate. No single reconciled
joint distribution spanning all three heads has been validated.
"""
from datetime import datetime, timedelta
import hashlib
import json
import numpy as np
from live_backend import DefaultLiveSimulator
from simulator import distribution, market_probabilities

FIT_SEED = 20270121
STATE_FIELDS = {
    "game_id", "day", "asof_day", "season", "team_ids", "pace_prior", "ppp_prior",
    "period", "remaining", "score", "possession", "shot_clock", "team_fouls",
    "phase", "timeouts", "clock_running", "pending_ft", "free_throw_queue",
    "observed_box", "shot_clock_uncertain", "shot_clock_options", "arrow_uncertain",
    "arrow", "bonus_uncertain", "rebound_offense", "rim_contact", "shooter",
    "team_ft_probability", "regulation_score",
}


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Timestamps must be ISO-8601 strings with time zones")
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("Market and prior timestamps require explicit time zones")
    return t


def packet(pregame, market):
    """Validate an explicit m5 snapshot; freshness is at pregame cutoff, not now."""
    start = timestamp(market["start_time"])
    cutoff = start - timedelta(minutes=5)
    if timestamp(pregame["asof_time"]) > cutoff:
        raise ValueError("Pregame priors must be available by the market cutoff")
    gid = str(pregame["game_id"])
    if not gid.isdigit():
        raise ValueError("A numeric mapped game_id is required")
    if not isinstance(pregame["team_ids"],list) or not isinstance(pregame["ppp_prior"],list):
        raise ValueError("team_ids and ppp_prior must be two-element arrays")
    teams = [str(t) for t in pregame["team_ids"]]
    if len(teams) != 2 or teams[0] == teams[1]:
        raise ValueError("Two distinct team IDs in home/away order are required")
    if str(market["game_id"]) != gid:
        raise ValueError("Market game identity mismatch")

    def quote(q):
        age = (cutoff - timestamp(q["timestamp"])).total_seconds()
        p = float(q["probability"])
        if not 0 < age <= 300:
            raise ValueError("Price must precede the m5 cutoff and be at most five minutes old")
        if not np.isfinite(p) or not .01 <= p <= .99:
            raise ValueError("Price probability must be between .01 and .99")
        return p

    prices = []
    for i, side in enumerate(["home", "away"]):
        q = market[side]
        if str(q["team_id"]) != teams[i]:
            raise ValueError("Market team identity mismatch")
        prices.append(quote(q))
    if not .9 <= sum(prices) <= 1.1:
        raise ValueError("Incoherent paired winner prices")
    targets = {"winner": prices[0] / sum(prices)}
    if market.get("total") is not None:
        q = market["total"]; p = quote(q); strike = float(q["strike"])
        if not np.isfinite(strike) or strike <= 0 or strike % 1 != .5:
            raise ValueError("Total strike must be a positive half-integer")
        if q.get("direction") != "over":
            raise ValueError("Total quote must price the over outcome")
        targets["total"] = dict(strike=strike, probability=p)
    state = dict(game_id=gid, day=int(pregame["day"]), season=int(pregame["season"]),
        team_ids=teams, pace_prior=float(pregame["pace_prior"]),
        ppp_prior=[float(p) for p in pregame["ppp_prior"]],
        period=1, remaining=1200., score=[0, 0], shot_clock=30., team_fouls=[0, 0],
        phase="live", timeouts=[4, 4], clock_running=True, pending_ft=None,
        free_throw_queue=[], observed_box=[[0.] * 6, [0.] * 6],
        shot_clock_uncertain=False, arrow_uncertain=False, bonus_uncertain=False,
        rebound_offense=None, rim_contact=True, possession=0, arrow=1)
    provenance = dict(game_id=gid, start_time=start.isoformat(), cutoff=cutoff.isoformat(),
        prior_asof_time=timestamp(pregame["asof_time"]).isoformat(),
        market=market, base_prior=state, targets=targets)
    digest = hashlib.sha256(json.dumps(provenance, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return state, targets, digest


def shifted(state, d=0., c=0.):
    out = {k: v for k, v in state.items() if k in STATE_FIELDS}
    a, b = out["ppp_prior"]
    out["ppp_prior"] = [a+c+d, b+c-d]
    if min(out["ppp_prior"]) < .2-1e-10:
        raise ValueError("PPP lower bound violated")
    return out


def project(state, d, c):
    a, b = state["ppp_prior"]
    c = float(np.clip(c, -.30, .30))
    d = float(np.clip(d, max(-.35, .20-a-c), min(.35, b+c-.20)))
    return d, c


def pregame_scores(model, state, n, seed):
    return np.concatenate([model.draws({**state, "possession": owner, "arrow": 1-owner},
        n//2, (seed+19001*owner)%(2**31-1))[1] for owner in [0, 1]])


def fit(model, state, targets):
    """Exact promoted study algorithm; no outcomes enter this function."""
    model.inputs(state)
    seed = (int(state["game_id"])+FIT_SEED)%(2**31-1)
    target = targets["winner"]
    lo, _ = project(state, -.35, 0); hi, _ = project(state, .35, 0)
    trials = []
    def estimate(d):
        scores = pregame_scores(model, shifted(state,d), 1024, seed)
        p = float(np.mean(scores[:,0]>scores[:,1]))
        trials.append(dict(d=d,c=0.,winner=p))
        return p
    plo, phi = estimate(lo), estimate(hi)
    for _ in range(9):
        mid = (lo+hi)/2; p = estimate(mid)
        if p < target: lo = mid
        else: hi = mid
    best = min(trials,key=lambda q:(abs(q["winner"]-target),abs(q["d"])))
    winner = {k:best[k]for k in ["d","c"]}
    d,c = best["d"],0.; joint_trials=[]
    if "total" in targets:
        t=targets["total"]
        for _ in range(8):
            scores=pregame_scores(model,shifted(state,d,c),2048,seed+713)
            margin,total=scores[:,0]-scores[:,1],scores.sum(axis=1)
            pw,pt=float(np.mean(margin>0)),float(np.mean(total>t["strike"]))
            joint_trials.append(dict(d=d,c=c,winner=pw,total=pt))
            dd=-float(np.quantile(margin,1-target))/(2*state["pace_prior"])
            dc=(t["strike"]-float(np.quantile(total,1-t["probability"])))/(2*state["pace_prior"])
            d,c=project(state,d+float(np.clip(.65*dd,-.06,.06)),c+float(np.clip(.65*dc,-.08,.08)))
        best=min(joint_trials,key=lambda q:((q["winner"]-target)**2+(q["total"]-t["probability"])**2,abs(q["c"])+abs(q["d"])))
        joint={k:best[k]for k in ["d","c"]}
    else: joint=winner.copy()
    return dict(winner=winner,joint=joint,has_total="total" in targets,
        outside_bracket=not min(plo,phi)<=target<=max(plo,phi),
        trials=trials,joint_trials=joint_trials)


class MarketLiveSession:
    """Freeze one pregame price packet per game, then update supplied live states."""
    def __init__(self, legacy_half=False):
        self.model=DefaultLiveSimulator()
        config=self.model.release["market_conditioning"]
        if type(legacy_half) is not bool:
            raise ValueError("legacy_half must be boolean")
        if config["winner_weight"]!=.5 or config["margin_weight"]!=.5 or config["total_weight"]!=1. or config["engine"]!="live_fouls_v2":
            raise ValueError("Untested market-conditioning configuration")
        # Retain the previously validated release for portable golden-path tests.
        self.legacy_half=legacy_half
        self.total_weight=.5 if legacy_half else config["total_weight"]
        self.cache={}

    def forecast(self, message, draws=20000, seed=20261231):
        if type(draws) is not int or draws<1:
            raise ValueError("Draw count must be a positive integer")
        s=message["state"];gid=str(s["game_id"])
        if "market" in message or "pregame" in message:
            if "market" not in message or "pregame" not in message:
                raise ValueError("Provide both pregame priors and market snapshot")
            pre,targets,digest=packet(message["pregame"],message["market"])
            if pre["game_id"]!=gid:raise ValueError("Live/pregame game identity mismatch")
            if gid in self.cache and self.cache[gid][2]!=digest:
                raise ValueError("Cannot replace a frozen pregame anchor within a live session")
            if gid not in self.cache:self.cache[gid]=(pre,fit(self.model,pre,targets),digest)
        if gid not in self.cache:
            raise ValueError("No checked pregame market snapshot for this game")
        pre,anchor,digest=self.cache[gid]
        if [str(t)for t in s["team_ids"]]!=pre["team_ids"]:
            raise ValueError("Live team identity mismatch")
        if int(s.get("day",s.get("asof_day",-1)))!=pre["day"] or int(s["season"])!=pre["season"]:
            raise ValueError("Live date/season mismatch")
        for key in ["pace_prior","ppp_prior"]:
            if key in s and not np.array_equal(np.asarray(s[key]),np.asarray(pre[key])):
                raise ValueError("Live state must carry the original unanchored priors")
        state={k:v for k,v in s.items() if k in STATE_FIELDS}
        state.update(pace_prior=pre["pace_prior"],ppp_prior=pre["ppp_prior"])
        at_pregame=message.get("pregame_forecast",False)
        if type(at_pregame) is not bool:raise ValueError("pregame_forecast must be boolean")
        if at_pregame:
            if state["period"]!=1 or state["remaining"]!=1200 or state["score"]!=[0,0]:
                raise ValueError("Pregame forecast requires an unstarted zero-score state")
            if draws%2:raise ValueError("Pregame draw count must be even for equal initial-possession weights")
            state=pre
        self.model.inputs(state)
        winner=anchor["winner"];joint=anchor["joint"]
        ws=shifted(state,.5*winner["d"],.5*winner["c"])
        js=shifted(state,.5*joint["d"],.5*joint["c"])
        ts=shifted(state,self.total_weight*joint["d"],self.total_weight*joint["c"])
        wf=pregame_scores(self.model,ws,draws,seed) if at_pregame else self.model.draws(ws,draws,seed)[1]
        if ws["ppp_prior"]==js["ppp_prior"]:
            jf=wf
        else:
            jf=pregame_scores(self.model,js,draws,seed) if at_pregame else self.model.draws(js,draws,seed)[1]
        if ts["ppp_prior"]==js["ppp_prior"]:
            tf=jf
        else:
            tf=pregame_scores(self.model,ts,draws,seed) if at_pregame else self.model.draws(ts,draws,seed)[1]
        d=distribution(jf)
        lines={k:float(message[k])for k in ["total_line","home_handicap"] if k in message}
        if any(not np.isfinite(float(v)) for v in lines.values()):raise ValueError("Lines must be finite")
        joint_prior="joint_half" if anchor["has_total"] else "winner_half_no_total_quote"
        total_prior=joint_prior if self.legacy_half else "joint_full" if anchor["has_total"] else "winner_full_no_total_quote"
        markets=market_probabilities(jf,**lines)
        if "total_line" in lines:
            markets["total"]=market_probabilities(tf,total_line=lines["total_line"])["total"]
        reference=dict(prior=joint_prior,total=d["total"],home_margin=d["home_margin"],
            home_win_probability=d["home_win_probability"],markets=market_probabilities(jf,**lines))
        result=dict(model="live_fouls_v2_with_market_priors",
            model_status="historical_half_anchor_comparison" if self.legacy_half else "default_with_validated_pregame_market",
            output_schema_version=2,
            default_release=self.model.release["release_id"],game_id=gid,draws=draws,seed=seed,
            raw_efficiency_update=False,market_snapshot_sha256=digest,
            winner=dict(home_win_probability=float(np.mean(wf[:,0]>wf[:,1])),prior="winner_half"),
            total=distribution(tf)["total"],home_margin=d["home_margin"],
            target_priors=dict(winner="winner_half",total=total_prior,margin=joint_prior),
            total_margin_prior=joint_prior if self.legacy_half else "separate_total_and_margin_priors",
            markets=markets,joint_reference=reference,
            heads_reconciled=False,
            probability_semantics="Winner, total and margin are separately validated marginal forecasts. joint_reference retains coherent half-anchor paths; its total is not the promoted total forecast. No reconciled joint distribution spanning the promoted heads is claimed.",
            within_primary_validation_window=state["period"]==1 or (state["period"]==2 and state["remaining"]>=240),
            validation_scope="Primary stronger-anchor evidence covers pregame through 4:00 remaining in regulation. Later forecasts continue with the same fixed priors; no betting cutoff is enforced and no new overtime-state validation is claimed.",
            adjusted_ppp=dict(winner=ws["ppp_prior"],total=ts["ppp_prior"],margin=js["ppp_prior"],joint_reference=js["ppp_prior"]),
            anchor_fit_outside_bracket=anchor["outside_bracket"])
        if "total_line" in lines and "home_handicap" in lines:
            cells=(jf.sum(axis=1)>lines["total_line"]).astype(int)*2+(jf[:,0]-jf[:,1]+lines["home_handicap"]>0).astype(int)
            reference["joint_strict_over_cover"]={k:float(p)for k,p in zip(
                ["not_over_not_cover","not_over_cover","over_not_cover","over_cover"],np.bincount(cells,minlength=4)/draws)}
        if self.legacy_half:
            result["joint_total_margin_home_win_probability"]=d["home_win_probability"]
            if "joint_strict_over_cover" in reference:
                result["joint_strict_over_cover"]=reference["joint_strict_over_cover"]
        return result
