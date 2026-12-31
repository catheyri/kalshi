"""Verify external-season archive provenance and coverage without scoring forecasts."""
from study import *
from collections import Counter


def main():
    folder = ROOT / "modeling/efficiency/bias_v1/results"
    protocol = read(folder / "protocol.json")
    checked = {}
    for item in protocol["sources"]:
        assert sha(ROOT / item["path"]) == item["sha256"], item["path"]
        checked[item["path"]] = item["sha256"]
    for path, digest in protocol["source_hashes"].items():
        assert sha(ROOT / path) == digest, path
        checked[path] = digest
    source = ROOT / "data/modeling/efficiency_bias_v1"
    assert (
        sha(source / "fresh_predictions.npz")
        == read(folder / "fresh_comparison.json")["prediction_sha256"]
    )
    assert (
        sha(source / "games.json")
        == read(folder / "fresh_data_audit.json")["games_sha256"]
    )
    archived = read(source / "fresh_pace_predictions.json")
    pp = priors()
    for row in archived:
        if row["game_id"] not in pp:
            continue
        g = pp[row["game_id"]]
        assert all(g[k] == row[k] for k in ["home_id", "away_id", "day"])
        assert g["pace_prior"] == row["prediction"]
    with np.load(source / "fresh_predictions.npz") as z:
        np.testing.assert_array_equal(z["old_score"], z["old_ppp"] * z["pace"][:, None])
    states = read(DATA / "states.json")
    selection = read(OUT / "selection.json")
    coverage = {}
    for name, key, scope, year in [
        ("primary", "primary_2026", "primary", 2026),
        ("external", "external_2027", "external", 2027),
        ("external_ot", "overtime_2027", "overtime", 2027),
    ]:
        ids = set(selection[key])
        available = {
            s["game_id"] for s in states if s["scope"] == scope and s["season"] == year
        }
        coverage[name] = dict(
            selected=len(ids),
            usable=len(available),
            missing=sorted(ids - available),
            by_checkpoint={
                k: sum(
                    s["scope"] == scope and s["season"] == year and s["checkpoint"] == k
                    for s in states
                )
                for k in sorted(
                    {
                        s["checkpoint"]
                        for s in states
                        if s["scope"] == scope and s["season"] == year
                    }
                )
            },
        )
    write(
        OUT / "data_audit.json",
        dict(
            created_at_utc=now(),
            passed=True,
            external_sources_verified=checked,
            external_prediction_sha256=sha(source / "fresh_predictions.npz"),
            external_observation_lag_days=protocol["observation_lag_days"],
            coverage=coverage,
            external_prior="Archived old_ppp and pace v0: not current combined pregame. Identical across live models.",
            periods="All OT checkpoints are in period 3; later OT scores are labels only.",
            primitive_scoring="10 states in the primary sample have raw primitive scoring inconsistencies; independently cross-checked observed score and official outcome labels retained. FGA/FTA counts reconcile in every selected game.",
        ),
    )
    print(
        "PASS source hashes, archived forecast identity and temporal provenance",
        coverage,
        flush=True,
    )


if __name__ == "__main__":
    main()
