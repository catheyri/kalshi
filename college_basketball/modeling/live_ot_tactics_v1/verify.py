"""Verify source identities and lock the fresh run after development selection."""
from context import *
from collections import Counter


def main():
    verify_archives()
    for lock in [read(HERE/"protocol.json"),read(OUT/"development_lock.json"),read(OUT/"clock_development_lock.json")]:
        for p,digest in lock["files"].items():assert sha(ROOT/p)==digest,p
    states=read(DATA/"states.json");prior=current_priors();sel=read(OUT/"selection.json")
    fresh=set(sel["fresh_2027"])
    prior_primary=set(sel["repeat_2027"])|set(sel["previous_fresh_2027"])
    assert not fresh&prior_primary
    for s in states:
        g=prior[s["game_id"]]
        assert s["pace_prior"]==g["pace_prior"]
        assert s["ppp_prior"]==g["ppp_prior"]
        assert s["mean_prior"]==g["mean_prior"]
        assert s["team_ids"]==[g["home_id"],g["away_id"]]
        assert s["day"]==g["day"]
        assert s["period"]<=3
        if s["scope"]=="fresh":assert s["game_id"] in fresh
    assert len({s["state_id"] for s in states})==len(states)
    dev=read(OUT/"selected_development.json")
    assert dev["selected"] in ["hazards","full","clock"]
    assert sha(DATA/"fitted.npz")==read(OUT/"fit.json")["fitted_sha256"]
    report=dict(created_at_utc=now(),passed=True,states=len(states),selected=dev["selected"],
                fresh_previous_primary_overlap=0,prior_ot_diagnostic_overlap=len(sel["prior_ot_diagnostic_overlap"]),
                all_states_current_combined_priors=True,all_archived_inputs_unchanged=True)
    if (OUT/"verification.json").exists():
        old=read(OUT/"verification.json")
        assert {k:v for k,v in old.items() if k!="created_at_utc"}=={k:v for k,v in report.items() if k!="created_at_utc"}
    else:write(OUT/"verification.json",report)
    paths=[HERE/k for k in ["context.py","fit.py","tactics_model.py","tactics_kernel.py","clock_fit.py","clock_model.py","clock_kernel.py","scoring_extra.py","run_evaluation.py","decision.py","protocol.json"]]
    paths += [DATA/k for k in ["fitted.npz","clock_fitted.npz","states.json"]]
    paths += [OUT/k for k in ["selected_development.json","selection.json","verification.json"]]
    lock=dict(created_at_utc=now(),files={str(p.relative_to(ROOT)):sha(p) for p in paths})
    if (OUT/"execution_lock.json").exists():
        old=read(OUT/"execution_lock.json")
        for p,h in old["files"].items():
            assert sha(ROOT/p)==h,p
    else:write(OUT/"execution_lock.json",lock)
    print("Verification passed; fresh execution inputs locked",flush=True)


if __name__=="__main__":main()
