"""Isolated helpers and immutable dependencies for this variance-only study."""
import os
for variable in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS']:
    os.environ[variable] = '1'
import importlib.util
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent
ROOT = MODEL.parent
CYCLE = MODEL / 'research_cycle_v1'
sys.path.insert(0, str(CYCLE))
from common import sha, now, write, source_contract
from study07_joint import panel, product_moments
from distributions import scores, paired_score_interval

DATA = ROOT / 'data/modeling/joint_uncertainty_v1'
RESULTS = MODEL / 'results/joint_uncertainty_v1'
CONFIG = json.loads((HERE / 'config.json').read_text())


def load_efficiency_module():
    name = 'cbb_frozen_efficiency_for_uncertainty'
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, MODEL / 'efficiency/model.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def frozen_contract():
    original = source_contract()
    sources = json.loads((MODEL / 'efficiency/results/v0/run_manifest.json').read_text())['source_hashes']
    for name, digest in sources.items():
        if sha(MODEL / 'efficiency' / name) != digest:
            raise ValueError('Frozen efficiency source changed: ' + name)
    index = json.loads((CYCLE / 'ARTIFACT_INDEX.json').read_text())
    for relative, record in index['files'].items():
        if sha(ROOT / relative) != record['sha256']:
            raise ValueError('Frozen research-cycle artifact changed: ' + relative)
    return {'original_pace': original, 'efficiency_sources': sources,
            'research_cycle_index_sha256': sha(CYCLE / 'ARTIFACT_INDEX.json')}


def code_hashes():
    return {p.name: sha(p) for p in sorted(HERE.glob('*.py')) if not p.name.startswith('test_')}


def require_new(path):
    if Path(path).exists():
        raise ValueError('Refuse to overwrite ' + str(path))
