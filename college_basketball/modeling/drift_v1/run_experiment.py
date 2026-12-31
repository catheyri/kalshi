"""Tune on 2025, freeze choices, then run the already-inspected 2026 comparison."""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
os.environ['VECLIB_MAXIMUM_THREADS'] = '1'
import argparse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
import itertools
import json
from pathlib import Path
import platform
import time

import numpy as np
import scipy

from drift import DriftConfig, DriftExperiment, PARENT
from pace import Config, FEATURES, OBSERVATION_LAG_DAYS, paired_interval
from build_game_dataset import ROOT, sha, write_json
from run_pace_experiment import evaluate, slices

HERE = Path(__file__).resolve().parent
DEFAULT_OUTPUT = PARENT / 'results/pace_drift_v1'
DEFAULT_DATA = ROOT / 'data/modeling/pace_drift_v1'


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def source_contract():
    v0 = PARENT / 'results/pace_v0'
    saved = json.loads((v0 / 'run_manifest.json').read_text())
    for name, expected in saved['source_hashes'].items():
        if sha(PARENT / name) != expected:
            raise ValueError('Changed v0 source: ' + name)
    data = ROOT / 'data/modeling/pace_v0'
    expected_data = {'features.json': saved['features_sha256'],
                     'game_labels.json': saved['dataset_summary']['label_sha256'],
                     'player_feature_audit.json': saved['player_feature_audit_sha256']}
    for name, expected in expected_data.items():
        if sha(data / name) != expected:
            raise ValueError('Changed v0 input: ' + name)
    return {'v0_sources': saved['source_hashes'], 'v0_inputs': expected_data,
            'v0_run_manifest_sha256': sha(v0 / 'run_manifest.json'),
            'v0_selection_sha256': sha(v0 / 'selection.json'),
            'v0_test_results_sha256': sha(v0 / 'test_results.json'),
            'new_sources': {p.name: sha(p) for p in sorted(HERE.glob('*.py'))}}


def references(exp, season, spec):
    result = {}
    for row in spec['references']:
        cfg = Config(**{k: v for k, v in row.items() if k != 'name'})
        result[row['name']] = exp.static.replay(season, cfg)[0]
    return result


def check_reference_metrics(games, predictions, stage):
    root = PARENT / 'results/pace_v0'
    if stage == 'tune':
        rows = {r['key']: r for r in json.loads((root / 'validation_grid.json').read_text())}
    else:
        rows = {k: v['strict'] for k, v in json.loads((root / 'test_results.json').read_text())['models'].items()}
    keys = {'v0_flat': 'combined_rotation_hflat_l5_r0.5', 'v0_decay30': 'combined_rotation_h30_l1_r0.5'}
    for name, pred in predictions.items():
        actual = evaluate(games, pred)
        for metric in ['mae', 'rmse', 'bias']:
            if not np.isclose(actual[metric], rows[keys[name]][metric], atol=1e-10, rtol=0):
                raise ValueError('Reference forecast changed: ' + name)


def movement_diagnostics(games, records, snapshots, teams):
    strict = [r for g, r in zip(games, records) if g['tier'] == 'strict' and g['target'] is not None]
    observed = defaultdict(int)
    for g in games:
        if g['tier'] == 'strict' and g['target'] is not None:
            observed[g['home_id']] += 1
            observed[g['away_id']] += 1
    eligible = [i for i, team in enumerate(teams) if observed[team] >= 10]
    checkpoints = {}
    for row in snapshots:
        month = str(date(1970, 1, 1) + timedelta(days=row['day']))[:7]
        checkpoints[month] = row
    monthly = {}
    previous = None
    for month, row in checkpoints.items():
        drift = np.asarray(row['drift'])[eligible]
        entry = {'teams': len(eligible), 'rms_drift': float(np.sqrt(np.mean(drift**2))),
                 'median_abs_drift': float(np.median(np.abs(drift))),
                 'p90_abs_drift': float(np.quantile(np.abs(drift), .9))}
        if previous is not None:
            elapsed = row['day'] - previous['day']
            delta = drift - np.asarray(previous['drift'])[eligible]
            entry['days_since_previous'] = elapsed
            entry['median_abs_change_since_previous'] = float(np.median(np.abs(delta)))
        monthly[month] = entry
        previous = row
    return {'monthly': monthly,
            'strict_game_mean_abs_drift_sum': float(np.mean([abs(r['drift_sum']) for r in strict])),
            'strict_game_p90_abs_drift_sum': float(np.quantile([abs(r['drift_sum']) for r in strict], .9)),
            'meaning': 'Posterior component allocation, including learning; not measured causal strategy changes.'}


