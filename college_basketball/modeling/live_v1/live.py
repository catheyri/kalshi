"""Manual states or a streaming provider adapter; no scheduler or model promotion.

Each JSONL message can supply an exact state, weighted state hypotheses, or the
complete observed NCAA primitive prefix. Revised prefixes are rebuilt from zero.
"""
from common import *
from simulator import LiveSimulator
from replay import Prefix, groups
import argparse, sys


class LiveSession:
    def __init__(self, model):
        self.model = model
        self.revisions = {}

    def forecast(self, message, draws=20000, seed=20261231):
        if "state" in message:
            state = message["state"]
        elif "hypotheses" in message:
            result, final = self.model.simulate_mixture(
                message["hypotheses"],
                draws,
                seed,
                total_line=message.get("total_line"),
                home_handicap=message.get("home_handicap"),
            )
            return {**result, "generated_at_utc": now()}, None, final, None
        elif "ncaa_prefix" in message:
            gid = str(message["game_id"])
            revision = message.get("revision")
            if type(revision) is not int or revision <= self.revisions.get(gid, -1):
                raise ValueError("Revision must increase for this game")
            if not message.get("clock_group_complete"):
                raise ValueError(
                    "Complete clock group required; use explicit state for a partial stoppage"
                )
            rows = message["ncaa_prefix"]
            ids = [r["game_play_number"] for r in rows]
            if len(ids) != len(set(ids)) or ids != sorted(ids):
                raise ValueError("Prefix IDs must be unique and in source order")
            p = Prefix(int(message["season"]))
            for group in groups(rows, bool(message.get("source_home_away_reversed"))):
                p.consume(group)
            state = p.state()
            if state is None:
                raise ValueError(
                    "Current possession is unresolved; retain prior output and await a resolving observation or supply hypotheses"
                )
            state.update(
                {k: message[k] for k in ["pace_prior", "ppp_prior", "asof_day"]}
            )
            if "team_ids" in message:
                state["team_ids"] = message["team_ids"]
            # This adapter never labels archived foul totals as live ground truth.
            state["source"] = "NCAA observed primitive prefix"
            self.revisions[gid] = revision
        else:
            raise ValueError("Supply state, hypotheses, or ncaa_prefix")
        result, reg, final, stats = self.model.simulate(
            state, draws, seed, message.get("total_line"), message.get("home_handicap")
        )
        result.update(
            generated_at_utc=now(),
            input_game_id=message.get("game_id"),
            input_revision=message.get("revision"),
        )
        return result, reg, final, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--state")
    ap.add_argument("--stdin", action="store_true")
    ap.add_argument("--output")
    ap.add_argument("--model", default="frozen")
    ap.add_argument("--draws", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=20261231)
    a = ap.parse_args()
    session = LiveSession(LiveSimulator(a.model))
    if a.stdin:
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                result, *_ = session.forecast(json.loads(line), a.draws, a.seed)
            except (ValueError, KeyError, TypeError, RuntimeError) as e:
                result = {"error": str(e), "forecast_produced": False}
            print(json.dumps(result, allow_nan=False), flush=True)
    else:
        if not a.state or not a.output:
            ap.error("--state and --output required, or use --stdin")
        output = Path(a.output)
        if output.exists() or output.with_suffix(".npz").exists():
            raise FileExistsError(output)
        message = read(a.state)
        if not any(k in message for k in ["state", "hypotheses", "ncaa_prefix"]):
            message = {"state": message}
        result, reg, final, stats = session.forecast(message, a.draws, a.seed)
        write(output, result)
        np.savez_compressed(
            output.with_suffix(".npz"), regulation=reg, final=final, stats=stats
        )
        print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
