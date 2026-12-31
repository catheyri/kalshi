"""Freeze tail calibration before opening either reserved anchor/tail holdout."""
from experiment import *
from tail_models import FAMILIES,QUANTILES,weighted_fit,score
from collections import defaultdict
import argparse


def features(stage):
    selection=read(OUT/"anchor_selection_locked.json")["selected"]
    source=read(DATA/(stage+"_anchor_scores.json"));markets={r["game_id"]:r for r in read(DATA/"markets.json")}
    groups=defaultdict(list)
    for r in source:
        if r["checkpoint"]in PRIMARY:groups[r["game_id"]].append(r)
    rows=[]
    for gid,states in sorted(groups.items()):
        with np.load(DATA/"draws"/(gid+".npz")) as z:
            for s in states:
                cp=s["checkpoint"]
                for target in ["total","margin"]:
                    f=z[cp+"__"+selection[target]].astype(float);b=z[cp+"__joint_50"].astype(float)
                    vals=f.sum(axis=1)if target=="total"else f[:,0]-f[:,1]
                    base=b.sum(axis=1)if target=="total"else b[:,0]-b[:,1]
                    actual=sum(s["actual_final"])if target=="total"else s["actual_final"][0]-s["actual_final"][1]
                    thresholds=np.floor(np.quantile(vals,QUANTILES))+.5
                    row={k:s[k]for k in ["game_id","checkpoint","split","week","day","phase"]}
                    row.update(target=target,mean=float(vals.mean()),sd=float(vals.std()),observed_total=sum(s["score"]),actual=actual,
                        thresholds=thresholds.tolist(),tail_outcomes=np.concatenate([actual<=thresholds[:3],actual>thresholds[3:]]).astype(int).tolist())
                    assert row["sd"]>0
                    line=markets[gid]["lines"].get("total"if target=="total"else"spread")
                    row["line"]=line
                    for name,x in [("native",vals),("incumbent",base)]:
                        row[name]=dict(tail_probability=np.concatenate([np.mean(x[:,None]<=thresholds[:3],axis=0),np.mean(x[:,None]>thresholds[3:],axis=0)]).tolist(),
                            crps=crps(x,actual),mean=float(x.mean()),bias=float(x.mean()-actual),mae=float(abs(x.mean()-actual)),win_probability=float(np.mean(x>0)))
                        if line:row[name]["line_probability"]=float(np.mean(x*line["side"]>line["strike"]))
                    rows.append(row)
    write(DATA/(stage+"_tail_features.json"),rows)
    return rows


def scored(rows,parameters,complete=True):
    return [{**{k:r[k]for k in ["game_id","checkpoint","split","week","target","phase"]},
        "metrics":{family:score(r,family,parameters[r["target"]],complete)for family in FAMILIES+["incumbent"]}}for r in rows]


def develop():
    assert not (OUT/"all_choices_locked.json").exists()
    rows=features("development")
    partition=read(OUT/"tail_development_partition.json")["partition"]
    fitrows=[r for r in rows if partition[r["game_id"]]=="fit"]
    validation=[r for r in rows if partition[r["game_id"]]=="validation"]
    params={target:weighted_fit([r for r in fitrows if r["target"]==target])for target in ["total","margin"]}
    values=scored(validation,params,False)
    table={target:{family:average([r for r in values if r["target"]==target],family,"tail_brier")for family in FAMILIES}for target in ["total","margin"]}
    selected={target:min(FAMILIES,key=lambda f:(table[target][f],FAMILIES.index(f)))for target in table}
    refit={target:weighted_fit([r for r in rows if r["target"]==target])for target in ["total","margin"]}
    write(OUT/"tail_parameters.json",dict(training=refit,earlier_fit=params,selected=selected,validation_scores=table))
    write(OUT/"all_choices_locked.json",dict(locked_utc=now(),anchor_selection=read(OUT/"anchor_selection_locked.json")["selected"],tail_selection=selected,
        tail_validation_scores=table,fit_games=len({r["game_id"]for r in fitrows}),validation_games=len({r["game_id"]for r in validation}),
        source_hashes={str(p.relative_to(ROOT)):sha(p)for p in sorted(HERE.glob("*.py"))},
        artifact_hashes={str(p.relative_to(ROOT)):sha(p)for p in [OUT/"protocol.json",OUT/"protocol_amendment.json",OUT/"anchor_selection_locked.json",OUT/"tail_parameters.json",DATA/"development_anchor_scores.json",DATA/"development_tail_features.json"]}))
    print("ALL CHOICES LOCKED",read(OUT/"all_choices_locked.json"),flush=True)


