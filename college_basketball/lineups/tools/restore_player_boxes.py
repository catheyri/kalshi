"""Restore the pinned player-box files, preserving the frozen manifest and engine."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

LINEUPS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LINEUPS))
from fetch_player_boxes import ROOT, download


def restore(asset):
    # Never accept updated upstream bytes under an old manifest, even if its
    # original metadata did not include a digest.
    pinned = {**asset, "expected_digest": "sha256:" + asset["sha256"]}
    digest, action = download.download_file(pinned, ROOT / asset["path"])
    assert digest == asset["sha256"]
    return {"season": asset["season"], "action": action, "sha256": digest}


def main():
    manifest = json.loads((LINEUPS / "player_box_manifest.json").read_text())
    with ThreadPoolExecutor(max_workers=3) as pool:
        print(json.dumps(list(pool.map(restore, manifest["files"])), indent=2))


if __name__ == "__main__":
    main()
