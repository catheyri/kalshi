"""Reuse the frozen causal replay builder in a separate output directory."""
from market_context import *
import importlib.util
from collections import Counter


def main():
    spec = importlib.util.spec_from_file_location("market_replay_adapter",
        HERE.parent / "tempo_reference_v1/prepare_states.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    mod.OUT, mod.DATA = OUT, DATA
    mod.priors = ot_context.current_priors
    mod.main()
    raw = read(DATA / "states.json")
    markets = {r["game_id"]: r for r in read(DATA / "markets.json")}
    pre = read(DATA / "pregame_inputs.json")
    selected = []
    for gid, s in pre.items():
        r = markets[gid]
        g = next((x for x in raw if x["game_id"] == gid), None)
        selected.append(dict(**s, checkpoint="pregame", anchor_id=-1,
            actual_final=[r["home_score"], r["away_score"]],
            actual_additional_ot=(g["actual_ot"] if g else int(ot_context.current_priors()[gid]["status_period"]>2)),
            split=r["split"]))
    for s in raw:
        if s["checkpoint"] in CHECKPOINTS + DIAGNOSTICS and s["checkpoint"] != "pregame":
            s["split"] = markets[s["game_id"]]["split"]
            selected.append(s)
    selected.sort(key=lambda s: (s["game_id"], (CHECKPOINTS+DIAGNOSTICS).index(s["checkpoint"])))
    assert len({(s["game_id"],s["checkpoint"]) for s in selected}) == len(selected)
    write(DATA / "selected_states.json", selected)
    write(OUT / "state_coverage.json", {
        split: {cp: sum(s["split"]==split and s["checkpoint"]==cp for s in selected)
            for cp in CHECKPOINTS+DIAGNOSTICS}
        for split in sorted({s["split"] for s in selected})})
    print(read(OUT / "state_coverage.json"), flush=True)


if __name__ == "__main__":
    main()
