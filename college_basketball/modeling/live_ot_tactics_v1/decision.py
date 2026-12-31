"""Apply predeclared promotion rules without tuning to fresh results."""
from context import *


def decide(evaluation,verification,development):
    groups=evaluation["groups"]
    primary=groups["fresh"]["overall"]
    late=groups["fresh"]["slices"]["late_close"]
    ot=groups["overtime"]["overall"]
    checks={}
    def upper(name,group,target,metric,limit,comparison="combined-default"):
        x=group["paired"][comparison][target][metric]
        checks[name]=dict(passed=x["ci95"][1]<=limit,observed=x,upper_limit=limit)
    x=primary["paired"]["combined-default"]["total"]["crps"]
    checks["fresh_total_improvement"]=dict(passed=x["mean"]<=-.005 and x["ci95"][1]<0,observed=x)
    upper("fresh_margin",primary,"margin","crps",.03)
    upper("incremental_total",primary,"total","crps",.03,"combined-tempo")
    upper("incremental_margin",primary,"margin","crps",.03,"combined-tempo")
    x=primary["paired"]["combined-tempo"]["ot_brier"]["mean"]
    checks["incremental_ot_brier"]=dict(passed=x<=.001,observed=x,limit=.001)
    upper("late_total",late,"total","crps",.05)
    upper("late_margin",late,"margin","crps",.03)
    upper("overtime_total",ot,"total","crps",.05)
    upper("overtime_margin",ot,"margin","crps",.05)
    upper("overtime_total_mae",ot,"total","mae",.10)
    x=ot["paired"]["combined-default"]["ot_brier"]["mean"]
    checks["overtime_brier"]=dict(passed=x<=.002,observed=x,limit=.002)
    for name,g,n in [("fresh_games",primary,700),("late_games",late,200),("overtime_games",ot,80)]:
        checks[name]=dict(passed=g["games"]>=n,observed=g["games"],minimum=n)
    for name in ["fresh","regression_repeat","regression_fresh"]:
        h=groups[name]["slices"]["halftime"]["models"]
        x=abs(h["combined"]["scores"]["total"]["bias"])-abs(h["default"]["scores"]["total"]["bias"])
        checks[name+"_halftime_bias"]=dict(passed=x<=.20,observed=x,limit=.20)
    checks["mechanics"]=dict(passed=bool(verification["passed"]))
    checks["development_eligible"]=dict(passed=bool(development["promotion_allowed"]))
    return dict(eligible_for_promotion=all(v["passed"] for v in checks.values()),checks=checks)


def main():
    r=decide(read(OUT/"evaluation.json"),read(OUT/"verification.json"),read(OUT/"selected_development.json"))
    r.update(created_at_utc=now(),evaluation_sha256=sha(OUT/"evaluation.json"),protocol_sha256=sha(HERE/"protocol.json"))
    write(OUT/"decision.json",r)
    print("PROMOTION ELIGIBLE" if r["eligible_for_promotion"] else "RETAIN DEFAULTS")
    for k,v in r["checks"].items():print(k,"PASS" if v["passed"] else "FAIL",v.get("observed"))


if __name__=="__main__":main()
