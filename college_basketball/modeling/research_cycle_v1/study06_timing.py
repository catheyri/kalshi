from common import *
from distributions import paired_score_interval
from collections import defaultdict
import duckdb,gzip


def half_models(games,season,monthly):
    pred=[]
    for half in [1,2]:
        rows=[{**g,'target':g['half'+str(half)],'reliability_weight':g['reliability_weight'] if g['half'+str(half)] is not None else 0.} for g in games]
        pred.append(ResearchFilter(rows,baseline=35.).replay(season,DriftConfig(monthly,5,.5,observation_std=3.))[0])
    return np.column_stack(pred)


def half_metrics(games,p):
    m=strict(games);y=np.array([[g['half1'] or 0,g['half2'] or 0] for g in games])
    return {'full_game':evaluate(games,p.sum(axis=1)), 'first_half':metrics(y[m,0],p[m,0]),'second_half':metrics(y[m,1],p[m,1])}


def halftime(games,p):
    x=np.array([[1., (g['half1'] or p[i,0])-p[i,0], abs((g['home_points1'] or 0)-(g['away_points1'] or 0))/10, float(abs((g['home_points1'] or 0)-(g['away_points1'] or 0))<6)] for i,g in enumerate(games)])
    y=np.array([(g['half2'] or p[i,1])-p[i,1] for i,g in enumerate(games)]);valid=strict(games)&np.array([g['home_points1'] is not None and g['away_points1'] is not None for g in games]);days=np.array([g['day'] for g in games]);weeks=(days+3)//7;pred=p[:,1].copy()
    for week in np.unique(weeks):
        train=valid&(days<=week*7-5);test=weeks==week
        if not train.any():continue
        coef=np.linalg.solve(x[train].T@x[train]+20*np.eye(4),x[train].T@y[train]);pred[test]+=x[test]@coef
    out={}
    for season in [2025,2026]:
        m=valid&np.array([g['season']==season for g in games]);target=np.array([g['half2'] or 0 for g in games])
        out[str(season)]={'games':int(m.sum()),'pregame_second_half':metrics(target[m],p[m,1]),'halftime_second_half':metrics(target[m],pred[m])}
    return out,pred


def timing_audit():
    c=duckdb.connect(str(ROOT/'data/dataset/v1/dataset.duckdb'),read_only=True)
    gate=c.execute('SELECT count(*),sum(duration_eligible::INT),sum(state_eligible::INT) FROM games').fetchone()
    statuses=c.execute('SELECT coalesce(strict_ordering_status,\'missing\'),pace_tier,count(*) FROM games GROUP BY 1,2 ORDER BY 1,2').fetchall()
    samples=c.execute('''SELECT game_id,season,strict_ordering_status,pace_tier FROM games QUALIFY row_number() OVER(PARTITION BY coalesce(strict_ordering_status,'missing'),pace_tier ORDER BY game_id)<=3 ORDER BY game_id''').fetchall();c.close()
    audit=[]
    for gid,season,status,tier in samples:
        path=ROOT/f'data/dataset/v1/artifacts/pace/{season}/{gid}.json.gz';j=json.loads(gzip.decompress(path.read_bytes()));r=((j.get('strict') or {}).get('reconstruction') or {})
        audit.append({'game_id':gid,'season':season,'ordering':status,'tier':tier,'artifact_sha256':sha(path),
            'exact_event_order':r.get('exact_event_order'),'boundary_eligible':r.get('boundary_eligible'),
            'possessions':len(r.get('possessions',[])),'issue_counts':r.get('issue_counts'),
            'first_possession_fields':list(r.get('possessions',[{}])[0]) if r.get('possessions') else []})
    out={'games':int(gate[0]),'duration_eligible_games':int(gate[1]),'state_eligible_games':int(gate[2]),'status_counts':[dict(zip(['ordering','tier','games'],r)) for r in statuses],
         'sample_policy':'First three IDs per ordering/tier stratum, including both unique-order games. Structural audit, not manual video truth.', 'sample':audit,
         'decision':'No duration or state targets admitted. Count/lineup certificates do not certify a timing likelihood.'}
    write(RESULTS/'06_halves_v2/timing_audit.json',out);print('Timing audit',out['games'],out['duration_eligible_games'],len(audit),'sampled artifacts',flush=True)

if __name__=='__main__':
    out=RESULTS/'06_halves_v2'
    if out.exists():raise ValueError('Refuse overwrite')
    out.mkdir();games=load();base=np.load(DATA/'baseline.npz');candidates=[0.,.5,1.]
    write(out/'manifest.json',{'created_at':now(),'candidates':candidates,'selection':'2025 full-game strict MAE; whole-game baseline allowed',
        'half_model':'Separate two-half filters, baseline35, observationSD3, precision5, carryover.5; same pregame features and lag.',
        'games_sha256':sha(DATA/'games.json'),'code_hashes':{p.name:sha(p) for p in [Path(__file__),HERE/'common.py']}})
    val=season_games(games,2025);tg=season_games(games,2026);vp={'whole_baseline':np.column_stack([base['p2025']/2]*2)}
    for s in candidates:vp['half_s'+str(s)]=half_models(games,2025,s)
    grid={k:half_metrics(val,p) for k,p in vp.items()};selected=min(grid,key=lambda k:grid[k]['full_game']['mae'])
    half_selected=min((k for k in grid if k!='whole_baseline'),key=lambda k:(grid[k]['first_half']['mae']+grid[k]['second_half']['mae'])/2)
    write(out/'selection.json',{'locked_at':now(),'selected':selected,'half_selected':half_selected,'models':grid,'amendment':'Same candidates and validation-only choices as initial run; record halftime choice before comparison replay. Initial results retained.'})
    tp={'whole_baseline':np.column_stack([base['p2026']/2]*2)}
    for s in candidates:tp['half_s'+str(s)]=half_models(games,2026,s)
    comparison={k:{**half_metrics(tg,p),'minus_baseline':paired_interval(tg,p.sum(axis=1),base['p2026'])} for k,p in tp.items()}
    write(out/'comparison.json',{'selected':selected,'models':comparison})
    # For halftime research, select half-specific models by validation two-half
    # average MAE, a separate predeclared objective from full-game summation.
    monthly=float(half_selected.split('half_s')[1]);early=half_models(games,2024,monthly)
    combined=np.vstack([early,vp[half_selected],tp[half_selected]])
    halftime_results,halftime_pred=halftime(games,combined)
    write(out/'halftime.json',{'half_model':half_selected,'selection_objective':'2025 average half MAE among separate-half candidates','results':halftime_results,
        'availability':'Retrospective forecast after first-half counts and scores are known; not a pregame predictor or certified live feed. No second-half information in its inputs.'})
    np.savez_compressed(DATA/'06_halves_v2.npz',**{'v_'+k:p for k,p in vp.items()},**{'t_'+k:p for k,p in tp.items()},halftime=halftime_pred)
    timing_audit();print('06_halves_v2',selected,comparison[selected],halftime_results,flush=True)
