"""Build an auditable SQLite CBB market catalog, optionally including public trades."""
from __future__ import annotations

import argparse
import fcntl
import json
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
from pathlib import Path

from .client import Client, epoch, now, read_json, write_json

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS series (
 ticker TEXT PRIMARY KEY, title TEXT, market_family TEXT, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 event_ticker TEXT PRIMARY KEY, series_ticker TEXT NOT NULL REFERENCES series(ticker),
 title TEXT, sub_title TEXT, strike_date TEXT, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS markets (
 ticker TEXT PRIMARY KEY, event_ticker TEXT NOT NULL REFERENCES events(event_ticker),
 series_ticker TEXT NOT NULL REFERENCES series(ticker), title TEXT, yes_sub_title TEXT,
 no_sub_title TEXT, status TEXT, result TEXT, created_time TEXT, open_time TEXT,
 close_time TEXT, expected_expiration_time TEXT, settlement_ts TEXT, volume_fp TEXT,
 open_interest_fp TEXT, last_price_dollars TEXT, yes_bid_dollars TEXT, yes_ask_dollars TEXT,
 strike_type TEXT, floor_strike REAL, cap_strike REAL, source_endpoint TEXT,
 fetched_at TEXT, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS catalog_downloads (
 series_ticker TEXT PRIMARY KEY, completed_at TEXT, details_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trades (
 trade_id TEXT PRIMARY KEY, ticker TEXT NOT NULL REFERENCES markets(ticker),
 created_time TEXT NOT NULL, count_fp TEXT NOT NULL, yes_price_dollars TEXT,
 no_price_dollars TEXT, taker_side TEXT, is_block_trade INTEGER, source_endpoint TEXT);
CREATE TABLE IF NOT EXISTS trade_downloads (
 ticker TEXT PRIMARY KEY, status TEXT NOT NULL, trade_count INTEGER,
 count_fp TEXT, first_trade_time TEXT, last_trade_time TEXT, completed_at TEXT,
 details_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS markets_series ON markets(series_ticker);
CREATE INDEX IF NOT EXISTS markets_event ON markets(event_ticker);
CREATE INDEX IF NOT EXISTS markets_close ON markets(close_time);
CREATE INDEX IF NOT EXISTS trades_market_time ON trades(ticker,created_time);
CREATE VIEW IF NOT EXISTS market_overview AS
 SELECT m.*,s.market_family,e.title event_title,e.sub_title event_sub_title,
 e.strike_date event_strike_date,
 CAST(m.volume_fp AS REAL) volume_contracts,
 CAST(m.last_price_dollars AS REAL) snapshot_last_price,
 CASE WHEN m.result='yes' THEN 1 WHEN m.result='no' THEN 0 END outcome_yes,
 d.status trade_download_status,d.trade_count,
 CAST(d.count_fp AS REAL) downloaded_trade_contracts
 FROM markets m JOIN series s ON m.series_ticker=s.ticker
 LEFT JOIN events e ON m.event_ticker=e.event_ticker
 LEFT JOIN trade_downloads d ON m.ticker=d.ticker;
"""


def family(ticker, title):
    if ticker in ("KXNCAAMBGAME", "KXNCAABGAME"):
        return "game_winner"
    if ticker == "KXNCAAMBSPREAD":
        return "full_game_spread"
    if ticker == "KXNCAAMBTOTAL":
        return "full_game_total"
    if any(x in ticker for x in ("1H", "2H", "HTEAM")):
        return "half_game"
    if "TEAMTOTAL" in ticker:
        return "team_total"
    if any(x in ticker for x in ("FIRST", "RACE", "WINMARGIN")) or ticker.endswith("OT"):
        return "game_prop"
    if "MARMAD" in ticker:
        return "march_madness"
    if "conference tournament" in title.lower() or "basketball tournament" in title.lower():
        return "conference_tournament"
    return "season_and_other"


def decimal_field(obj, fixed, legacy, scale=1):
    value = obj.get(fixed)
    if value is not None:
        return str(Decimal(str(value)))
    value = obj.get(legacy)
    return str(Decimal(str(value)) / Decimal(scale)) if value is not None else None


def catalog(client, run, selection, inventory):
    ticker = selection["ticker"]
    directory = run / "raw" / ticker
    events, markets, page_stats = {}, {}, {}
    for name, endpoint, field, limit in (
        ("events", "/events", "events", 200),
        ("markets_live", "/markets", "markets", 1000),
        ("markets_historical", "/historical/markets", "markets", 1000),
    ):
        pages = rows = 0
        for env in client.pages(directory / name, endpoint,
                                {"series_ticker": ticker, "limit": limit}, field):
            pages += 1
            for original in env["response"][field]:
                row = dict(original)
                rows += 1
                row["_source_endpoint"] = endpoint
                row["_fetched_at"] = env["fetched_at"]
                if field == "events":
                    if row.get("series_ticker") != ticker:
                        raise ValueError(f"Wrong event series for {ticker}")
                    events[row["event_ticker"]] = row
                else:
                    if not row["event_ticker"].startswith(ticker + "-"):
                        raise ValueError(f"Wrong market series for {ticker}")
                    previous = markets.get(row["ticker"])
                    key = lambda x: (x.get("updated_time") or "", x["_fetched_at"])
                    if previous is None or key(row) > key(previous):
                        markets[row["ticker"]] = row
        page_stats[name] = {"pages": pages, "rows": rows, "cursor_exhausted": True}
    for event_ticker in sorted({m["event_ticker"] for m in markets.values()} - events.keys()):
        env = client.cached(directory / "event_details" / f"{event_ticker}.json.gz",
                            f"/events/{event_ticker}")
        event = env["response"]["event"]
        if event.get("series_ticker") != ticker:
            raise ValueError("Wrong recovered event series")
        events[event_ticker] = dict(event, _fetched_at=env["fetched_at"])
    series = inventory[ticker]
    result = {"series": series, "events": list(events.values()), "markets": list(markets.values()),
              "pagination": page_stats, "completed_at": now()}
    write_json(run / "catalog" / f"{ticker}.json.gz", result)
    return result


def import_catalog(db, obj):
    series = obj["series"]
    with db:
        db.execute("INSERT OR REPLACE INTO series VALUES (?,?,?,?)",
                   (series["ticker"], series["title"], family(series["ticker"], series["title"]), json.dumps(series)))
        db.executemany("INSERT OR REPLACE INTO events VALUES (?,?,?,?,?,?)", [
            (e["event_ticker"], e["series_ticker"], e.get("title"), e.get("sub_title"),
             e.get("strike_date"), json.dumps(e)) for e in obj["events"]])
        rows = []
        for m in obj["markets"]:
            rows.append(tuple(m.get(k) for k in ("ticker", "event_ticker")) + (series["ticker"],)
                        + tuple(m.get(k) for k in ("title", "yes_sub_title", "no_sub_title", "status", "result",
                                                   "created_time", "open_time", "close_time", "expected_expiration_time", "settlement_ts"))
                        + tuple(decimal_field(m, f, old, scale) for f, old, scale in (
                            ("volume_fp", "volume", 1), ("open_interest_fp", "open_interest", 1),
                            ("last_price_dollars", "last_price", 100), ("yes_bid_dollars", "yes_bid", 100),
                            ("yes_ask_dollars", "yes_ask", 100)))
                        + tuple(m.get(k) for k in ("strike_type", "floor_strike", "cap_strike", "_source_endpoint", "_fetched_at"))
                        + (json.dumps(m, separators=(",", ":")),))
        db.executemany("INSERT OR REPLACE INTO markets VALUES (" + ",".join("?" * 24) + ")", rows)
        db.execute("INSERT OR REPLACE INTO catalog_downloads VALUES (?,?,?)",
                   (series["ticker"], obj["completed_at"], json.dumps(obj["pagination"])))


def trade_routes(market, cutoff):
    # Trades have their own archive boundary, independent of market location.
    routes = []
    settled = epoch(market.get("settlement_ts"))
    created = epoch(market.get("created_time"))
    if not (market.get("status") == "finalized" and settled is not None and settled < cutoff):
        routes.append("/markets/trades")
    if created is None or created < cutoff:
        routes.append("/historical/trades")
    return routes


def download_trades(client, run, market, manifest):
    ticker = market["ticker"]
    root = run / "raw" / market["series_ticker"] / "trades" / ticker
    done = root / "complete.json"
    if done.exists():
        result = read_json(done)
        if result["max_ts"] != manifest["max_ts"]:
            raise ValueError("Trade snapshot mismatch")
        return result
    endpoints = {}
    for endpoint in trade_routes(market, epoch(manifest["cutoffs"]["trades_created_ts"])):
        folder = "historical" if endpoint.startswith("/historical") else "live"
        rows = pages = 0
        for env in client.pages(root / folder, endpoint,
                                {"ticker": ticker, "limit": 1000, "max_ts": manifest["max_ts"]}, "trades"):
            pages += 1
            for trade in env["response"]["trades"]:
                if trade.get("ticker") != ticker or not trade.get("trade_id"):
                    raise ValueError(f"Unexpected trade for {ticker}")
                if epoch(trade["created_time"]) >= manifest["max_ts"] + 1:
                    raise ValueError("Trade after frozen snapshot")
                rows += 1
        endpoints[folder] = {"endpoint": endpoint, "pages": pages, "rows": rows, "cursor_exhausted": True}
    result = {"ticker": ticker, "root": str(root.relative_to(run)), "max_ts": manifest["max_ts"],
              "endpoints": endpoints, "completed_at": now()}
    write_json(done, result)
    return result


def import_trades(db, run, result):
    ticker = result["ticker"]
    with db:
        for folder, stats in result["endpoints"].items():
            for page in range(stats["pages"]):
                env = read_json(run / result["root"] / folder / f"{page:06d}.json.gz")
                rows = []
                for t in env["response"]["trades"]:
                    rows.append((t["trade_id"], ticker, t["created_time"],
                                 decimal_field(t, "count_fp", "count"),
                                 decimal_field(t, "yes_price_dollars", "yes_price", 100),
                                 decimal_field(t, "no_price_dollars", "no_price", 100),
                                 t.get("taker_side", t.get("taker_outcome_side")),
                                 t.get("is_block_trade"), stats["endpoint"]))
                db.executemany("INSERT OR REPLACE INTO trades VALUES (?,?,?,?,?,?,?,?,?)", rows)
        total = Decimal(0)
        count = 0
        first = last = None
        for qty, date in db.execute("SELECT count_fp,created_time FROM trades WHERE ticker=? ORDER BY created_time", (ticker,)):
            total += Decimal(qty)
            count += 1
            first = first or date
            last = date
        db.execute("INSERT OR REPLACE INTO trade_downloads VALUES (?,?,?,?,?,?,?,?)",
                   (ticker, "complete", count, str(total), first, last, result["completed_at"], json.dumps(result)))


def coverage(db):
    db.row_factory = sqlite3.Row
    return [dict(r) for r in db.execute("""
      SELECT s.ticker,s.title,s.market_family,COUNT(m.ticker) markets,
      COUNT(DISTINCT m.event_ticker) events,
      SUM(CASE WHEN m.status='finalized' THEN 1 ELSE 0 END) settled_markets,
      MIN(m.open_time) first_open, MAX(m.close_time) last_close,
      COALESCE(SUM(CAST(m.volume_fp AS REAL)),0) volume_contracts,
      COUNT(d.ticker) markets_with_trades_downloaded,COALESCE(SUM(d.trade_count),0) trades
      FROM series s LEFT JOIN markets m ON s.ticker=m.series_ticker
      LEFT JOIN trade_downloads d ON d.ticker=m.ticker GROUP BY s.ticker ORDER BY s.ticker
    """)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "data/kalshi" / ("full_history_" + now()[:10]))
    parser.add_argument("--series-config", type=Path, default=Path(__file__).with_name("series.json"))
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--requests-per-second", type=float, default=10)
    parser.add_argument("--trades", action="store_true", help="Download every public trade after catalog completion")
    args = parser.parse_args()
    if args.workers < 1 or args.requests_per_second <= 0:
        parser.error("workers and requests-per-second must be positive")
    run = args.run_dir.resolve()
    run.mkdir(parents=True, exist_ok=True)
    lock = open(run / ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    config = read_json(args.series_config)
    client = Client(args.requests_per_second)
    path = run / "manifest.json"
    if path.exists():
        manifest = read_json(path)
        if manifest["selection"] != config:
            raise ValueError("Selection changed: create a new run directory")
    else:
        cutoffs = client.cached(run / "raw/cutoff.json.gz", "/historical/cutoff")["response"]
        manifest = {"created_at": now(), "max_ts": int(time.time()), "cutoffs": cutoffs,
                    "selection": config, "catalog_status": "pending", "trades_status": "not_requested"}
        write_json(path, manifest)
    inventory = client.cached(run / "raw/series.json.gz", "/series", {"category": "Sports"})["response"]["series"]
    inventory = {s["ticker"]: s for s in inventory}
    db = sqlite3.connect(run / "cbb.sqlite")
    db.executescript(SCHEMA)
    errors = []
    completed = {r[0] for r in db.execute("SELECT series_ticker FROM catalog_downloads")}
    work = [s for s in config["series"] if s["ticker"] not in completed]
    manifest["catalog_status"] = "running" if work else "complete"
    write_json(path, manifest)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(catalog, client, run, s, inventory): s["ticker"] for s in work}
        for future in as_completed(futures):
            ticker = futures[future]
            try:
                obj = future.result()
                import_catalog(db, obj)
                print(json.dumps({"catalog": ticker, "markets": len(obj["markets"]), "events": len(obj["events"])}), flush=True)
            except Exception as e:
                errors.append({"stage": "catalog", "ticker": ticker, "error": str(e)})
                print(json.dumps(errors[-1]), flush=True)
    manifest["catalog_status"] = "incomplete" if errors else "complete"
    write_json(run / "coverage.json", coverage(db))
    write_json(path, dict(manifest, errors=errors))
    manifest.update(errors=errors, updated_at=now(), requests=client.requests, retries=client.retries)
    write_json(path, manifest)
    write_json(run / "coverage.json", coverage(db))
    write_json(run.parent / "latest.json", {"run_dir": str(run), "database": str(run / "cbb.sqlite")})
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    db.close()
    lock.close()
    print(json.dumps({"database": str(run / "cbb.sqlite"), "catalog": manifest["catalog_status"],
                      "trades": manifest["trades_status"], "errors": len(errors)}), flush=True)
    if errors:
        raise SystemExit(1)
    if args.trades:
        from .trades import collect
        collect(run,args.workers,args.requests_per_second)


if __name__ == "__main__":
    main()
