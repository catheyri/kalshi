"""Chronological, disjoint-window efficiency persistence research.

No production or frozen simulator artifacts are modified.
"""
import os
for key in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[key] = '1'
from pathlib import Path
import sys, json, hashlib
from collections import Counter
import numpy as np
import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'live_v1'))
from common import priors, read, write, sha, now

OUT = HERE / 'results'
DATA = ROOT / 'data/modeling/efficiency_persistence_v1'
STAT = ['points', 'fga', 'three_pa', 'fta', 'ftm', 'oreb', 'turnovers', 'fouls']
COMPONENTS = ['effective_fg_pct', 'three_attempt_share', 'fta_per_exposure',
              'ft_accuracy_shrunk', 'oreb_per_fga', 'turnovers_per_exposure']
BASE_NAMES = ['intercept', 'pregame_own_ppp', 'pregame_opponent_ppp',
              'pregame_pace', 'home_non_neutral', 'season_progress']
STATE_NAMES = ['margin', 'absolute_margin', 'margin_over10', 'margin_over20',
               'observed_pace_surprise', 'own_foul_events', 'opponent_foul_events']


def extract():
    path = DATA / 'windows.parquet'
    if not path.exists():
        DATA.mkdir(parents=True, exist_ok=True)
        with duckdb.connect(config={'threads': 2, 'memory_limit': '2GB'}) as c:
            c.execute('copy (select * from read_json_auto(?) where elapsed in (0,300,600,1080)) to ? (format parquet)',
                      [str(ROOT / 'data/modeling/game_state_v1/windows.json'), str(path)])
    with duckdb.connect() as c:
        q = c.execute('select * from read_parquet(?)', [str(path)])
        names = [v[0] for v in q.description]
        rows = [dict(zip(names, r)) for r in q.fetchall()]
    return {(r['game_id'], r['period'], r['elapsed']): r for r in rows}


def stats(w, stage):
    return np.array([[w[f'{side}_{stage}_{s}'] for s in STAT] for side in ['home', 'away']], float)


def exposure(b, ftweight):
    return b[:, 1] + ftweight * b[:, 3] - b[:, 5] + b[:, 6]


def components(b, n):
    return np.column_stack([
        (b[:, 0] - b[:, 4]) / np.maximum(1, 2 * b[:, 1]),
        b[:, 2] / np.maximum(1, b[:, 1]), b[:, 3] / n,
        (b[:, 4] + 7.2) / (b[:, 3] + 10),
        b[:, 5] / np.maximum(1, b[:, 1]), b[:, 6] / n,
    ])


