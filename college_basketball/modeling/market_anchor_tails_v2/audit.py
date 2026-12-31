from experiment import *
from collections import Counter


def main():
    verify()
    lock=read(OUT/"all_choices_locked.json")
    for p,h in {**lock["source_hashes"],**lock["artifact_hashes"]}.items():assert sha(ROOT/p)==h,p
    markets=read(DATA/"markets.json");states=read(DATA/"selected_states.json")
    ids={r["game_id"]for r in markets};previous={r["game_id"]for r in read(old.DATA/"markets.json")}
    assert not ids&previous
    assert len(ids)==1800
    assert all(s["period"]<2 or s["remaining"]>=240 for s in states if s["checkpoint"]in PRIMARY)
    paths=0
    for gid in sorted(ids):
        stamp=read(DATA/"runs"/(gid+".json"));assert stamp["sha256"]==sha(DATA/"draws"/(gid+".npz"))
        paths+=len(stamp["keys"])*stamp["draws"]
    fits=[read(DATA/"anchors"/(gid+".json"))for gid in sorted(ids)]
    baseline=read(OUT/"baseline_registry.json");current=read(ROOT/"modeling/defaults/registry.json")
    for k in ["pregame","live"]:assert baseline[k]==current[k],k
    for p,h in baseline["assets"].items():
        assert current["assets"][p]==h,p
        assert sha(ROOT/"modeling/defaults"/p)==h,p
    write(OUT/"audit.json",dict(created_utc=now(),games=len(ids),states=len(states),forecast_paths=paths,
        states_by_checkpoint=dict(Counter(s["checkpoint"]for s in states)),
        anchor_bracket_failures=sum(r["outside_bracket"]for r in fits),anchor_mc_reversal_games=sum(r["large_reversals"]>0 for r in fits),
        checks={"no_previous_market_sample_overlap":True,"all_primary_states_before_provisional_cutoff":True,
            "anchor_and_tail_choices_frozen_before_holdout_scoring":True,"all_draw_hashes_match":True,
            "previous_studies_immutable":True,"native_live_engine_weights_unchanged":True},
        limitations=["Previously inspected historical seasons, not a pristine prospective sample","Recorded timestamps do not prove actual receipt times","Native thresholds share Monte Carlo uncertainty; independent games/weeks are bootstrap units","CRPS for parametric calibrators uses 512 deterministic quantiles and is a guardrail/diagnostic, not the tail selection metric","Alternative distributions are marginal calibrators; no new joint dependence or physical trajectory generator is claimed","The four-minute betting cutoff is provisional and not enforced by runtime"] ))
    write(OUT/"artifact_manifest.json",dict(created_utc=now(),files={str(p.relative_to(ROOT)):sha(p)for p in sorted(HERE.rglob("*"))if p.is_file()and"__pycache__"not in str(p)and p.name!="artifact_manifest.json"},
        inputs={str(p.relative_to(ROOT)):sha(p)for p in [DATA/"markets.json",DATA/"pregame_inputs.json",DATA/"selected_states.json",DATA/"development_anchor_scores.json",DATA/"evaluation_anchor_scores.json",DATA/"development_tail_features.json",DATA/"evaluation_tail_features.json",DATA/"evaluation_tail_scores.json"]}))
    print(read(OUT/"audit.json"),flush=True)


if __name__=="__main__":main()
