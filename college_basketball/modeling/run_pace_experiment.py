"""Chronological pace tuning, locked test replay, and schedule/rotation diagnostics."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
os.environ['VECLIB_MAXIMUM_THREADS']='1'
import argparse
from collections import Counter,defaultdict
from datetime import date,datetime,timezone,timedelta
import itertools
import json
from pathlib import Path
import platform
import time

import duckdb
import numpy as np
import scipy

from build_game_dataset import ROOT,HERE,sha,write_json
from features_asof import build
from pace import Config,PaceExperiment,FEATURES,metrics,paired_interval,OBSERVATION_LAG_DAYS


def evaluate(games,pred,tier='strict'):
    ids=[i for i,g in enumerate(games) if g['target'] is not None and (tier=='all' or g['tier']==tier)]
    return metrics([games[i]['target'] for i in ids],pred[ids])


def slices(games,pred):
    out={}
    for name,fn in {
        'month':lambda g:(date(1970,1,1)+timedelta(days=g['day'])).strftime('%m'),
        'conference':lambda g:'conference' if g['conference'] else 'nonconference',
        'overtime':lambda g:'OT' if g['status_period']>2 else 'regulation',
        'special_fouls':lambda g:'special' if g['special_foul_game'] else 'ordinary',
        'experience':lambda g:'0-4' if min(g['home_prior_games'],g['away_prior_games'])<5 else '5-14' if min(g['home_prior_games'],g['away_prior_games'])<15 else '15+',
        'rotation':lambda g:'unavailable' if g['rotation_missing'] else 'high (>=.20)' if g['rotation_change']>=.20 else 'low (<.20)',
        'mismatch':lambda g:'high (>=10 points)' if g['strength_mismatch']>=1 else 'low (<10 points)',
    }.items():
        groups=defaultdict(list)
        for i,g in enumerate(games):
            if g['tier']=='strict' and g['target'] is not None:groups[fn(g)].append(i)
        out[name]={key:metrics([games[i]['target'] for i in ids],pred[ids]) for key,ids in sorted(groups.items())}
    return out


def baselines(games,all_games,lane='strict'):
    year=games[0]['season']
    previous=[g['target'] for g in all_games if g['season']==year-1 and g['tier']=='strict' and g['target'] is not None]
    prior=float(np.mean(previous)) if previous else 70.
    total=0.;n=0;teams=defaultdict(list);league=[];raw=[];available=0
    for day,group in itertools.groupby(enumerate(games),key=lambda z:z[1]['day']):
        while available<len(games) and games[available]['day']<=day-OBSERVATION_LAG_DAYS:
            g=games[available]
            if g['tier']=='strict' and g['target'] is not None:
                total+=g['target'];n+=1
                for t in [g['home_id'],g['away_id']]:teams[t].append(g['target'])
            available+=1
        group=list(group);mu=(total+20*prior)/(n+20)
        for i,g in group:
            league.append(mu)
            means=[(sum(teams[t])+5*mu)/(len(teams[t])+5) for t in [g['home_id'],g['away_id']]]
            raw.append(sum(means)/2)
    return {'league':np.array(league),'unadjusted_team_average':np.array(raw)}


def descriptive_drift(games):
    """Retrospective early/late associations, not pregame features or causal effects."""
    strict=[g for g in games if g['tier']=='strict' and g['target'] is not None]
    by_team=defaultdict(lambda:[[],[]])
    for g in strict:
        split=int((date(1970,1,1)+timedelta(days=g['day'])).month<7)
        for t in [g['home_id'],g['away_id']]:by_team[(g['season'],t)][split].append(g['target'])
    deltas=[np.mean(late)-np.mean(early) for early,late in by_team.values() if len(early)>=5 and len(late)>=5]
    return {'team_seasons_with_5_games_each':len(deltas),'mean_Jan_Apr_minus_Nov_Dec':float(np.mean(deltas)) if deltas else None,
            'median_absolute_change':float(np.median(np.abs(deltas))) if deltas else None,
            'interpretation':'Raw within-team change; schedule, state and selection remain confounded.'}


def source_hashes():
    return {p.name:sha(p) for p in sorted(HERE.glob('*.py'))}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,default=ROOT/'data/modeling/pace_v0')
    ap.add_argument('--output',type=Path,default=HERE/'results/pace_v0')
    ap.add_argument('--stage',choices=['tune','test'],required=True)
    ap.add_argument('--config',type=Path,default=HERE/'configs/pace_v0.json')
    args=ap.parse_args();spec=json.loads(args.config.read_text())
    summary=json.loads((args.data/'dataset_summary.json').read_text())
    if not summary['complete']:raise ValueError('Full-schedule build required')
    if sha(args.data/'game_labels.json')!=summary['label_sha256']:raise ValueError('Changed labels')
    args.output.mkdir(parents=True,exist_ok=True)
    run=args.output/'run_manifest.json'
    manifest={'created_at_utc':datetime.now(timezone.utc).isoformat(),'config':spec,
              'config_sha256':sha(args.config),'dataset_summary':summary,'source_hashes':source_hashes(),
              'runtime':{'python':platform.python_version(),'numpy':np.__version__,
                         'scipy':scipy.__version__,'duckdb':duckdb.__version__}}
    if args.stage=='tune':
        if run.exists():raise ValueError('Refuse to overwrite experiment; choose a new output')
        write_json(run,manifest)
        features=build(args.data)
        manifest['features_sha256']=sha(args.data/'features.json')
        manifest['player_feature_audit_sha256']=sha(args.data/'player_feature_audit.json')
        write_json(run,manifest)
    else:
        saved=json.loads(run.read_text())
        for k in ['config_sha256','source_hashes']:
            if saved[k]!=manifest[k]:raise ValueError('Experiment implementation/config changed after tuning')
        if (saved['dataset_summary']!=summary or saved['features_sha256']!=sha(args.data/'features.json')
                or saved['player_feature_audit_sha256']!=sha(args.data/'player_feature_audit.json')):
            raise ValueError('Experiment data changed after tuning')
        features=json.loads((args.data/'features.json').read_text())
    # Complete denominator is retained; model and common evaluation population are explicit.
    games=[g for g in features if g['in_scope']]
    exp=PaceExperiment(games,spec['baseline_prior'],spec['baseline_penalty'],spec['context_penalty'])
    val_year=spec['validation_season'];test_year=spec['test_season']
    val_games=exp.prepared(val_year,'team','strict')['games']
    val_preds={};grid=[];start=time.monotonic()
    if args.stage=='tune':
        for lane,variant in itertools.product(spec['training_lanes'],spec['variants']):
            for h,lam,rho in itertools.product(spec['half_lives_days'],spec['shrinkages'],spec['carryovers']):
                cfg=Config(h,lam,rho,variant,lane)
                pred,_=exp.replay(val_year,cfg)
                val_preds[cfg.key]=pred
                grid.append({'key':cfg.key,'config':cfg.to_dict(),**evaluate(val_games,pred)})
            print(f'Tuned {lane}/{variant}: {len(grid)} configurations, {time.monotonic()-start:.1f}s',flush=True)
        finalists=[];recommended=[];comparisons={}
        for lane,variant in itertools.product(spec['training_lanes'],spec['variants']):
            group=[r for r in grid if r['config']['lane']==lane and r['config']['variant']==variant]
            flat=min((r for r in group if r['config']['half_life'] is None),key=lambda r:r['mae'])
            decay=min((r for r in group if r['config']['half_life'] is not None),key=lambda r:r['mae'])
            comparison=paired_interval(val_games,val_preds[decay['key']],val_preds[flat['key']])
            comparisons[f'{lane}/{variant}']=comparison
            pick=decay if comparison['high']<0 else flat
            finalists.extend([flat,decay]);recommended.append(pick)
        selected=min(recommended,key=lambda r:r['mae'])
        selection={'locked_at_utc':datetime.now(timezone.utc).isoformat(),'test_season':test_year,
                   'selection_rule':spec['selection'],'selected':selected,'finalists':finalists,
                   'decay_minus_flat_validation':comparisons,
                   'caution':'Intervals do not account for hyperparameter search; held-out test is the separate confirmation.'}
        write_json(args.output/'validation_grid.json',grid)
        write_json(args.output/'selection.json',selection)
        records=[]
        for r in finalists:
            for g,p in zip(val_games,val_preds[r['key']]):
                records.append({'game_id':g['game_id'],'day':g['day'],'tier':g['tier'],'target':g['target'],'model':r['key'],'prediction':float(p)})
        write_json(args.data/'validation_predictions.json',records)
        write_json(args.output/'validation_baselines.json',{k:evaluate(val_games,p) for k,p in baselines(val_games,games).items()})
        print('LOCKED',json.dumps(selected),flush=True)
        return
    selection=json.loads((args.output/'selection.json').read_text())
    if (args.output/'test_results.json').exists():raise ValueError('Test already evaluated; do not overwrite')
    test_games=exp.prepared(test_year,'team','strict')['games']
    predictions={};results={};details=[]
    for row in selection['finalists']:
        cfg=Config(**row['config']);pred,detail=exp.replay(test_year,cfg,details=True)
        predictions[cfg.key]=pred
        results[cfg.key]={'config':cfg.to_dict(),'strict':evaluate(test_games,pred),'estimated':evaluate(test_games,pred,'estimated'),
                          'slices':slices(test_games,pred)}
        details.extend({**g,**d,'model':cfg.key} for g,d in zip(test_games,detail))
    comparisons={}
    for lane,variant in itertools.product(spec['training_lanes'],spec['variants']):
        family=[r for r in selection['finalists'] if r['config']['lane']==lane and r['config']['variant']==variant]
        flat=next(r for r in family if r['config']['half_life'] is None)
        decay=next(r for r in family if r['config']['half_life'] is not None)
        comparisons[f'{lane}/{variant}']=paired_interval(test_games,predictions[decay['key']],predictions[flat['key']])
    context_comparisons={}
    for lane in spec['training_lanes']:
        for family in ['flat','decay']:
            rows_by_variant={r['config']['variant']:r for r in selection['finalists']
                if r['config']['lane']==lane and (r['config']['half_life'] is None)==(family=='flat')}
            for improved,base in [('calendar','team'),('rotation','calendar')]:
                context_comparisons[f'{lane}/{family}/{improved}-minus-{base}']=paired_interval(
                    test_games,predictions[rows_by_variant[improved]['key']],predictions[rows_by_variant[base]['key']])
    selected=selection['selected'];cfg=Config(**selected['config'])
    cut=max(g['day'] for g in test_games)+OBSERVATION_LAG_DAYS;coef=exp.fit_at(test_year,cut,cfg)
    names={g['home_id']:g['home_name'] for g in games};names.update({g['away_id']:g['away_name'] for g in games})
    artifact={'model':cfg.to_dict(),'as_of_utc':str(date(1970,1,1)+timedelta(days=cut)),
              'trained_through_season':test_year,'prediction_units':'regulation possessions per team',
              'baseline':float(coef[0]),'team_effects':{str(t):{'name':names[t],'effect':float(coef[i+1])} for i,t in enumerate(exp.teams)},
              'context_coefficients':dict(zip(FEATURES[cfg.variant],map(float,coef[1+len(exp.teams):]))),
              'unknown_team_effect':0.,'selection_sha256':sha(args.output/'selection.json'),
              'warning':'Historical end-of-2026-season fit, not current-season/live calibration.'}
    write_json(args.output/'model.json',artifact)
    write_json(args.data/'test_predictions.json',details)
    b=baselines(test_games,games)
    test={'evaluated_at_utc':datetime.now(timezone.utc).isoformat(),'selection_sha256':sha(args.output/'selection.json'),
          'selected_key':selected['key'],'models':results,'decay_minus_flat':comparisons,
          'context_comparisons':context_comparisons,
          'baselines':{k:evaluate(test_games,p) for k,p in b.items()},
          'selected_minus_baselines':{k:paired_interval(test_games,predictions[selected['key']],p) for k,p in b.items()},
          'coverage':{'all_scheduled':len(features),'scope_games':len(games),
                      'by_season':{str(s):{'scope':len([g for g in games if g['season']==s]),
                                         'tiers':dict(Counter(g['tier'] for g in games if g['season']==s))} for s in spec['seasons']}},
          'raw_early_late_drift':descriptive_drift(games),
          'full_prediction_path':str((args.data/'test_predictions.json').relative_to(ROOT))}
    write_json(args.output/'test_results.json',test)
    if source_hashes()!=json.loads(run.read_text())['source_hashes']:raise ValueError('Code changed during experiment')
    print(json.dumps({'selected':selected['key'],'test':results[selected['key']]['strict'],'comparisons':comparisons,'baselines':test['baselines']},indent=2),flush=True)


if __name__=='__main__':main()
