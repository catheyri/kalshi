"""Run the identical frozen checkpoint builder with new sample IDs and priors."""
from context import *
import sys, importlib.util

sys.path.insert(0, str(PREVIOUS))
import study as previous_study

spec = importlib.util.spec_from_file_location(
    "frozen_tempo_preparation", PREVIOUS / "prepare_states.py"
)
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)


def main():
    if (DATA / "states.json").exists():
        raise RuntimeError("States already prepared")
    for p, h in read(PREVIOUS / "results/artifact_manifest.json")["files"].items():
        assert sha(ROOT / p) == h, p
    sel = read(OUT / "selection.json")
    priors = read(DATA / "priors.json")
    assert sha(DATA / "priors.json") == read(OUT / "prior_audit.json")["priors_sha256"]
    p = previous_study.priors()
    for gid, g in p.items():
        if g["season"] == 2027:
            q = priors[gid]
            for k in ["home_id", "away_id", "day"]:
                assert str(g[k]) == str(q[k]), (gid, k)
            g.update({k: q[k] for k in ["pace_prior", "ppp_prior", "mean_prior"]})
            g["cov_prior"] = None
    setup = OUT / "replay_setup"
    write(
        setup / "selection.json",
        dict(
            primary_2026=[],
            external_2027=sorted(set(sel["fresh_2027"]) | set(sel["repeat_2027"])),
            overtime_2027=sel["overtime_2027"],
            sampling_weights={},
            diagnostic_overlap=sel["previous_ot_overlap"],
        ),
    )
    replay.OUT = setup
    replay.DATA = DATA
    replay.priors = lambda: p
    replay.main()
    states = read(DATA / "states.json")
    fresh = set(sel["fresh_2027"])
    for s in states:
        if s["scope"] in ["external", "pending_external"]:
            prefix = "pending_" if s["scope"].startswith("pending_") else ""
            s["scope"] = prefix + ("fresh" if s["game_id"] in fresh else "repeat")
    # The repeated cohort must have byte-identical causal inputs except for priors.
    old = read(ROOT / "data/modeling/tempo_reference_v1/states.json")
    lookup = {
        (s["game_id"], s["checkpoint"], s["scope"].startswith("pending_")): s
        for s in old
        if s["season"] == 2027
    }
    allowed = {
        "state_id",
        "scope",
        "pace_prior",
        "ppp_prior",
        "mean_prior",
        "prior_provenance",
        "diagnostic_overlap",
    }
    matched = 0
    for s in states:
        key = (s["game_id"], s["checkpoint"], s["scope"].startswith("pending_"))
        if key not in lookup:
            continue
        a = {k: v for k, v in s.items() if k not in allowed}
        b = {k: v for k, v in lookup[key].items() if k not in allowed}
        assert a == b, key
        matched += 1
    write(DATA / "states.json", states)
    write(
        OUT / "preparation.json",
        dict(
            created_at_utc=now(),
            states=len(states),
            identical_prior_cohort_checkpoints=matched,
            states_sha256=sha(DATA / "states.json"),
            scopes={
                k: dict(
                    states=sum(s["scope"] == k for s in states),
                    games=len({s["game_id"] for s in states if s["scope"] == k}),
                )
                for k in sorted({s["scope"] for s in states})
            },
            previous_ot_diagnostic_overlap=sel["previous_ot_overlap"],
        ),
    )
    print(
        "Prepared",
        len(states),
        "states;",
        matched,
        "prior-cohort states exactly matched except priors",
        flush=True,
    )


if __name__ == "__main__":
    main()
