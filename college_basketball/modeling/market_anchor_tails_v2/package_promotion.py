"""Post-evaluation packaging only; no fitting, reselection or study mutation."""
from experiment import *
from datetime import datetime,timedelta,timezone


def main():
    anchor=read(OUT/"anchor_results.json");tail=read(OUT/"tail_results.json")
    assert {k:v["passes"]for k,v in anchor["decisions"].items()}==dict(winner=False,total=True,margin=False)
    assert not any(v["passes"]for v in tail["decisions"].values())
    dest=ROOT/"modeling/defaults";registry=read(dest/"registry.json")
    assert registry["release_id"]=="cbb-defaults-2026-12-31-market-priors"
    registry["previous_release_id"]=registry["release_id"]
    registry["release_id"]="cbb-defaults-2026-12-31-strong-total-anchor"
    registry["created_at_utc"]=now()
    config=registry["market_conditioning"]
    config.pop("total_margin_weight");config.pop("total_margin_prior")
    config.update(winner_weight=.5,total_weight=1.,margin_weight=.5,
        winner_prior="winner_half",total_prior="joint_full",margin_prior="joint_half",
        joint_reference_prior="joint_half",
        missing_total="Total uses the full winner-only shift; winner and margin retain their half shifts. No missing total price is inferred.",
        scope="Supplied checked pregame prices and as-of priors. Separate winner, total and margin heads are unreconciled. joint_reference retains coherent half-anchor paths. No automatic feed or betting cutoff.",
        stronger_anchor_validation_window="Pregame/H1/halftime and H2 with at least 240 seconds remaining. Two-minute states are diagnostic only; later forecasts continue the same fixed anchor without a new OT-state validation claim.",
        evidence="modeling/market_anchor_tails_v2/report.md",evaluation_games=800,development_games=1000,
        historical_partial_anchor_evidence="modeling/market_priors_v1/report.md")
    latest=registry["latest_research"]
    latest.update(reviewed_at_utc=now(),defaults_changed=True,
        market_anchor_status="Disjoint 1000-development/800-evaluation follow-up promotes full joint anchoring for totals only: CRPS 6.444000 to 6.388702; both periods improve and locked gates pass. Keep half winner and margin weights: full winner and 75% margin fail temporal replication.",
        distribution_decision="Market-conditioned final/live tails tested through the provisional four-minute cutoff. Native total tails beat recalibrated normal, Student-t and skew-normal. Selected Student-t margins fail temporal transfer and do not beat matched normal. No marginal or joint distribution promotion; cached regulation pregame normal remains unchanged.",
        late_game_priority="User deprioritized new very-late/OT engine research and suggested stopping new bets around four minutes. This is an evaluation boundary, not an installed execution rule.")
    for item in registry["experimental"]:
        if item["model"]=="full_market_anchor_and_market_plus_tempo_clock":
            item.update(model="stronger_winner_margin_anchors_and_market_plus_tempo_clock",
                reason="Full total anchoring separately passed and is promoted. Full winner anchoring remains uncertain; 75% margin improves pooled CRPS but slightly worsens March-April and fails the locked repeat-period gate. Tempo/clock repair remains unpromoted and very-late work is deprioritized.",
                evidence="modeling/market_anchor_tails_v2/report.md")
    registry["experimental"].append(dict(model="market_conditioned_live_tail_calibration",
        reason="Native totals win development and reserved tail scoring. Student-t margins improve March-April but worsen November-December versus the same-anchor native simulator; pooled improvement is uncertain and shape adds no clear advantage over matched normal. No promotion.",
        evidence="modeling/market_anchor_tails_v2/report.md"))
    markets={r["game_id"]:r for r in read(DATA/"markets.json")};pre=read(DATA/"pregame_inputs.json")
    states={(r["game_id"],r["checkpoint"]):r for r in read(DATA/"selected_states.json")}
    checkpoints=["pregame","halftime","p2_240","p2_120"]
    gids=[next(g for g in sorted(markets)if markets[g]["split"]!="development"and ("total"in markets[g]["lines"])==has and all((g,cp)in states for cp in checkpoints))for has in [True,False]]
    fixtures=[];paths={}
    for gid in gids:
        m=markets[gid];s=pre[gid];a=read(DATA/"anchors"/(gid+".json"))
        prior={k:s[k]for k in ["game_id","day","season","team_ids","pace_prior","ppp_prior"]}
        prior["asof_time"]=(datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(days=s["day"]-1)).isoformat()
        market=dict(game_id=gid,start_time=m["start_ts"],**{side:dict(team_id=m[side+"_id"],probability=m[side+"_quote"]["p"],timestamp=m[side+"_quote"]["ts"])for side in ["home","away"]})
        if "total"in m["lines"]:
            q=m["lines"]["total"];market["total"]=dict(strike=q["strike"],probability=q["probability"],timestamp=q["execution_ts"],direction="over")
        with np.load(DATA/"draws"/(gid+".npz"))as z:
            for cp in checkpoints:
                i=len(fixtures)
                message=dict(pregame=prior,market=market,state=inputs(states[gid,cp]),pregame_forecast=cp=="pregame",total_line=145.5,home_handicap=-3.5)
                fixtures.append(dict(message=message,checkpoint=cp,seed=(int(gid)+SEED+1000003+CHECKPOINTS.index(cp)*31013)%(2**31-1),winner_anchor=a["winner"],joint_anchor=a["joint"]))
                for head,variant in [("winner","winner_50"),("total","joint_100"),("margin","joint_50")]:paths[f"{i}_{head}"]=z[cp+"__"+variant]
    write(dest/"strong_total_test_fixtures.json",fixtures)
    np.savez_compressed(dest/"strong_total_test_paths.npz",**paths)
    write(dest/"registry.json",registry)
    write(OUT/"promotion.json",dict(packaged_utc=now(),release_id=registry["release_id"],
        promoted={"total":"joint_100/native"},retained={"winner":"winner_50","margin":"joint_50/native","joint_reference":"joint_50"},
        output_contract="Schema 2; total and margin probabilities are separate heads. joint_reference explicitly exposes the old coherent half-anchor paths, not a joint distribution spanning promoted heads.",
        betting_cutoff_installed=False,source_decisions={"anchors":sha(OUT/"anchor_results.json"),"tails":sha(OUT/"tail_results.json")},
        fixture_games=gids,fixture_states=len(fixtures),verification_pending=True))


if __name__=="__main__":main()
