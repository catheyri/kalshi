# Basketball bulk download status

Updated: 2026-12-29T04:46:21.944761+00:00

Requested season-ending years: 2010–2027. The latest season may be incomplete.

Verified files: **126/126**. Bytes: **2,727,044,741**.

Published SHA-256 checksums matched for 115 files. The other 11 files had no published SHA-256; local hashes were recorded alongside size and Parquet checks.

| Dataset | Files | Rows | Sum of season game counts |
| --- | ---: | ---: | ---: |
| ncaa_pbp | 18 | 47,433,355 | 102,693 |
| ncaa_possessions | 18 | 14,302,451 | 102,693 |
| ncaa_schedule | 18 | 102,693 | 102,693 |
| ncaa_team_box | 18 | 205,386 | 102,693 |
| espn_pbp | 18 | 30,718,995 | 89,669 |
| espn_schedule | 18 | 106,219 | 106,219 |
| espn_team_box | 18 | 205,148 | 102,574 |

Game counts overlap across datasets and must not be added across rows. Verification checks bytes, hashes when published, Parquet structure, required columns, and row/game counts; it does not validate event accuracy or possession boundaries.

Provider-derived NCAA schedules and team boxes share the PBP lineage; use ESPN and school sources for additional checks. ESPN schedules can contain future games. Season labels use ending years.

Files and manifests: `college_basketball/data/bulk/` (ignored by Git). Files are unmodified upstream datasets, with separate folders for each dataset and asset version.

Source: [SportsDataverse releases](https://github.com/sportsdataverse/sportsdataverse-data/releases); [NCAA-derived pipeline](https://github.com/sportsdataverse/ncaa-mbb-hoops-data); [ESPN-derived pipeline](https://github.com/sportsdataverse/hoopR-mbb-data). The source repositories declare CC BY 4.0; preserve attribution and upstream provenance.
