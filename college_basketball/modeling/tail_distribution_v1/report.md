# Frozen distribution families: tail evaluation

**Student-t is the promising margin alternative; skew-normal is the promising total alternative. Neither is promoted.** The extreme-margin calibration improvement is much larger than the overall average-density improvement suggested, but most paired score intervals still include zero. The total improvement is asymmetric rather than a general need for heavier tails.

This evaluates all 5,713 eligible 2026 regulation-score games using archived combined `p1e1u1` means/covariances. The four distribution fits were already fixed using 2025 errors. These seasons have been inspected before: this is a new tail-focused analysis, not a new untouched-season validation. No empirical joint sampler was fitted or evaluated.

## How the test avoids selecting its own successes

Each game's normal forecast defines fixed lower and upper thresholds at nominal 10%, 5%, 2.5%, 1%, 0.5% and 0.1% tail probabilities. All families price the same thresholds. Thresholds are half-points, eliminating integer pushes. Binary Brier/log losses score **every game**, including all the times a supposedly likely extreme does not happen. Selecting only realized surprises would incorrectly reward excessively wide distributions.

The primary comparisons were the 5% and 1% thresholds. Calendar-week paired bootstrap uses 2,500 resamples across 23 weeks. Intervals are exploratory and not adjusted for the multiple comparisons. A fitted-normal control separates simple scale/location adjustment from shape. Point-offset sensitivity and quantile pinball scores were also specified before scoring.

At the typical forecast SD, a 1% threshold is about 37 points from the predicted total and 27 points from the predicted home margin; a 0.1% threshold is about 49 and 36 points respectively. These are deviations from the forecast, not necessarily games with low absolute scores or large absolute winning margins.

## Expected versus observed tail counts

Lower/upper entries count the two sides separately, out of the same 5,713 games.

| Target | Nominal tail | Observed lower / upper | Normal | Fitted normal | Student-t | Skew-normal |
|---|---:|---:|---:|---:|---:|---:|
| total | 5% | 272 / 338 | 285.6 / 285.7 | 314.2 / 313.0 | 313.1 / 310.4 | 299.9 / 325.7 |
| total | 1% | 47 / 78 | 57.2 / 57.2 | 68.0 / 67.6 | 71.5 / 70.7 | 59.2 / 78.1 |
| total | 0.5% | 25 / 38 | 28.6 / 28.6 | 35.2 / 35.0 | 38.4 / 38.0 | 29.1 / 42.8 |
| total | 0.1% | 2 / 11 | 5.7 / 5.7 | 7.6 / 7.6 | 9.5 / 9.4 | 5.6 / 10.8 |
| margin | 5% | 284 / 281 | 286.0 / 286.2 | 274.0 / 293.5 | 273.0 / 283.1 | 247.6 / 315.9 |
| margin | 1% | 70 / 74 | 57.2 / 57.1 | 53.9 / 58.8 | 67.1 / 69.7 | 40.3 / 76.2 |
| margin | 0.5% | 43 / 37 | 28.6 / 28.6 | 26.8 / 29.5 | 38.8 / 40.4 | 18.2 / 42.1 |
| margin | 0.1% | 14 / 11 | 5.7 / 5.7 | 5.3 / 5.9 | 12.2 / 12.7 | 2.8 / 10.9 |

Margin errors are roughly symmetric but heavy-tailed. At the 0.1% thresholds, 25 outcomes occurred versus 11.4 expected under normal and 24.8 under Student-t. Total errors have a larger upper tail: at 1%, 78 upper-tail outcomes occurred versus 57.2 expected under normal and 78.1 under skew-normal. This does not mean skew-normal fixes every tail: it still predicts 59.2 lower-tail totals where only 47 occurred.

## Proper scores at the locked primary thresholds

Lower is better. Binary log loss averages upper/lower events over all games. Censored log loss pools the central outcomes into one category while retaining each extreme integer outcome's probability mass; it therefore checks both tail occurrence and severity without conditioning the evaluation sample on surprises.

