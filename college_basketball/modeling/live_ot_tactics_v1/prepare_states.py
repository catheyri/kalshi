"""Prepare fresh causal replay plus clearly labeled regression cohorts."""
from context import *
import importlib.util
from collections import Counter


def main():
    if (DATA / "states.json").exists():
        raise RuntimeError("States already prepared")
    verify_archives()
    spec = importlib.util.spec_from_file_location("frozen_preparation", TEMPO / "prepare_states.py")
    replay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replay)
    sel = read(OUT / "selection.json")
    setup = OUT / "replay_setup"
    write(setup / "selection.json", dict(primary_2026=[], external_2027=sel["fresh_2027"],
            overtime_2027=sel["overtime_2027"], sampling_weights={},
            diagnostic_overlap=sel["prior_ot_diagnostic_overlap"]))
    replay.OUT = setup
    replay.DATA = DATA
    replay.priors = current_priors
    replay.main()
    states = read(DATA / "states.json")
    for s in states:
        if s["scope"] in ["external", "pending_external"]:
            s["scope"] = s["scope"].replace("external", "fresh")
    # Replay earlier halftime cohorts only; not part of new primary inference.
    earlier = read(ROOT / "data/modeling/tempo_combined_priors_v1/states.json")
    for s in earlier:
        if s["checkpoint"] == "halftime" and s["scope"] in ["repeat", "fresh"]:
            s = dict(s, scope="regression_"+s["scope"])
            states.append(s)
    for i,s in enumerate(states):
        s["state_id"] = i
    write(DATA / "states.json", states)
    write(OUT / "preparation.json", dict(created_at_utc=now(), states=len(states),
        states_by_scope=dict(Counter(s["scope"] for s in states)),
        games_by_scope={k:len({s["game_id"] for s in states if s["scope"]==k}) for k in sorted({s["scope"] for s in states})},
        fresh_previous_primary_overlap=sel["previous_primary_overlap"],
        prior_ot_diagnostic_overlap=sel["prior_ot_diagnostic_overlap"],
        states_sha256=sha(DATA / "states.json")))
    verify_archives()


if __name__ == "__main__":
    main()
