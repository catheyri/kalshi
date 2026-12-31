"""Freeze validation-selected variance models before the 2026 comparison."""
from shared import *
import argparse,itertools,platform
from model import VarianceConfig,predict_distribution
from evaluate import evaluate,masks


def load_prepared():
    manifest=json.loads((RESULTS/'preparation.json').read_text())
    if frozen_contract()!=manifest['contract']:
        raise ValueError('Upstream frozen contract changed')
    if sha(HERE/'config.json')!=manifest['config_sha256']:
        raise ValueError('Configuration changed after preparation')
    for name,digest in manifest['source_hashes'].items():
        if sha(HERE/name)!=digest:raise ValueError('Preparation dependency changed: '+name)
    for name,digest in manifest['files'].items():
        if sha(ROOT/name)!=digest:raise ValueError('Prepared input changed: '+name)
    z=np.load(DATA/'features.npz',allow_pickle=False)
    return json.loads((DATA/'panel.json').read_text()),{k:z[k] for k in z.files}


def slice_data(rows,features,season):
    m=features['seasons']==season
    selected=[g for g,k in zip(rows,m) if k]
    f={k:v[m] for k,v in features.items()}
    assert [g['game_id'] for g in selected]==f['game_ids'].tolist()
    return selected,f


def configs():
    return [VarianceConfig(c,p,e) for c,p,e in itertools.product([False,True],CONFIG['pace_multipliers'],CONFIG['efficiency_multipliers'])]


def selection_key(row):
    c=row['config']
    return (row['scores']['all_scores']['mean_nll'],sum([c['context'],c['pace_multiplier']>0,c['efficiency_multiplier']>0]),c['pace_multiplier']+c['efficiency_multiplier'],row['key'])


