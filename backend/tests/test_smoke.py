"""
Basic tests: import check and fixture availability.
No live DB — only unit tests against fixtures.
"""

import json
from pathlib import Path


def test_import_base_adapter():
    """BaseAdapter is importable and has the expected pipeline."""
    from app.adapters.base import BaseAdapter

    assert hasattr(BaseAdapter, "fetch")
    assert hasattr(BaseAdapter, "parse")
    assert hasattr(BaseAdapter, "normalize")
    assert hasattr(BaseAdapter, "validate")
    assert hasattr(BaseAdapter, "run")


def test_import_app():
    """FastAPI app can be instantiated."""
    from app.main import app

    assert app.title == "RadiationAtlas API"


def test_fixtures_bfs_exists(fixtures_dir: Path):
    """BfS fixture exists and is valid JSON."""
    path = fixtures_dir / "bfs_odl_latest.json"
    assert path.exists()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    assert data["type"] == "FeatureCollection"
    assert data["totalFeatures"] > 0
    assert len(data["features"]) > 0


def test_fixtures_stuk_exists(fixtures_dir: Path):
    """STUK/FMI fixture exists and contains XML."""
    path = fixtures_dir / "stuk_radiation_simple.xml"
    assert path.exists()
    content = path.read_text(encoding="utf-8")
    assert "BsWfs:BsWfsElement" in content
    assert "DR_PT10M_avg" in content


def test_bfs_fixture_structure(bfs_odl_json):
    """BfS FeatureCollection has the expected fields."""
    feature = bfs_odl_json["features"][0]
    props = feature["properties"]
    assert "value" in props
    assert "unit" in props
    assert props["unit"] == "µSv/h"
    assert "name" in props
    assert "id" in props


def test_stuk_fixture_structure(stuk_radiation_xml):
    """STUK XML has the expected elements."""
    assert "gml:pos" in stuk_radiation_xml
    assert "BsWfs:ParameterValue" in stuk_radiation_xml


def test_qualitaetsflag_values():
    """The 9 qualitaetsflag values are defined in the SQL migration script."""
    migration_path = (
        Path(__file__).resolve().parent.parent
        / "migrations"
        / "versions"
        / "0001_initial.sql"
    )
    assert migration_path.exists()
    content = migration_path.read_text(encoding="utf-8")
    expected_flags = [
        "raw_ok",
        "converted_from_nSvh",
        "converted_from_nGyh",
        "cpm_relative",
        "rejected_negative",
        "rejected_zero_coord",
        "rejected_future_ts",
        "rejected_outlier",
        "stale",
    ]
    for flag in expected_flags:
        assert flag in content, f"qualitaetsflag '{flag}' fehlt in 0001_initial.sql"


def test_duplicate_typ_values():
    """The 3 duplicate_links.typ values are defined in the SQL migration script."""
    migration_path = (
        Path(__file__).resolve().parent.parent
        / "migrations"
        / "versions"
        / "0001_initial.sql"
    )
    content = migration_path.read_text(encoding="utf-8")
    for typ in ["gleicher_ort", "werte_ueberlappend", "koordinaten_nah"]:
        assert typ in content, f"duplicate_links.typ '{typ}' fehlt in 0001_initial.sql"
