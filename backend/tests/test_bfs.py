"""
Tests fuer den BfS-Adapter (app/adapters/bfs.py).

Nutzt die Fixture fixtures/bfs_odl_latest.json — keine Live-Netzwerkaufrufe.
"""

import json

import pytest

from app.adapters.bfs import BfsAdapter
from app.schemas.measurement import MeasurementCreate


@pytest.fixture
def adapter() -> BfsAdapter:
    return BfsAdapter()


@pytest.fixture
def raw_fixture(fixtures_dir) -> str:
    """Liest die BfS-Fixture als JSON-Text (simuliert HTTP-Antwort)."""
    path = fixtures_dir / "bfs_odl_latest.json"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def features(adapter, raw_fixture):
    """Geparste Features aus der Fixture."""
    return adapter.parse(raw_fixture)


def test_parse_returns_features(adapter, features):
    """parse() liefert mindestens ein Feature."""
    assert len(features) > 0


def test_parse_returns_list_of_dicts(features):
    """parse() liefert Liste von Dicts."""
    assert isinstance(features, list)
    assert all(isinstance(f, dict) for f in features)


def test_normalize_first_feature(adapter, features):
    """normalize() mappt erstes Feature korrekt."""
    feature = features[0]
    props = feature["properties"]
    result = adapter.normalize(feature)

    assert isinstance(result, MeasurementCreate)
    assert result.rohwert == float(props["value"])
    assert result.wert_usvh == float(props["value"])
    assert result.qualitaetsflag == "raw_ok"
    assert result.source_id == "bfs_odl"
    assert result.roheinheit == props["unit"]
    assert result.messgroesse == "Gamma-Ortsdosisleistung (1h-Mittel)"
    assert result.zeitstempel == props["end_measure"]


def test_normalize_station_id_is_none(adapter, features):
    """station_id ist None (BfS-Feld 'id' ist String wie 'DEZ0687')."""
    result = adapter.normalize(features[0])
    assert result.station_id is None


def test_validate_positive_keeps_raw_ok(adapter, features):
    """validate() laesst positive Messung auf raw_ok."""
    result = adapter.normalize(features[0])
    validated = adapter.validate(result)
    assert validated.qualitaetsflag == "raw_ok"


def test_validate_negative_sets_rejected(adapter):
    """validate() setzt rejected_negative bei negativem Wert."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ9999",
            "value": -0.5,
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00Z",
        },
    }
    normalized = adapter.normalize(fake_feature)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "rejected_negative"


def test_normalize_fallback_unit(adapter):
    """normalize() nutzt Fallback 'µSv/h' wenn unit fehlt."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ8888",
            "value": 0.12,
            "end_measure": "2026-12-04T11:00:00Z",
        },
    }
    result = adapter.normalize(fake_feature)
    assert result.roheinheit == "µSv/h"


def test_normalize_fallback_timestamp(adapter):
    """normalize() nutzt start_measure wenn end_measure fehlt."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ7777",
            "value": 0.09,
            "unit": "µSv/h",
            "start_measure": "2026-12-04T10:00:00Z",
        },
    }
    result = adapter.normalize(fake_feature)
    assert result.zeitstempel == "2026-12-04T10:00:00Z"


# --- float-Crash-Sicherheit ---

def test_normalize_missing_value_no_crash(adapter):
    """normalize() crasht nicht wenn 'value' fehlt — liefert stale."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ6666",
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00Z",
        },
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


def test_normalize_none_value_no_crash(adapter):
    """normalize() crasht nicht wenn value=None."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ5555",
            "value": None,
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00Z",
        },
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


def test_normalize_non_numeric_value_no_crash(adapter):
    """normalize() crasht nicht bei nicht-numerischem value wie 'n/a'."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ4444",
            "value": "n/a",
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00Z",
        },
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


# --- validate() TZ-naiv und leerer Zeitstempel ---

def test_validate_naive_timestamp_no_crash(adapter):
    """validate() crasht nicht bei TZ-naivem Zeitstempel — behandelt als UTC."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ3333",
            "value": 0.12,
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00",  # kein Offset → naive
        },
    }
    normalized = adapter.normalize(fake_feature)
    validated = adapter.validate(normalized)
    # Darf nicht crashen; Ergebnis ist raw_ok oder rejected_future_ts
    assert validated.qualitaetsflag in ("raw_ok", "rejected_future_ts")


def test_validate_empty_timestamp_sets_stale(adapter):
    """validate() setzt stale bei leerem Zeitstempel."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ2222",
            "value": 0.12,
            "unit": "µSv/h",
            "end_measure": "",
        },
    }
    normalized = adapter.normalize(fake_feature)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "stale"
