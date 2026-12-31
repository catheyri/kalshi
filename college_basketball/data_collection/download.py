"""Download versioned public basketball release assets with integrity checks.

These are unmodified provider datasets, including provider processing/labels;
they are not original scorer feeds or independently validated possessions.
"""

import argparse
import concurrent.futures
import fcntl
import hashlib
import json
import re
import shutil
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "bulk"
API = "https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/"
DATASETS = {
    "ncaa_pbp": ("ncaa_mbb_pbp", "ncaa_mbb_pbp", "contest_id", {"clock", "period", "event_description"}),
    "ncaa_possessions": ("ncaa_mbb_possessions", "ncaa_mbb_possessions", "contest_id", {"poss_num", "poss_team"}),
    "ncaa_schedule": ("ncaa_mbb_schedule", "ncaa_mbb_schedule", "contest_id", set()),
    "ncaa_team_box": ("ncaa_mbb_team_box", "ncaa_mbb_team_box", "contest_id", set()),
    "espn_pbp": ("espn_mens_college_basketball_pbp", "play_by_play", "game_id", set()),
    "espn_schedule": ("espn_mens_college_basketball_schedules", "mbb_schedule", "game_id", set()),
    "espn_team_box": ("espn_mens_college_basketball_team_boxscores", "team_box", "game_id", set()),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def request(url, headers=None):
    return urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "CollegeBasketballResearch/0.2", **(headers or {})}
    ), timeout=45)


def inventory(dataset, first, last, metadata_dir):
    tag, prefix, _, _ = DATASETS[dataset]
    with request(API + tag) as response:
        release = json.load(response)
    atomic_json(metadata_dir / f"{dataset}.json", release)
    assets = []
    for asset in release["assets"]:
        match = re.fullmatch(re.escape(prefix) + r"_(\d{4})\.parquet", asset["name"])
        if not match or not first <= int(match[1]) <= last:
            continue
        assets.append({
            "dataset": dataset, "season": int(match[1]), "asset_id": asset["id"],
            "name": asset["name"], "expected_bytes": asset["size"],
            "expected_digest": asset.get("digest"), "url": asset["browser_download_url"],
            "upstream_updated_at": asset["updated_at"], "release_url": release["html_url"],
            "metadata_observed_at": now(),
        })
    found = {a["season"] for a in assets}
    missing = sorted(set(range(first, last + 1)) - found)
    if missing:
        raise ValueError(f"{dataset}: no published asset for requested seasons {missing}")
    return sorted(assets, key=lambda a: a["season"], reverse=True)


def validate_file(path, asset):
    if path.stat().st_size != asset["expected_bytes"]:
        raise ValueError(f"Size mismatch: {path.name}")
    digest = sha256(path)
    expected = asset.get("expected_digest")
    if expected and expected.startswith("sha256:") and digest != expected.split(":", 1)[1]:
        raise ValueError(f"SHA-256 mismatch: {path.name}; refresh inventory if upstream changed")
    with path.open("rb") as f:
        first = f.read(4)
        f.seek(-4, 2)
        last = f.read(4)
    if first != b"PAR1" or last != b"PAR1":
        raise ValueError(f"Not a complete Parquet file: {path.name}")
    return digest