def run(stage):
    rows,features=load_prepared()
    sources=code_hashes()
    if stage=='tune':
        require_new(RESULTS/'run_manifest.json');require_new(RESULTS/'selection.json')
        write(RESULTS/'run_manifest.json',{'created_at':now(),'sources':sources,'preparation_sha256':sha(RESULTS/'preparation.json'),'config':CONFIG,'config_sha256':sha(HERE/'config.json'),'runtime':{'python':platform.python_version(),'numpy':np.__version__}})
        year=CONFIG['validation_season'];candidates=configs()
        rr,ff=slice_data(rows,features,year)
        u=ff['rating_cov'];ui=u[:,0,0]/16+(u[:,1,1]+u[:,2,2])/.0196
        cutoff=float(np.quantile(ui,.75))
    else:
        require_new(RESULTS/'comparison.json')
        manifest=json.loads((RESULTS/'run_manifest.json').read_text())
        if sources!=manifest['sources'] or sha(HERE/'config.json')!=manifest['config_sha256'] or sha(RESULTS/'preparation.json')!=manifest['preparation_sha256']:
            raise ValueError('Implementation/configuration changed after validation lock')
        selection=json.loads((RESULTS/'selection.json').read_text())
        if sha(RESULTS/'selection.json')!=json.loads((RESULTS/'selection_lock.json').read_text())['sha256']:
            raise ValueError('Selection changed')
        year=CONFIG['comparison_season'];candidates=[VarianceConfig(**r['config']) for r in selection['finalists']]
        cutoff=selection['high_uncertainty_threshold'];rr,ff=slice_data(rows,features,year)
    groups=masks(rr,ff,cutoff)
    grid=[];arrays={'game_ids':ff['game_ids'],'score_mean':ff['score_mean']};losses={};diagnostics={}
    for cfg in candidates:
        mean,cov,details=predict_distribution(ff,cfg)
        np.testing.assert_array_equal(mean,ff['score_mean'])
        results={}
        for name,mask in groups.items():
            score,nll,crps=evaluate(rr,mean,cov,mask);results[name]=score
            if name=='all_scores':losses[cfg.key]=(nll,crps)
        diagnostics[cfg.key]={
            'background_projection_games':int(details['background_projected'].sum()),
            'context_floor_games':int(details['context_variance_floored'].sum()),
            'mean_component_rating_variance':np.mean(np.diagonal(details['rating_cov'],axis1=1,axis2=2),axis=0).tolist(),
            'mean_component_background_variance':np.mean(np.diagonal(details['background_cov'],axis1=1,axis2=2),axis=0).tolist(),
            'mean_component_total_variance':np.mean(np.diagonal(details['component_cov'],axis1=1,axis2=2),axis=0).tolist(),
        }
        arrays[cfg.key+'_cov']=cov
        grid.append({'key':cfg.key,'config':cfg.to_dict(),'scores':results,'diagnostics':diagnostics[cfg.key]})
        print(stage,cfg.key,round(results['all_scores']['mean_nll'],6),flush=True)
    prediction_path=DATA/('validation.npz' if stage=='tune' else 'comparison.npz')
    require_new(prediction_path);np.savez_compressed(prediction_path,**arrays)
    if stage=='tune':
        winner=min(grid,key=selection_key)
        families={
            'baseline':lambda c:not c['context'] and c['pace_multiplier']==0 and c['efficiency_multiplier']==0,
            'context_only':lambda c:c['context'] and c['pace_multiplier']==0 and c['efficiency_multiplier']==0,
            'context_pace':lambda c:c['context'] and c['pace_multiplier']>0 and c['efficiency_multiplier']==0,
            'context_efficiency':lambda c:c['context'] and c['pace_multiplier']==0 and c['efficiency_multiplier']>0,
            'context_both':lambda c:c['context'] and c['pace_multiplier']>0 and c['efficiency_multiplier']>0,
            'ratings_without_context':lambda c:not c['context'] and (c['pace_multiplier']>0 or c['efficiency_multiplier']>0),
        }
        best={name:min((r for r in grid if condition(r['config'])),key=selection_key) for name,condition in families.items()}
        finalist={r['key']:r for r in [winner]+list(best.values())}
        write(RESULTS/'validation_grid.json',grid)
        selection={'locked_at':now(),'selected':winner['key'],'family_winners':{k:v['key'] for k,v in best.items()},
            'finalists':[{'key':r['key'],'config':r['config']} for r in finalist.values()],
            'high_uncertainty_threshold':cutoff,'prediction_sha256':sha(prediction_path),'evaluation_status':CONFIG['evaluation_status']}
        write(RESULTS/'selection.json',selection)
        write(RESULTS/'selection_lock.json',{'sha256':sha(RESULTS/'selection.json')})
        print('LOCKED',json.dumps(selection),flush=True)
    else:
        benchmark='ctx0_p0_e0';population=[g for g,k in zip(rr,groups['all_scores']) if k]
        comparisons={}
        for row in grid:
            key=row['key'];nll,crps=losses[key];bn,bc=losses[benchmark]
            comparisons[key]={'nll_minus_baseline':paired_score_interval(population,nll,bn),'crps_minus_baseline':paired_score_interval(population,crps,bc)}
        output={'evaluated_at':now(),'selected':selection['selected'],'selection_sha256':sha(RESULTS/'selection.json'),
            'models':{r['key']:r for r in grid},'paired_comparisons':comparisons,
            'prediction_sha256':sha(prediction_path),'evaluation_status':CONFIG['evaluation_status']}
        write(RESULTS/'comparison.json',output)
        # Decomposition is archived for the overall choice and fully connected finalist.
        for name,key in [('selected',selection['selected']),('fully_connected',selection['family_winners']['context_both'])]:
            cfg=next(c for c in candidates if c.key==key);_,_,dd=predict_distribution(ff,cfg)
            np.savez_compressed(DATA/(name+'_decomposition.npz'),game_ids=ff['game_ids'],**dd)
        print('COMPLETED',selection['selected'],json.dumps(comparisons[selection['selected']]),flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--stage',choices=['tune','compare'],required=True)
    run(ap.parse_args().stage)
