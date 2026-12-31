"""Past-only timestamp VWAP, retaining missing and invalid snapshots as rows."""
from pathlib import Path
import math
from .storage import timestamp, rows, digest, sha


def extract(c, files, requests):
    """Canonical trades strictly before cutoff; exact hundredths-of-contract units.

    requests: ticker, checkpoint, cutoff (aware timestamp), max_age_seconds.
    Bad prices/quantities at the latest timestamp invalidate that snapshot;
    they never cause a silent fallback to an older timestamp.
    """
    keys = [(r["ticker"], r["checkpoint"]) for r in requests]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate ticker/checkpoint request")
    values = []
    for r in requests:
        age = float(r["max_age_seconds"])
        if not r["ticker"] or not r["checkpoint"] or not math.isfinite(age) or age <= 0:
            raise ValueError("Invalid snapshot request")
        values.append((r["ticker"], r["checkpoint"], timestamp(r["cutoff"]), age))
    c.execute("CREATE OR REPLACE TEMP TABLE requested(ticker VARCHAR, checkpoint VARCHAR, cutoff TIMESTAMPTZ, max_age_seconds DOUBLE)")
    if not values:
        return []
    c.executemany("INSERT INTO requested VALUES (?,?,?,?)", values)
    c.execute("CREATE OR REPLACE TEMP TABLE raw(ticker VARCHAR, ts TIMESTAMPTZ, price DECIMAL(18,8), quantity DECIMAL(28,8))")
    existing = [str(Path(p).resolve()) for p in files if Path(p).is_file()]
    if len(existing) != len(set(existing)):
        raise ValueError("Duplicate source partition")
    if existing:
        c.execute("""INSERT INTO raw SELECT ticker,try_cast(created_time AS TIMESTAMPTZ),
            try_cast(yes_price_dollars AS DECIMAL(18,8)),try_cast(count_fp AS DECIMAL(28,8))
            FROM read_parquet(?,union_by_name=true,hive_partitioning=false) WHERE is_canonical""", [existing])
    return rows(c, """WITH typed AS (
      SELECT *,coalesce(price BETWEEN 0 AND 1 AND quantity>0 AND quantity*100=trunc(quantity*100),false) valid,
        CASE WHEN quantity>0 AND quantity*100=trunc(quantity*100) THEN (quantity*100)::HUGEINT END units
      FROM raw), history AS (
      SELECT q.ticker,q.checkpoint,max(t.ts) last_ts,count(t.ticker) prefix_trades,
        coalesce(sum(t.units),0)::HUGEINT prefix_quantity_units,
        count(t.ticker) FILTER(WHERE NOT t.valid) invalid_prefix_rows
      FROM requested q LEFT JOIN typed t ON t.ticker=q.ticker AND t.ts<q.cutoff GROUP BY 1,2),
      latest AS (
      SELECT h.ticker,h.checkpoint,count(t.ticker) fills,
        coalesce(sum(t.units),0)::HUGEINT timestamp_quantity_units,
        sum(t.price*t.units)/nullif(sum(t.units),0) raw_vwap,
        min(t.price)::DOUBLE low_price,max(t.price)::DOUBLE high_price,
        count(DISTINCT t.price) distinct_prices,
        count(t.ticker) FILTER(WHERE NOT t.valid) invalid_timestamp_rows
      FROM history h LEFT JOIN typed t ON t.ticker=h.ticker AND t.ts=h.last_ts GROUP BY 1,2),
      missing_time AS (SELECT ticker,count(*) invalid_time_rows FROM typed WHERE ts IS NULL GROUP BY 1)
      SELECT q.*,h.last_ts trade_ts,h.prefix_trades,h.prefix_quantity_units,h.invalid_prefix_rows,
        l.* EXCLUDE(ticker,checkpoint,raw_vwap),coalesce(m.invalid_time_rows,0) invalid_time_rows,
        CASE WHEN l.invalid_timestamp_rows=0 AND l.fills>0 THEN l.raw_vwap END price,
        epoch(q.cutoff-h.last_ts) age_seconds,
        coalesce(epoch(q.cutoff-h.last_ts) BETWEEN 0 AND q.max_age_seconds,false) fresh,
        coalesce(l.invalid_timestamp_rows=0 AND l.timestamp_quantity_units>0 AND l.fills>0
          AND coalesce(m.invalid_time_rows,0)=0 AND epoch(q.cutoff-h.last_ts) BETWEEN 0 AND q.max_age_seconds,false) usable
      FROM requested q JOIN history h USING(ticker,checkpoint) JOIN latest l USING(ticker,checkpoint)
      LEFT JOIN missing_time m USING(ticker) ORDER BY ticker,checkpoint""")


class SnapshotCache:
    """Atomic per-batch resume, checking both inputs and saved output rows."""
    def __init__(self, c):
        self.c = c
        c.execute("CREATE TABLE IF NOT EXISTS snapshot_batches(batch_id INTEGER PRIMARY KEY,input_hash VARCHAR,output_hash VARCHAR)")

    def run(self, batch_id, files, requests):
        fingerprint = digest(dict(requests=requests, files=[dict(path=str(Path(p).resolve()),
            sha256=sha(p) if Path(p).is_file() else None) for p in files]))
        old = self.c.execute("SELECT input_hash,output_hash FROM snapshot_batches WHERE batch_id=?", [batch_id]).fetchone()
        if old:
            if old[0] != fingerprint:
                raise ValueError("Source partition or request changed for a cached batch")
            saved = rows(self.c, "SELECT * EXCLUDE(batch_id) FROM snapshots WHERE batch_id=? ORDER BY ticker,checkpoint", [batch_id])
            if digest(saved) != old[1]:
                raise ValueError("Cached snapshot rows changed")
            return saved, True
        result = extract(self.c, files, requests)
        if not result:
            raise ValueError("Cannot cache an empty request batch")
        # Fixed columns from extract, never caller-controlled SQL identifiers.
        names = list(result[0])
        # Explicit types keep a missing first snapshot from fixing a NULL/INTEGER schema.
        types = dict(ticker="VARCHAR", checkpoint="VARCHAR", cutoff="TIMESTAMPTZ", max_age_seconds="DOUBLE",
            trade_ts="TIMESTAMPTZ", price="DOUBLE", low_price="DOUBLE", high_price="DOUBLE", age_seconds="DOUBLE",
            fresh="BOOLEAN", usable="BOOLEAN")
        self.c.execute("CREATE TEMP TABLE new_snapshots(" + ",".join(n+" "+types.get(n,"HUGEINT") for n in names) + ")")
        self.c.executemany("INSERT INTO new_snapshots VALUES ("+",".join("?" for _ in names)+")", [[r[n] for n in names] for r in result])
        self.c.execute("BEGIN")
        try:
            self.c.execute("CREATE TABLE IF NOT EXISTS snapshots AS SELECT 0::INTEGER batch_id,* FROM new_snapshots LIMIT 0")
            self.c.execute("INSERT INTO snapshots SELECT ?,* FROM new_snapshots", [batch_id])
            self.c.execute("INSERT INTO snapshot_batches VALUES (?,?,?)", [batch_id,fingerprint,digest(result)])
            self.c.execute("COMMIT")
        except Exception:
            self.c.execute("ROLLBACK")
            raise
        finally:
            self.c.execute("DROP TABLE new_snapshots")
        return result, False
