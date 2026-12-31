"""Summarize the frozen replay without fitting or changing any parameters."""
from common import *
from evaluate import average, paired_interval


def main():
    r = read(RESULTS / "evaluation_2026.json")
    rows = read(DATA / "evaluation_2026_rows.json")
    pop = [x for x in rows if x["random_population"] and x["period"] == 2]
    late = [x for x in pop if x["remaining"] <= 120]
    extra = {"late": average(late), "paired_changes": {}}
    for label, subset in [("overall", pop), ("late", late)]:
        extra["paired_changes"][label] = {
            target: paired_interval(subset, "final", target, "crps")
            for target in ["total", "margin"]
        }
    write(RESULTS / "summary_metrics.json", extra)
    table = []
    for key, label in [
        ("15", "0–15 seconds"),
        ("30", "15–30 seconds"),
        ("60", "30–60 seconds"),
        ("120", "1–2 minutes"),
        ("300", "2–5 minutes"),
        ("1200", "5–20 minutes"),
        ("overtime", "Overtime"),
    ]:
        v = r["strata"]["clock_" + key]
        table.append(
            f"| {label} | {v['n']:,} | {v['pooled']['final']['total']['mae']:.3f} → {v['state']['final']['total']['mae']:.3f} | {v['pooled']['final']['total']['crps']:.3f} → {v['state']['final']['total']['crps']:.3f} | {v['pooled']['final']['margin']['crps']:.3f} → {v['state']['final']['margin']['crps']:.3f} |"
        )
    shape = []
    for key, label in [
        ("pending_ft", "Pending free throws"),
        ("mid_possession", "Known partial possession"),
        ("shot_clock_le_10", "Shot clock ≤10 seconds"),
        ("uncertain_shot_clock", "Uncertain shot-clock reset"),
        ("close_late", "≤2 minutes, margin ≤8"),
    ]:
        v = r["strata"][key]
        shape.append(
            f"| {label} | {v['n']:,} | {v['pooled']['final']['total']['crps']:.3f} → {v['state']['final']['total']['crps']:.3f} | {v['pooled']['final']['margin']['crps']:.3f} → {v['state']['final']['margin']['crps']:.3f} |"
        )
    text = f"""# Live simulator: implementation and historical validation

The event-level live simulator is implemented. It handles possession, shot-clock
state, bonus and pending free throws, rebounds, clock stopping, and repeated
overtime. It returns joint integer final-score samples and total/spread/win/push
probabilities. A state or stream adapter can call it repeatedly as observations
change. **Existing defaults remain unchanged.**

The historical test supports the value of state-aware behavior, especially for
totals. It also exposes residual total bias, conservative intervals near the horn,
and small samples for some detailed states. No claim of profitable execution or
production feed reliability follows from this test.

## Design and separation from outcomes

The rules engine and empirical behavior model are separate. Per-second competing
hazards change with signed lead, remaining time and shot clock. Each simulated
shot, turnover, foul, FT and rebound updates the state before the next decision.
The foul hazard therefore changes as a trailer catches up, the lead grows, the
clock runs down, or the foul count moves into the bonus. This is learned behavior,
not an assumed optimal coaching policy or a hard-coded halftime blowout throttle.

Pregame pace scales event rates. Pregame efficiency adjusts shot probabilities;
observed scoring/box-event exposure updates efficiency with shrinkage. A known
FT shooter can use player history or an explicit make probability. The current
model still pools rebound tendencies and future FT-shooter selection at team level.
It does not learn substitution, foul-out, timeout-allocation or after-timeout
policies, or a separate future technical/flagrant incident rate. Explicitly awarded
special/compound penalties are supported by the rules/input interface.

Training uses seasons ending **2024 and 2025**. Development used 2025 after fitting
2024. The original archived team priors start in 2025, so 2024 transition training
uses fixed league priors rather than backfilled team estimates. Calibration
corrected the initial event model's underprediction of ordinary possession
completions. The selected ordinary/late hazard factors are 1.4/1.15; all choices
were made before the new 2026 replay. Source, model and input hashes are recorded
in [evaluation_freeze.json](evaluation_freeze.json).

The final comparison uses **2,048 draws per state**, 1,200 randomly selected 2026
games, and an additional overtime stratum. Of the random games, **1,197** have
accepted evaluation states. There are **8,207 regulation-time snapshots** and
**314 overtime snapshots**, or **8,521 states across 1,447 distinct games** overall.
Clock ranges contain observed anchors, pending-FT states and selected mid-possession
states; these are not all exact one-minute checkpoints or a uniform sample of time.
Paired uncertainty resamples games, not correlated states independently.

2026 was inspected by prior model research. This is a chronological historical
evaluation of a frozen new model, **not a pristine untouched holdout**. No new
prospective waiting period was imposed.

## Totals and spreads, including overtime

The principal comparator uses the **same rules engine, pregame priors and in-game
efficiency update**, with pooled timing/action/shot behavior. This isolates game-
state policy effects. The released model has no complete live equivalent; an
archived-normal remaining-exposure extrapolation is also reported for regulation.

Overall, state awareness changes final-total MAE **4.871 → 4.445**, total CRPS
**3.825 → 3.198**, margin MAE **2.613 → 2.546**, and margin CRPS **1.847 → 1.786**.
CRPS evaluates the whole predictive distribution; lower is better. It is not a
percentage or a profit metric.

| Clock at snapshot | States | Total MAE: pooled → state | Total CRPS: pooled → state | Margin CRPS: pooled → state |
|---|---:|---:|---:|---:|
{chr(10).join(table)}

At 30–60 seconds, the paired 95% interval for the total CRPS change is
**−0.812 to −0.611**; the margin interval is **−0.081 to −0.043**. Improvements in
distribution accuracy appear across the reported clock buckets, with smaller
gains for spreads. **Total MAE worsens in the final 15 seconds and in overtime**
even though CRPS improves. Those exceptions are retained rather than hidden.

| Detailed state | States | Total CRPS: pooled → state | Margin CRPS: pooled → state |
|---|---:|---:|---:|
{chr(10).join(shape)}

The 118 low-shot-clock states support functional testing and an initial accuracy
check, but are too few to establish precise tail calibration. Pending free throws
are evaluated before an attempt, so its result does not enter the state features.

The archived-normal extrapolation has regulation total CRPS **2.791**, versus
**2.320** for the state simulator; regulation margin CRPS is **1.799 → 1.703**.
That comparator is not assigned invented overtime outcomes.

## Probability calibration and remaining bias

Synthetic total thresholds and spread thresholds are fixed around the archived
forecast, before consulting the outcome. These are **not historical bookmaker
quotes**. Across the random regulation-time states, final-total threshold Brier
score improves **0.1592 → 0.1228** and margin threshold Brier improves
**0.1096 → 0.1054**. Home-win Brier changes **0.05852 → 0.05779**. In the final two
minutes, overtime Brier changes **0.04170 → 0.04009**.

The state model still underpredicts final totals by **1.18 points overall**:
**0.57** in the 30–60 second bucket, **1.17** in the 1–2 minute bucket, and **3.26**
in the 5–20 minute bucket. Overall margin bias is approximately **+0.03 points**.
Nominal 90% intervals cover 92.1% of totals and 92.8% of margins overall. Near the
horn, discreteness and conservative uncertainty produce roughly 95% coverage.
Better comparative scores do not mean probabilities are perfectly calibrated.

No parameters were changed after inspecting these 2026 results. The earlier-half
total bias, final-tenths policy and detailed-state calibration are concrete remaining
work; they are reasons to retain the default separation.

## Coverage, causal replay and ambiguous stretches

The state builder retains at least one cross-checked candidate state in **5,691
of 5,713** primary 2026 games (99.6%). That is **game-level availability**, not a
claim that every event, clock or possession is exact. Games without usable strict
or estimated possession counts have zero weight. Earlier usable prefixes survive
later corrupted events. NCAA and ESPN prefix scores are cross-checked, while
official final scores supply evaluation labels only.

Of 8,686 attempted evaluation snapshots, **163** have unresolved bonus counts and
**2** have contradictory pending-FT/phase fields. Those individual states are
withheld; their games' other states remain usable. The API also accepts explicit
weighted legal-state hypotheses. Historical uncertain reset states use discrete
shot-clock alternatives and appear in their own metric stratum.

An independent next-observed-actor audit of the selected 1,200 games gives
**98.79% agreement in the final two minutes** and **99.45% elsewhere**. The future
actor is used for this diagnostic only, never to construct or select the forecast.
Disagreement can reflect missing control changes or source ordering. This does
not certify every shot-clock reconstruction, and archive agreement does not certify
the latency or revision behavior of a real-time provider.

## Runnable output and checks

See [README.md](README.md) for one-shot and JSONL streaming use. The caller supplies
live states or observed event prefixes; no provider polling service was deployed.
Model requests on this machine took roughly **45–80 ms** for 20,000 one-minute
draws after initialization; the first compilation was roughly eight seconds.
Warm the process before requesting live updates. Those timings are illustrative,
not an end-to-end feed latency guarantee.

Thirty tests cover bonus transitions, pending attempts, shooting fouls, and-ones,
retained and technical penalties, shot-clock resets, airballs, held balls, timeout
bookkeeping, the horn, queued FTs, and repeated overtime. Integration checks verify
chronology, unchanged frozen inputs, ignored future labels, reproducible seeds,
integer nondecreasing scores, OT only after ties, no forced final ties, conserved
market probability mass, and unchanged old model contracts.

[Validation by clock](results/validation_by_clock.png) ·
[Probability calibration](results/pricing_calibration.png) ·
[Illustrative outcome distributions](results/live_scenarios.png) ·
[Full metrics](results/evaluation_2026.json) ·
[Verification](results/verification.json)
"""
    (HERE / "report.md").write_text(text)


if __name__ == "__main__":
    main()
