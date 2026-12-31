from common import *

if __name__=='__main__':
    candidates=[{'name':'baseline'},
        {'name':'pace_gap','features':BASE+['rating_gap']},
        {'name':'pace_product','features':BASE+['rating_product']},
        {'name':'gap_product','features':BASE+['rating_gap','rating_product']},
        {'name':'nonlinear','features':BASE+['rating_gap','rating_product','rating_level_squared']}]
    selected,_=study_mean('03_matchups',candidates)
    games=load();tg=season_games(games,2026);z=np.load(DATA/'03_matchups.npz')
    groups={'fast_fast':[(g['home_pace_effect']>1.5 and g['away_pace_effect']>1.5) for g in tg],
            'slow_slow':[(g['home_pace_effect']< -1.5 and g['away_pace_effect']< -1.5) for g in tg],
            'fast_slow':[(min(g['home_pace_effect'],g['away_pace_effect'])< -1.5 and max(g['home_pace_effect'],g['away_pace_effect'])>1.5) for g in tg]}
    output={name:{key:evaluate(tg,z['t_'+key],mask) for key in ['baseline',selected]} for name,mask in groups.items()}
    spec=next(s for s in candidates if s['name']==selected);_,_,_,state=run_variant(games,2026,spec)
    output['end_context_coefficients']=dict(zip(spec.get('features',BASE),map(float,state['mean'][state['nstatic']-len(spec.get('features',BASE)):state['nstatic']])))
    write(RESULTS/'03_matchups/diagnostics.json',output);print(json.dumps(output,indent=2))
