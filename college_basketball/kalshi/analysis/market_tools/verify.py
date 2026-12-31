"""Independent raw-trade reconciliation and resume checks for an extracted catalog."""
import argparse
from collections import defaultdict
from decimal import Decimal
import json
from pathlib import Path
import random
import duckdb
from .build import run, ROOT
from .storage import sha, rows, timestamp, write_json


def verify(output, count=500, resume=True):
    output = Path(output).resolve()
    inputs = json.loads((output/"inputs.json").read_text())
    summary = json.loads((output/"summary.json").read_text())
    for path,h in inputs["sources"].items():
        if sha(path) != h:
            raise ValueError("Source fingerprint changed: "+path)
    for name,h in inputs["code"].items():
        if sha(Path(__file__).parent/name) != h:
            raise ValueError("Tooling changed: "+name)
    for name,h in summary["output_hashes"].items():
        if sha(output/name) != h:
            raise ValueError("Output fingerprint changed: "+name)
    c=duckdb.connect()
    c.execute("SET TimeZone='UTC'")
    try:
        snapshots=rows(c,"SELECT * FROM read_parquet(?) ORDER BY ticker,checkpoint",[str(output/"snapshots.parquet")])
        # Ensure ambiguous timestamps/missing files are represented, then random coverage.
        priority=[s for s in snapshots if s["distinct_prices"]>1 or s["ticker"] in summary["missing_trade_files"]]
        ids={(s["ticker"],s["checkpoint"]) for s in priority}
        remaining=[s for s in snapshots if (s["ticker"],s["checkpoint"]) not in ids]
        sampled=priority+random.Random(20261231).sample(remaining,min(max(0,count-len(priority)),len(remaining)))
        archive=next(Path(p).parent for p in inputs["sources"] if Path(p).name=="cbb.duckdb")
        grouped=defaultdict(list)
        for s in sampled:
            grouped[s["ticker"]].append(s)
        for ticker,targets in grouped.items():
            file=archive/"trades"/ticker.split("-",1)[0]/(ticker+".parquet")
            raw=rows(c,"SELECT created_time,yes_price_dollars,count_fp FROM read_parquet(?) WHERE is_canonical AND ticker=?",[str(file),ticker]) if file.exists() else []
            for s in targets:
                cutoff=timestamp(s["cutoff"])
                history=[r for r in raw if timestamp(r["created_time"])<cutoff]
                latest=max((timestamp(r["created_time"]) for r in history),default=None)
                selected=[r for r in history if timestamp(r["created_time"])==latest]
                units=sum(Decimal(r["count_fp"])*100 for r in selected)
                vwap=float(sum(Decimal(r["yes_price_dollars"])*Decimal(r["count_fp"]) for r in selected)/(units/100)) if selected else None
                if s["trade_ts"]!=latest or s["fills"]!=len(selected) or s["timestamp_quantity_units"]!=units:
                    raise ValueError("Timestamp/quantity reconciliation failed: "+ticker)
                if (vwap is None)!=(s["price"] is None) or (vwap is not None and abs(s["price"]-vwap)>1e-12):
                    raise ValueError("VWAP reconciliation failed: "+ticker)
                if s["prefix_quantity_units"]!=sum(Decimal(r["count_fp"])*100 for r in history):
                    raise ValueError("Prefix quantity mismatch: "+ticker)
        strict=c.execute("SELECT count(*)=0 FROM read_parquet(?) WHERE trade_ts>=cutoff OR (usable AND NOT fresh)",[str(output/"snapshots.parquet")]).fetchone()[0]
        if not strict:
            raise ValueError("Past-only/freshness invariant failed")
    finally:
        c.close()
    resumed=None
    if resume:
        source_paths=[Path(p) for p in inputs["sources"]]
        config=inputs["config"]
        again=run(archive=archive,eda=next(p for p in source_paths if p.name=="eda.duckdb"),
            bulk=next(p for p in source_paths if p.name=="basketball.duckdb"),output=output,
            game_ids=config["game_ids"],limit_games=config["limit_games"],seed=config["seed"],batch_size=config["batch_size"])
        if again["output_hashes"]!=summary["output_hashes"]:
            raise ValueError("Resume changed exported data")
        resumed=again["resumed_batches"]
    evidence_comparison=None
    previous=ROOT/"data/kalshi/analysis/edge_research_v1/cohort_timing_audit.duckdb"
    if previous.exists():
        old=duckdb.connect(str(previous),read_only=True)
        try:
            evidence=json.loads((output/"play_evidence.json").read_text())
            original={r["game_id"]:r for r in rows(old,"SELECT * FROM play_evidence WHERE game_id IN (SELECT unnest(?))",[[e["game_id"] for e in evidence]])}
            for e in evidence:
                if e["game_id"] in original:
                    for k,v in e.items():
                        a=original[e["game_id"]][k]
                        if (timestamp(v)!=timestamp(a)) if k.endswith("_ts") and v is not None and a is not None else v!=a:
                            raise ValueError("Extracted timing definition changed: "+k)
            evidence_comparison=len(original)
        finally:
            old.close()
    result=dict(passed=True,games=summary["games"],markets=summary["markets"],snapshots=len(snapshots),
        independently_reconciled_snapshots=len(sampled),ambiguous_price_timestamps_checked=sum(s["distinct_prices"]>1 for s in sampled),
        strict_time_boundary=True,resumed_batches=resumed,resume_export_hashes_unchanged=resume,
        original_play_evidence_rows_matched=evidence_comparison,settlement_disagreements=summary["settlement_disagreements"],
        input_manifest_sha256=sha(output/"inputs.json"),verification_method="Independent Python Decimal aggregation of raw canonical trades; all price-tie and missing-file cases included before random completion.")
    write_json(output/"verification.json",result)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--count",type=int,default=500)
    p.add_argument("--no-resume",action="store_true")
    args=p.parse_args()
    if args.count<1:
        p.error("count must be positive")
    print(verify(args.output,args.count,not args.no_resume))


if __name__ == "__main__":
    main()
