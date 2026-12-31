# College basketball

Independent men's NCAA Division I data and modeling project. Start with [current status and decisions](CURRENT_STATUS.md), [promoted model defaults](modeling/defaults/README.md), and the [standard prediction entry point](modeling/defaults/predict.py). Women's coverage is noted in the original source survey.

The default pregame model combines richer pace, conference-only efficiency correction and selected uncertainty. The default live simulator uses repaired foul/bonus generation with raw efficiency updating off. Versioned experiment directories preserve their historical behavior; use the standard entry point for current defaults.

- [Efficiency model](modeling/efficiency/README.md) and [findings](modeling/efficiency/findings.md): chronological additive/log-link offense and defense models, estimated-count retention, and integration with the locked pace forecasts.
- [Data-source survey](research/data_sources.md): API and scraping options, coverage, costs, limitations, and recommended first dataset.
- [Endpoint checks](research/endpoint_checks.md): small, unauthenticated requests made during the survey, with reproducible URLs and observed results.
- [Play-by-play deep dive](research/play_by_play_sources.md): verified bulk events, school JSON/HTML/PDF sources, and possession/pace reconstruction requirements.
- [Reproducible PBP audit](research/audit_play_by_play.py) and [results](research/play_by_play_audit.json): a full sampled season plus school/ESPN source checks.
- [Data collection](data_collection/README.md): resumable, versioned historical downloads and a local query catalog.
- [Kalshi market history](kalshi/README.md): independent men's college basketball market/event database, source provenance, coverage checks, and starter EDA queries.
- [Kalshi market EDA](kalshi/analysis/findings.md): market coverage, exact trading volume, game-phase activity, and pregame/in-game price movement, with an illustrated report and reproducible notebook.
- [Ten-game validation](research/sample_validation.md): random sample from 2023–24 through 2025–26; scoring reconciliation, possession-boundary issues, and field/lineup completeness.
- [Basketball modeling reading list](research/basketball_modeling_reading_list.md): public articles and bettor interviews on pace, efficiency, conditional simulation, and evaluation, with podcast timestamps.
- [Pace-based model plan](modeling/pace_model_plan.md): concrete dataset contracts, opponent-adjusted benchmarks, joint score distributions, and staged game-state/player-dependent modeling using the current archive.
- [First pace model](modeling/README.md) and [chronological results](modeling/pace_v0_report.md): opponent-adjusted regression, tuned shrinkage/carryover, explicit flat-versus-decay comparisons, and lagged calendar/rotation diagnostics.
- [Stable pace with gradual drift](modeling/drift_v1/README.md): a separate season-level team effect and time-varying deviation, with calendar effects estimated without exponential forgetting; [follow-up comparison](modeling/drift_v1/report.md).
- [Possession reconstruction](possession/README.md) and [larger validation](possession/validation_report.md): independent event-based reconstruction, traceable repairs, fresh 1,000-game testing, and an exclusion audit. The frozen v3.2 gate accepts 885/1,000 benchmark games for pace counts.

## Project boundary

The [full three-season dataset](dataset/README.md) materializes completed games from 2023–24 through 2025–26, with separate pace and lineup eligibility, identity checks, and [coverage reporting](dataset/coverage_report.md).

Keep basketball code, dependencies, configuration, credentials, raw data, derived datasets, and models inside this directory. Do not import golf modules or reuse golf data, environments, databases, or collectors. The Kalshi collector is independently implemented here.

Raw datasets and research caches belong in ignored `data/`. Compact fitted weights and selected forecasts for the defaults are versioned under `modeling/defaults/weights/`. Collection/research/pregame dependencies use this project's `.venv/`; the Numba live runtime has separate pinned requirements and a dedicated environment (see the defaults README). Archived pregame forecasts are historical; live inference requires a supplied as-of state or observed event prefix. Current-season pregame ingestion and automatic live-feed integration remain outstanding. No prospective model-evaluation schedule is active.
