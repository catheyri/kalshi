"""Show the diagnostic clock arm against the same gates without changing selection."""
from context import *
import importlib.util,copy


def main():
    spec=importlib.util.spec_from_file_location("ot_tactics_decision",HERE/"decision.py")
    decision=importlib.util.module_from_spec(spec);spec.loader.exec_module(decision)
    evaluation=copy.deepcopy(read(OUT/"evaluation.json"))
    for block in evaluation["groups"].values():
        for group in [block["overall"],*block.get("slices",{}).values()]:
            if not group["states"]:continue
            group["models"]["combined"]=group["models"]["clock_combined"]
            for base in ["default","tempo"]:
                group["paired"]["combined-"+base]=group["paired"]["clock_combined-"+base]
    r=decision.decide(evaluation,read(OUT/"verification.json"),read(OUT/"selected_development.json"))
    r["passes_same_numerical_gates"]=r.pop("eligible_for_promotion")
    r.update(created_at_utc=now(),eligible_for_promotion=False,
             reason="Secondary diagnostic candidate, not selected by the locked development rule. No post-result switch.",
             evaluation_sha256=sha(OUT/"evaluation.json"))
    write(OUT/"secondary_decision.json",r)
    print("Secondary numerical gates",r["passes_same_numerical_gates"],"not a promotion decision",flush=True)


if __name__=="__main__":main()
