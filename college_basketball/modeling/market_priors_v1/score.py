"""Labels enter only here, after outcome-blind forecasts have been saved."""
from market_context import *
from collections import defaultdict
from datetime import date, timedelta
import argparse

TARGETS = {"winner": "win_brier", "total": "total_crps", "margin": "margin_crps"}


def crps(x, y):
    x = np.sort(x.astype(float)); n = len(x)
    return float(np.mean(abs(x-y))-np.sum((2*np.arange(n)-n+1)*x)/(n*n))


def metrics(final, ot, s, market, thresholds):
    actual = np.array(s["actual_final"])
    win = float(np.mean(final[:,0]>final[:,1])); y = int(actual[0]>actual[1])
    clipped = float(np.clip(win, .5/len(final), 1-.5/len(final)))
    result = dict(win_probability=win, win_outcome=y, win_brier=(win-y)**2,
        win_logloss=-y*np.log(clipped)-(1-y)*np.log(1-clipped),
        ot_probability=float(np.mean(ot)), ot_outcome=s["actual_additional_ot"],
        ot_brier=float((np.mean(ot)-s["actual_additional_ot"])**2))
    values = {"total":final.sum(axis=1),"margin":final[:,0]-final[:,1]}
    observed = {"total":sum(actual),"margin":actual[0]-actual[1]}
    tailq = [1,5,10,90,95,99]
    for target, x in values.items():
        y = observed[target]; q = np.quantile(x,[.05,.95]); err = float(np.mean(x)-y)
        result.update({target+"_mean":float(np.mean(x)),target+"_bias":err,
            target+"_mae":abs(err),target+"_crps":crps(x,y),
            target+"_coverage90":float(q[0]<=y<=q[1])})
        losses=[]
        for j,line in enumerate(thresholds[target]):
            p = float(np.mean(x<=line) if j<3 else np.mean(x>line))
            outcome = float(y<=line if j<3 else y>line)
            prefix = target+"_tail"+str(tailq[j])
            result[prefix+"_probability"] = p
            result[prefix+"_outcome"] = outcome
            result[prefix+"_brier"] = (p-outcome)**2
            losses.append((p-outcome)**2)
        result[target+"_tail_brier"] = float(np.mean(losses))
    events = {}
    for family, line in market["lines"].items():
        x = values["total"] if family=="total" else values["margin"]*line["side"]
        event = x>line["strike"]; p = float(np.mean(event)); y = line["outcome"]
        events[family] = event
        result[family+"_line_probability"] = p
        result[family+"_line_brier"] = (p-y)**2
    if len(events)==2:
        cells = events["total"].astype(int)*2+events["spread"].astype(int)
        probs = np.bincount(cells,minlength=4)/len(cells)
        y = market["lines"]["total"]["outcome"]*2+market["lines"]["spread"]["outcome"]
        result["joint_brier"] = float(np.sum((probs-np.eye(4)[y])**2))
    return result


def evaluate(split):
    markets = {r["game_id"]:r for r in read(DATA/"markets.json")}
    halftime_market=read(DATA/"halftime_market.json")
    groups = defaultdict(list)
    for s in read(DATA/"selected_states.json"):
        if (s["split"]=="development") == (split=="development"):
            groups[s["game_id"]].append(s)
    rows = []
    for gid,states in sorted(groups.items()):
        record = read(DATA/"runs"/(gid+".json"))
        assert record["sha256"] == sha(DATA/"draws"/(gid+".npz"))
        with np.load(DATA/"draws"/(gid+".npz")) as z:
            for s in states:
                cp=s["checkpoint"]
                base=z[cp+"__default__model"].astype(float)
                thresholds={k:(np.floor(np.quantile(x,[.01,.05,.1,.9,.95,.99]))+.5).tolist()
                    for k,x in [("total",base.sum(axis=1)),("margin",base[:,0]-base[:,1])]}
                day = date(1970,1,1)+timedelta(days=s["day"])
                row=dict(game_id=gid,checkpoint=cp,split=s["split"],day=s["day"],
                    week=(day-timedelta(days=day.weekday())).isoformat(),
                    pregame_market_probability=markets[gid]["market_probability"],
                    score=s["score"],remaining=s["remaining"],period=s["period"],
                    has_total="total" in markets[gid]["lines"],
                    has_spread="spread" in markets[gid]["lines"],thresholds=thresholds,
                    metrics={})
                for key in record["keys"]:
                    if not key.startswith(cp+"__"): continue
                    arm=key[len(cp)+2:]
                    row["metrics"][arm]=metrics(z[key],z[key+"__ot"],s,markets[gid],thresholds)
                if cp=="pregame":
                    m=markets[gid]; y=m["y"]; p=m["market_probability"]
                    row["market_metrics"]={"win_brier":(p-y)**2,"win_probability":p,"win_outcome":y}
                    for family,l in m["lines"].items():
                        row["market_metrics"][family+"_line_brier"]=(l["probability"]-l["outcome"])**2
                elif cp=="halftime" and gid in halftime_market:
                    q=halftime_market[gid];assert q["score"]==s["score"]
                    y=int(s["actual_final"][0]>s["actual_final"][1]);p=q["probability"]
                    row["market_metrics"]={"win_brier":(p-y)**2,"win_probability":p,"win_outcome":y}
                rows.append(row)
    write(DATA/(split+"_scores.json"),rows)
    return rows


