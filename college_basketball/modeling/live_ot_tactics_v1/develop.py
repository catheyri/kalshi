"""Choose between two training-only repairs using previously inspected 2026 games."""
from context import *
from tactics_model import TacticsSimulator
from scoring_extra import score
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import multiprocessing,time

MODELS={}


def init():
    par=read(V2 / "results/calibration.json")["parameters"]
    MODELS.update(tempo=VolumeSimulator("frozen",par,True),
                  hazards=TacticsSimulator(True,"hazards"),full=TacticsSimulator(True,"full"))


def one(s):
    return dict(game_id=s["game_id"],checkpoint=s["checkpoint"],period=s["period"],remaining=s["remaining"],score=s["score"],
                models={k:score(s,m,2048) for k,m in MODELS.items()})


def summary(rows):
    def avg(name,getter):
        groups=defaultdict(list)
        for r in rows:groups[r["game_id"]].append(getter(r["models"][name]))
        return float(np.mean([np.mean(v) for v in groups.values()]))
    return {name:dict(total_crps=avg(name,lambda x:x["final"]["total"]["crps"]),
           margin_crps=avg(name,lambda x:x["final"]["margin"]["crps"]),
           ot_brier=avg(name,lambda x:x["ot_brier"]),
           ot_predicted=avg(name,lambda x:x["ot_probability"]),
           ot_actual=avg(name,lambda x:x["ot_actual"]),
           ot_points_bias=avg(name,lambda x:x["ot_points_expected"]-x["ot_points_actual"]),
           total_bias=avg(name,lambda x:x["final"]["total"]["bias"])) for name in MODELS}


def main():
    verify_archives()
    selection=OUT / "development_lock.json"
    if not selection.exists():
        write(selection,dict(created_at_utc=now(),
          population="All halftime, last-two-minute close and fixed first-OT states from previously inspected 2026 tempo_reference_v1 replay",
          choice="Select smallest combined total+margin CRPS over game-averaged development checkpoints among variants with late margin CRPS delta <= .03, first-OT total/margin CRPS delta <= .05 and OT Brier delta <= .002. If none qualify, retain full as research-only and prohibit promotion.",
          fitting="No refit; variants use identical 2024-2025 training tables.",
          files={str(p.relative_to(ROOT)):sha(p) for p in [HERE/"develop.py",HERE/"tactics_model.py",HERE/"tactics_kernel.py",DATA/"fitted.npz",HERE/"scoring_extra.py"]}))
    init()
    path=DATA/"development_rows.json"
    if path.exists():rows=read(path)
    else:
        states=read(ROOT/"data/modeling/tempo_reference_v1/states.json")
        states=[s for s in states if s["season"]==2026 and not s["scope"].startswith("pending_") and (s["checkpoint"]=="halftime" or s["period"]==3 or s["period"]==2 and s["remaining"]<=120 and abs(s["score"][0]-s["score"][1])<=8)]
        rows=[];start=time.monotonic()
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn"),initializer=init) as pool:
            jobs=[pool.submit(one,s) for s in states]
            for i,j in enumerate(as_completed(jobs)):
                rows.append(j.result())
                if (i+1)%250==0:print("development",i+1,"/",len(states),"seconds",round(time.monotonic()-start),flush=True)
        write(path,sorted(rows,key=lambda r:(r["game_id"],r["checkpoint"])))
    all_scores=summary(rows)
    late=summary([r for r in rows if r["period"]==2])
    ot=summary([r for r in rows if r["period"]==3])
    ht=summary([r for r in rows if r["checkpoint"]=="halftime"])
    eligible=[]
    for name in ["hazards","full"]:
        if (late[name]["margin_crps"]-late["tempo"]["margin_crps"]<=.03 and
            all(ot[name][k]-ot["tempo"][k]<=.05 for k in ["total_crps","margin_crps"]) and
            all_scores[name]["ot_brier"]-all_scores["tempo"]["ot_brier"]<=.002):eligible.append(name)
    chosen=min(eligible,key=lambda n:all_scores[n]["total_crps"]+all_scores[n]["margin_crps"]) if eligible else "full"
    write(OUT/"development.json",dict(created_at_utc=now(),states=len(rows),games=len({r["game_id"] for r in rows}),overall=all_scores,late=late,overtime=ot,halftime=ht,eligible=eligible,selected=chosen,promotion_allowed=bool(eligible),rows_sha256=sha(path)))
    print("Development results",all_scores,"selected",chosen,"eligible",eligible,flush=True)


if __name__=="__main__":main()
