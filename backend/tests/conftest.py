"""
pytest fixtures for RadiationAtlas tests.

Loads fixture files from the project directory (fixtures/).
No live DB needed — unit tests against fixtures.
"""

import json
import os
from pathlib import Path

import pytest

# Path to the project root (two levels above backend/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    """Path to the fixtures/ directory."""
    return FIXTURES_DIR


@pytest.fixture
def bfs_odl_json() -> dict:
    """BfS ODL GeoJSON response (fixtures/bfs_odl_latest.json)."""
    path = FIXTURES_DIR / "bfs_odl_latest.json"
    if not path.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def stuk_radiation_xml() -> str:
    """STUK/FMI XML response (fixtures/stuk_radiation_simple.xml)."""
    path = FIXTURES_DIR / "stuk_radiation_simple.xml"
    if not path.exists():
        pytest.skip("fixtures/stuk_radiation_simple.xml nicht gefunden")
    with open(path, encoding="utf-8") as f:
        return f.read()