def game_means(rows,arm,metric):
    groups=defaultdict(list)
    for r in rows:
        m=r.get("market_metrics",{}) if arm=="market" else r["metrics"].get(arm,{})
        if metric in m: groups[r["game_id"]].append(m[metric])
    return {gid:float(np.mean(v)) for gid,v in groups.items()}


def average(rows,arm,metric):
    v=list(game_means(rows,arm,metric).values())
    return float(np.mean(v)) if v else None


def paired(rows,candidate,baseline,metric):
    a,b=game_means(rows,candidate,metric),game_means(rows,baseline,metric)
    ids=sorted(a.keys()&b.keys())
    if len(ids)<2:return None
    delta=np.array([a[g]-b[g] for g in ids])
    week={r["game_id"]:r["week"] for r in rows}
    weeks=defaultdict(list)
    for gid,d in zip(ids,delta):weeks[week[gid]].append(d)
    sums=np.array([sum(v)for v in weeks.values()]); counts=np.array([len(v)for v in weeks.values()])
    rng=np.random.default_rng(SEED)
    gameboot=delta[rng.integers(len(delta),size=(2000,len(delta)))].mean(axis=1)
    ix=rng.integers(len(sums),size=(2000,len(sums)))
    weekboot=sums[ix].sum(axis=1)/counts[ix].sum(axis=1)
    return dict(games=len(ids),weeks=len(weeks),change=float(delta.mean()),
        game_ci95=np.quantile(gameboot,[.025,.975]).tolist(),
        week_ci95=np.quantile(weekboot,[.025,.975]).tolist())


def select(rows):
    assert not (OUT/"selection_locked.json").exists()
    primary=[r for r in rows if r["checkpoint"] in CHECKPOINTS]
    table={target:{variant:average(primary,"default__"+variant,metric) for variant in VARIANTS}
        for target,metric in TARGETS.items()}
    chosen={target:min(VARIANTS,key=lambda v:(losses[v],VARIANTS.index(v))) for target,losses in table.items()}
    variants=[v for v in VARIANTS if v in {"model","winner_full",*chosen.values()}]
    write(OUT/"selection_locked.json",dict(locked_utc=now(),development_games=200,
        selection_metrics=table,selected_priors=chosen,evaluation_variants=variants,
        protocol_sha256=sha(OUT/"protocol.json"),development_scores_sha256=sha(DATA/"development_scores.json"),
        code_sha256={str(p.relative_to(ROOT)):sha(p)for p in HERE.glob("*.py")}))
    print(read(OUT/"selection_locked.json"),flush=True)


