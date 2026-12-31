# Foul/bonus candidate

This is an opt-in experiment. It does not register a new default or modify the frozen `live_v1` model. See [the historical validation report](report.md) and [the protocol](protocol.json).

`candidate.FoulSimulator` accepts the same causal state schema as `live_v1.LiveSimulator`. Its raw efficiency update is disabled. It loads repaired hazards from the matching `data/modeling/live_fouls_v2/` folder and the locked parameters in `results/calibration.json`.

```python
import sys
sys.path.insert(0, "college_basketball/modeling/live_fouls_v2")
from candidate import FoulSimulator

model = FoulSimulator("frozen")
result, regulation, final, diagnostics = model.simulate(
    state, draws=20000, seed=1234, total_line=145.5, home_handicap=-3.5
)
```

Use the dedicated `college_basketball/data/modeling/live_v1/.venv/bin/python`. The model validates that its event training precedes the state's date. State fields must represent information available at the forecast time. Unknown bonus states require explicit weighted legal hypotheses through `simulate_mixture`.

The diagnostics array retains the original first seven columns. Added columns are future home/away FGA (7–8), counted fouls (9–10), turnovers (11–12), generated bonus/shooting/and-one FTA (13–15), common/shooting/offensive/and-one foul counts (16–19), seventh/tenth-foul entries (20–21), and first-half endpoint total/remaining FTA/FGA/fouls/turnovers (22–26). FT-type diagnostics exclude any initial pending award whose origin is not supplied; the total FTA counters include it.

Run the pipeline in a new experiment copy to preserve the evaluated candidate. Calibration can warm-start from a recorded development fit only before evaluation artifacts exist. The report documents the original fit, halftime boundary-label correction, source hashes, random selection, paired comparisons and remaining limitations. Historical evaluation does not certify live feed latency or betting profitability.
