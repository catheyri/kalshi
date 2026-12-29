# College basketball

Independent research area for a potential college basketball model. Initial scope assumes men's NCAA Division I; women's coverage is noted in the survey.

- [Data-source survey](research/data_sources.md): API and scraping options, coverage, costs, limitations, and recommended first dataset.
- [Endpoint checks](research/endpoint_checks.md): small, unauthenticated requests made during the survey, with reproducible URLs and observed results.

## Project boundary

Keep basketball code, dependencies, configuration, credentials, raw data, derived datasets, and models inside this directory. Do not import golf modules or reuse golf data, environments, databases, or collectors. Any future Kalshi collector should be independently implemented here.

This branch contains research only: no model, bulk backfill, paid subscription, or scheduled collector has been created. Future local datasets belong in `data/`, which is ignored by this directory's `.gitignore`.