def export_model(exp, cfg, state, selection_hash, spec):
    mean = state['mean']; cov = state['covariance']; p = state['nstatic']
    names = {g[k + '_id']: g[k + '_name'] for g in exp.static.games for k in ['home', 'away']}
    teams = {}
    for i, team in enumerate(exp.teams):
        stable, dynamic = i + 1, p + i
        variance = cov[stable, stable] + cov[dynamic, dynamic] + 2 * cov[stable, dynamic]
        teams[str(team)] = {'name': names[team], 'effect': float(mean[stable] + mean[dynamic]),
                            'stable_effect': float(mean[stable]), 'drift_effect': float(mean[dynamic]),
                            'conditional_effect_std': float(np.sqrt(max(0., variance)))}
    return {'model_type': 'static_season_plus_team_random_walk', 'model': cfg.to_dict(),
            'as_of_utc': str(date(1970, 1, 1) + timedelta(days=state['day'])),
            'trained_through_season': spec['comparison_season'], 'prediction_units': 'regulation possessions per team',
            'baseline': float(mean[0]), 'team_effects': teams,
            'context_coefficients': dict(zip(FEATURES[cfg.variant], map(float, mean[1 + len(exp.teams):p]))),
            'unknown_team_effect': 0., 'selection_sha256': selection_hash,
            'warning': 'Historical follow-up experiment; 2026 is not a fresh holdout. Not current-season calibration. Conditional parameter uncertainty is not calibrated predictive uncertainty.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=['tune', 'compare'], required=True)
    parser.add_argument('--config', type=Path, default=HERE / 'config.json')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument('--data', type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    spec = json.loads(args.config.read_text())
    contract = source_contract()
    args.output.mkdir(parents=True, exist_ok=True)
    args.data.mkdir(parents=True, exist_ok=True)
    run_path = args.output / 'run_manifest.json'
    if args.stage == 'tune':
        if run_path.exists():
            raise ValueError('Refuse to overwrite a run; choose a new output')
        manifest = {'created_at_utc': timestamp(), 'config': spec, 'config_sha256': sha(args.config),
                    'contract': contract, 'runtime': {'python': platform.python_version(),
                    'numpy': np.__version__, 'scipy': scipy.__version__}, 'data_path': str(args.data)}
        write_json(run_path, manifest)
    else:
        manifest = json.loads(run_path.read_text())
        if manifest['contract'] != contract or manifest['config_sha256'] != sha(args.config):
            raise ValueError('Inputs or implementation changed after tuning')
        if str(args.data) != manifest['data_path']:
            raise ValueError('Use the same prediction directory as tuning')
        if (args.output / 'comparison.json').exists():
            raise ValueError('Comparison already evaluated; do not overwrite')
    features = json.loads((ROOT / 'data/modeling/pace_v0/features.json').read_text())
    games = [g for g in features if g['in_scope']]
    exp = DriftExperiment(games, spec['baseline_prior'], spec['baseline_penalty'], spec['context_penalty'])
    season = spec['validation_season'] if args.stage == 'tune' else spec['comparison_season']
    evaluation_games = exp.static.prepared(season, 'rotation', 'combined')['games']
    refs = references(exp, season, spec)
    check_reference_metrics(evaluation_games, refs, args.stage)
    if args.stage == 'tune':
        predictions, grid = {}, []
        start = time.monotonic()
        for lane, variant in itertools.product(spec['training_lanes'], spec['variants']):
            for monthly, shrinkage, carryover in itertools.product(spec['drift_std_per_30_days'], spec['shrinkages'], spec['carryovers']):
                cfg = DriftConfig(monthly, shrinkage, carryover, variant, lane, spec['observation_std'])
                pred = exp.replay(season, cfg)[0]
                predictions[cfg.key] = pred
                grid.append({'key': cfg.key, 'config': cfg.to_dict(), **evaluate(evaluation_games, pred)})
            print(f'Tuned {lane}/{variant}: {len(grid)} candidates, {time.monotonic() - start:.1f}s', flush=True)
        finalists, recommendations, comparisons = [], [], {}
        for lane, variant in itertools.product(spec['training_lanes'], spec['variants']):
            rows = [r for r in grid if r['config']['lane'] == lane and r['config']['variant'] == variant]
            zero = min((r for r in rows if r['config']['monthly_std'] == 0), key=lambda r: r['mae'])
            positive = min((r for r in rows if r['config']['monthly_std'] > 0), key=lambda r: r['mae'])
            ci = paired_interval(evaluation_games, predictions[positive['key']], predictions[zero['key']])
            comparisons[f'{lane}/{variant}'] = ci
            recommendations.append(positive if ci['high'] < 0 else zero)
            finalists.extend([zero, positive])
        selected = min(recommendations, key=lambda r: r['mae'])
        selection = {'locked_at_utc': timestamp(), 'selected': selected, 'finalists': finalists,
                     'positive_minus_zero': comparisons, 'selection_rule': spec['selection'],
                     'evaluation_status': spec['evaluation_status'],
                     'references': {k: evaluate(evaluation_games, p) for k, p in refs.items()}}
        write_json(args.output / 'validation_grid.json', grid)
        write_json(args.output / 'selection.json', selection)
        records = [{'model': row['key'], 'game_id': g['game_id'], 'prediction': float(p)}
                   for row in finalists for g, p in zip(evaluation_games, predictions[row['key']])]
        write_json(args.data / 'validation_predictions.json', records)
        if source_contract() != contract:
            raise ValueError('Source changed during tuning')
        print('LOCKED', json.dumps(selected), flush=True)
        return
    selection_path = args.output / 'selection.json'
    selection = json.loads(selection_path.read_text())
    selection_hash = sha(selection_path)
    selected_key = selection['selected']['key']
    models, predictions, details, movements = {}, {}, [], {}
    selected_model = None
    finish = max(g['day'] for g in evaluation_games) + OBSERVATION_LAG_DAYS
    for row in selection['finalists']:
        cfg = DriftConfig(**row['config'])
        pred, records, trace, state = exp.replay(season, cfg, details=True, trace=True, finish_day=finish)
        models[cfg.key] = {'config': cfg.to_dict(), 'strict': evaluate(evaluation_games, pred),
                           'estimated': evaluate(evaluation_games, pred, 'estimated'),
                           'slices': slices(evaluation_games, pred)}
        predictions[cfg.key] = pred
        details.extend({**g, **r, 'model': cfg.key} for g, r in zip(evaluation_games, records))
        movements[cfg.key] = movement_diagnostics(evaluation_games, records, trace, exp.teams)
        write_json(args.data / f'trace_{cfg.key}.json', {'teams': exp.teams, 'snapshots': trace})
        if cfg.key == selected_key:
            selected_model = export_model(exp, cfg, state, selection_hash, spec)
    comparisons = {key: {name: paired_interval(evaluation_games, pred, ref) for name, ref in refs.items()}
                   for key, pred in predictions.items()}
    positive_vs_zero = {}
    for lane, variant in itertools.product(spec['training_lanes'], spec['variants']):
        family = [r for r in selection['finalists'] if r['config']['lane'] == lane and r['config']['variant'] == variant]
        zero = next(r for r in family if r['config']['monthly_std'] == 0)
        positive = next(r for r in family if r['config']['monthly_std'] > 0)
        positive_vs_zero[f'{lane}/{variant}'] = paired_interval(evaluation_games, predictions[positive['key']], predictions[zero['key']])
    output = {'evaluated_at_utc': timestamp(), 'selection_sha256': selection_hash,
              'selected_key': selected_key, 'evaluation_status': spec['evaluation_status'],
              'models': models, 'references': {name: evaluate(evaluation_games, p) for name, p in refs.items()},
              'versus_references': comparisons, 'positive_minus_zero': positive_vs_zero,
              'movement_diagnostics': movements, 'original_baselines_reproduced': True,
              'scope': {'games': len(evaluation_games), 'strict': evaluate(evaluation_games, refs['v0_flat'])['games']}}
    if source_contract() != contract:
        raise ValueError('Sources changed during comparison')
    write_json(args.data / 'comparison_predictions.json', details)
    write_json(args.output / 'model.json', selected_model)
    write_json(args.output / 'comparison.json', output)
    print(json.dumps({'selected': selected_key, 'metrics': models[selected_key]['strict'],
                      'versus_references': comparisons[selected_key],
                      'positive_minus_zero': positive_vs_zero}, indent=2))


if __name__ == '__main__':
    main()
