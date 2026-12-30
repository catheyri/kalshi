# Combined pace, efficiency and uncertainty candidate

This experiment combines the previously selected richer pace specification, the conference-only efficiency correction, and the selected efficiency-rating uncertainty method. It is isolated from the default models and all previous experiment archives. See [results and disposition](report.md).

## Fixed components

- **Pace:** `full_context` from the completed research cycle, with stable season effects plus a random walk of monthly SD 1 possession, shrinkage 5 and 50% carryover. Its original opponent-adjusted mismatch, rest, calendar, venue, conference and lagged rotation features are retained.
- **Efficiency:** the existing `paired_plus_nonconference` model only for nonneutral matchups with matching conference memberships. Both PPP means and their conditional rating covariance come from the corrected component on routed games, and v0 elsewhere.
- **Uncertainty:** `ctx0_p0_e2`, the prior validation winner. It uses pooled joint residual covariance and multiplier 2 on the 0.02 efficiency-curvature scale. It does **not** add the separately studied context pace variance or pace-rating term. Those were not part of the selected variant.

Pace uses ESPN's conference-competition flag; efficiency uses season-specific conference membership equality. The frozen historical inputs differ on six games: five neutral games and the March 24, 2026 Tulsa–Wichita State home game. Both definitions are preserved explicitly. The five neutral games are unrouted; the home game is routed under the unchanged membership rule. The rule does not certify official league-game status. See the [protocol annotation correction](protocol_notes.md).

## What the comparison means

The primary baseline is the **actual released flat pace v0 plus efficiency v0**, retaining its exact `pace × PPP` score means. The released CLI has no predictive distribution. To compare probabilistic forecasts fairly, this experiment attaches the existing pooled earlier-error joint-covariance method to those baseline means, without rating-uncertainty adjustments. This distribution wrapper is a comparison instrument, not a new default.

All eight fixed combinations of the two pace choices, two efficiency choices and two uncertainty choices are reported. `p1e1u1` is the user-requested full combination and remains the primary candidate irrespective of rankings. `p0e0u0` is the baseline. No new grid is tuned. The two archived drift-pace/efficiency-v0 joint distributions are also reproduced as separate research references; they are not mislabeled as the released default.

Score centers remain `pace × PPP` in every new combination. The uncertainty calculation retains its fixed-center policy; no fitted bias calibration or extra covariance adjustment to expected scores is added. The archived research references retain their original small covariance mean adjustments and are labeled separately.

2024 supplies mean-model history, 2025 supplies an early secondary comparison and joint calibration history, and 2026 is the primary chronological comparison. **Both comparison years have already been inspected. These are development results, not fresh confirmation.** Original daily forecasts use the two-UTC-date outcome lag. Per-game residuals and rating covariances are recalculated for each mean model, then admitted to its calibration history only after that same lag. The selected variance method subtracts historical pregame rating covariance before adding the upcoming matchup's covariance once.

All reconciled regulation-score games stay in scoring, including games without usable possession counts. Only strict-exposure games calibrate component residual covariance. Pace and PPP diagnostics use the common strict population. Paired week-bootstrap intervals are descriptive; they do not undo earlier model selection or establish that a tiny subgroup is reliable.

## Corrected-model covariance

The corrected model fits offense, defense and its extra nonconference parameter while fixing the reciprocal-fixture venue coefficient. Its Hessian therefore uses the free-parameter design and the venue-adjusted exposure offset. Using v0's covariance, or assigning the fixed coefficient a fitted-regression variance, would describe a different model. [uncertainty.py](uncertainty.py) recomputes the correct conditional projection and verifies the archived corrected PPP means.

Venue-pair estimation and previous-season prior means are conditioned on. Their estimation uncertainty is not separately propagated. The curvature scale remains an inherited calibrated proxy; it is not an exact Bayesian posterior. This limitation is retained rather than introducing a new, unvalidated variance component in the combination.

## Reproduce and inspect

Run from the repository root using `college_basketball/.venv/bin/python`. Existing archived inputs from both conversations are required. Large inputs, calibration features and forecasts are under ignored `data/modeling/combined_v1`; compact results live in this directory's `results/`.

```bash
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/modeling/combined_v1 -p 'test_*.py' -v
college_basketball/.venv/bin/python college_basketball/modeling/combined_v1/verify.py
college_basketball/.venv/bin/python college_basketball/modeling/combined_v1/inspect_prediction.py --game-id 401813272 --variant combined --draws 20000
```

The inspection command returns a saved historical pregame distribution and optional correlated continuous-score simulations. It does not provide current-game forecasts, rounded scores, ties, overtime or betting settlement.

For a clean rebuild, use a separate checkout with the original pinned inputs and no new combined experiment outputs. Run `prepare.py` followed by `run.py` under the saved [protocol](protocol.json). Do not regenerate the protocol to bypass a changed dependency. Completed artifacts are protected from overwriting.

Two preparation checks failed before any combined forecasts or comparative metrics were produced: an old pace record omitted team IDs, and the two components used different conference definitions. The adapter was corrected to check the frozen canonical feature identities and preserve both definitions. Original protocol versions and dated implementation amendments are retained. No candidate, population, cutoff or scoring choice changed in response to performance.

This experiment cannot promote itself. It does not alter the conference-only Dec 28–Feb 7 protocol, the research-cycle Jan–March protocol, or any default prediction command. A combined prospective comparison requires its own registration and forecast archive.
