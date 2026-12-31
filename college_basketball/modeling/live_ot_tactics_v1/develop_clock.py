"""Second development candidate; fresh outcomes remain unopened."""
from context import *
from clock_model import ClockSimulator
import develop
from scoring_extra import score
from concurrent.futures import ProcessPoolExecutor,as_completed
import multiprocessing,time

MODEL=None


def init():
    global MODEL
    MODEL=ClockSimulator(True)


def one(s):
    return dict(game_id=s["game_id"],checkpoint=s["checkpoint"],model=score(s,MODEL,2048))


def main():
    if not (OUT/"clock_development_lock.json").exists():
        write(OUT/"clock_development_lock.json",dict(created_at_utc=now(),
           choice="Same development population, eligibility and total+margin CRPS selection rule; add clock candidate. No fresh outcome scoring yet.",
           files={str(p.relative_to(ROOT)):sha(p) for p in [HERE/"clock_fit.py",HERE/"clock_model.py",HERE/"clock_kernel.py",HERE/"develop_clock.py",DATA/"clock_fitted.npz"]}))
    path=DATA/"clock_development_rows.json"
    if path.exists():extra=read(path)
    else:
        states=read(ROOT/"data/modeling/tempo_reference_v1/states.json")
        states=[s for s in states if s["season"]==2026 and not s["scope"].startswith("pending_") and (s["checkpoint"]=="halftime" or s["period"]==3 or s["period"]==2 and s["remaining"]<=120 and abs(s["score"][0]-s["score"][1])<=8)]
        extra=[];start=time.monotonic()
        with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context("spawn"),initializer=init) as pool:
            jobs=[pool.submit(one,s) for s in states]
            for i,j in enumerate(as_completed(jobs)):
                extra.append(j.result())
                if (i+1)%500==0:print("clock development",i+1,"/",len(states),"seconds",round(time.monotonic()-start),flush=True)
        write(path,sorted(extra,key=lambda r:(r["game_id"],r["checkpoint"])))
    lookup={(r["game_id"],r["checkpoint"]):r["model"] for r in extra}
    rows=read(DATA/"development_rows.json")
    for r in rows:r["models"]["clock"]=lookup[(r["game_id"],r["checkpoint"])]
    develop.MODELS.update({k:None for k in ["tempo","hazards","full","clock"]})
    overall=develop.summary(rows);late=develop.summary([r for r in rows if r["period"]==2]);ot=develop.summary([r for r in rows if r["period"]==3]);ht=develop.summary([r for r in rows if r["checkpoint"]=="halftime"])
    eligible=[]
    for name in ["hazards","full","clock"]:
        if (late[name]["margin_crps"]-late["tempo"]["margin_crps"]<=.03 and all(ot[name][k]-ot["tempo"][k]<=.05 for k in ["total_crps","margin_crps"]) and overall[name]["ot_brier"]-overall["tempo"]["ot_brier"]<=.002):eligible.append(name)
    chosen=min(eligible,key=lambda n:overall[n]["total_crps"]+overall[n]["margin_crps"]) if eligible else "clock"
    write(OUT/"selected_development.json",dict(created_at_utc=now(),overall=overall,late=late,overtime=ot,halftime=ht,eligible=eligible,selected=chosen,promotion_allowed=bool(eligible),rows_sha256=sha(path)))
    print("Chosen",chosen,"eligible",eligible,"halftime",ht,"late",late,flush=True)


if __name__=="__main__":main()
