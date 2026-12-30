# College basketball

Independent research area for a potential college basketball model. Initial scope assumes men's NCAA Division I; women's coverage is noted in the survey.

- [Efficiency model](modeling/efficiency/README.md) and [findings](modeling/efficiency/findings.md): chronological additive/log-link offense and defense models, estimated-count retention, and integration with the locked pace forecasts.
- [Data-source survey](research/data_sources.md): API and scraping options, coverage, costs, limitations, and recommended first dataset.
- [Endpoint checks](research/endpoint_checks.md): small, unauthenticated requests made during the survey, with reproducible URLs and observed results.
- [Play-by-play deep dive](research/play_by_play_sources.md): verified bulk events, school JSON/HTML/PDF sources, and possession/pace reconstruction requirements.
- [Reproducible PBP audit](research/audit_play_by_play.py) and [results](research/play_by_play_audit.json): a full sampled season plus school/ESPN source checks.
- [Data collection](data_collection/README.md): resumable, versioned historical downloads and a local query catalog.
- [Ten-game validation](research/sample_validation.md): random sample from 2023–24 through 2025–26; scoring reconciliation, possession-boundary issues, and field/lineup completeness.
- [Possession reconstruction](possession/README.md) and [larger validation](possession/validation_report.md): independent event-based reconstruction, traceable repairs, fresh 1,000-game testing, an exclusion audit, and a conservative pace gate (606/1,000 accepted).

## Project boundary

The [full three-season dataset](dataset/README.md) materializes completed games from 2023–24 through 2025–26, with separate pace and lineup eligibility, identity checks, and [coverage reporting](dataset/coverage_report.md).

Keep basketball code, dependencies, configuration, credentials, raw data, derived datasets, and models inside this directory. Do not import golf modules or reuse golf data, environments, databases, or collectors. Any future Kalshi collector should be independently implemented here.

This branch contains research, a source audit, and a historical data collector. Local datasets belong in `data/`, which is ignored by this directory's `.gitignore`. Collection dependencies are in `data_collection/requirements.txt`; research dependencies are in `research/requirements.txt`. Both use this project's local `.venv/`. No trained model, paid subscription, or scheduled collector has been created.
