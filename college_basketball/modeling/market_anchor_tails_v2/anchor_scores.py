"""Anchor choice is development-only; outcomes never enter simulator workers."""
from experiment import *
from collections import defaultdict
from datetime import date,timedelta
import argparse

TARGETS={"winner":("win_brier","winner"),"total":("total_crps","joint"),"margin":("margin_crps","joint")}


def evaluate(stage):
    groups=defaultdict(list);markets={r["game_id"]:r for r in read(DATA/"markets.json")}
    for s in read(DATA/"selected_states.json"):
        if (s["split"]=="development")== (stage=="development"):groups[s["game_id"]].append(s)
    rows=[]
    for gid,states in sorted(groups.items()):
        record=read(DATA/"runs"/(gid+".json"));assert record["sha256"]==sha(DATA/"draws"/(gid+".npz"))
        with np.load(DATA/"draws"/(gid+".npz")) as z:
            for s in states:
                cp=s["checkpoint"];b=z[cp+"__joint_50"]
                thresholds={k:(np.floor(np.quantile(x,[.01,.05,.1,.9,.95,.99]))+.5).tolist()for k,x in [("total",b.sum(axis=1)),("margin",b[:,0]-b[:,1])]}
                day=date(1970,1,1)+timedelta(days=s["day"])
                row=dict(game_id=gid,checkpoint=cp,split=s["split"],day=s["day"],week=(day-timedelta(days=day.weekday())).isoformat(),
                    phase=phase(cp),period=s["period"],remaining=s["remaining"],score=s["score"],actual_final=s["actual_final"],
                    has_total="total"in markets[gid]["lines"],has_spread="spread"in markets[gid]["lines"],metrics={})
                for variant in VARIANTS:
                    key=cp+"__"+variant
                    row["metrics"][variant]=metrics(z[key],z[key+"__ot"],s,markets[gid],thresholds)
                rows.append(row)
    write(DATA/(stage+"_anchor_scores.json"),rows)
    return rows


def select(rows):
    assert not (OUT/"anchor_selection_locked.json").exists()
    primary=[r for r in rows if r["checkpoint"]in PRIMARY]
    table={target:{str(weight):average(primary,family+"_"+str(weight),metric)for weight in [50,75,100]}for target,(metric,family)in TARGETS.items()}
    chosen={target:family+"_"+min(table[target],key=lambda w:(table[target][w],int(w)))for target,(metric,family)in TARGETS.items()}
    write(OUT/"anchor_selection_locked.json",dict(locked_utc=now(),selected=chosen,development_metrics=table,
        development_scores_sha256=sha(DATA/"development_anchor_scores.json"),protocol_sha256=sha(OUT/"protocol.json")))
    print(read(OUT/"anchor_selection_locked.json"),flush=True)


def summarize(rows):
    chosen=read(OUT/"anchor_selection_locked.json")["selected"]
    summaries={};comparisons={}
    for split in ["test_mar_apr_2026","replication_2027","pooled"]:
        ss=[r for r in rows if split=="pooled"or r["split"]==split]
        scopes={"primary":[r for r in ss if r["checkpoint"]in PRIMARY],"total_available":[r for r in ss if r["checkpoint"]in PRIMARY and r["has_total"]]}
        scopes.update({cp:[r for r in ss if r["checkpoint"]==cp]for cp in CHECKPOINTS})
        for scope,rr in scopes.items():
            if not rr:continue
            key=split+"/"+scope
            summaries[key]=dict(games=len({r["game_id"]for r in rr}),states=len(rr),metrics={v:{m:average(rr,v,m)for m in ["win_brier","win_logloss","total_crps","margin_crps","total_bias","margin_bias","total_line_brier","spread_line_brier","joint_brier"]}for v in VARIANTS})
            comparisons[key]={target:paired(rr,chosen[target],family+"_50",metric)for target,(metric,family)in TARGETS.items()}
    decisions={}
    for target,(metric,family)in TARGETS.items():
        checks={}
        for split in ["test_mar_apr_2026","replication_2027"]:
            checks[split+"_improves"]=comparisons[split+"/primary"][target]["change"]<0
            for cp in PRIMARY:
                checks[split+"_"+cp]=comparisons[split+"/"+cp][target]["change"] <= (.002 if target=="winner"else .10)
        q=comparisons["pooled/primary"][target]
        checks["pooled_game_interval"]=q["game_ci95"][1]<0;checks["pooled_week_interval"]=q["week_ci95"][1]<0
        decisions[target]=dict(selected=chosen[target],passes=all(checks.values()),checks=checks)
    write(OUT/"anchor_results.json",dict(selected=chosen,summaries=summaries,comparisons=comparisons,decisions=decisions,defaults_changed=False))
    print("ANCHOR DECISIONS",decisions,flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument("stage",choices=["development","evaluation"]);a=ap.parse_args()
    if a.stage=="evaluation":
        lock=read(OUT/"all_choices_locked.json")
        for p,h in lock["source_hashes"].items():assert sha(ROOT/p)==h,p
    rows=evaluate(a.stage)
    select(rows)if a.stage=="development"else summarize(rows)


if __name__=="__main__":main()