def build(panel, windows, ftweight=.44, truncate=False, strict=False):
    tasks = {k: [] for k in read(HERE / 'protocol.json')['tasks']}
    audit = Counter()
    for gid, g in panel.items():
        if strict and g['tier'] != 'strict':
            continue
        audit[f"eligible_{g['season']}"] += 1
        h1p = np.array([g[f'{s}_points1'] for s in ['home', 'away']], float)
        h1n = np.array([g[f'{s}_poss1'] for s in ['home', 'away']], float)
        h2p = np.array([g[f'{s}_points2'] for s in ['home', 'away']], float)
        h2n = np.array([g[f'{s}_poss2'] for s in ['home', 'away']], float)
        if not np.isfinite(np.r_[h1p,h1n,h2p,h2n]).all():
            audit['invalid_half_counts'] += 1
            continue
        prior = np.array(g['ppp_prior'])
        for task in tasks:
            full = task == 'first_half_to_second_half'
            if full:
                if truncate:
                    continue
                early_n, future_n = h1n.copy(), h2n.copy()
                early_p, future_p = h1p.copy(), h2p.copy()
                elapsed = 1200
                margin = h1p[0] - h1p[1]
                period = 1
                w = windows.get((gid, 1, 0))
                b = stats(w, 'remaining') if w is not None else None
                fw = windows.get((gid, 2, 0))
                fb = stats(fw, 'remaining') if fw is not None else None
                if np.min(np.r_[early_n, future_n]) < 15:
                    audit['small_halves'] += 1
                    continue
            else:
                period = int(task[4])
                elapsed = 300 if 'first5_' in task else 600
                w = windows.get((gid, period, elapsed))
                if w is None:
                    audit[f'missing_window_{task}_{g["season"]}'] += 1
                    continue
                b, fb = stats(w, 'observed'), stats(w, 'remaining')
                if truncate:
                    end = windows.get((gid, period, 1080))
                    if end is None:
                        continue
                    fb = stats(end, 'observed') - b
                    if np.min(fb) < 0:
                        audit['negative_truncated_stats'] += 1
                        continue
                early_n, future_n = exposure(b, ftweight), exposure(fb, ftweight)
                early_p, future_p = b[:, 0].copy(), fb[:, 0].copy()
                margin = w['home_score'] - w['away_score']
                if np.min(early_n) < 5 or np.min(future_n) < 10:
                    audit[f'small_window_{task}_{g["season"]}'] += 1
                    continue
            if b is not None:
                assert np.array_equal(b[:, 0], early_p)
            if fb is not None:
                assert np.array_equal(fb[:, 0], future_p)
            if full:
                assert np.array_equal(early_p + future_p, h1p + h2p)
            elif not truncate:
                assert np.array_equal(early_p + future_p, h1p if period == 1 else h2p)
            e = early_p / early_n
            y = future_p / future_n
            comp = components(b, early_n) if b is not None else np.full((2, 6), np.nan)
            future_comp = components(fb, future_n) if fb is not None else np.full((2, 6), np.nan)
            for side in [0, 1]:
                opp = 1 - side
                xbase = [1, prior[side]-1.05, prior[opp]-1.05,
                         (g['pace_prior']-70)/10,
                         (1 if side == 0 else -1) * (not g['neutral_site']),
                         g['season_progress']]
                names = BASE_NAMES.copy()
                if period == 2:
                    xbase += [h1p[side]/h1n[side]-prior[side], h1p[opp]/h1n[opp]-prior[opp]]
                    names += ['first_half_own_surprise', 'first_half_opponent_surprise']
                signed = margin * (1 if side == 0 else -1)
                xstate = [signed/10, abs(signed)/10,
                          max(0, abs(signed)-10)/10, max(0, abs(signed)-20)/10,
                          (early_n.mean() * 2400/elapsed - g['pace_prior'])/10,
                          b[side, 7]/10 if b is not None else np.nan,
                          b[opp, 7]/10 if b is not None else np.nan]
                tasks[task].append(dict(
                    game_id=gid, season=g['season'], day=g['day'], side=side,
                    tier=g['tier'], xbase=xbase, base_names=names, xstate=xstate,
                    early_ppp=e[side], future_ppp=y[side], prior=prior[side],
                    early_surprise=e[side]-prior[side], opponent_surprise=e[opp]-prior[opp],
                    early_n=early_n[side], future_n=future_n[side],
                    early_points=early_p[side], future_points=future_p[side],
                    comp=np.r_[comp[side], comp[opp]].tolist(),
                    future_comp=future_comp[side].tolist(),
                    box_early_n=exposure(b, ftweight)[side] if b is not None else None,
                ))
    return tasks, dict(audit)


def fit(x, y):
    return np.linalg.lstsq(x, y, rcond=None)[0]


def coefficient_intervals(x, y, groups, names):
    beta = fit(x, y)
    _, codes = np.unique(groups, return_inverse=True)
    scores = np.zeros((codes.max()+1, x.shape[1]))
    np.add.at(scores, codes, x * (y - x @ beta)[:, None])
    inv = np.linalg.pinv(x.T @ x)
    n, k = x.shape
    count = len(scores)
    cov = inv @ (scores.T @ scores) @ inv * (count/(count-1)) * ((n-1)/(n-k))
    se = np.sqrt(np.maximum(0, np.diag(cov)))
    return {name: dict(coefficient=float(b), ci95=[float(b-1.96*s), float(b+1.96*s)])
            for name,b,s in zip(names,beta,se)}


