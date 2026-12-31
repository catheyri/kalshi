"""Collect every selected market's public trades into lossless compressed Parquet."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import shutil
import sqlite3
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

import duckdb

from .backfill import coverage, decimal_field, download_trades
from .client import Client, now, read_json, write_json


def compact(con, run, result):
    """Keep every returned trade field and page provenance; mark one canonical ID."""
    ticker = result["ticker"]
    folder = run / "trades" / ticker.split("-")[0]
    folder.mkdir(parents=True, exist_ok=True)
    destination = folder / (ticker + ".parquet")
    receipt_path = folder / (ticker + ".receipt.json.gz")
    if receipt_path.exists():
        receipt = read_json(receipt_path)
        if receipt["max_ts"] != result["max_ts"]:
            raise ValueError("Compacted snapshot mismatch")
        if receipt["trade_count"] and not destination.exists():
            raise ValueError("Compacted trade file missing")
        return receipt
    files, pages = [], []
    for name, stats in result["endpoints"].items():
        for number in range(stats["pages"]):
            path = run / result["root"] / name / f"{number:06d}.json.gz"
            env = read_json(path)
            files.append(str(path))
            response = env["response"]
            pages.append({"file": str(path.relative_to(run)), "request": env["request"],
                          "fetched_at": env["fetched_at"], "cursor": response["cursor"],
                          "records": len(response["trades"]),
                          "response_sha256": hashlib.sha256(json.dumps(response, sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()})
    if not files:
        raise ValueError("No trade endpoints queried")
    if sum(p["records"] for p in pages):
        # Flatten one API page at a time: lateral expansion of large nested JSON
        # pages can retain the parent object per row and exhaust memory.
        normalized = run / ".compaction_input.jsonl"
        known = {"trade_id","ticker","created_time","count_fp","yes_price_dollars",
                 "no_price_dollars","taker_side","taker_outcome_side","taker_book_side","is_block_trade"}
        with open(normalized,"w") as out:
            for name in files:
                env = read_json(name)
                for index,t in enumerate(env["response"]["trades"]):
                    row = {key:t.get(key) for key in known}
                    row.update(count_fp=decimal_field(t,"count_fp","count"),
                               yes_price_dollars=decimal_field(t,"yes_price_dollars","yes_price",100),
                               no_price_dollars=decimal_field(t,"no_price_dollars","no_price",100),
                               taker_side=t.get("taker_side",t.get("taker_outcome_side")),
                               source_endpoint=env["request"]["endpoint"],fetched_at=env["fetched_at"],
                               source_page=str(Path(name).relative_to(run)),row_in_page=index,
                               extra_fields_json=json.dumps({k:v for k,v in t.items() if k not in known},separators=(",",":")))
                    out.write(json.dumps(row,separators=(",",":"))+"\n")
        columns = {key:"VARCHAR" for key in known | {"source_endpoint","fetched_at","source_page","extra_fields_json"}}
        columns.update(is_block_trade="BOOLEAN",row_in_page="INTEGER")
        con.execute("""CREATE OR REPLACE TEMP TABLE compacting AS
          SELECT *,row_number() OVER (PARTITION BY trade_id ORDER BY fetched_at DESC,source_page DESC)=1 is_canonical
          FROM read_json(?,format='newline_delimited',columns=?)""", [str(normalized),columns])
        normalized.unlink()
        counts = con.execute("""SELECT COUNT(*),COUNT(DISTINCT trade_id),
          SUM(CASE WHEN is_canonical THEN count_fp::DECIMAL(38,8) ELSE 0 END),
          MIN(created_time),MAX(created_time),COUNT(DISTINCT ticker),MIN(ticker)
          FROM compacting""").fetchone()
        if counts[0] != sum(p["records"] for p in pages) or counts[5:] != (1, ticker):
            raise ValueError("Trade compaction count/ticker mismatch")
        invalid = con.execute("""SELECT COUNT(*) FROM compacting WHERE trade_id IS NULL OR
          count_fp::DECIMAL(38,8)<=0 OR yes_price_dollars::DECIMAL(20,8) NOT BETWEEN 0 AND 1
          OR no_price_dollars::DECIMAL(20,8) NOT BETWEEN 0 AND 1""").fetchone()[0]
        if invalid:
            raise ValueError("Invalid trade values")
        temp = destination.with_suffix(".parquet.tmp")
        con.execute("COPY compacting TO ? (FORMAT PARQUET,COMPRESSION ZSTD,COMPRESSION_LEVEL 9)", [str(temp)])
        check = con.execute("""SELECT COUNT(*),COUNT(DISTINCT trade_id),
          SUM(CASE WHEN is_canonical THEN count_fp::DECIMAL(38,8) ELSE 0 END)
          FROM read_parquet(?)""", [str(temp)]).fetchone()
        if check != counts[:3]:
            raise ValueError("Parquet verification failed")
        temp.replace(destination)
        with open(destination, "rb") as handle:
            checksum = hashlib.file_digest(handle, "sha256").hexdigest()
        receipt = {"ticker": ticker, "trade_count": counts[1], "raw_records": counts[0],
                   "count_fp": str(counts[2]), "first_trade_time": counts[3], "last_trade_time": counts[4],
                   "parquet": str(destination.relative_to(run)), "bytes": destination.stat().st_size,
                   "parquet_sha256": checksum}
        con.execute("DROP TABLE compacting")
    else:
        receipt = {"ticker": ticker, "trade_count": 0, "raw_records": 0, "count_fp": "0",
                   "first_trade_time": None, "last_trade_time": None, "parquet": None, "bytes": 0}
    receipt.update(completed_at=now(), max_ts=result["max_ts"], pages=pages)
    write_json(receipt_path, receipt)
    # These are only this collector's page files. All returned trade fields now
    # reside in verified Parquet, including unknown fields, duplicate observations
    # and source-page row order. Page envelopes remain in the receipt.
    for name in files:
        Path(name).unlink()
    return receipt


def record(db, receipt):
    with db:
        db.execute("INSERT OR REPLACE INTO trade_downloads VALUES (?,?,?,?,?,?,?,?)", (
            receipt["ticker"], "complete", receipt["trade_count"], receipt["count_fp"],
            receipt["first_trade_time"], receipt["last_trade_time"], receipt["completed_at"],
            json.dumps({k: v for k, v in receipt.items() if k != "pages"})))


def build_database(run):
    """Copy the small SQLite catalog; query compressed trade partitions natively."""
    source = sqlite3.connect(f"file:{run / 'cbb.sqlite'}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    target = run / "cbb.duckdb"
    con = duckdb.connect(str(target))
    for table in ("series", "events", "markets", "catalog_downloads", "trade_downloads"):
        columns = {r[1]: {"TEXT":"VARCHAR","REAL":"DOUBLE","INTEGER":"BIGINT"}[r[2]]
                   for r in source.execute(f"PRAGMA table_info({table})")}
        path = run / ("." + table + ".jsonl")
        with open(path, "w") as out:
            for row in source.execute(f"SELECT * FROM {table}"):
                out.write(json.dumps(dict(row), separators=(",", ":")) + "\n")
        if path.stat().st_size:
            con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_json(?,columns=?)", [str(path),columns])
        else:
            definition = ",".join(f'"{name}" {kind}' for name,kind in columns.items())
            con.execute(f"CREATE OR REPLACE TABLE {table} ({definition})")
        path.unlink()
    files = list((run / "trades").glob("*/*.parquet"))
    if files:
        glob = str(run / "trades/*/*.parquet").replace("'", "''")
        con.execute(f"CREATE OR REPLACE VIEW trade_observations AS SELECT * FROM read_parquet('{glob}',union_by_name=true,hive_partitioning=false)")
        con.execute("CREATE OR REPLACE VIEW trades AS SELECT * EXCLUDE(is_canonical) FROM trade_observations WHERE is_canonical")
    con.execute("""CREATE OR REPLACE VIEW market_overview AS
       SELECT m.*,s.market_family,e.title event_title,e.sub_title event_sub_title,
       e.strike_date event_strike_date,TRY_CAST(m.volume_fp AS DECIMAL(38,8)) volume_contracts,
       CASE WHEN m.result='yes' THEN 1 WHEN m.result='no' THEN 0 END outcome_yes,
       d.status trade_download_status,d.trade_count,
       TRY_CAST(d.count_fp AS DECIMAL(38,8)) downloaded_trade_contracts
       FROM markets m JOIN series s ON s.ticker=m.series_ticker
       LEFT JOIN events e ON e.event_ticker=m.event_ticker
       LEFT JOIN trade_downloads d ON d.ticker=m.ticker""")
    con.close()
    source.close()
    write_json(run.parent / "latest.json", {"run_dir": str(run), "database": str(target),
                                            "catalog_database": str(run / "cbb.sqlite"), "engine": "duckdb"})


def collect(run, workers=24, rps=12, auth_env=None):
    run = run.resolve()
    lock = open(run / ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    manifest = read_json(run / "manifest.json")
    if manifest["catalog_status"] != "complete":
        raise ValueError("Complete the market catalog before collecting every trade")
    db = sqlite3.connect(run / "cbb.sqlite")
    db.row_factory = sqlite3.Row
    work = [dict(r) for r in db.execute("""SELECT m.ticker,m.series_ticker,m.status,m.created_time,m.settlement_ts
        FROM markets m LEFT JOIN trade_downloads d
        ON m.ticker=d.ticker WHERE d.ticker IS NULL ORDER BY CAST(m.volume_fp AS REAL) DESC""")]
    client = Client(rps, auth_env=auth_env)
    client.get("/historical/cutoff")  # fail early if an optional signing configuration is invalid
    con = duckdb.connect(":memory:")
    con.execute("SET memory_limit='1GB'; SET threads=2; SET preserve_insertion_order=false")
    con.execute("SET temp_directory=?", [str(run / "compaction_tmp")])
    manifest.update(trades_status="running", trade_storage="parquet_with_all_source_fields", errors=[])
    write_json(run / "manifest.json", manifest)
    errors, done, last_report = [], 0, time.monotonic()
    started = time.monotonic()
    stopped_for_space = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending, iterator = {}, iter(work)
        while True:
            while len(pending) < workers * 2 and not stopped_for_space:
                market = next(iterator, None)
                if market is None:
                    break
                if shutil.disk_usage(run).free < 3e9:
                    stopped_for_space = True
                    break
                pending[pool.submit(download_trades, client, run, market, manifest)] = market["ticker"]
            if not pending:
                break
            ready, _ = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
            if not ready:
                manifest.update(requests=client.requests,retries=client.retries,updated_at=now())
                write_json(run / "manifest.json", manifest)
                print(json.dumps({"requests":client.requests,"retries":client.retries,"active_markets":len(pending)}),flush=True)
                continue
            future = next(iter(ready))
            ticker = pending.pop(future)
            try:
                receipt = compact(con, run, future.result())
                record(db, receipt)
            except Exception as e:
                errors.append({"stage": "trades", "ticker": ticker, "error": str(e)})
                print(json.dumps(errors[-1]), flush=True)
            done += 1
            if done % 100 == 0 or time.monotonic() - last_report > 30:
                totals = db.execute("SELECT COUNT(*),COALESCE(SUM(trade_count),0) FROM trade_downloads").fetchone()
                manifest.update(trade_markets_complete=totals[0], trade_count=totals[1],
                                requested_market_count=len(work), errors=errors, requests=client.requests,
                                retries=client.retries, updated_at=now(), elapsed_seconds=round(time.monotonic()-started))
                write_json(run / "manifest.json", manifest)
                print(json.dumps({k:manifest[k] for k in ("trade_markets_complete", "trade_count", "requests", "retries", "elapsed_seconds")}), flush=True)
                last_report = time.monotonic()
    totals = db.execute("SELECT COUNT(*),COALESCE(SUM(trade_count),0) FROM trade_downloads").fetchone()
    market_count = db.execute("SELECT COUNT(*) FROM markets").fetchone()[0]
    manifest.update(trades_status="complete" if totals[0] == market_count else "incomplete",
                    trade_markets_complete=totals[0], trade_count=totals[1], errors=errors,
                    stopped_for_space=stopped_for_space, updated_at=now(), requests=client.requests,retries=client.retries)
    write_json(run / "manifest.json", manifest)
    write_json(run / "coverage.json", coverage(db))
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    con.close()
    db.close()
    build_database(run)
    lock.close()
    print(json.dumps({"trades_status": manifest["trades_status"], "trade_count": totals[1],
                      "markets_complete": totals[0], "market_count": market_count}), flush=True)
    if manifest["trades_status"] != "complete":
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=24)
    parser.add_argument("--requests-per-second", type=float, default=12)
    parser.add_argument("--auth-env", type=Path, help="Optional existing Kalshi GET-signing configuration")
    args = parser.parse_args()
    if args.workers < 1 or args.requests_per_second <= 0:
        parser.error("workers and requests-per-second must be positive")
    collect(args.run_dir, args.workers, args.requests_per_second, args.auth_env)
