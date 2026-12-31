"""Build an auditable local data catalog; no forecasts, bets or model changes."""
import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path
import random
import duckdb
from .storage import attach, rows, sha, digest, prepare_output, write_json, timestamp
from .snapshots import SnapshotCache
from .quality import winner_pair, spread_side, settlement_check, curve_center
from .timing import play_evidence, audit_timing, conference_metadata

ROOT = Path(__file__).resolve().parents[3]
SERIES = {"KXNCAAMBGAME":"winner", "KXNCAAMBSPREAD":"spread", "KXNCAAMBTOTAL":"total"}


def run(archive, eda, bulk, output, game_ids=None, limit_games=None, seed=20261231, batch_size=256):
    archive, eda, bulk, output = map(lambda p:Path(p).resolve(), [archive,eda,bulk,output])
    if batch_size < 1 or (limit_games is not None and limit_games < 1):
        raise ValueError("Batch size and game limit must be positive")
    if game_ids and limit_games:
        raise ValueError("Choose explicit game IDs or a random game limit")
    source_paths = [archive/"manifest.json",archive/"cbb.duckdb",eda,bulk,bulk.parent/"manifest.json"]
    fingerprint = dict(schema_version=1,duckdb_version=duckdb.__version__,
        sources={str(p):sha(p) for p in source_paths},
        code={p.name:sha(p) for p in sorted(Path(__file__).parent.glob("*.py")) if not p.name.startswith("test_")},
        config=dict(game_ids=sorted(set(map(str,game_ids or []))),limit_games=limit_games,seed=seed,batch_size=batch_size,
            checkpoints={"m5":[-300,300],"halftime":[300,120]},cutoff="strictly_before"))
    # Validate sources before creating an output directory, and never open them for writes.
    c = duckdb.connect()
    c.execute("SET TimeZone='UTC'; SET threads=2; SET memory_limit='2GB'")
    try:
        attach(c,archive/"cbb.duckdb","source")
        attach(c,eda,"eda")
        attach(c,bulk,"bulk")
        games = rows(c,"SELECT * FROM eda.game_timing WHERE matched AND game_id IS NOT NULL ORDER BY game_id,event_ticker")
        available = sorted({str(g["game_id"]) for g in games})
        if game_ids:
            selected = set(map(str,game_ids))
            if selected-set(available):
                raise ValueError("Unknown mapped game IDs: "+", ".join(sorted(selected-set(available))))
        elif limit_games:
            selected = set(random.Random(seed).sample(available,min(limit_games,len(available))))
        else:
            selected = set(available)
        if not selected:
            raise ValueError("No mapped games")
        games = [g for g in games if str(g["game_id"]) in selected]
        fingerprint["selected_games"] = sorted(selected)
        markets = rows(c,"""SELECT m.ticker,m.event_ticker,m.series_ticker,m.floor_strike,m.strike_type,m.result,
            g.game_id,g.home_market,g.away_market,g.home_score,g.away_score,
            json_extract_string(m.payload_json,'$.custom_strike.basketball_team') team_uuid,
            json_extract_string(h.payload_json,'$.custom_strike.basketball_team') home_uuid,
            json_extract_string(a.payload_json,'$.custom_strike.basketball_team') away_uuid,
            g.event_ticker winner_event_ticker
            FROM source.markets m JOIN eda.market_map mm USING(ticker)
            JOIN eda.game_timing g ON mm.game_key=g.game_key
            LEFT JOIN source.markets h ON h.ticker=g.home_market
            LEFT JOIN source.markets a ON a.ticker=g.away_market
            WHERE g.game_id IN (SELECT unnest(?)) AND m.series_ticker IN (SELECT unnest(?))
            ORDER BY m.ticker""",[sorted(selected),list(SERIES)])
        if len(markets) != len({m["ticker"] for m in markets}):
            raise ValueError("Ambiguous market-to-game mapping")
        evidence = play_evidence(c, sorted(selected))
        conferences = conference_metadata(c, sorted(selected))
    finally:
        c.close()
    byevent = {g["event_ticker"]:g for g in games}
    evidence_bygame = {e["game_id"]:e for e in evidence}
    requests = []
    for m in markets:
        g = byevent[m["winner_event_ticker"]]
        if g["start_ts"] is not None:
            requests.append(dict(ticker=m["ticker"],checkpoint="m5",cutoff=timestamp(g["start_ts"])-timedelta(minutes=5),max_age_seconds=300.))
        if g["half1_end_ts"] is not None and g["half2_start_ts"] is not None:
            cutoff = timestamp(g["half1_end_ts"])+timedelta(minutes=5)
            if g["halftime_valid"] and cutoff < timestamp(g["half2_start_ts"]):
                requests.append(dict(ticker=m["ticker"],checkpoint="halftime",cutoff=cutoff,max_age_seconds=120.))
    fingerprint["metadata_hash"] = digest(dict(games=games,markets=markets,requests=requests,evidence=evidence,conferences=conferences))
    output = prepare_output(output,fingerprint)
    c = duckdb.connect(str(output/"catalog.duckdb"))
    c.execute("SET TimeZone='UTC'; SET threads=2; SET memory_limit='2GB'")
    try:
        grouped = defaultdict(list)
        for r in requests:
            grouped[r["ticker"]].append(r)
        tickers = sorted(grouped)
        cache = SnapshotCache(c)
        snapshots = []; missing = []; resumed = 0
        for i in range(0,len(tickers),batch_size):
            batch = tickers[i:i+batch_size]
            files = [archive/"trades"/t.split("-",1)[0]/(t+".parquet") for t in batch]
            missing.extend(t for t,p in zip(batch,files) if not p.is_file())
            result, skipped = cache.run(i//batch_size,files,[r for t in batch for r in grouped[t]])
            snapshots.extend(result); resumed += int(skipped)
            print(f"Snapshot partitions {min(i+batch_size,len(tickers))}/{len(tickers)}",flush=True)
        if len(snapshots) != len(requests):
            raise ValueError("Snapshot coverage changed unexpectedly")
        bykey = {(s["ticker"],s["checkpoint"]):s for s in snapshots}
        identities = []; curves = defaultdict(list)
        for m in markets:
            family = SERIES[m["series_ticker"]]
            if family == "winner":
                side = 0 if m["ticker"] == m["home_market"] else 1 if m["ticker"] == m["away_market"] else None
                reason = "exact_winner_contract" if side is not None else "unmapped_winner_contract"
            elif family == "spread":
                side,reason = spread_side(m["ticker"],m["home_market"],m["away_market"],m["team_uuid"],m["home_uuid"],m["away_uuid"])
            else:
                side,reason = None,"total_contract"
            supported = family == "winner" or m["strike_type"] == "greater"
            label = settlement_check(family,m["floor_strike"],side,m["home_score"],m["away_score"],m["result"]) if supported else dict(expected=None,matches=None,reason="unsupported_strike_type")
            identities.append(dict(ticker=m["ticker"],game_id=m["game_id"],family=family,side=side,
                identity_method=reason,**label))
            # Curves use identity, prices and timestamps only; outcome disagreements do not filter them.
            if family not in ["total","spread"] or not supported or m["floor_strike"] is None or (family == "spread" and side is None):
                continue
            for checkpoint in ["m5","halftime"]:
                s = bykey.get((m["ticker"],checkpoint))
                if not s or not s["usable"]:
                    continue
                # Separate each spread team's cover curve: no integer-boundary complement assumption.
                target = "total" if family == "total" else "home_cover" if side == 0 else "away_cover"
                point = dict(ticker=m["ticker"],game_id=m["game_id"],event_ticker=m["event_ticker"],target=target,
                    threshold=m["floor_strike"],tail=s["price"],trade_ts=s["trade_ts"],cutoff=s["cutoff"],prefix_quantity_units=s["prefix_quantity_units"])
                curves[(m["game_id"],m["event_ticker"],target,checkpoint)].append(point)
        centers = []
        for key,points in sorted(curves.items()):
            center,reason = curve_center(points,max_age=300 if key[3] == "m5" else 120)
            centers.append(dict(zip(["game_id","event_ticker","target","checkpoint"],key)) | dict(center=center,reason=reason))
        pairs = []
        for g in games:
            for checkpoint in ["m5","halftime"]:
                h,a = (bykey.get((g[k],checkpoint)) for k in ["home_market","away_market"])
                if h is not None and a is not None:
                    pairs.append(dict(game_id=g["game_id"],event_ticker=g["event_ticker"],checkpoint=checkpoint,**winner_pair(h,a)))
        audits = [dict(game_id=g["game_id"],event_ticker=g["event_ticker"],**audit_timing(g,evidence_bygame.get(g["game_id"]))) for g in games]
        payloads = dict(retrospective_game_metadata=games,market_metadata=markets,play_evidence=evidence,
            conference_metadata=conferences,timing_audit=audits,settlement_audit=identities,winner_pairs=pairs,curve_centers=centers)
        for name,data in payloads.items():
            path = output/(name+".json")
            write_json(path,data)
            if data:
                c.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM read_json_auto(?,sample_size=-1)",[str(path)])
                c.execute(f"COPY {name} TO ? (FORMAT PARQUET)",[str(output/(name+".parquet"))])
        if snapshots:
            c.execute("COPY (SELECT * EXCLUDE(batch_id) FROM snapshots ORDER BY ticker,checkpoint) TO ? (FORMAT PARQUET)",[str(output/"snapshots.parquet")])
        summary = dict(games=len(selected),event_listings=len(games),markets=len(markets),snapshot_requests=len(requests),
            usable_snapshots=sum(s["usable"] for s in snapshots),missing_trade_files=missing,resumed_batches=resumed,
            multiple_fill_snapshots=sum(s["fills"]>1 for s in snapshots),different_price_ties=sum(s["distinct_prices"]>1 for s in snapshots),
            usable_winner_pairs=sum(p["usable"] for p in pairs),settlement_disagreements=sum(x["matches"] is False for x in identities),
            unverified_settlements=sum(x["matches"] is None for x in identities),timing_flags=dict(Counter(f for a in audits for f in a["flags"])),
            curve_results=dict(Counter(x["reason"] or "center_available" for x in centers)))
    finally:
        c.close()
    summary["output_hashes"] = {p.name:sha(p) for p in sorted(output.glob("*.parquet"))}
    summary["input_manifest_sha256"] = sha(output/"inputs.json")
    summary["scope"] = "Historical execution-data tooling only. No fitted models, signals, trading rules or defaults changed. Feed timestamps are not receipt-time or fill guarantees."
    write_json(output/"summary.json",summary)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,default=ROOT/"data/kalshi/full_history_2026-12-30")
    p.add_argument("--eda",type=Path,default=ROOT/"data/kalshi/analysis/eda_v1/eda.duckdb")
    p.add_argument("--bulk",type=Path,default=ROOT/"data/bulk/basketball.duckdb")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--game-id",action="append",dest="game_ids")
    p.add_argument("--limit-games",type=int)
    p.add_argument("--seed",type=int,default=20261231)
    p.add_argument("--batch-size",type=int,default=256)
    print(run(**vars(p.parse_args())))


if __name__ == "__main__":
    main()
