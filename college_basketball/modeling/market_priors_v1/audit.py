"""Independent forecast/price matching, provenance and frozen-artifact audit."""
from market_context import *
from collections import Counter, defaultdict
from datetime import datetime


def main():
    verify()
    lock=read(OUT/"selection_locked.json")
    for path,h in lock["code_sha256"].items():assert sha(ROOT/path)==h,path
    assert lock["protocol_sha256"]==sha(OUT/"protocol.json")
    markets={r["game_id"]:r for r in read(DATA/"markets.json")}
    scores=read(DATA/"development_scores.json")+read(DATA/"evaluation_scores.json")
    states=read(DATA/"selected_states.json")
    anchors=[read(DATA/"anchors"/(gid+".json"))for gid in markets]
    baseline_registry=read(OUT/"baseline_registry.json")
    current_registry=read(ROOT/"modeling/defaults/registry.json")
    assert read(OUT/"protocol.json")["hashes"]["registry"]==sha(OUT/"baseline_registry.json")
    for key in ["pregame","live","assets"]:
        assert baseline_registry[key]==current_registry[key],key
    for path,h in baseline_registry["assets"].items():
        assert sha(ROOT/"modeling/defaults"/path)==h,path
    for m in markets.values():
        cutoff=datetime.fromisoformat(m["checkpoint_ts"])
        assert all(0<(cutoff-datetime.fromisoformat(m[k]["ts"])).total_seconds()<=300 for k in ["home_quote","away_quote"])
        assert abs((cutoff-datetime.fromisoformat(m["start_ts"])).total_seconds()+300)<1e-6
    fit_audit={}
    for split in ["development","test_mar_apr_2026","replication_2027"]:
        rows=[r for r in scores if r["split"]==split and r["checkpoint"]=="pregame"]
        fit_audit[split]={}
        for arm in ["default__winner_full","default__joint_full"]:
            for target,key in [("winner","win_probability"),("total","total_line_probability")]:
                if target=="total" and arm.endswith("winner_full"):continue
                errors=[]
                for r in rows:
                    if arm not in r["metrics"] or key not in r["metrics"][arm]:continue
                    m=markets[r["game_id"]]
                    price=m["market_probability"] if target=="winner" else m["lines"]["total"]["probability"]
                    errors.append(r["metrics"][arm][key]-price)
                if errors:
                    x=np.asarray(errors)
                    fit_audit[split][arm+"/"+target]=dict(games=len(x),bias=float(x.mean()),
                        median_absolute=float(np.median(abs(x))),p95_absolute=float(np.quantile(abs(x),.95)),
                        max_absolute=float(max(abs(x))))
    calibration={}
    selection=lock["selected_priors"]
    for cp in ["pregame","halftime","p2_120","p2_30"]:
        rows=[r for r in scores if r["split"]!="development" and r["checkpoint"]==cp]
        calibration[cp]={}
        for arm in ["default__model","default__"+selection["winner"],"repaired__"+selection["winner"]]:
            bins=[]
            for lo,hi in zip(np.arange(0,1,.1),np.arange(.1,1.1,.1)):
                rr=[r["metrics"][arm]for r in rows if lo<=r["metrics"][arm]["win_probability"] and (r["metrics"][arm]["win_probability"]<hi or hi>=1)]
                if rr: bins.append(dict(lower=float(lo),upper=float(hi),games=len(rr),
                    predicted=float(np.mean([m["win_probability"]for m in rr])),
                    observed=float(np.mean([m["win_outcome"]for m in rr]))))
            calibration[cp][arm]=bins
    paths=0;completed_paths=0
    for gid in markets:
        stamp=read(DATA/"runs"/(gid+".json"));assert stamp["sha256"]==sha(DATA/"draws"/(gid+".npz"))
        completed_paths+=len(stamp["keys"])*stamp["draws"]
    for a in anchors:paths+=len(a["trials"])*1024+len(a["joint_trials"])*2048
    result=dict(created_utc=now(),games=len(markets),evaluated_states=len(scores),
        simulation_paths=completed_paths,fitting_paths=paths,
        states_by_checkpoint=dict(Counter(s["checkpoint"]for s in states)),
        independent_anchor_fit=fit_audit,
        outside_bracket=sum(r["outside_bracket"]for r in anchors),
        large_mc_reversals=sum(r["large_reversals"]for r in anchors),
        games_with_reversals=sum(r["large_reversals"]>0 for r in anchors),
        calibration=calibration,checks={"frozen_archives_unchanged":True,"runtime_selections_and_assets_unchanged":True,
        "selection_and_code_frozen_before_evaluation":True,"saved_draw_hashes_match":True,
        "pregame_prices_strictly_before_m5_cutoff_and_fresh":True,"all_games_retained_after_anchor_fit":True})
    write(OUT/"audit.json",result)
    write(OUT/"artifact_manifest.json",dict(created_utc=now(),
        files={str(p.relative_to(ROOT)):sha(p)for p in sorted(HERE.rglob("*")) if p.is_file()
            and "__pycache__" not in str(p) and p.name!="artifact_manifest.json"},
        inputs={str(p.relative_to(ROOT)):sha(p)for p in [DATA/"markets.json",DATA/"pregame_inputs.json",
            DATA/"halftime_market.json",DATA/"selected_states.json",DATA/"development_scores.json",DATA/"evaluation_scores.json"]}))
    print({k:v for k,v in result.items() if k not in ["calibration","independent_anchor_fit"]},flush=True)


if __name__=="__main__":main()
