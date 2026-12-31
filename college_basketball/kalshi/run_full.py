"""Durable full-trade job: collect, verify, and refresh the EDA artifacts."""
import argparse
from pathlib import Path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--requests-per-second", type=float, default=12)
    parser.add_argument("--auth-env", type=Path)
    args = parser.parse_args()
    from .trades import collect
    collect(args.run_dir,args.workers,args.requests_per_second,args.auth_env)
    from .validate import validate
    report = validate(args.run_dir.resolve())
    if not report["passed"]:
        raise SystemExit("Final data validation failed; see validation.json")
    from .summarize import summarize
    summarize(args.run_dir.resolve())
