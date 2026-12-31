"""Read-only source access and reproducible derived-output bookkeeping."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def timestamp(value):
    t = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("A timestamp with an explicit time zone is required")
    return t.astimezone(timezone.utc)


def encoded(value):
    return json.dumps(value, sort_keys=True, default=str, allow_nan=False, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str, allow_nan=False) + "\n")
    temporary.replace(path)


def attach(c, path, alias):
    if not alias.isidentifier():
        raise ValueError("Invalid database alias")
    path = Path(path).resolve(strict=True)
    escaped = str(path).replace("'", "''")
    c.execute(f"ATTACH '{escaped}' AS {alias} (READ_ONLY)")


def rows(c, sql, params=None):
    result = c.execute(sql, params or [])
    names = [x[0] for x in result.description]
    return [dict(zip(names, row)) for row in result.fetchall()]


def prepare_output(path, fingerprint):
    path = Path(path)
    marker = path / "inputs.json"
    if marker.exists():
        if json.loads(marker.read_text()) != json.loads(encoded(fingerprint)):
            raise ValueError("Inputs or tooling changed; use a new output directory")
    else:
        if path.exists() and any(path.iterdir()):
            raise ValueError("Refusing to reuse a nonempty output directory without its input manifest")
        path.mkdir(parents=True, exist_ok=True)
        write_json(marker, fingerprint)
    return path
