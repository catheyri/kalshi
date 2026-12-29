# Basketball data collection

Downloads unmodified public SportsDataverse release files, preserving their upstream processing, provenance, and derived labels. These are not original scorer feeds. NCAA-derived possessions are comparison inputs pending validation, not ground truth.

See the [download results](download_status.md) and [coverage by season](coverage_status.md) for the collected snapshot.

## Run

From the repo root:

```sh
python3 -m venv college_basketball/.venv
college_basketball/.venv/bin/python -m pip install -r college_basketball/data_collection/requirements.txt
college_basketball/.venv/bin/python college_basketball/data_collection/download.py --start-season 2010 --end-season 2027
college_basketball/.venv/bin/python college_basketball/data_collection/build_catalog.py
```

Years are season-ending years: 2010 is 2009–10. The 2027 season is still in progress. The first collection covers seven datasets: NCAA-derived PBP, possessions, schedules, team boxes; ESPN-derived PBP, schedules, team boxes. The source inventories advertised 126 files totaling approximately 2.73 GB for this range.

Use `--plan-only` to inspect an inventory without downloading assets. `--datasets ncaa_pbp ncaa_possessions` narrows a run; `--workers 1` lowers concurrency. The coverage catalog requires both PBP sources and ESPN schedules. Each manifest/report describes the latest requested run, not all historical files on disk.

Rerun the download command to resume. Verified existing assets are checked and reused. Partial files resume if the server supports Range, otherwise restart. Transient failures retry; access denials are reported. A checksum failure is not silently accepted: inspect the failed asset, refresh the inventory, and remove a damaged `.part` file only if a clean re-download is needed.

## Storage and provenance

All downloaded data is ignored by Git and contained in this project:

```text
data/bulk/
  inventories/<run-time>/   # API responses, exact plan, checkpointed manifest
  sources/<dataset>/<asset-id>/<filename>.parquet
  manifest.json            # latest run, including failed/pending files
  basketball.duckdb        # views over source files plus small game-ID tables
  coverage.json
  missing_pbp_candidates.json
```

Each manifest records source URL, upstream asset ID/update time, expected size/digest, local SHA-256, schema, row count, game count, and verification time. Asset-ID paths preserve prior versions when a provider republishes a season. If a mutable upstream URL changes during transfer, a size/hash mismatch fails that asset; rerun discovery to obtain its new metadata.

The downloader uses a single-process lock, atomic manifest writes, bounded concurrency, and a disk-space reserve. Completed asset files are published only after byte/hash/Parquet checks; schema and season checks must also pass before the manifest labels them verified. It does not accept corrupt or empty files as completed datasets.

The catalog references absolute local paths without duplicating event payloads. Rebuild it after moving the repo or refreshing downloads. Its small ID tables identify completed ESPN-scheduled games missing from both downloaded PBP sources. A missing NCAA match can be a crosswalk error; investigate before scraping. The upstream NCAA schedules and team boxes are themselves derived from the same event lineage and are not independent completeness evidence.

```python
import duckdb

db = duckdb.connect("college_basketball/data/bulk/basketball.duckdb", read_only=True)
print(db.sql("SELECT season, count(*) FROM ncaa_pbp GROUP BY season ORDER BY season"))
print(db.sql("SELECT * FROM pbp_coverage WHERE completed AND NOT has_espn_pbp AND NOT has_ncaa_pbp_match LIMIT 10"))
```

## Verification

```sh
college_basketball/.venv/bin/python -m unittest discover -s college_basketball/data_collection -p 'test_*.py' -v
```

Tests exercise interrupted downloads, ignored Range requests, bad response ranges, checksum failures, cached verification, and wrong-season rejection. Actual bulk validation additionally checks every downloaded asset. These checks do not establish correct possessions, complete event streams, or real-time arrival timestamps.

## Sources

- [NCAA-derived pipeline](https://github.com/sportsdataverse/ncaa-mbb-hoops-data)
- [ESPN-derived pipeline](https://github.com/sportsdataverse/hoopR-mbb-data)
- [SportsDataverse releases](https://github.com/sportsdataverse/sportsdataverse-data/releases)

The source repositories declare CC BY 4.0. Preserve SportsDataverse attribution and upstream source identity in derived research. No paid APIs, credentials, automated schedules, or golf code are used.
