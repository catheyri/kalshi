# Historical distribution shape and game-state research

This work tests the Gaussian assumption against **actual forecast errors**, studies
state-dependent behavior, and supplies runnable distribution/simulation prototypes.
It uses existing historical seasons; it creates no waiting period, scheduled job,
new promotion gate, or model-default change. Season names are their ending years.
The original models, protocols and datasets remain intact.

See [findings](report.md), [normality plots](results/distribution_shape.png),
[late-game rates](results/state_trends.png), and
[example outcome distributions](results/scenario_distributions.png).

## What is implemented

1. `distribution_audit.py`: standardize combined-model actual regulation errors by
   their original predicted SD. Fit normal, Student-t and skew-normal marginal
   alternatives on 2025; compare on 2026. Report skew, kurtosis, tails, interval
   coverage, Q–Q plots and week-block bootstrap shape intervals. Drawing a normal
   simulator and inspecting its histogram is not a normality test.
2. `halftime.py`: fit a fixed ridge update to second-half possessions and each
   team's PPP using pregame predictions, first-half pace/shooting surprises and
   halftime margin features. Fit on 2025, evaluate on 2026. Generate an empirical
   joint calibration bank from earlier-week-only 2025 prediction errors.
3. `build_states.py`: rebuild event scoring from source facts and retain clock
   windows whose NCAA and ESPN score sums agree at both boundaries and with the
   schedule's period total. Same-clock groups are atomic. A broken period does
   not remove the other half; a conflicting boundary removes adjacent windows.
4. `state_analysis.py`: measure subsequent points, shots, three-point share,
   free throws and foul events by score/time state. Build the continuation library
   using only information present at the checkpoint plus archived pregame priors.
5. `simulator.py` / `simulate.py`: normal or empirical pregame distributions;
   empirical joint pace/PPP halftime distributions; and an integer-score
   conditional-continuation benchmark at supported second-half checkpoints.
6. `evaluate_state.py`: evaluate 2025-only donor distributions on 2026 games,
   comparing pregame-context-only matching with score/foul/observed-game matching.
   Report CRPS, MAE, bias, interval coverage and paired week-block uncertainty.

The continuation simulator samples **whole remaining historical outcomes**. It
therefore retains mixtures, zero-scoring mass, correlated scoring and observed
fouling behavior without assuming a normal final-score distribution. It updates
when called with a new observed state. It does **not** simulate each possession's
legal sequence or run a background live feed.

## Use

Use `college_basketball/.venv/bin/python` from the repository root. Extra plotting
dependencies are listed in `requirements.txt`; the basketball environment already
contains them after this run. Large inputs and draws are in ignored
`college_basketball/data/modeling/game_state_v1/`.

```bash
college_basketball/.venv/bin/python college_basketball/modeling/game_state_v1/test_game_state.py

# Original forecast means/covariance, empirical rather than normal error draws.
college_basketball/.venv/bin/python college_basketball/modeling/game_state_v1/simulate.py --mode pregame --game-id 401813272 --method empirical --draws 20000 --output /tmp/cbb-pregame.json

# Historical halftime illustration; explicitly uses the known first-half outcome.
college_basketball/.venv/bin/python college_basketball/modeling/game_state_v1/simulate.py --mode halftime --game-id 401813272 --draws 20000 --output /tmp/cbb-halftime.json

# Example state supplied by the caller, not an automated feed or betting order.
college_basketball/.venv/bin/python college_basketball/modeling/game_state_v1/simulate.py --mode checkpoint --state college_basketball/data/modeling/game_state_v1/example_live_state.json --draws 20000 --output /tmp/cbb-checkpoint.json
```

Each command writes a JSON summary and NPZ draws. It refuses existing output
paths. `simulator.summary` reports total/margin distributions and probabilities.
Pregame and halftime draws are continuous and regulation-only. Checkpoint draws
are integer outcomes; an optional separate empirical OT branch samples complete
historical overtime scoring for simulated regulation ties. That OT branch is an
illustration, **not a validated possession-by-possession overtime model**.

