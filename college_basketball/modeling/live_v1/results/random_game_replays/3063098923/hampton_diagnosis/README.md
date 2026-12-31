# Hampton–North Carolina A&T forecast diagnosis

Post-hoc explanation of random-sample game 401812065. Source: saved causal replay, archived possession reconstruction, raw NCAA events, and the frozen live simulator. All frozen source/data hashes verified before and after analysis. No fitting, defaults, or saved forecasts changed. Counterfactuals use 50,000 draws per state, seed 902104; see `analyze.py` and `analysis.json`.

| Combined statistic | First half | Second half |
| --- | ---: | ---: |
| Points | 56 | 85 |
| Reconstructed possessions, mean per team | 32.5 | 32.5 |
| Points per team possession | 0.862 | 1.308 |
| Field goals | 19/56 (33.9%) | 27/45 (60.0%) |
| Three-pointers | 3/15 | 6/11 |
| Free throws | 15/23 | 25/35 |

The pregame live forecast was 143.137, compared with the actual final total of 141. The archived pace prior was 65.885 possessions per team; reconstructed full-game pace was 65.0. The two halves had the same reconstructed possession counts: NCAT 32 and Hampton 33 in each half. These are reconstructed counts, not independently certified ground truth.

At halftime NCAT trailed 26–30. The original saved forecast was 124.943; the higher-draw diagnostic gives 125.090 (Monte Carlo standard error 0.055), or 69.090 expected additional points including potential overtime. Removing only the observed-efficiency update while retaining the same score, clock, possession, and rules raises the forecast to 128.511. Thus the efficiency update accounts for approximately 3.42 points of the 18.05-point fall from pregame; 14.63 points of decline remains when future efficiency is held to its pregame prior. This remaining difference includes the observed score and changed game state, not solely a scalar pace effect. The simulator does not update its pace prior from observed pace in this version.

Halftime updated PPP inputs were NCAT 1.013 and Hampton 1.032, versus pregame 1.070 and 1.081. The eventual second half produced 85 points, about 16 above the live expectation. It produced 35 free-throw attempts versus the model's expectation of 18.05 additional attempts including potential overtime. The final 141 was around the 90th percentile of the halftime distribution, inside its 106–146 central 90% interval. This single outcome cannot establish calibration.

At the trough, with 11:19 remaining and the score 40–42, the saved mean was 124.065; the diagnostic mean is 124.361. Removing the efficiency update adds only 1.326 points. By 5:15 remaining, removing it changes the total by less than 0.05 points. Continued early-second-half under-scoring explains why the curve stayed low, and improved scoring then raised it.

At 1:52 remaining Hampton led 67–60. State-aware behavior predicts 138.192 versus 133.522 under pooled behavior; expected remaining free-throw attempts are 7.47 versus 2.14. This contrast changes timing, shot mix, and accuracy together, so it is not a pure intentional-foul ablation. The final two minutes actually contained 17 points, including 8/9 free throws. Hampton committed three turnovers between 0:59 and 0:35 as NCAT tied the score.

At 0:35 the game was tied 68–68. The simulated final mean was 149.879, but the expected regulation total was only 138.251. A 51.2% modeled overtime probability contributed 11.628 expected points, explaining the spike and a strongly non-normal mixture. After Hampton led 70–68 at 0:25, modeled overtime probability fell to 24.9%, with a total mean of 146.671. At 0:04 NCAT completed a layup plus free throw to lead 71–70; the mean fell to 142.763 and overtime probability to 5.5%. The final horn fixes the prediction at the known 141 and is not evidence of forecast skill.

The pregame result benefited from offsetting cold and hot halves. The main diagnostic follow-up is historical calibration of second-half free-throw counts, efficiency updating after cold halves, and tied-late overtime probabilities. This game alone is not grounds to alter their weights.
