from experiment import *
from collections import Counter
import replay_builder


def main():
    verify();replay_builder.main()
    raw=read(DATA/"states.json")
    markets={r["game_id"]:r for r in read(DATA/"markets.json")}
    pre=read(DATA/"pregame_inputs.json");priors=ot_context.current_priors()
    selected=[];audit=Counter()
    for gid,s in pre.items():
        m=markets[gid]
        selected.append(dict(**s,checkpoint="pregame",anchor_id=-1,split=m["split"],
            actual_final=[m["home_score"],m["away_score"]],actual_additional_ot=int(priors[gid]["status_period"]>2)))
    for s in raw:
        cp=s["checkpoint"]
        if cp not in CHECKPOINTS or cp=="pregame":continue
        if cp in PRIMARY and s["period"]==2 and s["remaining"]<240:
            audit["fallback_below_cutoff"]+=1;continue
        s["split"]=markets[s["game_id"]]["split"];selected.append(s)
    selected.sort(key=lambda s:(s["game_id"],CHECKPOINTS.index(s["checkpoint"])))
    assert len(selected)==len({(s["game_id"],s["checkpoint"])for s in selected})
    write(DATA/"selected_states.json",selected)
    write(OUT/"state_coverage.json",dict(audit=dict(audit),coverage={split:{cp:sum(s["split"]==split and s["checkpoint"]==cp for s in selected)for cp in CHECKPOINTS}for split in sorted({s["split"]for s in selected})}))
    print(read(OUT/"state_coverage.json"),flush=True)


if __name__=="__main__":main()
