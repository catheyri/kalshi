"""Render saved experiment evidence without refitting or selecting on test results."""
from datetime import date,timedelta
import json
from pathlib import Path
from collections import Counter,defaultdict

import numpy as np

from build_game_dataset import ROOT,HERE,write_json,sha


def n(v):return '—' if v is None else f'{v:.3f}'


def main():
    out=HERE/'results/pace_v0';data=ROOT/'data/modeling/pace_v0'
    test=json.loads((out/'test_results.json').read_text());selection=json.loads((out/'selection.json').read_text())
    grid=json.loads((out/'validation_grid.json').read_text());manifest=json.loads((out/'run_manifest.json').read_text())
    coverage=json.loads((data/'dataset_summary.json').read_text());audit=json.loads((data/'player_feature_audit.json').read_text())
    labels=json.loads((data/'game_labels.json').read_text());predictions=json.loads((data/'test_predictions.json').read_text())
    best=selection['selected'];result=test['models'][best['key']]['strict'];cfg=best['config']
    lines=['# First pace model: chronological evaluation','',
           f"Selected on season **2025** and tested on **2026**: `{best['key']}`. Test MAE is **{result['mae']:.3f} possessions per team**, RMSE **{result['rmse']:.3f}**, over **{result['games']:,} strict-label games**. These are regulation possessions, not points or total possessions across both teams.",'',
           '## Dataset and scope','',
           f"The unchanged frozen v3.2 validator was applied to all **{coverage['scheduled_games']:,} completed scheduled games** in seasons ending 2024–2026. Outputs: **{coverage['tiers'].get('strict',0):,} strict**, **{coverage['tiers'].get('estimated',0):,} estimated**, and **{coverage['tiers'].get('unavailable',0):,} unavailable** labels. This is automated eligibility, not independently established accuracy. Estimated labels retain the pre-existing heuristic reliability weights; they never replace strict labels.",'',
           '| Season | Conference-identified games | Strict | Estimated | Unavailable |',
           '| --- | ---: | ---: | ---: | ---: |']
    for year,row in test['coverage']['by_season'].items():
        t=row['tiers'];lines.append(f"| {year} | {row['scope']:,} | {t.get('strict',0):,} | {t.get('estimated',0):,} | {t.get('unavailable',0):,} |")
    lines+=['',
      'The model cohort requires both ESPN conference IDs to be present. This is a documented conference-identified scope, not an independently complete NCAA division-membership crosswalk. Unmatched games remain in the dataset denominator. Overtime games use certified/estimated counts from the first two periods only. Counts are averaged across teams and can be half-integers. No possession duration or current lineup is inferred from these labels.','',
      '## Chronological design','',
      '- 2024 initializes history; 2025 chooses hyperparameters; 2026 tests locked finalists.',
      '- Every prediction uses games with start dates at least two UTC calendar dates earlier. The intervening full-day gap protects against overnight completion; ratings, player features and baselines share the same cutoff.',
      '- Within-season ratings update in the test year using the fixed algorithm. Previous-season priors use flat fits and the selected carryover; no 2026 result enters 2025 tuning.',
      '- There are 60 hyperparameter combinations per feature variant/training lane, 360 total: half-life flat/14/30/60/120 days; team penalty 1/5/15/40; carryover 0/.5/1.',
      '- Both training lanes are scored unweighted on the same strict-label games. Added estimates affect training only; their separate test errors are diagnostic.',
      '- Among flat and decayed finalists for a lane/variant, flat is retained unless the paired validation MAE interval favors decay. The final model is then chosen by validation MAE across these candidates.',
      '- Reconstruction researchers previously inspected samples across these seasons. This is a first locked predictive-model test, not untouched raw-data research or a live trading backtest.','',
      '## Flat versus decay','',
      'All hyperparameters below were chosen on 2025, including the decayed alternative. Negative test ΔMAE favors decay. Intervals resample complete calendar-week blocks; they do not adjust for model search, multiple comparisons, or every form of cross-week/team dependence.','',
      '| Training | Features | Flat λ / carryover | Decay days / λ / carryover | Flat val MAE | Decay val MAE | Flat test MAE | Decay test MAE | Test ΔMAE [95% interval] |',
      '| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |']
    for lane in ['strict','combined']:
        for variant in ['team','calendar','rotation']:
            family=[x for x in selection['finalists'] if x['config']['lane']==lane and x['config']['variant']==variant]
            f=next(x for x in family if x['config']['half_life'] is None);d=next(x for x in family if x['config']['half_life'] is not None)
            fc,dc=f['config'],d['config'];ci=test['decay_minus_flat'][f'{lane}/{variant}']
            lines.append(f"| {lane} | {variant} | {fc['shrinkage']} / {fc['carryover']} | {dc['half_life']} / {dc['shrinkage']} / {dc['carryover']} | {n(f['mae'])} | {n(d['mae'])} | {n(test['models'][f['key']]['strict']['mae'])} | {n(test['models'][d['key']]['strict']['mae'])} | {n(ci['difference'])} [{n(ci['low'])}, {n(ci['high'])}] |")
    lines+=['','## Calendar and rotation alternatives','',
      '`team` fits two additive team pace effects and a league baseline. `calendar` adds conference-game status, season progress, neutral venue, and a pregame strength-mismatch proxy (difference in shrunk prior scoring margins). `rotation` additionally uses prior player-minute-share changes and their missingness. These are feature bundles; any improvement cannot be attributed to a single feature without another preregistered ablation.','',
      'Rotation change is total variation between a team\'s last three completed games\' minute shares and its earlier-season shares, requiring at least three usable earlier games and usable last-three boxes. Only prior dates enter it. This measures a change in rotation, not which players inherently speed up or slow down play. It is not an on-court player-effect model.','',
      '| Comparison | Test ΔMAE | 95% week-block interval |','| --- | ---: | --- |']
    for key,ci in test['context_comparisons'].items():lines.append(f"| {key} | {n(ci['difference'])} | [{n(ci['low'])}, {n(ci['high'])}] |")
    lines+=['',f"Player-box audit: {audit['valid_team_games']:,} usable team-game minute-share distributions. Exclusions: `{audit['excluded_reasons']}`. Printed minute totals have tolerance for rounding, and correct minute totals do not prove correct identities or retrospective availability. No coaching-history dataset is present.",'',
      '## Baselines and selected-model slices','',
      '| Model | Test MAE | Test RMSE | Bias |','| --- | ---: | ---: | ---: |']
    for key,row in {**test['baselines'],'selected':result}.items():lines.append(f"| {key} | {n(row['mae'])} | {n(row['rmse'])} | {n(row['bias'])} |")
    lines+=['','The league benchmark updates its mean from earlier strict games; the raw-team benchmark averages each team\'s shrunk prior observed pace without opponent adjustment. Neither uses current-game outcomes.','',
      '| Slice | Games | MAE | Bias |','| --- | ---: | ---: | ---: |']
    for dimension in ['conference','month','experience','rotation','mismatch','special_fouls','overtime']:
        for key,row in test['models'][best['key']]['slices'][dimension].items():
            lines.append(f"| {dimension}: {key} | {row['games']} | {n(row['mae'])} | {n(row['bias'])} |")
    selected=[r for r in predictions if r['model']==best['key'] and r['tier']=='strict' and r['target'] is not None]
    decomposition={}
    for label,flag in [('conference',1.),('nonconference',0.)]:
        group=[r for r in selected if r['conference']==flag]
        decomposition[label]={'games':len(group)}
        for field in ['target','prediction','baseline','context_effect']:
            decomposition[label][field]=float(np.mean([r[field] for r in group])) if group else None
        decomposition[label]['team_effects']=float(np.mean([r['home_effect']+r['away_effect'] for r in group])) if group else None
        decomposition[label]['residual']=float(np.mean([r['target']-r['prediction'] for r in group])) if group else None
    write_json(out/'schedule_decomposition.json',decomposition)
    lines+=['','## Schedule-change diagnostics','',
      'These are descriptive averages over the test cohort, not causal decomposition. Teams, dates, game states and eligibility differ between the groups; even opponent-adjusted effects evolve as additional evidence arrives.','',
      '| Group | Observed pace | Predicted pace | Baseline | Team effects sum | Context effect | Actual minus predicted |',
      '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for key,row in decomposition.items():lines.append('| '+key+' | '+' | '.join(n(row[x]) for x in ['target','prediction','baseline','team_effects','context_effect','residual'])+' |')
    drift=test['raw_early_late_drift']
    lines+=['',f"Among {drift['team_seasons_with_5_games_each']} team-seasons with at least five strict games in each period, raw January–April pace minus November–December pace averaged {n(drift['mean_Jan_Apr_minus_Nov_Dec'])}; median absolute team change was {n(drift['median_absolute_change'])}. This raw change combines schedule, strategy, personnel, noise and selection. It does not establish within-team form changes.",'',
      '## What this can and cannot establish','',
      '- A flat-weight model is a serious structural alternative. Even if a 120-day half-life helps, that does not establish rapid changes in form: an observation 120 days old still retains half its weight.',
      '- Conference/calendar and lagged-rotation comparisons test prediction, not the causal reason pace changes. A weak rotation-change proxy result does not rule out directional player effects.',
      '- The half-life/shrinkage/carryover grid is finite; settings on its edges are not proven global optima. Do not change this model after looking at the 2026 scores and call the same season a fresh test.',
      '- Missing labels and conference IDs can create selection bias. The approximate-label lane is a sensitivity test, not a correction for all missingness.',
      '- No reliable coach identifiers, possession-duration labels, or possession-aligned player effects were added. Published research motivates coach priors and separate offensive/defensive timing, but neither is tested by this first model.',
      '- Output is an expected regulation possession count. It is not a calibrated full score distribution, a live feed, an injury-aware current-season forecast, or evidence of betting profitability.','',
      'Pomeroy reports the usefulness of head-coach history for preseason tempo in his [2015 methodology](https://kenpom.com/blog/2016-preseason-ratings/), and documents offensive possession-length persistence in [his 2013 study](https://kenpom.com/blog/behold-average-possession-length/). Those historical findings support the user\'s structural hypothesis but do not settle our empirical comparison.','',
      '## Reproduction and evidence','',
      'See [modeling README](README.md) for commands and prediction usage. Saved evidence: [configuration](configs/pace_v0.json), [run manifest](results/pace_v0/run_manifest.json), [validation grid](results/pace_v0/validation_grid.json), [locked selection](results/pace_v0/selection.json), [test results](results/pace_v0/test_results.json), [exported model](results/pace_v0/model.json), and [data audit](results/pace_v0/data_audit.json). Large labels and per-game predictions remain under ignored `data/modeling/pace_v0/`.','',
      'Source attribution: SportsDataverse NCAA-derived/ESPN-derived archives and ESPN player-box releases. All raw input files, reconstruction engine/validator and reference caches were hash-verified; no possession reconstruction code or original raw data was changed.']
    (HERE/'pace_v0_report.md').write_text('\n'.join(lines)+'\n')
    print('Wrote',HERE/'pace_v0_report.md')


if __name__=='__main__':main()
