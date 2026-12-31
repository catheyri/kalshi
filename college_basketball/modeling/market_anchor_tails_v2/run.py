from experiment import *
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict
import argparse,time


def main():
    ap=argparse.ArgumentParser();ap.add_argument("stage",choices=["anchors","development","evaluation"]);ap.add_argument("--workers",type=int,default=6);a=ap.parse_args()
    verify();t=time.monotonic()
    for folder in ["anchors","draws","runs"]:(DATA/folder).mkdir(exist_ok=True)
    markets={r["game_id"]:r for r in read(DATA/"markets.json")};jobs=[]
    if a.stage=="anchors":
        pre=read(DATA/"pregame_inputs.json")
        for gid,r in markets.items():
            if (DATA/"anchors"/(gid+".json")).exists():continue
            target={"winner":r["market_probability"]}
            if "total"in r["lines"]:target["total"]={k:r["lines"]["total"][k]for k in ["strike","probability"]}
            jobs.append((pre[gid],target))
        fn=fit
    else:
        if a.stage=="evaluation":
            lock=read(OUT/"all_choices_locked.json")
            for p,h in lock["source_hashes"].items():assert sha(ROOT/p)==h,p
        groups=defaultdict(list)
        for s in read(DATA/"selected_states.json"):
            if (s["split"]=="development")!=(a.stage=="development"):continue
            groups[s["game_id"]].append((s["checkpoint"],inputs(s)))
        for gid,states in sorted(groups.items()):
            path=DATA/"runs"/(gid+".json")
            if path.exists():
                assert read(path)["sha256"]==sha(DATA/"draws"/(gid+".npz"));continue
            jobs.append((gid,states,read(DATA/"anchors"/(gid+".json"))))
        fn=simulate
    print(a.stage,"jobs",len(jobs),flush=True)
    with ProcessPoolExecutor(max_workers=a.workers,initializer=initialize) as pool:
        futures=[pool.submit(fn,j)for j in jobs]
        for i,f in enumerate(as_completed(futures),1):
            r=f.result();folder="anchors"if a.stage=="anchors"else"runs"
            write(DATA/folder/(r["game_id"]+".json"),r)
            if i%25==0 or i==len(jobs):print(a.stage,i,"/",len(jobs),"seconds",round(time.monotonic()-t,1),flush=True)
    write(OUT/(a.stage+"_runtime.json"),dict(completed_utc=now(),jobs=len(jobs),seconds=time.monotonic()-t))


if __name__=="__main__":main()
