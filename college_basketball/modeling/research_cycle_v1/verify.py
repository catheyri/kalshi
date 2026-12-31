"""Read-only reproduction of key forecasts and frozen-input/code integrity checks."""
from common import *


def verify():
    manifest=json.loads((RESULTS/'input_manifest.json').read_text())
    assert source_contract()==manifest['contract'], 'An original model source/input changed'
    for file,key in [('games.json','games_sha256'),('baseline.npz','baseline_sha256'),('player_delta.json','players_sha256')]:
        assert sha(DATA/file)==manifest[key],file
    assert sha(ROOT/'data/dataset/v1/dataset.duckdb')==manifest['dataset_sha256']
    assert sha(HERE/'coach_sources.json')==manifest['coach_registry_sha256']
    checked=0
    for path in RESULTS.glob('*/manifest.json'):
        m=json.loads(path.read_text())
        for name,expected in m.get('code_hashes',{}).items():
            source=HERE/name
            if path.parent.name=='06_halves' and name=='study06_timing.py':source=HERE/'study06_timing_initial.py'
            assert sha(source)==expected, f'Changed recorded source {path.parent.name}/{name}'
            checked+=1
        for name,expected in m.get('inputs',{}).items():assert sha(ROOT/name)==expected,name
        for file,key in [('games.json','games_sha256'),('baseline.npz','baseline_sha256'),('player_delta.json','player_delta_sha256')]:
            if key in m:assert sha(DATA/file)==m[key]
    for row in json.loads((RESULTS/'coach_source_audit.json').read_text()):
        assert row.get('coach_name_present')
        assert sha(DATA/'coach_sources'/row['file'])==row['sha256']
    games=load();base=np.load(DATA/'baseline.npz');checks={}
    for season,stage in [(2025,'validation'),(2026,'test')]:
        sg=season_games(games,season)
        p=ResearchFilter(games).replay(season,DriftConfig(1,5,.5))[0]
        np.testing.assert_allclose(p,base['p'+str(season)],atol=1e-10,rtol=0)
        decay=PaceExperiment(games).replay(season,Config(30,1,.5,'rotation','combined'))[0]
        if season==2025:
            expected=next(r for r in json.loads((MODEL/'results/pace_v0/validation_grid.json').read_text()) if r['key']=='combined_rotation_h30_l1_r0.5')
        else:expected=json.loads((MODEL/'results/pace_v0/test_results.json').read_text())['models']['combined_rotation_h30_l1_r0.5']['strict']
        measured=evaluate(sg,decay)
        for key in ['mae','rmse','bias']:assert abs(measured[key]-expected[key])<1e-10
        ctxspec=next(c for c in json.loads((RESULTS/'02_context/manifest.json').read_text())['candidates'] if c['name']=='full_context')
        ctx=run_variant(games,season,ctxspec)[0];saved=np.load(DATA/'02_context.npz')[('v_' if season==2025 else 't_')+'full_context']
        np.testing.assert_allclose(ctx,saved,atol=1e-10,rtol=0)
        checks[str(season)]={'baseline':evaluate(sg,p),'decay30':measured,'context':evaluate(sg,ctx)}
    a=np.load(DATA/'06_halves.npz');b=np.load(DATA/'06_halves_v2.npz')
    for key in a.files:np.testing.assert_allclose(a[key],b[key],atol=1e-10,rtol=0)
    output={'verified_at':now(),'original_source_contract_unchanged':True,'dataset_hash_unchanged':True,'study_source_hash_checks':checked,'coach_pages':12,'forecast_reproduction':checks,'half_run_amendment_numerically_identical':True}
    print(json.dumps(output,indent=2))
    return output

if __name__=='__main__':verify()
