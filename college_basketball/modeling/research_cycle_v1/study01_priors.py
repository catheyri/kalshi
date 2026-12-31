from common import *


def cohort(games):
    rows=json.loads((HERE/'coach_sources.json').read_text())['rows'];keys={(r['season'],r['team_id']) for r in rows}
    return [any((g['season'],g[s+'_id']) in keys and g[s+'_prior_games']<5 for s in ['home','away']) for g in games]

if __name__=='__main__':
    candidates=[{'name':f'prior_l{l}_r{r}','shrinkage':l,'carryover':r} for l in [1,5,20] for r in [0.,.5,1.]]
    candidates += [{'name':'roster_continuity','features':BASE+['continuity_prior','returning_missing']},
                   {'name':'roster_level','features':BASE+['returning_share','returning_missing']}]
    study_mean('01_priors',candidates,objective='early')
    study_mean('01_coach_pilot',[{'name':f'coach_mix_{a}','options':{'coach_mix':a}} for a in [0.,.5,1.]],cohort=cohort)
