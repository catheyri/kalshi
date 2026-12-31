"""Read-only integrity, decomposition and selected-forecast reproduction checks."""
from shared import *
from model import VarianceConfig,predict_distribution
from run import load_prepared,slice_data


def verify():
    rows,f=load_prepared();manifest=json.loads((RESULTS/'run_manifest.json').read_text())
    assert code_hashes()==manifest['sources']
    selection=json.loads((RESULTS/'selection.json').read_text());comparison=json.loads((RESULTS/'comparison.json').read_text())
    assert sha(RESULTS/'selection.json')==comparison['selection_sha256']
    assert sha(DATA/'comparison.npz')==comparison['prediction_sha256']
    assert sha(DATA/'validation.npz')==selection['prediction_sha256']
    rows,t=slice_data(rows,f,2026);saved=np.load(DATA/'comparison.npz')
    for row in selection['finalists']:
        mean,cov,details=predict_distribution(t,VarianceConfig(**row['config']))
        np.testing.assert_array_equal(mean,saved['score_mean'])
        np.testing.assert_allclose(cov,saved[row['key']+'_cov'],rtol=0,atol=1e-10)
        np.testing.assert_allclose(cov,details['score_background_linear']+details['score_rating_linear']+details['score_product_quadratic'],rtol=0,atol=1e-10)
    print(json.dumps({'verified_at':now(),'upstream_unchanged':True,'frozen_mean_and_context_parity':True,'finalists_reproduced':len(selection['finalists']),'lag_passed':bool(np.all(f['latest_calibration_day']<=f['days']-2))},indent=2))

if __name__=='__main__':verify()
