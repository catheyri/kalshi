"""Locked four-arm historical replay with paired game-level inference."""
from context import *
from tactics_model import TacticsSimulator
from clock_model import ClockSimulator
from scoring_extra import score
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import multiprocessing,time

MODELS={}
COMPARISONS=[("tempo","default"),("tactics","default"),("combined","default"),("combined","tempo"),("clock_combined","default"),("clock_combined","tempo")]


def init():
    variant=read(OUT/"selected_development.json")["selected"]
    par=read(V2/"results/calibration.json")["parameters"]
    maker=(lambda repair:ClockSimulator(repair)) if variant=="clock" else (lambda repair:TacticsSimulator(repair,variant))
    MODELS.update(default=VolumeSimulator("frozen",par,False),tempo=VolumeSimulator("frozen",par,True),
                  tactics=maker(False),combined=maker(True),clock_combined=ClockSimulator(True))


def one(s):
    row={k:s[k] for k in ["state_id","game_id","season","day","scope","checkpoint","period","remaining","score","phase","diagnostic_overlap"]}
    n=4096 if s["period"]==3 else 2048
    row["models"]={name:score(s,m,n) for name,m in MODELS.items()}
    return row


def values(rows,getter):
    groups=defaultdict(list)
    for r in rows:
        v=getter(r)
        if v is not None:groups[r["game_id"]].append(v)
    return np.asarray([np.mean(groups[g]) for g in sorted(groups)])


def mean(rows,getter):
    v=values(rows,getter)
    return float(v.mean()) if len(v) else None


def interval(rows,getter):
    v=values(rows,getter)
    if not len(v):return None
    rng=np.random.default_rng(SEED);boot=[]
    for _ in range(25):
        ix=rng.integers(0,len(v),(100,len(v)))
        boot.extend(v[ix].mean(axis=1))
    return dict(mean=float(v.mean()),ci95=np.quantile(boot,[.025,.975]).tolist(),games=len(v))


def aggregate(rows):
    out=dict(states=len(rows),games=len({r["game_id"] for r in rows}),models={},paired={})
    if not rows:return out
    for name in MODELS:
        scores={target:{metric:mean(rows,lambda r:r["models"][name]["final"][target][metric])
                for metric in ["bias","mae","crps","coverage90","brier","interval_width"]} for target in ["total","margin"]}
        out["models"][name]=dict(scores=scores,
          ot={k:mean(rows,lambda r:r["models"][name][k]) for k in ["ot_probability","ot_actual","ot_brier","ot_logloss","ot_points_expected","ot_points_actual"]},
          win_brier=mean(rows,lambda r:r["models"][name]["win_brier"]),
          quantities_bias={scope:{field:mean(rows,lambda r:r["models"][name]["quantities"].get(scope,{}).get(field,{}).get("bias"))
               for field in ["points","fta","fga","fouls","turnovers","oreb","ftm","fg_points"]} for scope in ["regulation","period","final"]})
        out["models"][name]["ot"]["bias_interval"]=interval(rows,lambda r:r["models"][name]["ot_probability"]-r["models"][name]["ot_actual"])
        out["models"][name]["ot"]["points_bias_interval"]=interval(rows,lambda r:r["models"][name]["ot_points_expected"]-r["models"][name]["ot_points_actual"])
        expected=out["models"][name]["ot"]
        expected["points_per_entry"]=expected["ot_points_expected"]/expected["ot_probability"] if expected["ot_probability"] else None
        expected["actual_points_per_entry"]=expected["ot_points_actual"]/expected["ot_actual"] if expected["ot_actual"] else None
    for candidate,base in COMPARISONS:
        out["paired"][candidate+"-"+base]={target:{metric:interval(rows,lambda r:r["models"][candidate]["final"][target][metric]-r["models"][base]["final"][target][metric]) for metric in ["bias","mae","crps","brier"]} for target in ["total","margin"]}
        for metric in ["ot_brier","ot_logloss","ot_probability","win_brier"]:
            out["paired"][candidate+"-"+base][metric]=interval(rows,lambda r:r["models"][candidate][metric]-r["models"][base][metric])
    return out


def summarize(rows):
    groups={}
    for scope in ["fresh","regression_repeat","regression_fresh","overtime"]:
        rr=[r for r in rows if r["scope"]==scope]
        slices={k:[r for r in rr if r["checkpoint"]==k] for k in sorted({r["checkpoint"] for r in rr})}
        if scope=="fresh":
            slices["late_close"]=[r for r in rr if r["period"]==2 and r["remaining"]<=120 and abs(r["score"][0]-r["score"][1])<=8]
            slices["late_under2"]=[r for r in rr if r["period"]==2 and r["remaining"]<=120]
            slices["late_one_possession"]=[r for r in rr if r["period"]==2 and r["remaining"]<=60 and 0<abs(r["score"][0]-r["score"][1])<=3]
        groups[scope]=dict(overall=aggregate(rr),slices={k:aggregate(v) for k,v in slices.items()})
    pending=[r for r in rows if r["scope"].startswith("pending_")]
    groups["pending"]=dict(overall=aggregate(pending))
    write(OUT/"evaluation.json",dict(created_at_utc=now(),groups=groups,rows_sha256=sha(DATA/"evaluation_rows.json"),
               execution_lock_sha256=sha(OUT/"execution_lock.json"),defaults_changed=False))


def main():
    verify_archives()
    lock=read(OUT/"execution_lock.json")
    for p,digest in lock["files"].items():assert sha(ROOT/p)==digest,p
    init();path=DATA/"evaluation_rows.json"
    if path.exists():rows=read(path)
    else:
        states=read(DATA/"states.json");rows=[];start=time.monotonic()
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn"),initializer=init) as pool:
            jobs=[pool.submit(one,s) for s in states]
            for i,j in enumerate(as_completed(jobs)):
                rows.append(j.result())
                if (i+1)%500==0:print("fresh replay",i+1,"/",len(states),"seconds",round(time.monotonic()-start),flush=True)
        write(path,sorted(rows,key=lambda r:r["state_id"]))
    summarize(rows);verify_archives()
    print("Fresh evaluation complete",len(rows),flush=True)


if __name__=="__main__":main()
