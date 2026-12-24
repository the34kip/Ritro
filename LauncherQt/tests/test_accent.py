"""Tests for accent normalisation shared by config and theme."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ritro_launcher import config  # noqa: E402


def test_normalize_accent():
    assert config.normalize_accent("#abc") == "#AABBCC"
    assert config.normalize_accent("EAEAEA") == "#EAEAEA"
    assert config.normalize_accent("not-a-color") == "#EAEAEA"
    assert config.parse_hex("#4da3ff") == (0x4D, 0xA3, 0xFF)
