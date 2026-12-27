"""
Tests for the BfS adapter (app/adapters/bfs.py).

Uses the fixture fixtures/bfs_odl_latest.json — no live network calls.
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
    """Reads the BfS fixture as JSON text (simulates an HTTP response)."""
    path = fixtures_dir / "bfs_odl_latest.json"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def features(adapter, raw_fixture):
    """Parsed features from the fixture."""
    return adapter.parse(raw_fixture)


def test_parse_returns_features(adapter, features):
    """parse() returns at least one feature."""
    assert len(features) > 0


def test_parse_returns_list_of_dicts(features):
    """parse() returns a list of dicts."""
    assert isinstance(features, list)
    assert all(isinstance(f, dict) for f in features)


def test_normalize_first_feature(adapter, features):
    """normalize() maps the first feature correctly."""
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
    """station_id is None (BfS field 'id' is a string like 'DEZ0687')."""
    result = adapter.normalize(features[0])
    assert result.station_id is None


def test_validate_positive_keeps_raw_ok(adapter, features):
    """validate() leaves a positive measurement at raw_ok."""
    result = adapter.normalize(features[0])
    validated = adapter.validate(result)
    assert validated.qualitaetsflag == "raw_ok"


def test_validate_negative_sets_rejected(adapter):
    """validate() sets rejected_negative for a negative value."""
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
    """normalize() uses the fallback 'µSv/h' if unit is missing."""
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
    """normalize() uses start_measure if end_measure is missing."""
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


# --- float crash safety ---

def test_normalize_missing_value_no_crash(adapter):
    """normalize() does not crash if 'value' is missing — returns stale."""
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
    """normalize() does not crash if value=None."""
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
    """normalize() does not crash on a non-numeric value such as 'n/a'."""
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


# --- validate() TZ-naive and empty timestamp ---

def test_validate_naive_timestamp_no_crash(adapter):
    """validate() does not crash on a TZ-naive timestamp — treats it as UTC."""
    fake_feature = {
        "type": "Feature",
        "properties": {
            "id": "DEZ3333",
            "value": 0.12,
            "unit": "µSv/h",
            "end_measure": "2026-12-04T11:00:00",  # no offset → naive
        },
    }
    normalized = adapter.normalize(fake_feature)
    validated = adapter.validate(normalized)
    # Must not crash; result is raw_ok or rejected_future_ts
    assert validated.qualitaetsflag in ("raw_ok", "rejected_future_ts")


def test_validate_empty_timestamp_sets_stale(adapter):
    """validate() sets stale for an empty timestamp."""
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
