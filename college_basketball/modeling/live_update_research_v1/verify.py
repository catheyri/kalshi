"""Causality, invariance and archive checks for the research artifacts."""
from support import *
from personnel import reconstruct
from plot_random_games import rows_for
from replay import clock
import duckdb

def main():
    verify_frozen()
    pri=read(DATA/'component_priors.json')
    assert all(p['latest_source_day'] is None or p['latest_source_day']<=p['game_day']-2 for p in pri.values())
    phase=read(OUT/'phase_fit.json');assert phase['training_season']==2025
    states=read(DATA/'states.json')
    for s in states:
        assert s['score_crosschecked']
        for variant in PROTOCOL['variants']:
            out=state_for(s,variant,phase)
            assert out['score']==s['score'] and out['remaining']==s['remaining'] and out['period']==s['period']
            assert out['team_fouls']==s['team_fouls']
            assert all(v>0 for v in out['ppp_prior'])
        assert state_for(s,'current100',phase)==s
    # Compare full-game construction with physically truncated source prefixes.
    fs=read(ROOT/'data/bulk/manifest.json')['files']
    with duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True) as c:
        reverse=dict(c.execute('select game_id,source_home_away_reversed from games').fetchall())
    sample=['401812065']+read(OUT/'selection.json')['2026'][:4]
    path=ROOT/next(f['path'] for f in fs if f['dataset']=='ncaa_pbp' and f['season']==2026)
    comparisons=0
    with duckdb.connect() as c:
        for gid in sample:
            rows=rows_for(c,path,gid,True);full,_=reconstruct(rows,reverse[gid])
            for period,cut in [(1,300),(1,600),(1,1200),(2,300),(2,600)]:
                before=[r for r in rows if r['period']<period or (r['period']==period and clock(r['clock']) is not None and 1200-clock(r['clock'])<=cut)]
                prefix,_=reconstruct(before,reverse[gid])
                assert full[(period,cut)]==prefix[(period,cut)],(gid,period,cut)
                comparisons+=1
    # Reproduce baseline paths exactly, independent of alternate update order.
    simulations=read(DATA/'simulations.json')
    byid={r['state_id']:r for r in simulations};m=LiveSimulator('frozen')
    candidates=[next(s for s in states if s['season']==2026 and s['time_bucket']==b and s['scope']=='random') for b in ['first_half','halftime','60']]
    for s in candidates:
        seed=(int(s['game_id'])+int(s['anchor_id'])*31+PROTOCOL['seed'])%(2**31-1)
        features={k:v for k,v in s.items() if not k.startswith('actual_')}
        _,final,_=m.draws(features,PROTOCOL['draws_per_state'],seed)
        np.testing.assert_array_equal(final.mean(axis=0),byid[s['state_id']]['models']['current100']['mean_final'])
    verify_frozen()
    write(OUT/'verification.json',dict(verified_at_utc=now(),frozen_artifacts_unchanged=True,pregame_lag_checks=len(pri),variant_state_invariants=len(states)*len(PROTOCOL['variants']),personnel_truncated_prefix_comparisons=comparisons,baseline_exact_replays=len(candidates),training_season_precedes_evaluation=True,defaults_changed=False))
    print('verification passed',flush=True)

if __name__=='__main__':main()
