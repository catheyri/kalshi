"""Reproduce frozen means, extract as-of rating uncertainty and calibration data."""
from shared import *
from efficiency_uncertainty import replay_uncertainty
from calibration import build_features
from model import VarianceConfig,predict_distribution


def prepare():
    require_new(RESULTS/'preparation.json')
    require_new(DATA/'features.npz')
    DATA.mkdir(parents=True,exist_ok=True);RESULTS.mkdir(parents=True,exist_ok=True)
    contract=frozen_contract()
    rows,inputs,effkey=panel()
    oldmanifest=json.loads((MODEL/'results/research_cycle_v1/07_joint/manifest.json').read_text())
    if inputs!=oldmanifest['inputs']:
        raise ValueError('Frozen joint-model inputs changed')
    efficiency_games=json.loads((ROOT/'data/modeling/efficiency_v0/games.json').read_text())
    efficiency_games=[g for g in efficiency_games if g['in_scope'] and g['day'] is not None]
    em=load_efficiency_module()
    experiment=em.EfficiencyExperiment(efficiency_games)
    selected=json.loads((MODEL/'efficiency/results/v0/selection.json').read_text())['selected']
    cfg=em.Config(**selected['config'])
    audits={};information=[];uncertainties=[]
    for season in [2025,2026]:
        sg=[g for g in rows if g['season']==season]
        d=experiment.prepared(season)
        assert [g['game_id'] for g in sg]==[g['game_id'] for g in d['games']]
        u,info,audit=replay_uncertainty(experiment,season,cfg,np.array([g['ppp'] for g in sg]))
        uncertainties.append(u);information.append(info);audits[str(season)]=audit
        print(f'Reproduced efficiency means and rating uncertainty: {season}, {len(sg)} games',flush=True)
    rating=np.zeros((len(rows),3,3))
    rating[:,0,0]=[g['latent_variance'] for g in rows]
    rating[:,1:,1:]=np.concatenate(uncertainties)
    pace_history=json.loads((ROOT/'data/modeling/research_cycle_v1/games.json').read_text())
    features=build_features(rows,pace_history,rating)
    original=np.load(ROOT/'data/modeling/research_cycle_v1/07_joint.npz',allow_pickle=False)
    oldpace=np.load(ROOT/'data/modeling/research_cycle_v1/05_distribution_scales.npz',allow_pickle=False)
    features.update(
        game_ids=np.array([g['game_id'] for g in rows]),
        seasons=np.array([g['season'] for g in rows]),days=np.array([g['day'] for g in rows]),
        pace_mean=np.array([g['baseline_prediction'] for g in rows]),
        ppp_mean=np.array([g['ppp'] for g in rows]),rating_cov=rating,
        score_mean=np.vstack([original[f'{s}_components_joint_mean'] for s in [2025,2026]]),
        reference_score_cov=np.vstack([original[f'{s}_components_joint_cov'] for s in [2025,2026]]),
        information_games=np.vstack(information))
    _,cov,_=predict_distribution(features,VarianceConfig(False,0,0))
    np.testing.assert_allclose(cov,features['reference_score_cov'],atol=1e-9,rtol=0)
    _,_,context=predict_distribution(features,VarianceConfig(True,0,0))
    for season in [2025,2026]:
        m=features['seasons']==season
        np.testing.assert_allclose(context['component_cov'][m,0,0],oldpace[f'{season}_context_normal']**2,atol=1e-10,rtol=0)
    assert np.all(features['latest_calibration_day']<=features['days']-2)
    np.savez_compressed(DATA/'features.npz',**features)
    write(DATA/'panel.json',rows)
    write(RESULTS/'efficiency_temporal_audit.json',audits)
    files={str((DATA/f).relative_to(ROOT)):sha(DATA/f) for f in ['features.npz','panel.json']}
    dependencies=['shared.py','prepare.py','efficiency_uncertainty.py','calibration.py','model.py']
    write(RESULTS/'preparation.json',{'created_at':now(),'contract':contract,'inputs':inputs,'files':files,
        'source_hashes':{f:sha(HERE/f) for f in dependencies},'config_sha256':sha(HERE/'config.json'),
        'rows':len(rows),'efficiency_model':effkey,'checks':{'mean_forecasts_reproduced':True,'original_joint_covariance_reproduced':True,'context_pace_variance_reproduced':True,'lag_checks_passed':True},
        'rating_convention':'Pace latent covariance + 0.02-scaled inverse-curvature PPP covariance; block-independent parameter errors. Scale calibrated in candidate grid.',
        'prior_convention':'100 total-error pseudo-observations assigned the upcoming rating covariance, which cancels on subtraction/addition.'})
    print('Prepared',len(rows),'games; exact baseline and pace-context parity passed',flush=True)

if __name__=='__main__':prepare()
