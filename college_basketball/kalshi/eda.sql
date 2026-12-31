-- SQLite starter queries. Counts refer to contracts, not unique basketball games.
-- Fixed-point strings are preserved in base tables; REAL casts below are approximate.

-- Market-family coverage and contract volume.
SELECT market_family, COUNT(*) AS markets, COUNT(DISTINCT event_ticker) AS kalshi_events,
       SUM(status='finalized') AS settled_markets,
       SUM(volume_contracts) AS volume_contracts
FROM market_overview GROUP BY market_family ORDER BY volume_contracts DESC;

-- Calendar month of settlement (not opening year or an inferred NCAA season).
SELECT substr(settlement_ts,1,7) AS settlement_month, market_family,
       COUNT(*) AS markets, SUM(volume_contracts) AS volume_contracts
FROM market_overview WHERE status='finalized'
GROUP BY settlement_month,market_family ORDER BY settlement_month,market_family;

-- Which settled markets have no trading activity?
SELECT market_family, COUNT(*) AS settled_markets,
       SUM(volume_contracts=0) AS zero_volume_markets,
       SUM(volume_contracts IS NULL) AS unknown_volume_markets
FROM market_overview WHERE status='finalized' GROUP BY market_family;

-- Highest-volume historical game-winner events.
SELECT event_ticker,event_title,COUNT(*) AS contracts,SUM(volume_contracts) AS volume_contracts
FROM market_overview WHERE market_family='game_winner' AND status='finalized'
GROUP BY event_ticker,event_title ORDER BY volume_contracts DESC LIMIT 25;

-- Outcome and missing-outcome audit. Contracts within an event are correlated.
SELECT market_family,status,result,COUNT(*) AS markets
FROM market_overview GROUP BY market_family,status,result ORDER BY market_family,status,result;

-- Coverage of individual trades, if that optional collection has been run.
SELECT market_family,COUNT(*) AS markets,COUNT(trade_download_status) AS downloaded,
       SUM(trade_count) AS trades,SUM(downloaded_trade_contracts) AS downloaded_contracts
FROM market_overview GROUP BY market_family;

-- Never use snapshot_last_price for pregame calibration: settled markets often
-- have terminal prices, and current snapshots have no historical observation time.
-- A Kalshi event for a spread and an event for a winner can refer to the same game.
-- Tipoff and NCAA/ESPN game IDs require a separately validated schedule crosswalk.