def summary(rows):
    selection=read(OUT/"selection_locked.json")
    arms=list(rows[0]["metrics"])
    scores=["win_brier","win_logloss","total_crps","margin_crps","total_bias","margin_bias",
        "total_mae","margin_mae","ot_probability","ot_outcome","ot_brier",
        "total_line_brier","spread_line_brier","total_tail_brier","margin_tail_brier","joint_brier"]
    summaries={}; comparisons={}; primary=[r for r in rows if r["checkpoint"] in CHECKPOINTS]
    scopes={"all_primary":primary,"total_available":[r for r in primary if r["has_total"]],
        "pregame_big_favorites":[r for r in rows if r["checkpoint"]=="pregame" and max(r["pregame_market_probability"],1-r["pregame_market_probability"])>=.9],
        "pregame_competitive":[r for r in rows if r["checkpoint"]=="pregame" and abs(r["pregame_market_probability"]-.5)<=.15],
        "close_late":[r for r in rows if r["checkpoint"] in ["p2_120","p2_30"] and abs(r["score"][0]-r["score"][1])<=8],
        "late":[r for r in rows if r["checkpoint"] in ["p2_120","p2_30"]]}
    scopes.update({cp:[r for r in rows if r["checkpoint"]==cp] for cp in CHECKPOINTS+DIAGNOSTICS})
    for split in ["test_mar_apr_2026","replication_2027","pooled"]:
        for scope,rr in scopes.items():
            rr=[r for r in rr if split=="pooled" or r["split"]==split]
            if not rr:continue
            key=split+"/"+scope
            summaries[key]=dict(states=len(rr),games=len({r["game_id"]for r in rr}),
                arms={arm:{m:average(rr,arm,m)for m in scores}for arm in arms})
            comparisons[key]={}
            for target,metric in TARGETS.items():
                v=selection["selected_priors"][target]
                a="default__"+v; b="repaired__"+v
                comparisons[key][target]={"selected_prior":v,
                    "prior_vs_default":paired(rr,a,"default__model",metric),
                    "repair_with_prior":paired(rr,b,a,metric),
                    "combined_vs_default":paired(rr,b,"default__model",metric)}
            if scope in ["pregame","halftime"]:
                summaries[key]["market"]={m:average(rr,"market",m)for m in ["win_brier","total_line_brier","spread_line_brier"]}
                comparisons[key]["market"]={arm:{m:paired(rr,arm,"market",m)
                    for m in ["win_brier","total_line_brier","spread_line_brier"]}for arm in arms}
                summaries[key]["market_matched"]={}
                for metric in ["win_brier","total_line_brier","spread_line_brier"]:
                    matched=[r for r in rr if metric in r.get("market_metrics",{})]
                    if matched:
                        summaries[key]["market_matched"][metric]=dict(games=len(matched),
                            market=average(matched,"market",metric),
                            arms={arm:average(matched,arm,metric)for arm in arms})
    decisions={}
    for target,metric in TARGETS.items():
        v=selection["selected_priors"][target]; limit=.005 if target=="winner" else .20
        for contrast in ["prior_vs_default","repair_with_prior","combined_vs_default"]:
            result={}
            for split in ["test_mar_apr_2026","replication_2027"]:
                q=comparisons[split+"/all_primary"][target][contrast]
                result[split+"_improves"]=bool(q["change"]<0)
                for scope in ["halftime","late"]:
                    q=comparisons[split+"/"+scope][target][contrast]
                    result[split+"_"+scope+"_guardrail"]=bool(q["change"]<=limit)
            q=comparisons["pooled/all_primary"][target][contrast]
            result["pooled_game_interval"]=bool(q["game_ci95"][1]<0)
            result["pooled_week_interval"]=bool(q["week_ci95"][1]<0)
            decisions[target+"/"+contrast]={"passes":all(result.values()),"checks":result}
    engine_checks={target:decisions[target+"/repair_with_prior"]["passes"] for target in TARGETS}
    total_prior=selection["selected_priors"]["total"]
    for split in ["test_mar_apr_2026","replication_2027"]:
        a=summaries[split+"/halftime"]["arms"]
        increase=abs(a["repaired__"+total_prior]["total_bias"])-abs(a["default__"+total_prior]["total_bias"])
        engine_checks[split+"_absolute_halftime_bias"]=increase<=.20
    decisions["engine_overall"]={"passes":all(engine_checks.values()),"checks":engine_checks}
    write(OUT/"summary.json",dict(selection=selection["selected_priors"],summaries=summaries,
        comparisons=comparisons,decisions=decisions,defaults_changed=False))
    print("Decisions",decisions,flush=True)


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("stage",choices=["development","evaluation"]);args=ap.parse_args()
    if args.stage=="evaluation":
        lock=read(OUT/"selection_locked.json")
        assert lock["protocol_sha256"]==sha(OUT/"protocol.json")
        for p,h in lock["code_sha256"].items():assert sha(ROOT/p)==h,p
    rows=evaluate(args.stage)
    if args.stage=="development":select(rows)
    else:summary(rows)


if __name__=="__main__":main()
