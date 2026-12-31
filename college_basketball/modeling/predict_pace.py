"""Predict a matchup from an exported historical model; context must be as-of."""
import argparse
import json
from pathlib import Path


def predict(model,home_id,away_id,context=None):
    if str(home_id)==str(away_id):raise ValueError('A team cannot play itself')
    context=context or {}
    missing=set(model['context_coefficients'])-set(context)
    if missing:raise ValueError('Required as-of context: '+', '.join(sorted(missing)))
    effects=model['team_effects']
    unknown=[str(t) for t in [home_id,away_id] if str(t) not in effects]
    value=model['baseline']+sum(effects.get(str(t),{'effect':model['unknown_team_effect']})['effect'] for t in [home_id,away_id])
    value+=sum(coef*context[name] for name,coef in model['context_coefficients'].items())
    return {'regulation_possessions_per_team':value,'unknown_teams':unknown,'model_as_of':model['as_of_utc']}


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--model',type=Path,default=Path(__file__).parent/'results/pace_v0/model.json')
    ap.add_argument('--home-id',required=True)
    ap.add_argument('--away-id',required=True)
    ap.add_argument('--context',default='{}',help='JSON object containing required as-of feature values')
    a=ap.parse_args()
    print(json.dumps(predict(json.loads(a.model.read_text()),a.home_id,a.away_id,json.loads(a.context)),indent=2))
