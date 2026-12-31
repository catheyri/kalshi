# Reusable basketball market-data tools

This package extracts the useful data engineering from the other agent's market research. It builds inspectable historical inputs and quality reports from the existing local archives. It contains no model fitting, trading rules, payoff studies, order submission or default-model changes, and has no dependency on the uncommitted `edge_research` package.

The extraction preserves the original research files and archived outputs. [provenance.json](provenance.json) identifies the source files and the portions adapted; their strategies and model experiments are not included. This package has its own schema and output directory. It does not overwrite or silently replace the inputs of frozen model experiments.

| Tool | What it provides |
|---|---|
| `snapshots.extract` | Latest canonical execution timestamp strictly before each requested cutoff; quantity-weighted price of **all** fills at that timestamp; exact quantities in hundredths of a contract; freshness and invalid/missing-data flags |
| `SnapshotCache` | Transactional batch resume; checks source partition contents, requests and saved output rows; refuses changed inputs or cache corruption |
| `timing.play_evidence` / `audit_timing` | Independent first-play/first-score evidence, chronology contradictions, missing wall clocks and start-marker sequence checks |
| `conference_metadata` | Season/game-specific affiliation IDs and the archived official conference-game flag, preserved separately from membership equality |
| `quality` | Paired winner-price coherence, team UUID/ticker mapping, retrospective score/settlement checks and synchronized descriptive 50% line centers |
| `build` / `verify` | An offline DuckDB/Parquet/JSON catalog, coverage summary, fingerprints, raw-trade reconciliation and resume verification |

## Use

Use the existing basketball `.venv`, or install [requirements.txt](requirements.txt) in a basketball-only environment. Python 3.11+ is required; validation used DuckDB 2.0.1. No credentials or network connection are needed for extraction from downloaded archives.

```bash
college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.market_tools.build \
  --output college_basketball/data/kalshi/analysis/market_tools_v1/example \
  --limit-games 40 --seed 20261231

college_basketball/.venv/bin/python -m college_basketball.kalshi.analysis.market_tools.verify \
  college_basketball/data/kalshi/analysis/market_tools_v1/example

college_basketball/.venv/bin/python -m unittest \
  college_basketball.kalshi.analysis.market_tools.test_tools -v
```

The default source paths point to the frozen December 30 market archive, the existing EDA database and the basketball bulk database. Override `--archive`, `--eda` and `--bulk` to use another compatible snapshot. Source manifests must accompany the archive/bulk databases. `--game-id` may be repeated instead of random sampling. Omit both selectors to process all mapped games. No game selection uses a price discrepancy, model error or payoff.

Repeating the identical build resumes batches and regenerates exports. A changed source, selected-game list, batch size or implementation requires a **new output directory**. Missing trade partitions are recorded and their requested snapshots retained; they are not assumed to be zero-price trades. If a missing partition later appears, the cached batch is rejected so a new run can capture the changed coverage. Raw data and derived catalogs remain under ignored `college_basketball/data/`.

The catalog retains all mapped game listings and all winner/spread/total contracts in the requested sample. It requests pregame prices at recorded start minus five minutes, and halftime prices five minutes after the explicit H1-end marker when that checkpoint precedes H2. It does not select a favorable team, a particular odds bucket or a profitable alternate line.

## Semantics and limits

- `snapshots` contains price/timestamp features only. The exact-cutoff execution is excluded. A bad latest fill invalidates the snapshot instead of silently falling back to an older price. Simultaneous fills never depend on trade-ID ordering. Exact quantity aggregation assumes the archive's hundredths-of-contract format; finer quantities are flagged.
- `usable` means the execution snapshot has valid latest fills and satisfies its freshness window. It does **not** certify tipoff time, possession reconstruction, real-time receipt or an executable quote. Consult the separate game/timing audits.
- Missing, stale, incoherent and ambiguous records remain inspectable. Settlement disagreements are labels in `settlement_audit`; they do not remove a game or influence snapshot/curve selection. `retrospective_game_metadata` and `market_metadata` include archived outcome/timing information and are **not live model feature tables**.
- Spread identities use exact team UUIDs when present, refuse UUID/ticker conflicts, and use an exact winner-contract-code fallback only when the UUID is absent. Official conference-game status is not inferred from matching conference IDs.
- `curve_centers` describes one event/target's synchronized executed-price curve. Home-cover and away-cover curves remain separate to avoid incorrect integer-boundary complements. Repeated strikes use only prefix activity and deterministic ticker ordering. Curves with inversions, stale points or an excessively wide/asynchronous bracket get a reason rather than an invented center. This is a median-like observed reference, not a forecast or arbitrage signal.
- First-play/score audits preserve the source research's definitions. Technical free throws and retrospective feed corrections can precede a nominal start marker. Flags identify contradictions; they do not establish actual latency or justify deleting whole games.
- Source database/manifests, selected metadata, code and individual trade partitions are fingerprinted. External bulk Parquet content is represented by its frozen source manifest; the tool does not independently re-hash the entire bulk archive.

## Verification

[validation.json](validation.json) records the reviewed build: 40 random games, 989 markets and 1,954 requested snapshots. Ten behavior tests cover strict cutoffs, canonical duplicates, timestamp VWAP, exact fractional quantities, stale/missing data, invalid latest fills, cache mutation, identity conflicts and conference/timing distinctions. Independent reconciliation checks raw canonical trades using Python `Decimal`, including all sampled conflicting timestamp prices and missing-file cases. Resume must preserve exported Parquet hashes.

The existing source archives and model defaults remain unchanged. This catalog supplements the current model workflow; it is not a replacement live feed or a recreation of every original research experiment.
