import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import evaluate_v3_2


class ReferenceInputIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.here = self.root / 'possession'
        self.here.mkdir()
        self.cache = self.root / 'data/penalty_review/espn_summaries_v3_2'
        self.cache.mkdir(parents=True)
        self.selection = self.here / 'selection_v3_2.json'
        self.selection.write_text('{"fixture":true}')
        self.fetcher = self.here / 'fetch_reference_summaries.py'
        self.fetcher.write_text('# fixed source-selection policy\n')
        self.cached = self.cache / 'example.json'
        self.cached.write_text('{"reference":"original"}')
        sources = []
        for season in [2024, 2025, 2026]:
            for dataset in ['ncaa_pbp', 'espn_team_box']:
                path = self.root / f'{dataset}_{season}.parquet'
                path.write_bytes(f'{dataset}/{season}'.encode())
                sources.append({'path': str(path.relative_to(self.root)), 'sha256': self.sha(path),
                                'dataset': dataset, 'season': season})
        bulk = self.root / 'data/bulk/manifest.json'
        bulk.parent.mkdir(parents=True)
        bulk.write_text(json.dumps({'files': sources}))
        self.manifest = self.here / 'reference_inputs_v3_2_evaluation.json'
        self.inventory = {
            'version': 1, 'policy': 'raw_ncaa_box_stat_disagreement_v2',
            'include_holdout': True, 'selection_uses_reconstruction': False,
            'fetched_before_holdout_outcome_inspection': True,
            'selection_path': 'possession/selection_v3_2.json', 'selection_sha256': self.sha(self.selection),
            'fetcher_sha256': self.sha(self.fetcher), 'source_inputs': sources,
            'cache_directory': 'data/penalty_review/espn_summaries_v3_2',
            'files': [{'path': str(self.cached.relative_to(self.root)),
                       'bytes': self.cached.stat().st_size, 'sha256': self.sha(self.cached)}],
        }
        self.save_manifest()
        patched = patch.multiple(evaluate_v3_2, ROOT=self.root, HERE=self.here,
                                 SELECTION=self.selection, REFERENCE_MANIFEST=self.manifest)
        patched.start()
        self.addCleanup(patched.stop)

    @staticmethod
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def save_manifest(self):
        self.manifest.write_text(json.dumps(self.inventory))

    def test_verifies_inventory_without_reading_reference_outcomes(self):
        self.assertEqual(evaluate_v3_2.reference_input_hash(), self.sha(self.manifest))

    def test_changed_reference_bytes_are_rejected_even_at_same_size(self):
        self.cached.write_text('{"reference":"modified"}')
        with self.assertRaisesRegex(ValueError, 'contents changed'):
            evaluate_v3_2.reference_input_hash()

    def test_added_and_removed_cache_files_are_rejected(self):
        extra = self.cache / 'another.meta.json'
        extra.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            evaluate_v3_2.reference_input_hash()
        extra.unlink()
        self.cached.unlink()
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            evaluate_v3_2.reference_input_hash()

    def test_changed_selection_or_fetch_policy_is_rejected(self):
        for path, message in [(self.selection, 'different game selection'),
                              (self.fetcher, 'fetch policy changed')]:
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            with self.assertRaisesRegex(ValueError, message):
                evaluate_v3_2.reference_input_hash()
            path.write_bytes(original)

    def test_source_file_tampering_and_source_manifest_drift_are_rejected(self):
        entry = self.inventory['source_inputs'][0]
        source = self.root / entry['path']
        original = source.read_bytes()
        source.write_bytes(original + b' ')
        with self.assertRaisesRegex(ValueError, 'source input changed'):
            evaluate_v3_2.reference_input_hash()
        source.write_bytes(original)
        entry['sha256'] = '0' * 64
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, 'different source inputs'):
            evaluate_v3_2.reference_input_hash()


class EvaluationRunIntegrityTests(unittest.TestCase):
    def test_unchanged_run_is_accepted(self):
        frozen = {'engine_sha256': 'same', 'reference_inputs_sha256': 'same'}
        with patch.object(evaluate_v3_2, 'state_hashes', return_value=dict(frozen)):
            evaluate_v3_2.verify_unchanged(frozen)

    def test_changed_bundle_or_input_refuses_final_report(self):
        frozen = {'engine_sha256': 'same', 'reference_inputs_sha256': 'same'}
        for field in frozen:
            with self.subTest(field=field):
                changed = {**frozen, field: 'changed'}
                with patch.object(evaluate_v3_2, 'state_hashes', return_value=changed):
                    with self.assertRaisesRegex(ValueError, 'changed during evaluation'):
                        evaluate_v3_2.verify_unchanged(frozen)


if __name__ == '__main__':
    unittest.main()
