# NCAA men's live simulator

This is an explicit event-by-event simulator, isolated from the released models
and from golf. It runs from a supplied live state through the end of regulation
and as many overtimes as needed. It returns joint integer final-score draws,
total/spread distributions, win probabilities, and separate push probabilities.
No default, scheduled collection, market connection, or betting execution changed.

See [historical validation](report.md), [state sensitivity examples](results/live_scenarios.png),
and [the frozen evaluation inputs](evaluation_freeze.json).

## State and transitions

`rules.py` provides shared transitions for possession changes; live/inbound/FT/
rebound phases; 30-second and 20-second shot-clock resets; rim versus airball
rebounds; frontcourt versus backcourt foul resets; team-control fouls; shooting
fouls and and-ones; one-and-one and double bonus; retained-ball and point-of-
interruption penalties; held-ball arrows; and timeout bookkeeping. Free throws
do not consume game-clock time. Penalties at the horn finish before deciding
whether overtime is necessary. Halftime resets fouls; overtime carries them,
starts with a jump, lasts five minutes, and repeats if tied.

Rules references: the [NCAA rule book](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/PRMBB_RulesBook.pdf),
[2023–24 table crew reference](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2023-24PRMBB_TableCrewReferenceSheet.pdf),
[2024–25 rules comparison](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/common/2024-25PRXBB_MajorRulesDifferences.pdf),
and [2025–27 changes](https://ncaaorg.s3.amazonaws.com/championships/sports/basketball/rules/men/2025-26PRMBB_RulesChanges.pdf).
The simulated rules core applies to men's seasons ending 2024–2027. This is not
a general officiating adjudicator for every violation or replay-review decision.

`behavior.py` learns competing per-second shot, turnover, and foul hazards from
historical transitions. Score differential, time remaining and shot clock change
the hazards and shot mix. Shot accuracy also varies by score/time context and
pregame PPP. Pregame pace scales the event rate. Current observed box-event
exposure updates efficiency with shrinkage toward the pregame estimate. The
box-exposure proxy is **not** represented as an exact possession count.

The behavior model is a statistical policy learned from observed play. It does
not assume normal scores, label every late foul intentional, or solve for an
optimal coaching policy. Its game-clock updates allow slow ordinary offense and
fast clock-stopped scoring to coexist. Future FT shooters use team rates; a known
pending shooter uses an earlier-season player estimate or an explicit supplied
probability. Offensive-rebound rates are pooled. Timeout allocation, substitutions,
individual foul-outs, and after-timeout play quality are not learned policies.
The rules layer accepts explicitly awarded special/compound penalties; the
stochastic policy does not forecast rare technical/flagrant incidents separately.

## Run

Use the separate environment, which avoids changing the original model's NumPy
version. All large datasets, bundles and draws are in ignored
`college_basketball/data/modeling/live_v1/`.

```bash
python3 -m venv college_basketball/data/modeling/live_v1/.venv
college_basketball/data/modeling/live_v1/.venv/bin/python -m pip install -r college_basketball/modeling/live_v1/requirements.txt

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/live_v1/live.py \
  --state college_basketball/modeling/live_v1/examples/leader_ball.json \
  --draws 20000 --output /tmp/cbb-live-example.json

# One JSON message per line; emits one forecast or explicit error per line.
college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/live_v1/live.py --stdin --draws 20000

college_basketball/data/modeling/live_v1/.venv/bin/python college_basketball/modeling/live_v1/verify.py
```

The one-shot command writes JSON and NPZ draws and refuses existing output files.
`--stdin` runs only while invoked; it creates no automation or background collector.
The first request may compile the numerical kernel. Warm the process before
connecting live updates; subsequent requests reuse the loaded model.

## Input contract

See the runnable JSON examples in `examples/`. Team indices are home `0`, away `1`.
Supply cumulative scores, period, game-clock seconds, possession, shot-clock
seconds, current team-foul counts, phase, arrow, and the remaining timeouts. Use
the underlying shot-clock allowance even if the display is off because the game
clock will expire first. `asof_day` is a UTC epoch day and must follow training.
`pace_prior` is expected possessions per team per 40 minutes; `ppp_prior` has two
team values. Optional observed box counters are `[FGA, FTA, OREB, TO, FTM, points]`
for each team, accumulated **only up to this snapshot**.

For `phase: "free_throw"`, `pending_ft` identifies the shooter team, attempts
remaining and whether the first attempt is the front end of a one-and-one.
After a successful front end, set `remaining: 1` and `one_and_one: false`.
An explicit `probability` overrides the player estimate. `post_owner: -1` means
a normal trip whose final miss is live. A retained/technical award supplies its
actual post-trip owner and shot clock. Ordered additional awarded trips go in
`free_throw_queue`; the input foul counters must already include those penalties.

Each request may include `total_line` and `home_handicap`. Home -3 is
`home_handicap: -3`. Output probabilities include overtime; pushes are returned
separately. A regulation distribution is also returned when available.

For uncertain observations, supply `hypotheses: [{weight, state}, ...]`.
Each alternative must be a legal, explicit state. The simulator samples the
mixture instead of dropping the entire game. Historical uncertain shot-clock
resets use discrete alternatives, reported separately in validation. Unresolved
bonus counts are rejected by the ordinary state interface; callers must resolve
them or provide explicit alternatives. Do not treat the mixture weights as
measured certainty when they are assumptions.

`live.py` also accepts `ncaa_prefix`, a complete observed primitive-event prefix,
with game ID, season, increasing revision number, canonical orientation, priors,
and `clock_group_complete: true`. Corrections rebuild the prefix from zero;
stale revisions and duplicate event IDs are rejected. This adapter is not a
deployed provider transport. The caller must supply observed updates and accurate
clock/penalty information. It does not scrape or poll in the background.

## Historical validation and remaining limits

`replay.py` constructs state from raw NCAA facts, cross-checking the cumulative
score against ESPN at the snapshot. It never imports provider possession numbers,
intentional-foul flags, or future reconstructed ownership. Local ambiguity can
recover at a later observed control anchor. An earlier usable state is retained
when later events are corrupt. Pending-FT features exclude the current attempt's
outcome. `build_midstates.py` additionally advances known live-ball prefixes to
clock checkpoints, including short shot clocks, without using the next outcome.

Training uses seasons ending 2024 and 2025. Parameter development uses 2025 after
fitting 2024. The original combined priors begin in 2025; transition training in
2024 uses fixed outcome-independent league priors, not retrospectively fitted
team predictions. The final parameters and input hashes were frozen before the
new 2026 replay. That season was inspected by earlier research, so this is a
chronological historical test, not a pristine untouched holdout.

The principal comparator uses the same legal engine with pooled behavior; an
archived-normal extrapolation supplies a regulation-only reference. Price-threshold
tests use predetermined synthetic lines around the archived forecast, not actual
historical bookmaker quotes. Results therefore establish forecast behavior and
calibration, not trading profitability or execution quality.

The raw archive is not an independently verified record of feed arrival time.
Shot-clock location/rim uncertainty, a small rate of owner contradictions, rare
compound stoppages, subsecond tip/foul policy, and feed latency remain limits.
Subsecond behavior uses coarse empirical hazards and a tip-only approximation;
it has not been separately certified for final-tenths pricing. These limits and
the model's calibration errors remain visible in the report. Defaults stay intact.
