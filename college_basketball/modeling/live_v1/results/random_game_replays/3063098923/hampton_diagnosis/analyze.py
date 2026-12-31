"""Post-hoc explanation of the saved replay; no fitting or default changes."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
from common import ROOT, priors, read, write, sha, np
from simulator import LiveSimulator
from plot_random_games import rows_for
from replay import normalized, FG
import duckdb

GID = "401812065"
DRAWS = 50000
SEED = 902104
freeze_path = HERE.parents[3] / "evaluation_freeze.json"
freeze = read(freeze_path)
for path, digest in freeze["files"].items():
    assert sha(ROOT / path) == digest, path
g = priors()[GID]
replay = next(x for x in read(HERE.parent / "replays.json")["games"] if x["game_id"] == GID)
predictions = [r for r in replay["predictions"] if r.get("state") and r["mean"] is not None]
model = LiveSimulator("frozen")

def summarize(state, state_aware=True):
    reg, final, stats = model.draws(state, DRAWS, SEED, state_aware=state_aware)
    total = final.sum(axis=1)
    regtotal = reg.sum(axis=1)
    return dict(
        mean=float(total.mean()),
        mcse=float(total.std(ddof=1) / np.sqrt(DRAWS)),
        expected_remaining_points=float(total.mean() - sum(state["score"])),
        regulation_mean=float(regtotal.mean()),
        expected_overtime_points=float((total - regtotal).mean()),
        probability_overtime=float((stats[:, 4] > 0).mean()),
        remaining_possessions=stats[:, :2].mean(axis=0).tolist(),
        remaining_fta=stats[:, 2:4].mean(axis=0).tolist(),
        quantiles={str(q): float(np.quantile(total, q)) for q in [.05, .5, .95]},
        percentile_actual=float((total < replay["final_total"]).mean() + .5 * (total == replay["final_total"]).mean()),
    )

rows = []
times = [1200, 1721, 2085, 2288, 2341, 2365, 2375, 2383, 2396]
for t in times:
    r = min(predictions, key=lambda r: abs(r["elapsed_seconds"] - t))
    s = r["state"]
    _, pace, ppp, _ = model.inputs(s)
    no_update = {k: v for k, v in s.items() if k != "observed_box"}
    row = dict(
        elapsed_seconds=r["elapsed_seconds"], remaining=s["remaining"],
        period=s["period"], score=s["score"], saved_mean=r["mean"],
        pace_prior=pace, ppp_prior=s["ppp_prior"], ppp_updated=ppp.tolist(),
        observed_box=s["observed_box"], team_fouls=s["team_fouls"],
        actual_model=summarize(s),
        no_efficiency_update=summarize(no_update),
    )
    if t in [1200, 1721, 2288, 2365]:
        row["pooled_behavior"] = summarize(s, False)
        row["pooled_behavior_no_efficiency_update"] = summarize(no_update, False)
    rows.append(row)
    print(json_brief := {"elapsed": t, "score": s["score"], "mean": row["actual_model"]["mean"],
                        "without_eff_update": row["no_efficiency_update"]["mean"],
                        "ot_probability": row["actual_model"]["probability_overtime"],
                        "ot_points": row["actual_model"]["expected_overtime_points"]}, flush=True)

fs = read(ROOT / "data/bulk/manifest.json")["files"]
ncaa_path = ROOT / next(f["path"] for f in fs if f["dataset"] == "ncaa_pbp" and f["season"] == 2026)
with duckdb.connect(str(ROOT / "data/dataset/v1/dataset.duckdb"), read_only=True) as c:
    reverse = c.execute("select source_home_away_reversed from games where game_id=?", [GID]).fetchone()[0]
with duckdb.connect(config={"threads": 2}) as c:
    raw = rows_for(c, ncaa_path, GID, True)
events = [normalized(r, reverse) for r in raw]
sections = {}
for label, selected in [
    ("first_half", [e for e in events if e["period"] == 1]),
    ("second_half", [e for e in events if e["period"] == 2]),
    ("last_two_minutes", [e for e in events if e["period"] == 2 and e["remaining"] is not None and e["remaining"] <= 120]),
]:
    sections[label] = [dict(
        points=sum(e["points"] for e in selected if e["side"] == side),
        fga=sum(e["kind"] in FG for e in selected if e["side"] == side),
        fgm=sum(e["kind"] in FG and e["result"] == "made" for e in selected if e["side"] == side),
        three_pa=sum(e["kind"] in FG and e["value"] == 3 for e in selected if e["side"] == side),
        three_pm=sum(e["kind"] in FG and e["value"] == 3 and e["result"] == "made" for e in selected if e["side"] == side),
        fta=sum(e["kind"] == "Free Throw" for e in selected if e["side"] == side),
        ftm=sum(e["kind"] == "Free Throw" and e["result"] == "made" for e in selected if e["side"] == side),
    ) for side in [0, 1]]
assert [sections["first_half"][i]["points"] + sections["second_half"][i]["points"] for i in [0,1]] == replay["final_score"]
for path, digest in freeze["files"].items():
    assert sha(ROOT / path) == digest, path
report = dict(game_id=GID, team_order=[g["home_name"], g["away_name"]],
              draws_per_counterfactual=DRAWS, seed=SEED, sections=sections,
              half_possession_counts=g["period_counts"], pace_prior=g["pace_prior"],
              archived_pregame_mean=g["mean_prior"], saved_pregame_forecast=replay["predictions"][0]["mean"],
              snapshots=rows,
              late_events=[e for e in events if e["period"] == 2 and e["remaining"] is not None and e["remaining"] <= 120],
              replay_sha256=sha(HERE.parent / "replays.json"), freeze_sha256=sha(freeze_path),
              script_sha256=sha(__file__), frozen_files_verified=True, defaults_changed=False,
              limitations=["Single-game post-hoc explanation, not calibration validation.",
                           "Counterfactuals hold the observed state fixed; pooled behavior changes timing, shot mix, and accuracy together.",
                           "Recorded possession counts are reconstruction outputs, not ground truth."])
write(HERE / "analysis.json", report)
print("sections", sections, flush=True)
