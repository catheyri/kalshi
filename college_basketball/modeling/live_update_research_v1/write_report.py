from support import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

LABELS={'current100':'Current update','none':'No efficiency update','weak500':'Weaker update','phase100':'Phase-centered update','phase500':'Weak + phase-centered','phase_shared500':'Weak shared-game update'}

def main():
    s=read(OUT/'simulation_summary.json');repair=read(OUT/'foul_repair_summary.json');comp=read(OUT/'component_results.json');people=read(OUT/'personnel_results.json');cal=read(OUT/'calibration.json');fa=read(OUT/'foul_audit.json');clock=read(OUT/'offensive_clock_sensitivity.json')
    ht=s['years']['2026']['slices']['halftime'];late=s['years']['2026']['slices']['late_under2'];tied=s['tied_late_supplement']
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,2,figsize=(13,9.5))
    models=['current100','none','phase100','phase_shared500'];labels=['Current','No update','Phase-centered','Weak shared']
    for j,(target,title) in enumerate([('total','Halftime: final-total error'),('margin','Halftime: final-margin error')]):
        values=[ht['models'][m]['final'][target]['mae'] for m in models]
        axes[0,j].bar(labels,values,color=['#c45f36','#2467a0','#859cae','#008570'])
        for i,v in enumerate(values):axes[0,j].text(i,v+.1,f'{v:.2f}',ha='center')
        axes[0,j].set_ylim(0,max(values)*1.16);axes[0,j].set_ylabel('Mean absolute error, points');axes[0,j].set_title(title,loc='left',fontweight='bold');axes[0,j].grid(axis='y',alpha=.15)
    stages=['first_half','halftime','1200','300','late_under2'];x=np.arange(len(stages))
    pred=[s['years']['2026']['slices'][k]['models']['current100']['fta']['mean'] for k in stages]
    actual=[s['years']['2026']['slices'][k]['models']['current100']['fta']['actual'] for k in stages]
    axes[1,0].plot(x,actual,'o-',color='#172b42',label='Observed remaining FT attempts')
    axes[1,0].plot(x,pred,'o-',color='#c45f36',label='Current simulator expectation')
    axes[1,0].set_xticks(x,['1st-half\n5/10 min','Halftime','2nd-half\n20–5 min left','5–2 min\nleft','Last\n2 min'])
    axes[1,0].set_title('Free-throw deficit is concentrated earlier',loc='left',fontweight='bold');axes[1,0].set_ylabel('Remaining attempts, both teams');axes[1,0].legend(fontsize=9,frameon=False);axes[1,0].grid(alpha=.15)
    bins=cal['tied_late']['current100']['bins'];p=np.array([b['predicted'] for b in bins]);y=np.array([b['observed'] for b in bins]);n=np.array([b['games'] for b in bins]);z=1.96
    center=(y+z*z/(2*n))/(1+z*z/n);radius=z*np.sqrt(y*(1-y)/n+z*z/(4*n*n))/(1+z*z/n)
    axes[1,1].plot([0,1],[0,1],ls='--',color='#94a3b8');axes[1,1].errorbar(p,y,yerr=[y-(center-radius),(center+radius)-y],fmt='o',color='#2467a0',capsize=3)
    axes[1,1].set(xlim=(0,1),ylim=(0,1),xlabel='Predicted overtime probability',ylabel='Observed overtime frequency')
    axes[1,1].set_title('Tied with ≤60 seconds left: overtime calibration',loc='left',fontweight='bold')
    axes[1,1].text(.04,.93,f"{tied['games']} games • predicted {tied['models']['current100']['ot_probability']:.1%}\nObserved {tied['models']['current100']['ot_observed']:.1%}",transform=axes[1,1].transAxes,va='top',fontsize=10)
    fig.suptitle('Live simulator investigation: useful update changes, a larger foul-rate gap',x=.055,ha='left',fontsize=17,fontweight='bold',y=.985)
    fig.text(.055,.94,'Historical 2026 evaluation • 597 random games; 596 halftime states • separate tied-late supplement • defaults unchanged',fontsize=10,color='#475569')
    fig.text(.055,.02,'Six efficiency variants used the same event engine and historical states. Error bars on overtime bins are 95% Wilson intervals.\nThe evaluation season had been examined previously; these are historical research findings, not a new untouched holdout.',fontsize=9,color='#475569')
    fig.subplots_adjust(top=.88,bottom=.11,left=.07,right=.97,hspace=.46,wspace=.28)
    fig.savefig(OUT/'findings.png',dpi=170);fig.savefig(OUT/'findings.pdf');plt.close(fig)
    lines=['# Live update investigation','',
        'The full event simulator confirms that the current efficiency update overreacts to early team scoring, particularly cold starts. Disabling it or using a much weaker shared update improves historical total and margin forecasts. However, the larger unresolved issue is ordinary-game foul/free-throw generation: all efficiency variants still substantially underpredict remaining free throws and halftime totals. Defaults and frozen artifacts remain unchanged.','',
        '## Scope and validation','',
        'Initial simulation compared six fixed efficiency-update variants on 8,490 accepted states: 2,439 development states from 275 of 300 sampled 2025 games, 5,628 evaluation states from 597 of 600 sampled 2026 games, and 423 separate tied-late 2026 states (one per game; possible overlap with the random population). No excluded game was replaced. Usable states were retained locally. Each state/variant used 2,048 draws and a matched deterministic seed. The largest baseline total-mean Monte Carlo standard error was 0.38 points.','',
        'The development event engine was trained on 2024; the evaluation engine on 2024–2025. Phase offsets were fitted on 2025 only. Their 2025 results are training diagnostics; 2026 is temporally separated, but this season was previously inspected in other project research and is not an untouched holdout. The later offensive-foul repair was an explicitly exploratory extension, with no 2026 training events or fitted parameters.','',
        'Primary metrics weight games equally within each slice and bootstrap by game. Component/personnel regression uncertainty also uses calendar-week blocks. Early states occur after the first usable completed clock group within 45 seconds of the 5/10-minute checkpoint. Halftime states are created only after the first-half score and event box reconcile. Overtime is included in final total/margin and remaining-free-throw labels. No prospective wait period or automation was introduced.','',
        '## Efficiency updating in the full simulator','',
        '| Halftime variant (596 games) | Total MAE | Total bias | Total CRPS | Margin MAE | Margin CRPS |',
        '| --- | ---: | ---: | ---: | ---: | ---: |']
    for k,label in LABELS.items():
        v=ht['models'][k];t=v['final']['total'];m=v['final']['margin']
        lines.append(f"| {label} | {t['mae']:.3f} | {t['bias']:+.3f} | {t['crps']:.3f} | {m['mae']:.3f} | {m['crps']:.3f} |")
    lines += ['',
        'No update reduces halftime total CRPS by 0.264 (95% paired interval −0.385 to −0.148) and margin MAE by about 0.40 points. A weak phase-centered/shared update performs similarly; its halftime total CRPS difference versus no update is −0.008 (95% interval −0.040 to +0.024), so its small numerical advantage does not establish a benefit from extra complexity. Phase centering alone improves total bias and CRPS but leaves the overly strong team-specific update and does not improve margin forecasts.','',
        'Halftime threshold Brier scores also improve with no update: total 0.2437 → 0.2325 and margin 0.2347 → 0.2213. These use five synthetic half-point thresholds centered on a pregame extrapolation, not historical sportsbook prices. Central 90% interval coverage changes from 87.4% to 88.6% for totals and 89.8% to 90.8% for margins. These metrics do not establish betting profitability.','',
        'Cold early-game states benefit most: disabling the update reduces total MAE from 13.245 to 11.789 and mean underprediction from 8.462 to 4.812 points. Hot-start totals are mixed: no update shifts their mean forecast further below the outcome, with a small CRPS deterioration whose interval includes zero. The update is partly compensating for a separate low-scoring baseline in those games. Last-two-minute total CRPS barely changes (2.1672 → 2.1668; paired interval includes zero).','',
        'The weaker update uses a 500-possession prior instead of 100. Phase-centered variants subtract the expected cumulative scoring shortfall for that clock before updating; the shared variant pools both teams’ surprises and uses a 1,000-exposure joint prior. Those expected phase offsets were learned only from 2025. No update still conditions on actual score, clock, possession, shot clock, bonus, pending free throws and the engine’s state-dependent behavior. It removes only the raw scoring-based efficiency adjustment.','',
        '## Free throws: the larger unresolved problem','',
        '| Evaluation stage | Predicted remaining FTA | Actual remaining FTA | Bias |',
        '| --- | ---: | ---: | ---: |']
    for k in stages:
        v=s['years']['2026']['slices'][k]['models']['current100']['fta']
        lines.append(f"| {k} | {v['mean']:.2f} | {v['actual']:.2f} | {v['bias']:+.2f} |")
    lines += ['',
        'At halftime, the −7.56-attempt bias has a 95% game-bootstrap interval of −8.31 to −6.85. Removing the efficiency update barely changes expected attempts (18.39 → 18.53). The source audit independently matched NCAA full-game FT event counts to the verified team-box FTA totals in all 275 development and all 597 evaluation games. This gap is not a simple final-box versus event-count discrepancy.','',
        'The same problem is present in the earlier development season (17.91 predicted versus 24.39 observed at halftime). By the final two minutes, aggregate FTA calibration is close (3.12 versus 3.14), so a uniform foul-rate increase across the entire game would be poorly targeted. Missing FT attempts cannot be translated one-for-one into missing points: changing foul rates also changes shots, turnovers, possession duration, and bonus progression.','',
        '## A concrete extraction gap and its isolated repair','',
        f"The frozen archive contains zero offensive-foul terminal actions. A common same-clock offensive foul plus turnover pair is rejected by the one-terminal-event extractor. A narrow repair recognizes exactly one offensive foul and one turnover with the same team/player as one action, while preserving the existing known-control and duration filters. It recovers {fa['counts']['2024_added_offensive_episodes']:,} training episodes from 2024 and {fa['counts']['2025_added_offensive_episodes']:,} from 2025.",
        '',
        '| Halftime comparison | Predicted FTA | Total MAE | Total bias | Total CRPS |',
        '| --- | ---: | ---: | ---: | ---: |']
    rh=repair['years']['2026']['slices']['halftime']
    for k in ['current100','offensive_repair_current100','none','offensive_repair_none']:
        v=rh['models'][k];t=v['final']['total'];lines.append(f"| {k} | {v['fta']['mean']:.2f} | {t['mae']:.3f} | {t['bias']:+.3f} | {t['crps']:.3f} |")
    lines += ['',
        'This repair is a real structural correction, but it explains only a small portion of the FTA shortfall: expected halftime attempts rise about 0.29, while total forecast quality worsens without recalibration. The generator now produces additional turnover-ending possessions and different transition rates. This result rules out treating the repair as a standalone accuracy fix. It remains an isolated research candidate. The remaining work is to examine selection among uncertain-clock transitions and recalibrate ordinary foul, turnover, shot and bonus behavior jointly.','',
        f"The primary repair preserves the original 30-second assumption after an offensive-foul possession change. In 100 sampled halftime states, changing that reset to 20 seconds moved mean total forecasts by about {-clock['difference_clock30_minus_clock20']['mean_total']:.2f} points and expected FT attempts by about {-clock['difference_clock30_minus_clock20']['mean_fta']:.2f}; it does not explain the main deficit. Court location remains unobserved. The legal reset depends on resumption location; see the [NCAA table-crew reference](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2023-24PRMBB_TableCrewReferenceSheet.pdf).",
        '',
        '## Behavior and personnel after controlling for team tendencies','',
        'Pregame component priors use only verified historical boxes available at least two days earlier. They combine a team’s offensive tendency with its opponent’s defensive tendency, using pooled shrinkage and previous-season carryover. Current-game boxes are never used as pregame inputs.','',
        '| Observation window | Later three-point-share RMSE improvement | Later PPP improvement from early behavior | PPP improvement from player foul trouble |',
        '| --- | ---: | ---: | ---: |']
    for task,r in comp['tasks'].items():
        mix=r['component_targets']['three_attempt_share']['models']['early_component']['rmse_improvement_pct'];eff=r['future_ppp']['models']['early_behavior']['rmse_improvement_pct'];p=people['tasks'][task]['models']['player_foul_trouble']['rmse_improvement_pct']
        lines.append(f'| {task} | {mix:+.2f}% | {eff:+.2f}% | {p:+.2f}% |')
    validation=people['lineup_validation']['overall'];known=validation['causally_known_five']/validation['candidate'];agreement=validation['agreement']/validation['validation_available']
    lines += ['',
        'Early shot selection remains informative after team/opponent style priors, but the improvement in scoring forecasts is tiny and inconsistent. Earlier apparent persistence in FT rate mostly disappears after those priors and score/foul controls. No tested live behavior-feature set establishes a material PPP gain. Made-shot outcomes also add very little. These are exploratory, pointwise comparisons, not a multiple-testing-adjusted claim that any small positive result is deployable.','',
        f"Every pre-existing lineup stint is marked as using future evidence, so none was used as a feature. A separate forward-only tracker uses observed actions, substitutions and personal-foul counts, forgetting ambiguous control locally. It identifies five players at {known:.1%} of {validation['candidate']:,} team checkpoints. Where reliable retrospective labels and identity mappings are available, agreement is {agreement:.2%} ({validation['agreement']:,}/{validation['validation_available']:,}). Validation labels never filter or repair the feature stream. Halftime endpoint agreement is weaker than within-half agreement, and an ending first-half lineup is not assumed to be the second-half starting lineup.",
        '',
        'Coarse player-foul counts, active-player foul burden and substitution/lineup-change features do not improve later PPP after the existing controls; several combinations slightly worsen it. This does not test a player-quality-weighted injury/foul-out model, and does not establish that particular players are unimportant. The causal tracker is groundwork for that separate test. Technical/special fouls are excluded from these coarse individual personal-foul counters.','',
        '## Overtime and distribution shape','',
        f"Across {tied['games']} tied-late games, the current model predicted overtime {tied['models']['current100']['ot_probability']:.1%} of the time and it occurred {tied['models']['current100']['ot_observed']:.1%} of the time. The probability-bias interval is approximately −3.4 to +5.1 percentage points. This is encouraging aggregate calibration, not proof that every tied state is calibrated. It supports treating Hampton’s late spike as a plausible regulation/overtime mixture rather than removing the overtime tail.",
        '',
        '## Recommended direction','',
        'Carry forward no raw efficiency update as the simplest candidate, with the weak shared/phase-centered update as a challenger. Prioritize recalibrating ordinary-game foul/bonus generation and auditing transition exclusion before relying on early-game/halftime totals. Retain state-conditioned late fouling and explicit overtime; their aggregate calibration is much closer. Defer player-quality and richer behavior integration until they demonstrate meaningful incremental forecast improvement.','',
        'All results are research artifacts. No model defaults, frozen source/data, schedulers, or prospective evaluation requirements changed. See `verification.json`, `repair_verification.json`, the protocols, full summaries and the artifact manifest for reproducibility.']
    (HERE/'report.md').write_text('\n'.join(lines)+'\n')
    files=[p for p in HERE.iterdir() if p.is_file()]+[p for p in OUT.iterdir() if p.is_file() and p.name!='artifact_manifest.json']
    write(OUT/'artifact_manifest.json',dict(created_at_utc=now(),files={str(p.relative_to(HERE)):sha(p) for p in files},defaults_changed=False))

if __name__=='__main__':main()