def metrics(y, pred):
    e = pred-y
    return dict(rmse=float(np.sqrt(np.mean(e*e))), mae=float(np.abs(e).mean()), bias=float(e.mean()))


def loss_interval(diff, groups, reps=2000):
    _, codes = np.unique(groups, return_inverse=True)
    counts = np.bincount(codes)
    sums = np.bincount(codes, weights=diff)
    rng = np.random.default_rng(20261231)
    means = []
    for _ in range(reps):
        ids = rng.integers(0, len(sums), len(sums))
        means.append(sums[ids].sum()/counts[ids].sum())
    return dict(mean=float(np.mean(diff)), ci95=np.quantile(means, [.025,.975]).tolist(), clusters=len(sums))


def compare(rows, use_state=False, bootstrap=True):
    usable = [r for r in rows if not use_state or np.isfinite(r['xstate']).all()]
    x = np.array([r['xbase'] + (r['xstate'] if use_state else []) for r in usable])
    names = usable[0]['base_names'] + (STATE_NAMES if use_state else [])
    surprise = np.array([[r['early_surprise'], r['opponent_surprise']] for r in usable])
    y = np.array([r['future_ppp'] for r in usable])
    tr = np.array([r['season'] == 2025 for r in usable])
    te = ~tr
    gid = np.array([r['game_id'] for r in usable])
    week = np.array([r['day']//7 for r in usable])
    xeff = np.column_stack([x, surprise])
    bbase, beff = fit(x[tr], y[tr]), fit(xeff[tr], y[tr])
    base, eff = x @ bbase, xeff @ beff
    n = np.array([r['early_n'] for r in usable])
    fixed_delta = n/(100+n)*surprise[:,0]
    fixed = x @ fit(x[tr], y[tr]-fixed_delta[tr]) + fixed_delta
    result = dict(
        train_games=int(len(set(gid[tr]))), test_games=int(len(set(gid[te]))),
        test_team_observations=int(te.sum()), baseline_features=names,
        raw_correlation=float(np.corrcoef([r['early_ppp'] for r,t in zip(usable,te) if t], y[te])[0,1]),
        pregame_residual_correlation=float(np.corrcoef(surprise[te,0], y[te]-np.array([r['prior'] for r,t in zip(usable,te) if t]))[0,1]),
        mean_early_exposure=float(n[te].mean()),
        mean_fixed100_weight=float(np.mean(n[te]/(100+n[te]))),
        train_coefficients=coefficient_intervals(xeff[tr], y[tr], gid[tr], names+['own_surprise','opponent_surprise']),
        test_descriptive_coefficients=coefficient_intervals(xeff[te], y[te], gid[te], names+['own_surprise','opponent_surprise']),
        models={k:metrics(y[te],p[te]) for k,p in [('baseline',base),('efficiency_update',eff),('fixed100',fixed)]},
        train_model_coefficients={'baseline': bbase.tolist(), 'efficiency_update':beff.tolist()},
    )
    for k,p in [('efficiency_update',eff),('fixed100',fixed)]:
        diff=(p[te]-y[te])**2-(base[te]-y[te])**2
        result['models'][k]['mse_change_vs_baseline']=float(diff.mean())
        result['models'][k]['rmse_improvement_pct']=100*(1-result['models'][k]['rmse']/result['models']['baseline']['rmse'])
        if bootstrap:
            result['models'][k]['mse_change_game_bootstrap']=loss_interval(diff,gid[te])
            result['models'][k]['mse_change_week_bootstrap']=loss_interval(diff,week[te])
    # Out-of-season calibration bins: early-surprise cutpoints use training only.
    edges=np.r_[-np.inf,np.quantile(surprise[tr,0],np.arange(.1,1,.1)),np.inf]
    bins=[]
    for lo,hi in zip(edges[:-1],edges[1:]):
        m=te & (surprise[:,0]>lo) & (surprise[:,0]<=hi)
        residual=y[m]-base[m]
        se=residual.std(ddof=1)/np.sqrt(m.sum())
        bins.append(dict(n=int(m.sum()),early_surprise=float(surprise[m,0].mean()),
                         future_surprise=float(residual.mean()), se=float(se)))
    result['heldout_bins']=bins
    return result


def component_test(rows):
    rows=[r for r in rows if np.isfinite(r['xstate']).all() and np.isfinite(r['comp']).all()]
    x=np.array([r['xbase']+r['xstate'] for r in rows])
    comp=np.array([r['comp'] for r in rows])
    surprise=np.array([[r['early_surprise'],r['opponent_surprise']] for r in rows])
    y=np.array([r['future_ppp'] for r in rows])
    tr=np.array([r['season']==2025 for r in rows]);te=~tr
    gid=np.array([r['game_id'] for r in rows])
    base=x@fit(x[tr],y[tr])
    model_inputs={'total_ppp':np.c_[x,surprise], 'all_components':np.c_[x,comp]}
    for j,name in enumerate(COMPONENTS):
        model_inputs[name]=np.c_[x,comp[:,[j,j+6]]]
    result=dict(train_games=len(set(gid[tr])),test_games=len(set(gid[te])),baseline=metrics(y[te],base[te]),models={})
    for name,xx in model_inputs.items():
        pred=xx@fit(xx[tr],y[tr])
        m=metrics(y[te],pred[te])
        m['rmse_improvement_pct']=100*(1-m['rmse']/result['baseline']['rmse'])
        if name in ['all_components','total_ppp']:
            m['mse_change_game_bootstrap']=loss_interval((pred[te]-y[te])**2-(base[te]-y[te])**2,gid[te])
        result['models'][name]=m
    return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    freeze=read(HERE.parent/'live_v1/evaluation_freeze.json')
    for p,d in freeze['files'].items():
        assert sha(ROOT/p)==d,p
    panel=priors()
    windows=extract()
    tasks,audit=build(panel,windows)
    report=dict(created_at_utc=now(),protocol=read(HERE/'protocol.json'),coverage=audit,tasks={})
    for name,rows in tasks.items():
        report['tasks'][name]=dict(primary=compare(rows),state_controlled=compare(rows,True),components=component_test(rows))
        r=report['tasks'][name]['primary']
        print(name,'n',r['test_games'],'own slope',r['test_descriptive_coefficients']['own_surprise'],
              'opp',r['test_descriptive_coefficients']['opponent_surprise'],
              'models',r['models'],flush=True)
    report['sensitivity']={}
    for variant,kwargs in [('strict_only',{'strict':True}),('fta_weight_040',{'ftweight':.40}),
                           ('fta_weight_0475',{'ftweight':.475}),('without_last_two_minutes',{'truncate':True})]:
        ts,a=build(panel,windows,**kwargs)
        report['sensitivity'][variant]={name:compare(rows,bootstrap=False) for name,rows in ts.items() if rows and (variant=='strict_only' or name!='first_half_to_second_half')}
        print('sensitivity',variant,'complete',flush=True)
    # Persist the compact analysis rows for reproducibility, without JSON NaNs.
    clean=[dict(task=name,**r) for name,rows in tasks.items() for r in rows]
    with duckdb.connect() as c:
        tmp=DATA/'rows.json'
        tmp.write_text(json.dumps(clean,default=float))
        c.execute('copy (select * from read_json_auto(?)) to ? (format parquet)',[str(tmp),str(DATA/'analysis_rows.parquet')])
        tmp.unlink()
    report['input_hashes']={str(p.relative_to(ROOT)):sha(p) for p in [
        ROOT/'data/modeling/game_state_v1/windows.json', DATA/'windows.parquet',
        ROOT/'data/modeling/combined_v1/panel.json',ROOT/'data/modeling/combined_v1/inputs.npz',
        ROOT/'data/modeling/combined_v1/predictions.npz', HERE/'protocol.json',HERE/'analyze.py']}
    for p,d in freeze['files'].items():
        assert sha(ROOT/p)==d,p
    report['frozen_files_unchanged']=True
    report['defaults_changed']=False
    write(OUT/'analysis.json',report)
    print(OUT/'analysis.json',flush=True)


if __name__=='__main__':
    main()