def download_file(asset, path):
    """Keep interrupted transfers; publish a final filename only after validation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return validate_file(path, asset), "cached"
    part = path.with_suffix(path.suffix + ".part")
    for attempt in range(4):
        offset = part.stat().st_size if part.exists() else 0
        if offset > asset["expected_bytes"]:
            part.unlink()
            offset = 0
        if offset == asset["expected_bytes"]:
            digest = validate_file(part, asset)
            part.replace(path)
            return digest, "resumed"
        try:
            with request(asset["url"], {"Range": f"bytes={offset}-"} if offset else {}) as response:
                if response.status == 206:
                    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                    if not match or int(match[1]) != offset or int(match[3]) != asset["expected_bytes"]:
                        raise ValueError("Unexpected Content-Range")
                    mode = "ab" if offset else "wb"
                elif response.status == 200:
                    mode = "wb"  # Server may ignore Range: restart rather than append.
                    offset = 0
                else:
                    raise ValueError(f"Unexpected HTTP status {response.status}")
                with part.open(mode) as target:
                    total = offset
                    while chunk := response.read(1024 * 1024):
                        total += len(chunk)
                        if total > asset["expected_bytes"]:
                            raise ValueError("Response exceeds advertised asset size")
                        target.write(chunk)
            if part.stat().st_size < asset["expected_bytes"]:
                raise OSError("Incomplete transfer")
            digest = validate_file(part, asset)
            part.replace(path)
            return digest, "downloaded"
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise
            if attempt == 3:
                raise
            delay = exc.headers.get("Retry-After", "")
            # Defer long server cooldowns to a later rerun instead of retrying early.
            if delay.isdigit() and int(delay) > 30:
                raise
            time.sleep(max(int(delay) if delay.isdigit() else 0, 2 ** attempt))
        except (OSError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError("Transfer attempts exhausted")


def inspect_parquet(path, asset):
    _, _, game_key, required = DATASETS[asset["dataset"]]
    connection = duckdb.connect(config={"threads": 1, "memory_limit": "512MB"})
    try:
        relation = connection.read_parquet(str(path))
        columns = relation.columns
        missing = ({game_key} | required) - set(columns)
        if missing:
            raise ValueError(f"Missing columns {sorted(missing)}")
        relation.create_view("source")
        count, games, missing_ids = connection.execute(
            f'SELECT count(*),count(DISTINCT "{game_key}"),count(*) FILTER(WHERE "{game_key}" IS NULL) FROM source'
        ).fetchone()
        if not count:
            raise ValueError("Empty dataset")
        result = {"rows": count, "games": games, "missing_game_ids": missing_ids,
                  "columns": columns}
        if "season" in columns:
            seasons = [x[0] for x in connection.execute("SELECT DISTINCT season FROM source").fetchall()]
            result["observed_seasons"] = seasons
            if any(x is None or int(x) != asset["season"] for x in seasons):
                raise ValueError(f"Unexpected season values: {seasons}")
        return result
    finally:
        connection.close()


def acquire(asset):
    path = DATA / "sources" / asset["dataset"] / str(asset["asset_id"]) / asset["name"]
    result = {**asset, "path": str(path.relative_to(ROOT))}
    try:
        digest, action = download_file(asset, path)
        result.update(sha256=digest, action=action, **inspect_parquet(path, asset))
        result.update(status="verified", verified_at=now())
    except Exception as exc:
        result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
    return result


def write_summary(manifest, path):
    good = [x for x in manifest["files"] if x.get("status") == "verified"]
    published_hashes = sum(str(x.get("expected_digest", "")).startswith("sha256:") for x in good)
    lines = ["# Basketball bulk download status", "", f"Updated: {manifest['updated_at']}", "",
             f"Requested season-ending years: {manifest['start_season']}–{manifest['end_season']}. The latest season may be incomplete.", "",
             f"Verified files: **{len(good)}/{len(manifest['files'])}**. Bytes: **{sum(x['expected_bytes'] for x in good):,}**.", "",
             f"Published SHA-256 checksums matched for {published_hashes} files. The other {len(good) - published_hashes} files had no published SHA-256; local hashes were recorded alongside size and Parquet checks.", "",
             "| Dataset | Files | Rows | Sum of season game counts |", "| --- | ---: | ---: | ---: |"]
    for name in manifest["datasets"]:
        subset = [x for x in good if x["dataset"] == name]
        lines.append(f"| {name} | {len(subset)} | {sum(x['rows'] for x in subset):,} | {sum(x['games'] for x in subset):,} |")
    lines += ["", "Game counts overlap across datasets and must not be added across rows. Verification checks bytes, hashes when published, Parquet structure, required columns, and row/game counts; it does not validate event accuracy or possession boundaries.", "",
              "Provider-derived NCAA schedules and team boxes share the PBP lineage; use ESPN and school sources for additional checks. ESPN schedules can contain future games. Season labels use ending years.", "",
              "Files and manifests: `college_basketball/data/bulk/` (ignored by Git). Files are unmodified upstream datasets, with separate folders for each dataset and asset version.", "",
              "Source: [SportsDataverse releases](https://github.com/sportsdataverse/sportsdataverse-data/releases); [NCAA-derived pipeline](https://github.com/sportsdataverse/ncaa-mbb-hoops-data); [ESPN-derived pipeline](https://github.com/sportsdataverse/hoopR-mbb-data). The source repositories declare CC BY 4.0; preserve attribution and upstream provenance."]
    failures = [x for x in manifest["files"] if x.get("status") == "failed"]
    if failures:
        lines += ["", "## Failed files", ""] + [f"- {x['dataset']} {x['season']}: {x['error']}" for x in failures]
    temporary = path.with_suffix(".md.tmp")
    temporary.write_text("\n".join(lines) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-season", type=int, default=2010)
    today = datetime.now(timezone.utc)
    parser.add_argument("--end-season", type=int, default=today.year + (today.month >= 10))
    parser.add_argument("--datasets", nargs="+", choices=DATASETS, default=list(DATASETS))
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    if args.start_season > args.end_season:
        parser.error("start season must not exceed end season")
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / "download.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Another download is running")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        metadata = DATA / "inventories" / stamp
        metadata.mkdir(parents=True)
        assets = []
        for dataset in dict.fromkeys(args.datasets):
            assets.extend(inventory(dataset, args.start_season, args.end_season, metadata))
        total = sum(a["expected_bytes"] for a in assets)
        print(f"Inventory: {len(assets)} files, {total / 1e9:.3f} GB", flush=True)
        atomic_json(metadata / "plan.json", assets)
        if args.plan_only:
            return
        needed = sum(a["expected_bytes"] for a in assets if not (
            DATA / "sources" / a["dataset"] / str(a["asset_id"]) / a["name"]).exists())
        if shutil.disk_usage(DATA).free < needed + 2 * 1024 ** 3:
            raise RuntimeError("Insufficient free disk space including a 2 GiB reserve")
        manifest = {"started_at": now(), "updated_at": now(), "start_season": args.start_season,
                    "end_season": args.end_season, "datasets": list(dict.fromkeys(args.datasets)),
                    "inventory_path": str(metadata.relative_to(ROOT)),
                    "files": [{**a, "status": "pending"} for a in assets]}
        def checkpoint():
            manifest["updated_at"] = now()
            atomic_json(DATA / "manifest.json", manifest)
            atomic_json(metadata / "manifest.json", manifest)
        checkpoint()
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(acquire, a): i for i, a in enumerate(assets)}
            for number, future in enumerate(concurrent.futures.as_completed(jobs), 1):
                result = future.result()
                manifest["files"][jobs[future]] = result
                checkpoint()
                print(f"[{number}/{len(assets)}] {result['dataset']} {result['season']}: "
                      f"{result['status']} {result.get('rows', '')} {result.get('error', '')}", flush=True)
        write_summary(manifest, Path(__file__).parent / "download_status.md")
        if any(x["status"] != "verified" for x in manifest["files"]):
            raise SystemExit("Some files failed; inspect manifest and rerun after resolving errors")


if __name__ == "__main__":
    main()
