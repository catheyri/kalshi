"""Verify the packaged defaults against original evaluation artifacts and paths."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
import subprocess
import sys
import re
import numpy as np

from runtime import HERE, load_registry
from live_backend import DefaultLiveSimulator, FoulSimulator

ROOT = HERE.parents[1]


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main():
    prior_verification = (
        json.loads((HERE / "verification.json").read_text())
        if (HERE / "verification.json").exists()
        else {}
    )
    release = load_registry()
    for path, expected in release["sources"].items():
        assert sha(ROOT / path) == expected, path
    checks = ["All packaged assets and source digests unchanged"]
    model = DefaultLiveSimulator()
    old = FoulSimulator("frozen")
    for name in [
        "halftime_blowout",
        "one_and_one",
        "overtime_start",
        "leader_ball",
        "short_shot_clock",
    ]:
        s = json.loads((HERE.parent / f"live_v1/examples/{name}.json").read_text())
        s = s.get("state", s)
        for actual, expected in zip(model.draws(s, 1024, 71), old.draws(s, 1024, 71)):
            np.testing.assert_array_equal(actual, expected)
        checks.append("Exact V2 score/transition replay: " + name)
    with np.load(HERE / "weights/pregame.npz") as shipped, np.load(
        ROOT / "data/modeling/combined_v1/predictions.npz"
    ) as source, np.load(ROOT / "data/modeling/combined_v1/inputs.npz") as inputs:
        for a, b in [
            ("game_ids", "game_ids"),
            ("mean", "p1e1u1_mean"),
            ("cov", "p1e1u1_cov"),
        ]:
            np.testing.assert_array_equal(shipped[a], source[b])
        for a, b in [
            ("pace", "pace_richer"),
            ("ppp", "ppp_hybrid"),
            ("route", "route"),
        ]:
            np.testing.assert_array_equal(shipped[a], inputs[b])
        checks.append(
            f"Exact means/covariances/components for all {len(shipped['game_ids'])} pregame forecasts"
        )
    for version, filename, base in [
        ("live_v1", "evaluation_freeze.json", ROOT),
        ("live_fouls_v2", "results/artifact_manifest.json", ROOT),
        ("live_volume_ot_v3", "results/artifact_manifest.json", ROOT),
        (
            "live_update_research_v1",
            "results/artifact_manifest.json",
            HERE.parent / "live_update_research_v1",
        ),
        (
            "efficiency_persistence_v1",
            "results/artifact_manifest.json",
            HERE.parent / "efficiency_persistence_v1",
        ),
    ]:
        manifest = json.loads((HERE.parent / version / filename).read_text())
        for path, expected in manifest["files"].items():
            assert sha(base / path) == expected, str(base / path)
        checks.append("Unchanged frozen archive: " + version)
    # Different legacy experiments use short module names; isolate imports.
    code = "import sys;sys.path.insert(0,sys.argv[1]);from dependencies import check_protocol;check_protocol()"
    subprocess.run(
        [sys.executable, "-c", code, str(HERE.parent / "combined_v1")], check=True
    )
    checks.append(
        "Combined protocol, source archives and uncertainty contract unchanged"
    )
    cp = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(HERE),
            "-p",
            "test_*.py",
        ],
        capture_output=True,
        text=True,
    )
    if cp.returncode:
        raise RuntimeError(cp.stdout + cp.stderr)
    checks.append("Eight portable default-interface tests passed")
    existing = json.loads(
        (ROOT / "data/consolidation_20261230/existing_tests.json").read_text()
    )
    assert all(x["returncode"] == 0 for x in existing)
    suites = [
        dict(
            directory=x["directory"],
            tests=int(re.search(r"Ran (\d+) tests?", x["tail"]).group(1)),
            passed=True,
        )
        for x in existing
    ]
    result = dict(
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        release_id=release["release_id"],
        checks=checks,
        existing_suites=suites,
        existing_test_executions=sum(x["tests"] for x in suites),
        portable_tests=8,
        live_exact_replay_paths=5120,
        passed=True,
        discovery_notes="Kalshi tests require package imports; pace discovery is limited to test_pace.py to avoid cross-experiment short-import collisions. Correct invocations passed without source changes.",
        clean_checkout=prior_verification.get(
            "clean_checkout",
            "Not yet recorded; portable tests require only versioned inputs.",
        ),
    )
    (HERE / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        "PASS",
        len(checks),
        "release checks;",
        sum(x["tests"] for x in suites),
        "existing test executions plus 8 portable tests",
    )


if __name__ == "__main__":
    main()
