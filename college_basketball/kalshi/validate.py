"""Audit database integrity, market scope, provenance and download coverage."""
import argparse
import hashlib
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

from .client import now, read_json, write_json


def validate(run):
    manifest = read_json(run / "manifest.json")
    db = sqlite3.connect(f"file:{run / 'cbb.sqlite'}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    selected = {s["ticker"] for s in manifest["selection"]["series"]}
    cataloged = {r[0] for r in db.execute("SELECT series_ticker FROM catalog_downloads")}
    checks = {
        "integrity": integrity == "ok",
        "catalog_scope_complete": selected == cataloged,
        "foreign_keys": not db.execute("PRAGMA foreign_key_check").fetchall(),
        "market_series_prefix": db.execute("SELECT COUNT(*) FROM markets WHERE substr(event_ticker,1,length(series_ticker)+1) != series_ticker || '-' ").fetchone()[0] == 0,
        "catalog_pagination_exhausted": all(
            v["cursor_exhausted"] for r in db.execute("SELECT details_json FROM catalog_downloads")
            for v in json.loads(r[0]).values()),
        "market_numeric_ranges": db.execute("""SELECT COUNT(*) FROM markets WHERE
            CAST(volume_fp AS REAL)<0 OR CAST(open_interest_fp AS REAL)<0 OR
            CAST(last_price_dollars AS REAL) NOT BETWEEN 0 AND 1 OR
            CAST(yes_bid_dollars AS REAL) NOT BETWEEN 0 AND 1 OR
            CAST(yes_ask_dollars AS REAL) NOT BETWEEN 0 AND 1""").fetchone()[0] == 0,
        "trade_numeric_ranges": db.execute("""SELECT COUNT(*) FROM trades WHERE CAST(count_fp AS REAL)<=0
            OR CAST(yes_price_dollars AS REAL) NOT BETWEEN 0 AND 1
            OR CAST(no_price_dollars AS REAL) NOT BETWEEN 0 AND 1""").fetchone()[0] == 0,
    }
    volume_differences = []
    for r in db.execute("""SELECT m.ticker,m.volume_fp,d.count_fp FROM markets m JOIN trade_downloads d
                       ON m.ticker=d.ticker WHERE m.status='finalized' AND m.volume_fp IS NOT NULL"""):
        if Decimal(r["volume_fp"]) != Decimal(r["count_fp"]):
            volume_differences.append(dict(r))
    counts = {t: db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ("series", "events", "markets", "trades", "trade_downloads")}
    if manifest.get("trade_storage", "").startswith("parquet"):
        counts["trades"] = db.execute("SELECT COALESCE(SUM(trade_count),0) FROM trade_downloads").fetchone()[0]
        if manifest["trades_status"] == "complete":
            import duckdb
            verified = True
            for row in db.execute("SELECT details_json FROM trade_downloads WHERE trade_count>0"):
                receipt = json.loads(row[0])
                path = run / receipt["parquet"]
                if not path.exists():
                    verified = False
                    continue
                with open(path, "rb") as handle:
                    verified &= hashlib.file_digest(handle,"sha256").hexdigest() == receipt["parquet_sha256"]
            checks["parquet_checksums"] = verified
            data = duckdb.connect(str(run / "cbb.duckdb"),read_only=True)
            data.execute("SET memory_limit='1GB'; SET threads=2")
            actual_count = data.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
            checks["parquet_trade_count"] = actual_count == counts["trades"]
            checks["parquet_market_reconciliation"] = data.execute("""WITH actual AS (
              SELECT ticker,COUNT(*) trade_count,SUM(count_fp::DECIMAL(38,8)) quantity
              FROM trades GROUP BY ticker)
              SELECT COUNT(*) FROM trade_downloads d FULL OUTER JOIN actual a USING(ticker)
              WHERE COALESCE(a.trade_count,0) != COALESCE(d.trade_count,0)
                OR COALESCE(a.quantity,0) != COALESCE(d.count_fp::DECIMAL(38,8),0)""").fetchone()[0] == 0
            checks["parquet_numeric_ranges"] = data.execute("""SELECT COUNT(*) FROM trades WHERE
              count_fp IS NULL OR count_fp::DECIMAL(38,8)<=0 OR
              yes_price_dollars::DECIMAL(20,8) NOT BETWEEN 0 AND 1 OR
              no_price_dollars::DECIMAL(20,8) NOT BETWEEN 0 AND 1""").fetchone()[0] == 0
            data.close()
    missing_trades = counts["markets"] - counts["trade_downloads"]
    if manifest["trades_status"] == "complete":
        checks["all_markets_trades_downloaded"] = missing_trades == 0
    report = {"checked_at": now(), "passed": all(checks.values()), "checks": checks, "counts": counts,
              "catalog_status": manifest["catalog_status"], "trades_status": manifest["trades_status"],
              "markets_without_trade_download": missing_trades,
              "finalized_market_trade_volume_mismatches": len(volume_differences),
              "limitations": ["API-exposed history, not proof of complete exchange history.",
                              "Snapshot quotes are not pregame or historical closing odds.",
                              "Kalshi event IDs across different market families are not unique basketball game IDs.",
                              "Market opening and closing times do not establish actual tipoff time."]}
    write_json(run / "validation.json", report)
    write_json(run / "trade_volume_differences.json", volume_differences)
    db.close()
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run-dir", type=Path, required=True)
    args = p.parse_args()
    report = validate(args.run_dir.resolve())
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
