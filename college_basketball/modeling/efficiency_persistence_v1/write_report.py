"""Render the saved statistical results, without refitting any model."""
from analyze import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

LABELS={
    'first_half_to_second_half':'First half → second half',
    'half1_first5_to_rest':'1st half: first 5 → remaining 15 min',
    'half1_first10_to_rest':'1st half: first 10 → remaining 10 min',
    'half2_first5_to_rest':'2nd half: first 5 → remaining 15 min',
    'half2_first10_to_rest':'2nd half: first 10 → remaining 10 min',
}


def main():
    d=read(OUT/'analysis.json'); f=read(OUT/'followup_diagnostics.json')
    assert f['analysis_sha256']==sha(OUT/'analysis.json')
    with duckdb.connect() as c:
        q=c.execute("select season,early_ppp,future_ppp,prior,early_points,early_n,box_early_n from read_parquet(?) where task='first_half_to_second_half'",[str(DATA/'analysis_rows.parquet')])
        rows=q.fetchall()
    phase={}
    for season in [2025,2026]:
        x=np.array([r for r in rows if r[0]==season],float)
        b=x[np.isfinite(x[:,-1])]
        phase[str(season)]=dict(games=len(x)//2,first_half_ppp=float(x[:,1].mean()),
            second_half_ppp=float(x[:,2].mean()),pregame_ppp=float(x[:,3].mean()),
            first_half_surprise=float((x[:,1]-x[:,3]).mean()),
            second_half_surprise=float((x[:,2]-x[:,3]).mean()),
            current_engine_mean_halftime_ppp_adjustment=float(np.mean((100*b[:,3]+b[:,4])/(100+b[:,6])-b[:,3])))
    write(OUT/'phase_baseline.json',phase)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    fig,ax=plt.subplots(1,2,figsize=(14,7.4),gridspec_kw={'width_ratios':[1.1,1]})
    y=np.arange(5)
    for key,offset,color,label in [('own_only',-.12,'#1f5b99','Own-team early surprise'),('combined_game',.12,'#00856a','Both teams combined')]:
        v=np.array([f['tasks'][k][key]['test_descriptive_slope']['coefficient'] for k in LABELS])
        ci=np.array([f['tasks'][k][key]['test_descriptive_slope']['ci95'] for k in LABELS])
        ax[0].errorbar(v,y+offset,xerr=[v-ci[:,0],ci[:,1]-v],fmt='o',capsize=3,color=color,label=label)
    ax[0].axvline(0,color='#64748b',lw=1,ls='--')
    ax[0].set_yticks(y,list(LABELS.values()))
    ax[0].invert_yaxis();ax[0].set_xlim(-.08,.12)
    ax[0].set_xticks([-.08,-.04,0,.04,.08,.12])
    ax[0].xaxis.set_major_formatter(PercentFormatter(1,0))
    ax[0].set_xlabel('Fraction of early efficiency surprise carried forward')
    ax[0].set_title('Little own-team persistence beyond pregame expectations',loc='left',fontsize=11,pad=16)
    ax[0].legend(loc='upper left',bbox_to_anchor=(0,-.19),fontsize=9,frameon=False)
    ax[0].grid(axis='x',alpha=.15)
    for key,offset,color,label in [('efficiency_update',-.15,'#00856a','Learned own + opponent update'),('fixed100',.15,'#bf5b31','Fixed 100-possession-prior update')]:
        v=[-d['tasks'][k]['primary']['models'][key]['rmse_improvement_pct'] for k in LABELS]
        ax[1].barh(y+offset,v,height=.26,color=color,label=label)
        for yy,vv in zip(y+offset,v):
            ax[1].text(vv+(.07 if vv>=0 else -.07),yy,f'{vv:+.2f}%',ha='left' if vv>=0 else 'right',va='center',fontsize=9)
    ax[1].axvline(0,color='#64748b',lw=1)
    ax[1].set_yticks(y,['']*5);ax[1].invert_yaxis()
    ax[1].set_xlim(-1.7,5.3)
    ax[1].set_xlabel('Change in later PPP prediction RMSE (%) • lower is better')
    ax[1].set_title('Fixed positive carryover worsened held-out PPP forecasts',loc='left',fontsize=11,pad=16)
    ax[1].legend(loc='upper left',bbox_to_anchor=(0,-.19),fontsize=9,frameon=False)
    ax[1].grid(axis='x',alpha=.15)
    fig.suptitle('How much does early efficiency tell us about later efficiency?',fontsize=17,fontweight='bold',x=.025,ha='left',y=.98)
    fig.text(.025,.92,'Updates fitted on 2025; evaluated on ~5,700 games in 2026. Left: descriptive 2026 slopes with game-cluster 95% intervals.',fontsize=10,color='#475569')
    fig.text(.025,.025,'Halftime uses reconstructed possessions; 5/10-minute windows use a box-stat possession proxy. Regulation only.\nPPP forecast diagnostics, not a replay of the full event simulator. Historical evaluation season was previously examined in other research.',fontsize=9,color='#475569')
    fig.subplots_adjust(left=.25,right=.98,top=.82,bottom=.28,wspace=.3)
    fig.savefig(OUT/'efficiency_persistence.png',dpi=170)
    fig.savefig(OUT/'efficiency_persistence.pdf')
    plt.close(fig)
    lines=['# Early efficiency persistence','',
        'Early realized team efficiency provides very little positive information about its later efficiency beyond archived pregame expectations. The observed pattern is consistent across the first half and the first 5/10 minutes of either half. A small shared-game signal remains. This does not establish a causal hot-hand or compensation effect. No default model changed.','',
        '## Design and scope','',
        'The primary analysis uses 5,708 training games from season 2025 and 5,713 evaluation games from season 2026, with two team observations per game. All coefficients used for evaluation predictions were fitted on 2025. The 2026 season was previously inspected in other project research, so this is a chronological historical evaluation, not a newly untouched holdout. The 2024 season is not part of the incremental-prediction study because the archived combined pregame forecasts cover 2025–2026.','',
        'The baseline calibrates pregame own/opponent PPP, pace, venue and season progress. For second-half 5/10-minute tasks, it also uses the first-half results already known before that half started. Separate models add score-margin, observed pace and foul-count controls. Early and future outcome windows are disjoint; overtime is excluded. Confidence intervals for coefficients cluster both teams within games; paired prediction-loss intervals also use calendar-week resampling.','',
        'Halftime denominators are previously reconstructed own-team possession counts. Within-half windows use FGA + 0.44 FTA − OREB + TO; these are approximate exposures, not certified short-window possession counts. Boundary scoring is crosschecked between NCAA and ESPN. The evaluation samples retain 5,666–5,689 games for short windows, 99.2–99.6% of the eligible population. Training windows retain 5,098–5,141 games, about 89–90%, mainly because older source score windows could not all be reconciled.','',
        '## Own-team and shared-game signal','',
        'Slopes below describe the fraction of an early efficiency surprise that carries into future efficiency after controlling for the baseline. They are descriptive evaluation-season estimates; evaluated forecasting coefficients came only from the training season. Own-team models use only that team’s early surprise; shared-game models aggregate both teams’ points and exposures.','',
        '| Observation → prediction | Evaluation games | Own-team carryover (95% CI) | Combined-game carryover (95% CI) |',
        '| --- | ---: | ---: | ---: |']
    for k,label in LABELS.items():
        r=f['tasks'][k]
        def cell(key):
            s=r[key]['test_descriptive_slope'];lo,hi=s['ci95']
            return f"{100*s['coefficient']:.1f}% ({100*lo:.1f} to {100*hi:.1f}%)"
        lines.append(f"| {label} | {r['own_only']['test_games']:,} | {cell('own_only')} | {cell('combined_game')} |")
    lines += ['',
        'For first half → second half, the raw same-team efficiency correlation is 0.103, falling to −0.039 after subtracting the pregame PPP expectations. The negative coefficients are small predictive associations; they do not mean a team is owed makes after misses. Opponent performance, relative score, subsequent strategy, and residual measurement effects can all contribute. The two teams’ shared efficiency surprise carries forward only about 6.5% at halftime: a shared +0.20 PPP surprise corresponds to about +0.013 future PPP, roughly 0.9 combined points over 34 possessions per team.','',
        '## Forecast comparison','',
        'RMSE changes compare each update with a separately calibrated pregame/context baseline. Negative values below mean improvement. The fixed-100 comparator mimics the positive PPP shrinkage rule with the chosen analysis exposure, while re-estimating its baseline calibration on training data. It is a diagnostic of updating PPP, not an end-to-end ablation of the live engine’s nonlinear shot probabilities, state hazards or overtime.','',
        '| Task | Learned own + opponent update | Fixed 100-possession-prior update | Learned update after state controls |',
        '| --- | ---: | ---: | ---: |']
    for k,label in LABELS.items():
        r=d['tasks'][k]
        vals=[-r['primary']['models'][z]['rmse_improvement_pct'] for z in ['efficiency_update','fixed100']]
        vals += [-r['state_controlled']['models']['efficiency_update']['rmse_improvement_pct']]
        lines.append(f'| {label} | {vals[0]:+.2f}% | {vals[1]:+.2f}% | {vals[2]:+.2f}% |')
    lines += ['',
        'The learned two-team update reduced halftime PPP RMSE from 0.19527 to 0.19383 (0.74%), with a negative squared-error change under both game and week bootstrap intervals. The fixed positive update worsened it to 0.20382 (4.38%). After margin/pace/foul controls, the learned update improved halftime RMSE only 0.19%, and short-window improvements were 0.02–0.07%. Adding the team’s own surprise alone improved halftime RMSE just 0.08%; most of the useful two-team relationship is not persistence of that team’s own hot/cold performance.','',
        '## The expected efficiency level changes by half','',
        '| Season | First-half PPP | Pregame full-game PPP | Second-half PPP |',
        '| --- | ---: | ---: | ---: |']
    for year,r in phase.items():
        lines.append(f"| {year} | {r['first_half_ppp']:.3f} | {r['pregame_ppp']:.3f} | {r['second_half_ppp']:.3f} |")
    lines += ['',
        'In both seasons the first half is about 0.048 PPP below the full-game prior and the second half about 0.044 above it. The current live PPP update compares observed first-half scoring against that full-game prior and shifts its latent PPP inputs downward by about 0.011 on average at halftime. The event engine already has state-dependent behavior, so these aggregate differences should not simply be added to its forecasts. They motivate testing updates centered on the model’s expected scoring for the observed phase, as well as an update-disabled ablation.','',
        '## Behavior versus made-shot outcomes','',
        'Exploratory component models show more persistence in three-point attempt share, free-throw attempt rate, offensive rebounds per field-goal attempt and turnover rate than in effective field-goal percentage. At halftime, early three-point attempt share reduced later three-point-share RMSE by 8.86%; early eFG% reduced later eFG% RMSE by only 0.06%. However, these models control for pregame PPP, not component-specific team/opponent priors. They do not yet establish how much new in-game information remains after known team styles are included. Predicting a component better also does not guarantee a better total or spread forecast. Adding all components to the state-controlled PPP model improved halftime PPP RMSE by only 0.25%, and did not consistently improve short-window PPP forecasts.','',
        '## Checks and interpretation','',
        'The weak own-team signal survives restriction to strict-count games, alternate free-throw exposure coefficients (0.40 and 0.475), and removal of the final two minutes from short-window future targets. These checks do not remove every boundary or denominator approximation. No lineup or player-foul information is used in this study; reliable causal lineup changes remain a possible source of conditional persistence. Coefficient intervals are pointwise, without correction for the exploratory component comparisons.','',
        'All frozen live-model source/data hashes were verified before and after analysis. Saved analysis rows, protocols, input hashes, regression coefficients, coverage, intervals, and sensitivity results are available alongside this report. Existing priors use archived pregame forecasts; the efficiency archive’s chronology checks exclude same-day/previous-day future outcomes.','',
        '## Recommended next experiment','',
        '1. Replay the full live simulator with the current efficiency update, no raw efficiency update, and an update centered on expected efficiency for the observed phase. Fit any weight on the earlier season, then compare later-season totals/spreads and distribution scores, including cold/hot starts.','2. Calibrate free-throw trip rates and bonus transitions by game state, distinguishing actual foul/lineup information from noisy made-shot results.','3. Test shared-game updates separately from team-specific updates. Add pregame component priors before interpreting attempt-share or foul-rate persistence as new live information.','4. Keep the tied-late overtime probability audit separate: overtime created the Hampton forecast spike and changes distribution shape even without any efficiency-learning effect.','',
        'No default changes, new prospective evaluation window, or automation were introduced.']
    (HERE/'report.md').write_text('\n'.join(lines)+'\n')
    write(OUT/'artifact_manifest.json',dict(created_at_utc=now(),files={str(p.relative_to(HERE)):sha(p) for p in [HERE/'protocol.json',HERE/'analyze.py',HERE/'followup_diagnostics.py',HERE/'write_report.py',HERE/'report.md',OUT/'analysis.json',OUT/'followup_diagnostics.json',OUT/'phase_baseline.json',OUT/'efficiency_persistence.png',OUT/'efficiency_persistence.pdf']},defaults_changed=False))


if __name__=='__main__':
    main()
