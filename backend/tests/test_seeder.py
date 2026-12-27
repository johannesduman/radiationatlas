"""
Tests for the sources seeder.

Only checks the pure logic (YAML loading + dict→ORM mapping) — no PostGIS,
no session. The DB upsert needs PostGIS.
"""

from datetime import date
from pathlib import Path

import pytest

from app.ingest.seeder import (
    DEFAULT_YAML_PATH,
    load_sources_yaml,
    source_dict_to_orm,
)


# ---------------------------------------------------------------------------
# load_sources_yaml
# ---------------------------------------------------------------------------

def test_laden_liest_echte_sources_yaml():
    """The real sources.yaml in the project loads and yields a list."""
    if not DEFAULT_YAML_PATH.exists():
        pytest.skip("sources/sources.yaml nicht gefunden")
    sources = load_sources_yaml()
    assert isinstance(sources, list)
    assert len(sources) > 0
    # Minimum fields per entry
    for s in sources:
        assert "id" in s
        assert "typ" in s


def test_laden_fehlende_datei_wirft():
    with pytest.raises(FileNotFoundError):
        load_sources_yaml("/gibt/es/nicht.yaml")


def test_laden_falscher_aufbau_wirft(tmp_path):
    p = tmp_path / "leer.yaml"
    p.write_text("kein_sources_key: true\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_sources_yaml(p)


# ---------------------------------------------------------------------------
# source_dict_to_orm
# ---------------------------------------------------------------------------

def test_dict_zu_orm_vollstaendig():
    d = {
        "id": "bfs_odl",
        "name": "BfS ODL",
        "land": "DE",
        "betreiber": "BfS",
        "typ": "amtlich",
        "endpoint": "https://example/bfs",
        "format": "WFS",
        "einheit": "µSv/h",
        "status": "aktiv",
        "letzter_prueftermin": "2026-12-04",
        "stationen_ca": 1700,
    }
    src = source_dict_to_orm(d)
    assert src.id == "bfs_odl"
    assert src.name == "BfS ODL"
    assert src.land == "DE"
    assert src.typ == "amtlich"
    assert src.quellentyp == "amtlich"  # Redundancy: both from yaml.typ
    assert src.endpoint == "https://example/bfs"
    assert src.stationen_ca == 1700
    assert src.letzter_prueftermin == date(2026, 12, 4)
    assert src.status == "aktiv"


def test_dict_zu_orm_typ_gleich_quellentyp_fuer_buergernetz():
    """Citizen network source sets typ AND quellentyp correctly (CHECK-compliant)."""
    d = {"id": "safecast", "name": "Safecast", "land": "weltweit",
         "typ": "Buergernetz", "endpoint": "https://x", "format": "JSON",
         "einheit": "cpm", "status": "aktiv"}
    src = source_dict_to_orm(d)
    assert src.typ == "Buergernetz"
    assert src.quellentyp == "Buergernetz"


def test_dict_zu_orm_letzter_prueftermin_none_wenn_fehlt():
    d = {"id": "x", "typ": "amtlich"}
    src = source_dict_to_orm(d)
    assert src.letzter_prueftermin is None


def test_dict_zu_orm_letzter_prueftermin_ungueltig_none():
    d = {"id": "x", "typ": "amtlich", "letzter_prueftermin": "kaputt"}
    src = source_dict_to_orm(d)
    assert src.letzter_prueftermin is None


def test_dict_zu_orm_ohne_id_wirft():
    with pytest.raises(KeyError):
        source_dict_to_orm({"typ": "amtlich"})


def test_dict_zu_orm_ohne_typ_wirft():
    with pytest.raises(KeyError):
        source_dict_to_orm({"id": "x"})


def test_dict_zu_orm_optionale_felder_none():
    d = {"id": "x", "typ": "amtlich"}
    src = source_dict_to_orm(d)
    assert src.betreiber is None
    assert src.lizenz is None
    assert src.anfrage is None