Checkpoint input requires the current cumulative scoreboard scores during the
second half, game-clock time remaining, observed second-half foul/FTA counts,
pregame pace and PPP, first-half pace, an
as-of epoch day later than all training games, and an explicitly completed clock
group. Supported remaining seconds are 1200, 900, 600, 300, and every 15 seconds
from 240 down to 15. Pending free throws or an unfinished clock group are rejected.
Do not round an arbitrary live clock/state into a supported checkpoint and call
that an exact prediction. Effective neighbor count is returned for support checks.

## Data contract and limits

The primary modeling population has usable **strict or estimated** possession
counts and reconciled scores. No-count games have zero weight in these experiments.
Half possession counts are approved by the existing reconstruction; event-level
ownership and durations remain uncertified. The new checks establish **cross-feed
score-clock agreement**, not independent ground truth or a complete live state
certificate. The provider archives may have correlated errors and later revisions.

Observed field-goal attempts are not possessions. Event-window shot/foul rates
are reported per **game-clock minute**, not wall time. Foul events do not identify
intent; the studies never use the provider's intentional-foul/garbage-time/win-
probability flags. Raw team-foul events are predictive observations, not a certified
legal bonus counter. Final scores, future events, final lineups and remaining
outcomes do not enter the matching features.

A small set of older ESPN rows has a made-shot description but `score_value=0`.
The adapter repairs only explicit made two-point/three-point/free-throw text and
still requires period-score reconciliation. Missing descriptions remain unresolved.
Full coverage and failures are in `results/window_audit.json`; its conditional
window coverage is not the full-schedule coverage percentage.

All results are historical development evidence. 2026 had already been inspected
for prior models. The new state coefficients and donor library use 2025 only;
2026 is not used for their fitting or neighbor tuning. The 200-neighbor rule and
ridge penalty 50 are fixed implementations, not a search optimized on 2026.
The empirical pregame bootstrap recenters past joint whitened errors, preserving
supplied centers in expectation while allowing their learned shape and scale.
The halftime bootstrap samples joint pace/PPP errors and propagates their product;
its sampled score expectation can differ from the plug-in point forecast.

## Completing the live engine

The current benchmark demonstrates that game state matters, especially for late
**totals**. It is not yet a complete live betting simulator. The next implementation
needs the following coupled state transitions, tested by historical prefix replay:

- Track the ball's owner, game clock, shot clock and its age, foul/bonus state,
  pending free throws, timeouts, possession arrow and available player identities.
  Keep uncertainty local when an observation is ambiguous.
- Model possession duration and action choice as functions of signed lead,
  time remaining and team tendencies: ordinary play, protecting a lead, chasing,
  deliberate fouling, and stopping the chase. Learn transitions rather than hard-
  coding a 30-point halftime slowdown.
- Model shot mix/make probability, turnovers, offensive rebounds, fouling, shooter
  FT probability and rebound outcomes. Update pace and efficiency separately,
  with shrinkage of noisy in-game observations toward pregame estimates.
- Execute legal FT trips, clock stopping, possession retention/change and shot-
  clock resets. A trailing team's foul strategy can increase points per game-clock
  minute while the leading offense is deliberately using more time when it can.
- Branch into overtime for tied regulation outcomes. Carry the applicable foul
  state; evaluate full-game total/spread probabilities and integer push/tie handling.
- Replay snapshots from **prefixes only**, including late corrections and ambiguous
  stoppages. Test calibration by time, margin, possession, bonus, FT phase and
  team strength. Validate feed latency separately from historical model accuracy.

The current [NCAA rules comparison](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/common/2026-27PRXBB_MajorRulesDifferences.pdf)
confirms men's one-and-one on the seventh team foul, double bonus on the tenth,
reset after the first half, five-minute overtime, and stopped clock after made
baskets in the final minute of the second half/OT. These rules explain why a
single normal remainder distribution or a fixed points-per-minute extrapolation
cannot represent every late-game situation. A physical rules engine must use the
correct season's rules; raw foul-event counts alone do not establish all penalties.
