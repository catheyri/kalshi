"""Render saved drift-model results without refitting or changing selection."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / 'results/pace_drift_v1'


def number(value):
    return f'{value:.3f}'


def interval(row):
    return f"{number(row['difference'])} [{number(row['low'])}, {number(row['high'])}]"


def main():
    selection = json.loads((RESULTS / 'selection.json').read_text())
    comparison = json.loads((RESULTS / 'comparison.json').read_text())
    grid = json.loads((RESULTS / 'validation_grid.json').read_text())
    chosen = selection['selected']
    cfg = chosen['config']
    result = comparison['models'][chosen['key']]['strict']
    best_positive = min((r for r in selection['finalists'] if r['config']['monthly_std'] > 0), key=lambda r: r['mae'])
    lines = ['# Stable team pace plus gradual drift', '',
             '**Evaluation status:** 2026 was inspected in the first experiment and helped motivate this proposal. These are follow-up chronological comparisons, not a fresh untouched holdout. Settings were selected on 2025 and locked before this new 2026 replay.', '',
             f"Selected configuration: `{chosen['key']}`. Monthly team-drift innovation standard deviation **{cfg['monthly_std']:g} possessions**, shrinkage **{cfg['shrinkage']:g}**, prior-season carryover **{cfg['carryover']:g}**; `{cfg['variant']}` features and `{cfg['lane']}` training. Validation MAE **{chosen['mae']:.3f}**; 2026 comparison MAE **{result['mae']:.3f}**, RMSE **{result['rmse']:.3f}**, on **{result['games']:,} strict-label games**.", '',
             '## What changed', '',
             'Each team has a season-level effect and an additional deviation that starts at zero and follows a random walk. Only those team deviations receive process variance. The league baseline and calendar/rotation coefficients are constant latent season parameters, learned jointly from all eligible past observations with no recency discount. Their estimates can still change as information accumulates.', '',
             'The drift setting is a prior standard deviation for an unobserved 30-day change in one team\'s contribution. It does not force a change, specify an evidence half-life, or measure a causal coaching effect. Both teams contribute to matchup pace. Zero drift exactly reproduces the original flat ridge model.', '',
             '## Chronological comparison', '',
             '| Model | Validation MAE | 2026 MAE | 2026 RMSE | 2026 bias |',
             '| --- | ---: | ---: | ---: | ---: |']
    for name, val in selection['references'].items():
        row = comparison['references'][name]
        lines.append(f"| {name} | {number(val['mae'])} | {number(row['mae'])} | {number(row['rmse'])} | {number(row['bias'])} |")
    lines.append(f"| selected drift experiment | {number(chosen['mae'])} | {number(result['mae'])} | {number(result['rmse'])} | {number(result['bias'])} |")
    if best_positive['key'] != chosen['key']:
        row = comparison['models'][best_positive['key']]['strict']
        lines.append(f"| best positive-drift candidate on validation | {number(best_positive['mae'])} | {number(row['mae'])} | {number(row['rmse'])} | {number(row['bias'])} |")
    lines += ['', 'The original flat and 30-day forecasts reproduce their saved v0 MAE, RMSE and bias to numerical precision. All comparisons share the same population, labels, quality weights, feature values, prior construction and two-UTC-date availability lag.', '',
              'Selected-model MAE minus each reference; negative favors the new selection:', '']
    for name, row in comparison['versus_references'][chosen['key']].items():
        lines.append(f'- {name}: **{interval(row)}**.')
    lines += ['', 'Intervals resample calendar-week blocks. They do not account for hyperparameter search, all cross-week dependence, or the fact that 2026 has already been examined.', '',
              '## Is drift useful after preserving the stable effects?', '',
              '| Training / features | Zero-drift λ / carryover | Drift SD / λ / carryover | Zero val MAE | Drift val MAE | Zero 2026 MAE | Drift 2026 MAE | Drift minus zero [95% interval] |',
              '| --- | --- | --- | ---: | ---: | ---: | ---: | --- |']
    for lane in ['strict', 'combined']:
        for variant in ['calendar', 'rotation']:
            rows = [r for r in selection['finalists'] if r['config']['lane'] == lane and r['config']['variant'] == variant]
            zero = next(r for r in rows if r['config']['monthly_std'] == 0)
            positive = next(r for r in rows if r['config']['monthly_std'] > 0)
            z, p = zero['config'], positive['config']
            zr = comparison['models'][zero['key']]['strict']
            pr = comparison['models'][positive['key']]['strict']
            ci = comparison['positive_minus_zero'][f'{lane}/{variant}']
            lines.append(f"| {lane}/{variant} | {z['shrinkage']:g} / {z['carryover']:g} | {p['monthly_std']:g} / {p['shrinkage']:g} / {p['carryover']:g} | {number(zero['mae'])} | {number(positive['mae'])} | {number(zr['mae'])} | {number(pr['mae'])} | {interval(ci)} |")
    lines += ['', '## Validation profile for the selected feature/training family', '',
              'Shrinkage and carryover are independently tuned within each drift setting. These are 2025 scores only.', '',
              '| Monthly drift SD | Best shrinkage | Carryover | MAE |', '| ---: | ---: | ---: | ---: |']
    family = [r for r in grid if r['config']['lane'] == cfg['lane'] and r['config']['variant'] == cfg['variant']]
    for sigma in sorted({r['config']['monthly_std'] for r in family}):
        r = min((r for r in family if r['config']['monthly_std'] == sigma), key=lambda r: r['mae'])
        lines.append(f"| {sigma:g} | {r['config']['shrinkage']:g} | {r['config']['carryover']:g} | {number(r['mae'])} |")
    lines += ['', '## Estimated movement', '',
              'The following describes the best positive-drift candidate selected on 2025, including when the parsimony rule retains zero drift. Teams need at least ten strict games in the comparison season. Each row uses the final saved forecast state in that calendar month; April includes the final export state.', '',
              f"Candidate: `{best_positive['key']}`. Changes in these posterior means combine learning about teams with the model\'s allocation to drift. They are not direct measurements of actual strategy changes.", '',
              '| Month | Teams | RMS deviation | Median absolute deviation | 90th percentile | Median absolute change since previous checkpoint |',
              '| --- | ---: | ---: | ---: | ---: | ---: |']
    movement = comparison['movement_diagnostics'][best_positive['key']]
    for month, row in movement['monthly'].items():
        change = row.get('median_abs_change_since_previous')
        lines.append(f"| {month} | {row['teams']} | {number(row['rms_drift'])} | {number(row['median_abs_drift'])} | {number(row['p90_abs_drift'])} | {number(change) if change is not None else '—'} |")
    lines += ['', f"Mean absolute combined-team drift contribution on strict games: **{movement['strict_game_mean_abs_drift_sum']:.3f}** possessions; 90th percentile **{movement['strict_game_p90_abs_drift_sum']:.3f}**.", '',
              '## Selected-model slices', '', '| Slice | Games | MAE | Bias |', '| --- | ---: | ---: | ---: |']
    for dimension in ['conference', 'month', 'experience', 'rotation']:
        for label, row in comparison['models'][chosen['key']]['slices'][dimension].items():
            lines.append(f"| {dimension}: {label} | {row['games']} | {number(row['mae'])} | {number(row['bias'])} |")
    lines += ['', '## Limits and next decision', '',
              '- The static and dynamic components are jointly regularized latent quantities. Their split depends on priors, observation noise and the drift setting; it is not a uniquely observed decomposition into coaching, learning and personnel.',
              '- Drift can still compensate for omitted or misspecified calendar and player features. Keeping process variance out of the calendar coefficients helps isolate the comparison but does not make it causal.',
              '- Observation standard deviation is fixed at 4 possessions, a rounded scale close to the original development-season residual RMSE. Estimated-label weights remain heuristic. Conditional state uncertainty has not been calibrated as a full predictive distribution.',
              '- A random walk permits persistent changes and increasing uncertainty through inactive periods; it does not revert toward zero. The deviation resets each new season. Previous-season priors retain the original flat-fit construction to keep the comparison controlled.',
              '- The finite grid includes zero and monthly innovation SDs .25/.5/1/2. A boundary optimum calls for a separately declared development experiment, not silently expanding the grid after this comparison.',
              '- Preserve the original v0 artifact. Any deployment or claim of superiority needs a newly reserved evaluation period and current-season input calibration.', '',
              '## Reproduce and inspect', '',
              'See [implementation and commands](README.md), [configuration](config.json), [selection](../results/pace_drift_v1/selection.json), [validation grid](../results/pace_drift_v1/validation_grid.json), [comparison](../results/pace_drift_v1/comparison.json), [manifest](../results/pace_drift_v1/run_manifest.json), and [historical model](../results/pace_drift_v1/model.json). Per-game predictions and team-state traces are under ignored `data/modeling/pace_drift_v1/`.']
    (HERE / 'report.md').write_text('\n'.join(lines) + '\n')
    print('Wrote', HERE / 'report.md')


if __name__ == '__main__':
    main()
