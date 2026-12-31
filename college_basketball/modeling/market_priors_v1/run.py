"""Resumable outcome-blind fitting and frozen-arm simulation."""
from market_context import *
from anchor_model import initialize, fit, simulate_game
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import defaultdict
import argparse, time


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("stage",choices=["anchors","development","evaluation"])
    ap.add_argument("--workers",type=int,default=6); args=ap.parse_args()
    verify(); t = time.monotonic()
    markets = {r["game_id"]:r for r in read(DATA / "markets.json")}
    (DATA / "anchors").mkdir(exist_ok=True); (DATA / "draws").mkdir(exist_ok=True)
    (DATA / "runs").mkdir(exist_ok=True)
    jobs = []
    if args.stage == "anchors":
        pre = read(DATA / "pregame_inputs.json")
        for gid,r in markets.items():
            if (DATA / "anchors" / (gid+".json")).exists(): continue
            target = {"winner":r["market_probability"]}
            if "total" in r["lines"]:
                target["total"] = {k:r["lines"]["total"][k] for k in ["strike","probability"]}
            jobs.append((pre[gid], target))
        fn = fit
    else:
        groups = defaultdict(list)
        for s in read(DATA / "selected_states.json"):
            if (s["split"] == "development") != (args.stage == "development"): continue
            groups[s["game_id"]].append((s["checkpoint"],inputs(s)))
        variants = VARIANTS if args.stage == "development" else read(OUT / "selection_locked.json")["evaluation_variants"]
        for gid,states in sorted(groups.items()):
            stamp = DATA / "runs" / (gid+".json")
            if stamp.exists():
                record = read(stamp)
                assert record["sha256"] == sha(DATA / "draws" / (gid+".npz"))
                assert all(any("__"+v in k for k in record["keys"]) for v in variants)
                continue
            jobs.append((gid,states,read(DATA / "anchors" / (gid+".json")),variants))
        fn = simulate_game
    print(args.stage,"jobs",len(jobs),flush=True)
    with ProcessPoolExecutor(max_workers=args.workers,initializer=initialize) as pool:
        futures = [pool.submit(fn,j) for j in jobs]
        for i,f in enumerate(as_completed(futures),1):
            r = f.result()
            folder = "anchors" if args.stage == "anchors" else "runs"
            write(DATA / folder / (r["game_id"]+".json"),r)
            if i%10==0 or i==len(jobs): print(args.stage,i,"/",len(jobs),"seconds",round(time.monotonic()-t,1),flush=True)
    write(OUT / (args.stage+"_runtime.json"),dict(completed_utc=now(),jobs=len(jobs),seconds=time.monotonic()-t))


if __name__=="__main__":
    main()
