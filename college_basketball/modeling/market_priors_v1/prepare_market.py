"""Timestamp-VWAP m5 prices, identity checks, and outcome-independent selection."""
from market_context import *
from collections import Counter, defaultdict
import duckdb
from datetime import timedelta


def latest(c, ticker, cutoff):
    path = ARCHIVE / "trades" / ticker.split("-")[0] / (ticker + ".parquet")
    if not path.exists():
        return None
    rows = records(c, """WITH x AS (SELECT try_cast(created_time AS TIMESTAMPTZ) ts,
      try_cast(yes_price_dollars AS DOUBLE) p,try_cast(count_fp AS DOUBLE) n
      FROM read_parquet(?) WHERE is_canonical), last AS
      (SELECT max(ts) ts FROM x WHERE ts < ?)
      SELECT x.ts, sum(p*n)/nullif(sum(n),0) p, sum(n) quantity,count(*) fills,
        min(p) minimum,max(p) maximum FROM x JOIN last USING(ts) GROUP BY 1""",
      [str(path), cutoff])
    return rows[0] if rows else None


def main():
    assert not (OUT / "protocol.json").exists(), "Do not overwrite a locked study"
    DATA.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    verify()
    prior = ot_context.current_priors()
    c = duckdb.connect(config={"threads": 2})
    c.execute("SET TimeZone='UTC'")
    for name, path in [("pre", EDGE / "pregame/pregame.duckdb"),
                       ("lines", EDGE / "lines/lines.duckdb"),
                       ("market", ARCHIVE / "cbb.duckdb"),
                       ("timing", EDGE / "cohort_timing_audit.duckdb")]:
        c.execute(f"ATTACH '{path}' AS {name} (READ_ONLY)")
    evidence = {r["game_id"]: r for r in records(c, "SELECT * FROM timing.play_evidence")}
    candidates = records(c, "SELECT * FROM pre.pairs_all WHERE checkpoint='m5' AND fresh")
    byid = defaultdict(list); audit = Counter()
    for r in candidates:
        g = prior.get(r["game_id"])
        if not g:
            audit["no_eligible_current_prior"] += 1; continue
        if any(str(g[k]) != str(r[k]) for k in ["season", "home_id", "away_id", "home_score", "away_score"]):
            audit["identity_or_score_mismatch"] += 1; continue
        byid[r["game_id"]].append(r)
    caps = {"development": 200, "test_mar_apr_2026": 300, "replication_2027": 400}
    selected = []; rng = np.random.default_rng(SEED)
    for split, cap in caps.items():
        ids = sorted(gid for gid, rr in byid.items() if rr[0]["split"] == split)
        audit[split + "_candidate_games"] = len(ids)
        for gid in rng.permutation(ids):
            accepted = []
            for r in byid[gid]:
                a = latest(c, r["home_market"], r["checkpoint_ts"])
                b = latest(c, r["away_market"], r["checkpoint_ts"])
                if not a or not b or not all(0 <= (r["checkpoint_ts"] - q["ts"]).total_seconds() <= 300 for q in [a,b]):
                    audit["stale_or_missing_vwap"] += 1; continue
                if not .9 <= a["p"] + b["p"] <= 1.1:
                    audit["incoherent_vwap"] += 1; continue
                e = evidence.get(gid)
                if not e or any(e.get(k) is None for k in ["first_nonzero_ts", "first_ordinary_ts"]):
                    audit["missing_timing_evidence"] += 1; continue
                if any(e[k] <= max(a["ts"], b["ts"]) for k in ["first_nonzero_ts", "first_ordinary_ts"]):
                    audit["pregame_timing_contradiction"] += 1; continue
                accepted.append({**r, "market_probability": a["p"]/(a["p"]+b["p"]),
                    "home_quote": a, "away_quote": b})
            if accepted:
                selected.append(sorted(accepted, key=lambda r: (-r["pre_contracts"], r["event_ticker"]))[0])
            if sum(r["split"] == split for r in selected) == cap:
                break
    selected.sort(key=lambda r: r["game_id"])
    wanted = {r["game_id"] for r in selected}
    c.execute("CREATE TABLE wanted(game_id VARCHAR)")
    c.executemany("INSERT INTO wanted VALUES (?)", [(g,) for g in sorted(wanted)])
    # Check scoring evidence in every period, not just the opening half.
    # The first-period check above applies in both seasons; all-period checks below
    # run over both season files and fail closed before freezing the sample.
    for season in [2026, 2027]:
        path = ROOT / next(f["path"] for f in read(ROOT / "data/bulk/manifest.json")["files"]
            if f["dataset"] == "espn_pbp" and f["season"] == season)
        rr = records(c, """SELECT cast(b.game_id AS VARCHAR) game_id,
          min(try_cast(wallclock AS TIMESTAMPTZ)) FILTER(WHERE home_score+away_score>0) first_nonzero
          FROM read_parquet(?) b JOIN wanted w ON cast(b.game_id AS VARCHAR)=w.game_id GROUP BY 1""", [str(path)])
        for e in rr:
            r = next(r for r in selected if r["game_id"] == e["game_id"])
            assert e["first_nonzero"] > max(r["home_quote"]["ts"], r["away_quote"]["ts"]), e
    # Re-select nearest-50c lines using timestamp VWAP, without settlement labels.
    line_rows = records(c, """SELECT l.*, t.p_vwap, t.fills,
        json_extract_string(m.payload_json,'$.custom_strike.basketball_team') team
        FROM lines.panel l JOIN wanted w USING(game_id)
        JOIN read_parquet(?) t ON t.ticker=l.ticker AND t.checkpoint='pre'
        JOIN market.markets m ON m.ticker=l.ticker
        WHERE l.ts_pre<l.pre_ts AND epoch(l.pre_ts-l.ts_pre) BETWEEN 0 AND 300
          AND l.strike_type='greater' AND t.p_vwap BETWEEN .01 AND .99""",
        [str(EDGE / "lines/timestamp_prices.parquet")])
    teams = dict(c.execute("SELECT ticker,json_extract_string(payload_json,'$.custom_strike.basketball_team') FROM market.markets WHERE series_ticker='KXNCAAMBGAME'").fetchall())
    ll = defaultdict(list)
    for r in line_rows:
        ll[r["game_id"]].append(r)
    for r in selected:
        r["lines"] = {}
        for family, series in [("total", "KXNCAAMBTOTAL"), ("spread", "KXNCAAMBSPREAD")]:
            options = [v for v in ll[r["game_id"]] if v["series_ticker"] == series
                and v["pre_ts"] == r["checkpoint_ts"]]
            if family == "spread":
                options = [v for v in options if v["team"] in [teams[r["home_market"]], teams[r["away_market"]]]]
            if not options:
                audit[r["split"] + "_missing_" + family] += 1; continue
            v = min(options, key=lambda v: (abs(v["p_vwap"]-.5), -v["pre_units"], v["ticker"]))
            side = 1 if family == "total" or v["team"] == teams[r["home_market"]] else -1
            y = (r["home_score"]+r["away_score"] if family == "total" else side*(r["home_score"]-r["away_score"])) > v["floor_strike"]
            assert (v["home_score"], v["away_score"]) == (r["home_score"], r["away_score"])
            assert y == bool(v["y"]) == (v["result"] == "yes"), v["ticker"]
            r["lines"][family] = dict(ticker=v["ticker"], strike=v["floor_strike"], side=side,
                probability=v["p_vwap"], execution_ts=v["ts_pre"], cutoff=v["pre_ts"], outcome=int(y))
    # JSON helper in legacy modules does not stringify timestamps.
    import json
    (DATA / "markets.json").write_text(json.dumps(selected, indent=2, default=str))
    write(DATA / "pregame_inputs.json", {r["game_id"]: pregame(prior[r["game_id"]]) for r in selected})
    write(OUT / "selection.json", dict(primary_2026=[r["game_id"] for r in selected if r["season"]==2026],
        external_2027=[r["game_id"] for r in selected if r["season"]==2027], overtime_2027=[],
        sampling_weights={}, diagnostic_overlap=[]))
    write(OUT / "coverage.json", dict(audit=dict(audit), selected=dict(Counter(r["split"] for r in selected)),
        total_lines=dict(Counter(r["split"] for r in selected if "total" in r["lines"])),
        spread_lines=dict(Counter(r["split"] for r in selected if "spread" in r["lines"]))))
    write(OUT / "protocol.json", dict(locked_utc=now(), seed=SEED,
        status="Chronological holdout from this fit; seasons have been inspected in earlier research, not pristine unseen data.",
        split="Development: 2026 before March; test: March/April 2026; replication: 2027. Existing market archive labels.",
        sample=caps, checkpoints=CHECKPOINTS, diagnostics=DIAGNOSTICS,
        priors="Current combined p1e1u1 means, fixed as-of archived game date. Efficiency updating remains OFF.",
        anchors="Default engine only; identical PPPs reused in both engines. Winner differential shift bounded +/-0.35, each PPP>=0.2. Joint adds common PPP shift +/-0.30 to match total exceedance price. No pace changes.",
        fitting="Winner: two endpoints plus nine bisections, 1024 paths per trial. Joint: eight fixed empirical-quantile feedback iterations, 2048 paths per iteration; step size 0.65, differential/common changes capped .06/.08. Select tried pair minimizing sum squared probability errors. No outcome labels. Missing total falls back to winner anchor, reported separately.",
        variants=VARIANTS, engines=["default", "repaired"],
        simulation="2048 paths per state and arm, common random seeds; pregame first owner marginalized 50/50. Audit seed independent of anchor fitting.",
        selection="Default-engine prior selected separately for winner Brier, margin CRPS, total CRPS on development, averaging six primary checkpoints within game then games. Tie favors less market influence. Freeze before scoring holdouts. Evaluate baseline, full winner anchor, and union of selected priors in both engines.",
        inference="Paired differences, game and calendar-week cluster bootstrap, 2000 replicates. Temporal cohorts separately; repeated states averaged per game. OT and pending-FT diagnostic states excluded from primary selection.",
        promotion="Target-specific candidate: improves primary loss in BOTH temporal holdouts; pooled game AND week 95% CI below zero; no >0.005 Brier deterioration or >0.20 CRPS deterioration at halftime or last two minutes in either cohort. Engine promotion requires these gates for totals, margin and winner and no >0.20 worsening in absolute halftime total bias. Experimental otherwise. A market-dependent runtime path additionally requires explicit fresh input contract; no silent defaults change.",
        market_comparison="Pregame executions only, no quote/fill claims. Frozen pregame prices are not a contemporaneous live benchmark. Spread independently evaluates winner/total anchoring; spread not used as extra strength target.",
        hashes={"markets": sha(DATA / "markets.json"), "pregame_inputs":sha(DATA / "pregame_inputs.json"),
            "registry":sha(ROOT / "modeling/defaults/registry.json"),"selection":sha(OUT / "selection.json")}))
    print(read(OUT / "coverage.json"), flush=True)


if __name__ == "__main__":
    main()
