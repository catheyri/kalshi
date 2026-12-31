"""Read-only OT diagnostic of the other agent's fixed market-anchor experiment.

This does not alter the ongoing fresh experiment, its priors or model selection.
"""
from context import *


def main():
    folder=ROOT/"data/kalshi/analysis/edge_research_v1/live"
    files=[folder/"promoted_replay_all/game_predictions.json",
           folder/"promoted_anchor_remaining311/all561_simulation_records.json",
           folder/"promoted_anchor250/simulation_records.json",
           ROOT/"data/modeling/live_fouls_v2/states.json"]
    old={r["game_id"]:r for r in read(files[0])}
    anchored=read(files[1]);first={r["game_id"] for r in read(files[2])}
    states={s["game_id"]:s for s in read(files[3]) if s.get("snapshot_kind")=="halftime" and s["season"]==2026}
    result={}
    for name,rows in [("all561",anchored),("original250",[r for r in anchored if r["game_id"] in first]),("remaining311",[r for r in anchored if r["game_id"] not in first])]:
        y=np.asarray([states[r["game_id"]]["actual_ot"] for r in rows])
        a=np.asarray([r["ot_probability"] for r in rows])
        o=np.asarray([old[r["game_id"]]["ot_probability"] for r in rows])
        d=(a-y)**2-(o-y)**2;rng=np.random.default_rng(SEED)
        boot=d[rng.integers(0,len(d),(2500,len(d)))].mean(axis=1)
        result[name]=dict(games=len(rows),observed_ot_games=int(y.sum()),observed_rate=float(y.mean()),
              original_probability=float(o.mean()),anchored_probability=float(a.mean()),
              original_brier=float(np.mean((o-y)**2)),anchored_brier=float(np.mean((a-y)**2)),
              brier_change=dict(mean=float(d.mean()),ci95=np.quantile(boot,[.025,.975]).tolist()))
    write(OUT/"market_anchor_audit.json",dict(created_at_utc=now(),scope="Exploratory OT readout of another fixed historical experiment, not a fresh test or an interaction with the tactical/tempo candidates.",
          results=result,source_files={str(p.relative_to(ROOT)):sha(p) for p in files},
          current_default_uses_market=False,fresh_experiment_priors_changed=False))
    print(result,flush=True)


if __name__=="__main__":main()
