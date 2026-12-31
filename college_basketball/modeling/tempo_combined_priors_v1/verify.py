"""Verify the historical prior adapter and replay contract without retuning."""
from context import *


def main():
    for p, h in read(HERE / "protocol.json")["files"].items():
        assert sha(ROOT / p) == h, p
    for p, h in read(PREVIOUS / "results/artifact_manifest.json")["files"].items():
        assert sha(ROOT / p) == h, p
    prior = read(OUT / "prior_audit.json")
    prep = read(OUT / "preparation.json")
    sel = read(OUT / "selection.json")
    assert prior["passed"] and prior["strength"]["historical_pace_max_error"] < 1e-9
    assert prior["strength"]["historical_feature_max_error"] < 1e-10
    assert not sel["previous_primary_overlap"]
    assert sha(DATA / "priors.json") == prior["priors_sha256"]
    assert sha(DATA / "features_2027.json") == prior["features_sha256"]
    assert sha(DATA / "states.json") == prep["states_sha256"]
    states = read(DATA / "states.json")
    keys = [(s["game_id"], s["scope"], s["checkpoint"]) for s in states]
    assert len(keys) == len(set(keys))
    assert all(s["period"] == 3 for s in states if "ot1_" in s["checkpoint"])
    assert prep["identical_prior_cohort_checkpoints"] == 7554
    if not (OUT / "execution_lock.json").exists():
        paths = list(HERE.glob("*.py")) + [
            HERE / "protocol.json",
            HERE / "protocol_amendment.json",
            OUT / "selection.json",
            OUT / "preparation.json",
            OUT / "prior_audit.json",
            DATA / "states.json",
            DATA / "priors.json",
        ]
        write(
            OUT / "execution_lock.json",
            dict(
                created_at_utc=now(),
                files={str(p.relative_to(ROOT)): sha(p) for p in paths},
            ),
        )
    for p, h in read(OUT / "execution_lock.json")["files"].items():
        assert sha(ROOT / p) == h, p
    print(
        "PASS frozen sources, historical priors, temporal recipe and identical replay checkpoints",
        flush=True,
    )


if __name__ == "__main__":
    main()
