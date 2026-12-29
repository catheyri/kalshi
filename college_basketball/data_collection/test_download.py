"""Offline checks for interrupted transfers and invalid upstream responses."""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb

import download


class Response(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {}


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "sample.parquet"
        self.body = b"PAR1test payloadPAR1"
        self.asset = {
            "url": "https://example.invalid/sample.parquet",
            "expected_bytes": len(self.body),
            "expected_digest": "sha256:" + hashlib.sha256(self.body).hexdigest(),
        }

    def test_valid_partial_transfer_resumes(self):
        self.path.with_suffix(".parquet.part").write_bytes(self.body[:7])
        reply = Response(self.body[7:], 206, {"Content-Range": f"bytes 7-{len(self.body)-1}/{len(self.body)}"})
        with patch.object(download, "request", return_value=reply) as call:
            download.download_file(self.asset, self.path)
        self.assertEqual(call.call_args.args[1], {"Range": "bytes=7-"})
        self.assertEqual(self.path.read_bytes(), self.body)

    def test_server_ignoring_range_restarts_file(self):
        self.path.with_suffix(".parquet.part").write_bytes(self.body[:7])
        with patch.object(download, "request", return_value=Response(self.body)):
            download.download_file(self.asset, self.path)
        self.assertEqual(self.path.read_bytes(), self.body)

    def test_bad_checksum_never_publishes_final_filename(self):
        damaged = self.body.replace(b"test", b"bad!")
        with patch.object(download, "request", return_value=Response(damaged)):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                download.download_file(self.asset, self.path)
        self.assertFalse(self.path.exists())

    def test_wrong_range_never_appends(self):
        part = self.path.with_suffix(".parquet.part")
        part.write_bytes(self.body[:7])
        with patch.object(download, "request", return_value=Response(self.body[7:], 206, {"Content-Range": "bytes 8-18/19"})):
            with self.assertRaisesRegex(ValueError, "Content-Range"):
                download.download_file(self.asset, self.path)
        self.assertEqual(part.read_bytes(), self.body[:7])
        self.assertFalse(self.path.exists())

    def test_incomplete_response_is_retained_for_resume(self):
        with patch.object(download, "request", side_effect=lambda *args: Response(self.body[:7])), patch.object(download.time, "sleep"):
            with self.assertRaisesRegex(OSError, "Incomplete"):
                download.download_file(self.asset, self.path)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.path.with_suffix(".parquet.part").read_bytes(), self.body[:7])

    def test_cached_file_is_checked_without_network(self):
        self.path.write_bytes(self.body)
        with patch.object(download, "request") as call:
            _, action = download.download_file(self.asset, self.path)
        call.assert_not_called()
        self.assertEqual(action, "cached")

    def test_wrong_season_is_rejected(self):
        with duckdb.connect() as c:
            c.sql("select 123 as game_id,2024 as season").write_parquet(str(self.path))
        with self.assertRaisesRegex(ValueError, "Unexpected season"):
            download.inspect_parquet(self.path, {"dataset": "espn_team_box", "season": 2025})


if __name__ == "__main__":
    unittest.main()
