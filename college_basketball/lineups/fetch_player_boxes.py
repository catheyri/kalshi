"""Collect independently sourced ESPN player boxes without changing pace inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import importlib.util, json
from pathlib import Path
import urllib.request
import duckdb

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).parent
RELEASE = "https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases/tags/espn_mens_college_basketball_player_boxscores"
spec = importlib.util.spec_from_file_location(
    "basketball_download", ROOT / "data_collection/download.py"
)
download = importlib.util.module_from_spec(spec)
spec.loader.exec_module(download)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, default=HERE / "player_box_manifest.json")
    args = ap.parse_args()
    if args.manifest.exists():
        manifest = json.loads(args.manifest.read_text())
        for f in manifest["files"]:
            assert download.sha256(ROOT / f["path"]) == f["sha256"]
        print("Verified existing immutable player-box inventory")
        return
    with download.request(RELEASE) as response:
        release = json.load(response)
    dest = ROOT / "data/player_box"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "release_metadata.json").write_text(json.dumps(release, indent=2) + "\n")
    assets = []
    for year in [2024, 2025, 2026]:
        matches = [
            a for a in release["assets"] if a["name"] == f"player_box_{year}.parquet"
        ]
        if len(matches) != 1:
            raise ValueError("Missing or duplicate player-box asset")
        a = matches[0]
        assets.append(
            {
                "season": year,
                "name": a["name"],
                "asset_id": a["id"],
                "url": a["browser_download_url"],
                "expected_bytes": a["size"],
                "expected_digest": a.get("digest"),
                "upstream_updated_at": a["updated_at"],
            }
        )

    def acquire(a):
        path = dest / "sources" / str(a["asset_id"]) / a["name"]
        digest, action = download.download_file(a, path)
        c = duckdb.connect()
        relation = c.read_parquet(str(path))
        relation.create_view("boxes")
        fields = relation.columns
        count, games = c.execute(
            "select count(*),count(distinct game_id) from boxes"
        ).fetchone()
        c.close()
        return {
            **a,
            "path": str(path.relative_to(ROOT)),
            "sha256": digest,
            "action": action,
            "rows": count,
            "games": games,
            "columns": fields,
        }

    with ThreadPoolExecutor(max_workers=3) as pool:
        files = list(pool.map(acquire, assets))
    manifest = {
        "source": "SportsDataverse distribution of ESPN player box scores",
        "release_url": release["html_url"],
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "files": files,
        "independence_limit": "Player boxes are separate measurements from reconstructed minutes, but can share original scorer errors with PBP. Minutes are used for validation, never to select a lineup.",
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    with args.manifest.open("x") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(
        json.dumps(
            {
                "files": [
                    {k: f[k] for k in ["season", "rows", "games", "path"]}
                    for f in files
                ]
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