| Target | Tail | Family | Brier | Binary log loss | Censored log loss |
|---|---:|---|---:|---:|---:|
| total | 5% | Normal default | 0.050537 | 0.208366 | 0.724751 |
| total | 5% | Fitted normal | 0.050528 | 0.208286 | 0.724572 |
| total | 5% | Student-t | 0.050529 | 0.208294 | 0.724776 |
| total | 5% | Skew-normal | 0.050506 | 0.208068 | 0.723841 |
| total | 1% | Normal default | 0.010822 | 0.060384 | 0.180617 |
| total | 1% | Fitted normal | 0.010823 | 0.060384 | 0.180570 |
| total | 1% | Student-t | 0.010824 | 0.060445 | 0.180762 |
| total | 1% | Skew-normal | 0.010817 | 0.060110 | 0.180002 |
| margin | 5% | Normal default | 0.047013 | 0.196989 | 0.666398 |
| margin | 5% | Fitted normal | 0.047017 | 0.197026 | 0.666571 |
| margin | 5% | Student-t | 0.047013 | 0.196994 | 0.664782 |
| margin | 5% | Skew-normal | 0.047052 | 0.197395 | 0.668602 |
| margin | 1% | Normal default | 0.012450 | 0.067921 | 0.202863 |
| margin | 1% | Fitted normal | 0.012451 | 0.067957 | 0.202992 |
| margin | 1% | Student-t | 0.012443 | 0.067622 | 0.201531 |
| margin | 1% | Skew-normal | 0.012457 | 0.068390 | 0.204825 |

## Paired changes for the relevant alternatives

Changes are candidate minus control; negative is better. CIs resample weeks together for both models.

| Target / candidate | Tail | Binary log-loss change vs normal [95% CI] | Censored change vs normal [95% CI] | Censored change vs fitted normal [95% CI] |
|---|---:|---:|---:|---:|
| total / Skew-normal | 5% | -0.000298 [-0.000757, +0.000141] | -0.000910 [-0.001888, +0.000141] | -0.000731 [-0.001369, -0.000140] |
| total / Skew-normal | 1% | -0.000274 [-0.000656, +0.000116] | -0.000615 [-0.001479, +0.000300] | -0.000567 [-0.001089, -0.000071] |
| total / Skew-normal | 0.1% | -0.000185 [-0.000543, +0.000170] | -0.000308 [-0.001029, +0.000374] | -0.000323 [-0.000756, +0.000105] |
| margin / Student-t | 5% | +0.000005 [-0.000156, +0.000156] | -0.001616 [-0.003350, -0.000034] | -0.001789 [-0.003546, -0.000149] |
| margin / Student-t | 1% | -0.000299 [-0.000649, +0.000029] | -0.001332 [-0.002967, +0.000055] | -0.001461 [-0.003146, +0.000002] |
| margin / Student-t | 0.1% | -0.000509 [-0.001166, +0.000081] | -0.000961 [-0.002451, +0.000253] | -0.001072 [-0.002634, +0.000200] |

Student-t reduces margin binary tail log loss by about 0.44% at the 1% thresholds and 3.16% at 0.1%; the corresponding intervals still cross zero. Its 5% censored-score improvement narrowly excludes zero before multiplicity adjustment, and survives comparison to fitted normal. The signal merits follow-up but is small in absolute scoring terms and partly based on only 25 extreme outcomes.

Skew-normal reduces total binary tail log loss by about 0.45% at 1% and 2.07% at 0.1%, with intervals crossing zero. Student-t does not improve the total 1% censored score, and significantly worsens the total lower-1% quantile pinball loss in this exploratory comparison. Applying symmetric fat tails indiscriminately would be a mistake. Skew-normal makes margin tail scores worse, especially on the lower side; its 2025 skew did not transfer to 2026's nearly symmetric margin errors.

Fixed point-offset sensitivity agrees with the broad direction: Student-t's margin log loss improves at ±10, ±20 and ±30 points, but their paired intervals include zero; skew-normal's total log loss improves at ±15, ±25 and ±35, also with intervals including zero. All quantile, side-specific, fitted-normal-control and sensitivity results are in [evaluation.json](results/evaluation.json).

## Decision and limits

Keep the normal pregame default for now. Preserve **Student-t for margins** and **skew-normal for totals** as distinct candidates; avoid a single blanket replacement family. This study does not construct a coherent joint score sampler from those two marginal preferences. The empirical joint sampler remains the next requested topic.

These are pregame regulation-score marginals. They do not validate final-score markets including overtime, the live simulator's state-dependent tails, joint total/spread bets, or historical betting profitability. The live engine already produces integer-score paths with overtime rather than imposing a normal final-score distribution. The next comparison should test the empirical joint sampler against these frozen marginal benchmarks and inspect joint tail dependence; no new default is justified by merely matching the aggregate rare-event counts.

## Reproduction

Use the live runtime venv to run `audit.py`, `test_tail_scores.py`, then `report.py` in this folder. [protocol.json](protocol.json) locks the inputs, family parameters and score definitions. [protocol_amendments.json](protocol_amendments.json) records one implementation-only fix: NumPy boolean outcomes were explicitly converted to floats after the initial run failed before producing scores. The original locked source is preserved; no sample, metric or model was retuned.

![Tail calibration](results/tail_calibration.png)
