"""Standard basketball prediction entry point, using the promoted defaults."""
import argparse
import json
from pathlib import Path
import sys
from runtime import load_registry, pregame


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "status", help="Show promoted components and experimental alternatives"
    )
    pre = commands.add_parser(
        "pregame", help="Inspect an archived historical pregame forecast"
    )
    pre.add_argument("--game-id", required=True)
    pre.add_argument("--draws", type=int, default=0)
    pre.add_argument("--seed", type=int, default=20261230)
    live = commands.add_parser(
        "live", help="Forecast a supplied live state or observed prefix"
    )
    source = live.add_mutually_exclusive_group(required=True)
    source.add_argument("--state", type=Path)
    source.add_argument(
        "--stdin", action="store_true", help="Keep one model loaded for JSONL updates"
    )
    live.add_argument("--draws", type=int, default=20000)
    live.add_argument("--seed", type=int, default=20261231)
    conditioned = commands.add_parser("market-live", help="Use promoted partial priors from checked pregame prices")
    conditioned_source = conditioned.add_mutually_exclusive_group(required=True)
    conditioned_source.add_argument("--state", type=Path)
    conditioned_source.add_argument("--stdin", action="store_true")
    conditioned.add_argument("--draws", type=int, default=20000)
    conditioned.add_argument("--seed", type=int, default=20261231)
    a = p.parse_args()
    try:
        if a.command == "status":
            print(json.dumps(load_registry(), indent=2, allow_nan=False))
            return
        if a.command == "pregame":
            print(
                json.dumps(
                    pregame(a.game_id, a.draws, a.seed), indent=2, allow_nan=False
                )
            )
            return
        if a.draws < 1:
            raise ValueError("Live draw count must be positive")
        from live_backend import DefaultLiveSimulator, LiveSession

        if a.command == "market-live":
            from market_backend import MarketLiveSession
            session = MarketLiveSession()
        else:
            session = LiveSession(DefaultLiveSimulator())

        def forecast(message):
            if a.command == "market-live":
                return session.forecast(message, a.draws, a.seed)
            if not any(k in message for k in ["state", "hypotheses", "ncaa_prefix"]):
                message = {"state": message}
            result, *_ = session.forecast(message, a.draws, a.seed)
            return result

        if a.stdin:
            for line in sys.stdin:
                if not line.strip():
                    continue
                try:
                    result = forecast(json.loads(line))
                except (ValueError, KeyError, TypeError, RuntimeError) as e:
                    result = dict(error=str(e), forecast_produced=False)
                print(json.dumps(result, allow_nan=False), flush=True)
        else:
            print(
                json.dumps(
                    forecast(json.loads(a.state.read_text())), indent=2, allow_nan=False
                )
            )
    except (ValueError, KeyError, TypeError, RuntimeError, FileNotFoundError) as e:
        p.exit(2, str(e) + "\n")


if __name__ == "__main__":
    main()
