"""Shared by the test modules that run compiled payloads: skip them if the payloads or unicorn are missing."""
import os
from pathlib import Path

import pytest

PAYLOAD = Path(__file__).resolve().parent.parent.parent / 'payload'
NAMES = ('spiid', 'spistat', 'spiread', 'spiwrite')


def require():
    """Skip the calling module without `make -C payload` and unicorn; fail instead if SIM_REQUIRED=1 (set in CI)."""
    missing = [n for n in NAMES if not (PAYLOAD / (n + '.bin')).exists()]
    try:
        import player_sim  # noqa: F401
    except ImportError:
        missing.append('unicorn')
    if missing and os.environ.get('SIM_REQUIRED') == '1':
        raise RuntimeError('missing: %s' % missing)
    if missing:
        pytest.skip('needs `make -C payload` and unicorn', allow_module_level=True)
