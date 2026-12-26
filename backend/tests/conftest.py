"""
pytest-Fixtures fuer RadiationAtlas-Tests.

Lädt Fixture-Dateien aus dem Projektverzeichnis (fixtures/).
Keine Live-DB noetig — Unit-Tests gegen Fixtures.
"""

import json
import os
from pathlib import Path

import pytest

# Pfad zum Projekt-Root (zwei Ebenen ueber backend/)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    """Pfad zum fixtures/-Verzeichnis."""
    return FIXTURES_DIR


@pytest.fixture
def bfs_odl_json() -> dict:
    """BfS ODL GeoJSON-Antwort (fixtures/bfs_odl_latest.json)."""
    path = FIXTURES_DIR / "bfs_odl_latest.json"
    if not path.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def stuk_radiation_xml() -> str:
    """STUK/FMI XML-Antwort (fixtures/stuk_radiation_simple.xml)."""
    path = FIXTURES_DIR / "stuk_radiation_simple.xml"
    if not path.exists():
        pytest.skip("fixtures/stuk_radiation_simple.xml nicht gefunden")
    with open(path, encoding="utf-8") as f:
        return f.read()
