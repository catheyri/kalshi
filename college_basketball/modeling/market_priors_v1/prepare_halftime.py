"""Secondary, score-aligned halftime winner-price benchmark; no model inputs."""
from market_context import *
import duckdb, json
from collections import Counter


def main():
    assert not (OUT/"halftime_benchmark_locked.json").exists()
    markets={r["game_id"]:r for r in read(DATA/"markets.json")}
    states={s["game_id"]:s for s in read(DATA/"selected_states.json") if s["checkpoint"]=="halftime"}
    c=duckdb.connect(); c.execute("SET TimeZone='UTC'")
    rr=records(c,"""SELECT o.*,h.price_vwap home_vwap,a.price_vwap away_vwap
      FROM read_parquet(?) o JOIN read_parquet(?) h ON h.task='half' AND h.checkpoint_id=5
        AND h.ticker=o.home_market AND h.price_ts=o.home_price_ts
      JOIN read_parquet(?) a ON a.task='half' AND a.checkpoint_id=5
        AND a.ticker=o.away_market AND a.price_ts=o.away_price_ts
      WHERE o.checkpoint_minutes=5""",[str(EDGE/"live/observations.parquet"),
        str(EDGE/"live/timestamp_price_audit.parquet"),str(EDGE/"live/timestamp_price_audit.parquet")])
    chosen={}; audit=Counter()
    for r in rr:
        gid=r["game_id"]
        if gid not in markets or gid not in states:continue
        m,s=markets[gid],states[gid]
        if r["event_ticker"]!=m["event_ticker"]:continue
        assert str(r["home_id"])==str(m["home_id"]) and str(r["away_id"])==str(m["away_id"])
        if s["score"]!=[r["halftime_home"],r["halftime_away"]]:
            audit["score_mismatch"]+=1;continue
        if not (r["half1_end_ts"]<=r["score_ts"]<=r["checkpoint"]<r["half2_start_ts"]):
            audit["timing_mismatch"]+=1;continue
        if not all(r["half1_end_ts"]<=r[k]<r["checkpoint"] and (r["checkpoint"]-r[k]).total_seconds()<=120
            for k in ["home_price_ts","away_price_ts"]):
            audit["stale_or_prehalftime_execution"]+=1;continue
        total=r["home_vwap"]+r["away_vwap"]
        if not .9<=total<=1.1:
            audit["incoherent_vwap"]+=1;continue
        assert gid not in chosen
        chosen[gid]=dict(probability=r["home_vwap"]/total,score=s["score"],
            home_ts=r["home_price_ts"],away_ts=r["away_price_ts"],cutoff=r["checkpoint"],
            half1_end=r["half1_end_ts"],half2_start=r["half2_start_ts"])
    (DATA/"halftime_market.json").write_text(json.dumps(chosen,indent=2,default=str))
    write(OUT/"halftime_benchmark_locked.json",dict(locked_utc=now(),
        status="Secondary benchmark locked before development scoring; does not alter selection or promotion criteria.",
        rule="Paired last-timestamp VWAP five minutes after explicit halftime marker, within break; executions after H1 end and <120s old; observed scores and team identity agree. No late-game market comparison.",
        caveat="Recorded event time, not proven feed-receipt time. Quotes may incorporate information beyond our reconstructed state. Historical executions, not executable bid/ask quotes.",
        coverage=dict(Counter(markets[g]["split"]for g in chosen)),audit=dict(audit),
        sha256=sha(DATA/"halftime_market.json")))
    print(read(OUT/"halftime_benchmark_locked.json"),flush=True)


if __name__=="__main__":main()