def summarize(rows):
    selected=read(OUT/"all_choices_locked.json")["tail_selection"]
    summaries={};contrasts={};names=["tail_brier","tail1_brier","tail_logloss","crps","bias","mae","line_brier","win_brier"]
    for target in ["total","margin"]:
        for split in ["test_mar_apr_2026","replication_2027","pooled"]:
            ss=[r for r in rows if r["target"]==target and (split=="pooled"or r["split"]==split)]
            scopes={"primary":ss};scopes.update({cp:[r for r in ss if r["checkpoint"]==cp]for cp in PRIMARY})
            for scope,rr in scopes.items():
                key=target+"/"+split+"/"+scope;family=selected[target]
                summaries[key]=dict(games=len({r["game_id"]for r in rr}),states=len(rr),metrics={f:{m:average(rr,f,m)for m in names}for f in FAMILIES+["incumbent"]})
                contrasts[key]={against:{m:paired(rr,family,against,m)for m in names if average(rr,family,m)is not None}for against in ["native","normal","incumbent"]}
    decisions={}
    for target in ["total","margin"]:
        family=selected[target];checks={}
        for split in ["test_mar_apr_2026","replication_2027"]:
            key=target+"/"+split+"/primary"
            for against in ["native","incumbent"]:
                checks[split+"_improves_vs_"+against]=contrasts[key][against]["tail_brier"]["change"]<0
            for m,limit in [("line_brier",.002),("crps",.10)]+([("win_brier",.002)]if target=="margin"else[]):
                checks[split+"_"+m]=contrasts[key]["native"][m]["change"]<=limit
            for cp in PRIMARY:checks[split+"_"+cp]=contrasts[target+"/"+split+"/"+cp]["native"]["tail_brier"]["change"]<=.005
        for against in ["native","incumbent"]:
            q=contrasts[target+"/pooled/primary"][against]["tail_brier"]
            for kind in ["game_ci95","week_ci95"]:checks[against+"_"+kind]=q[kind][1]<0
        shape=contrasts[target+"/pooled/primary"]["normal"]["tail_brier"]
        decisions[target]=dict(selected=family,passes=all(checks.values()),checks=checks,
            shape_advantage_over_matched_normal=family in ["student_t","skew_normal"] and shape["game_ci95"][1]<0 and shape["week_ci95"][1]<0)
    calibration={}
    for target in ["total","margin"]:
        calibration[target]={}
        for cp in PRIMARY:
            rr=[r for r in rows if r["target"]==target and r["checkpoint"]==cp]
            assert len(rr)==len({r["game_id"]for r in rr})
            columns=[(f,q)for f in FAMILIES for q in [1,5,10,90,95,99]]
            pp=np.array([[r["metrics"][f][f"tail{q}_probability"]for f,q in columns]for r in rr])
            yy=np.array([[r["metrics"][f][f"tail{q}_outcome"]for f,q in columns]for r in rr])
            rng=np.random.default_rng(SEED)
            w=rng.multinomial(len(rr),np.full(len(rr),1/len(rr)),size=2000)
            errors=w@(pp-yy)/len(rr);observed=w@yy
            calibration[target][cp]={f:{}for f in FAMILIES}
            for j,(f,q)in enumerate(columns):
                calibration[target][cp][f][str(q)]=dict(games=len(rr),predicted=float(pp[:,j].sum()),observed=int(yy[:,j].sum()),
                    predicted_minus_observed_rate=float((pp[:,j]-yy[:,j]).mean()),rate_error_game_ci95=np.quantile(errors[:,j],[.025,.975]).tolist(),
                    observed_count_game_ci95=np.quantile(observed[:,j],[.025,.975]).tolist())
    write(OUT/"tail_results.json",dict(selection=selected,summaries=summaries,contrasts=contrasts,decisions=decisions,calibration_counts=calibration,defaults_changed=False))
    print("TAIL DECISIONS",decisions,flush=True)


def evaluate():
    lock=read(OUT/"all_choices_locked.json")
    for p,h in {**lock["source_hashes"],**lock["artifact_hashes"]}.items():assert sha(ROOT/p)==h,p
    rows=features("evaluation");params=read(OUT/"tail_parameters.json")["training"]
    output=[]
    for i in range(0,len(rows),200):
        output.extend(scored(rows[i:i+200],params))
        if i%1000==0:print("tail scored",i,"/",len(rows),flush=True)
    write(DATA/"evaluation_tail_scores.json",output);summarize(output)


if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("stage",choices=["development","evaluation"]);a=ap.parse_args()
    develop()if a.stage=="development"else evaluate()
