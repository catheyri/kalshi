"""Inspect a historical as-of distribution, optionally simulating regulation scores."""
from shared import *
import argparse
from model import VarianceConfig,predict_distribution,sample_scores
from run import load_prepared

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--game-id',required=True)
    ap.add_argument('--variant',choices=['selected','fully_connected','baseline'],default='selected')
    ap.add_argument('--draws',type=int,default=0)
    a=ap.parse_args();rows,features=load_prepared()
    selection=json.loads((RESULTS/'selection.json').read_text())
    key={'selected':selection['selected'],'fully_connected':selection['family_winners']['context_both'],'baseline':'ctx0_p0_e0'}[a.variant]
    cfg=VarianceConfig(**next(r['config'] for r in selection['finalists'] if r['key']==key))
    ids=np.flatnonzero(features['game_ids']==a.game_id)
    if len(ids)!=1:raise ValueError('Game ID not uniquely present in the research archive')
    i=int(ids[0]);g=rows[i];f={k:v[ids] for k,v in features.items()}
    mean,cov,d=predict_distribution(f,cfg)
    sd=lambda vector:float(np.sqrt(np.asarray(vector)@cov[0]@np.asarray(vector)))
    output={'game_id':a.game_id,'date':g['date'],'home':g['home_name'],'away':g['away_name'],'model':cfg.to_dict(),
        'historical_only':True,'prediction_information_cutoff_day':g['day']-2,
        'score_mean':mean[0].tolist(),'score_covariance':cov[0].tolist(),
        'total_mean':float(mean.sum()),'total_sd':sd([1,1]),'home_margin_mean':float(mean[0,0]-mean[0,1]),'home_margin_sd':sd([1,-1]),
        'component_background_variances':np.diag(d['background_cov'][0]).tolist(),
        'component_rating_variances':np.diag(d['rating_cov'][0]).tolist(),
        'component_total_variances':np.diag(d['component_cov'][0]).tolist(),
        'warning':'Continuous regulation approximation; no overtime, integer-score settlement or live current-season forecast.'}
    if a.draws:
        draw=sample_scores(mean[0],cov[0],draws=a.draws)
        output['simulation']={'draws':a.draws,'mean_scores':draw.mean(axis=0).tolist(),'score_covariance':np.cov(draw.T).tolist(),
                              'total_quantiles_05_50_95':np.quantile(draw.sum(axis=1),[.05,.5,.95]).tolist(),
                              'margin_quantiles_05_50_95':np.quantile(draw[:,0]-draw[:,1],[.05,.5,.95]).tolist()}
    print(json.dumps(output,indent=2))
