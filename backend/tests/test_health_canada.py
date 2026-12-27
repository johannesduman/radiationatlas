"""
Tests for the Health Canada adapter (app/adapters/health_canada.py).

Uses the fixture fixtures/canada_layer1.json — no live network calls.
The fixture contains 3 ESRI features with nSv/h values and EPSG:3978 geometry.
Lat/lon are extracted from location_name (WGS84).
"""

import pytest

from app.adapters.health_canada import HealthCanadaAdapter
from app.ingest.station_resolver import InMemoryStationResolver
from app.schemas.measurement import MeasurementCreate


@pytest.fixture
def adapter() -> HealthCanadaAdapter:
    return HealthCanadaAdapter()


@pytest.fixture
def raw_fixture(fixtures_dir) -> str:
    """Reads the Canada fixture as JSON text (simulates an HTTP response)."""
    path = fixtures_dir / "canada_layer1.json"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def features(adapter, raw_fixture):
    """Parsed features from the fixture."""
    return adapter.parse(raw_fixture)


# --- parse() ---


def test_parse_returns_three_features(adapter, features):
    """parse() returns 3 features from the fixture."""
    assert len(features) == 3


def test_parse_returns_list_of_dicts(features):
    """parse() returns a list of dicts."""
    assert isinstance(features, list)
    assert all(isinstance(f, dict) for f in features)


def test_parse_empty_on_invalid_json(adapter):
    """parse() returns an empty list for invalid JSON."""
    assert adapter.parse("{invalid") == []


def test_parse_empty_on_empty_string(adapter):
    """parse() returns an empty list for an empty string."""
    assert adapter.parse("") == []


# --- normalize() ---


def test_normalize_first_feature(adapter, features):
    """normalize() maps the first feature correctly: rohwert=29, wert_usvh=0.029."""
    feature = features[0]
    result = adapter.normalize(feature)

    assert isinstance(result, MeasurementCreate)
    assert result.rohwert == 29.0
    assert abs(result.wert_usvh - 0.029) < 1e-9
    assert result.qualitaetsflag == "converted_from_nSvh"
    assert result.source_id == "health_canada_fps"
    assert result.roheinheit == "nSv/h"
    assert result.messgroesse == "Gamma-Dosisleistung (Terrestrial Gamma)"
    assert result.station_key == "9000_1_45.1_-75.2"


def test_normalize_timestamp_is_iso_utc(adapter, features):
    """normalize() converts epoch ms to ISO UTC with a Z suffix."""
    feature = features[0]
    result = adapter.normalize(feature)

    # Timestamp must end with Z and be in ISO format
    assert result.zeitstempel.endswith("Z")
    assert "T" in result.zeitstempel


def test_normalize_second_feature(adapter, features):
    """normalize() maps the second feature: rohwert=44, wert_usvh=0.044."""
    feature = features[1]
    result = adapter.normalize(feature)

    assert result.rohwert == 44.0
    assert abs(result.wert_usvh - 0.044) < 1e-9
    assert result.station_key == "9000_2_46.3_-76.4"


def test_normalize_missing_value_no_crash(adapter):
    """normalize() does not crash if latest_value_nSvHr is missing — returns stale."""
    fake_feature = {
        "attributes": {
            "OBJECTID": 9999,
            "location_name": "1000_99_50.0_-100.0",
            "time": 1796231700000,
        }
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


def test_normalize_none_value_no_crash(adapter):
    """normalize() does not crash if latest_value_nSvHr=None."""
    fake_feature = {
        "attributes": {
            "OBJECTID": 9998,
            "location_name": "1000_98_50.0_-100.0",
            "latest_value_nSvHr": None,
            "time": 1796231700000,
        }
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


def test_normalize_non_numeric_value_no_crash(adapter):
    """normalize() does not crash on a non-numeric latest_value_nSvHr."""
    fake_feature = {
        "attributes": {
            "OBJECTID": 9997,
            "location_name": "1000_97_50.0_-100.0",
            "latest_value_nSvHr": "n/a",
            "time": 1796231700000,
        }
    }
    result = adapter.normalize(fake_feature)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


# --- extract_stations() ---


def test_extract_stations_returns_three(adapter, features):
    """extract_stations() returns 3 unique stations."""
    stations = adapter.extract_stations(features)
    assert len(stations) == 3


def test_extract_stations_coordinates(adapter, features):
    """extract_stations() extracts lat/lon correctly from location_name."""
    stations = adapter.extract_stations(features)

    # First station: 9000_1_45.1_-75.2
    st0 = stations[0]
    assert abs(st0.lat - 45.1) < 1e-4
    assert abs(st0.lon - (-75.2)) < 1e-4
    assert st0.station_key == "9000_1_45.1_-75.2"
    assert st0.source_id == "health_canada_fps"


def test_extract_stations_all_have_coords(adapter, features):
    """All extracted stations have valid coordinates."""
    stations = adapter.extract_stations(features)
    for st in stations:
        assert st.lat is not None
        assert st.lon is not None
        assert isinstance(st.lat, float)
        assert isinstance(st.lon, float)


def test_extract_stations_deduplication(adapter, features):
    """extract_stations() deduplicates by station_key."""
    # Fixture has 3 different stations — no duplicates.
    # Double the features artificially.
    doubled = features + features
    stations = adapter.extract_stations(doubled)
    assert len(stations) == 3


def test_extract_stations_skips_invalid_location_name(adapter):
    """extract_stations() skips features without valid coordinates."""
    bad_features = [
        {"attributes": {"location_name": "invalid_no_coords"}},
        {"attributes": {"location_name": ""}},
        {"attributes": {}},
    ]
    stations = adapter.extract_stations(bad_features)
    assert len(stations) == 0


# --- e2e with InMemoryStationResolver ---


@pytest.mark.asyncio
async def test_e2e_run_with_resolver(adapter, raw_fixture):
    """
    End-to-end test with InMemoryStationResolver.

    fetch() is overridden to return the fixture.
    After run(), station_id must be != None.
    """
    resolver = InMemoryStationResolver()
    adapter.resolver = resolver

    # Override fetch() — no network
    async def fake_fetch():
        return raw_fixture

    adapter.fetch = fake_fetch

    results = await adapter.run()

    assert len(results) == 3
    for m in results:
        assert m.station_id is not None
        assert m.station_key is not None
        assert m.qualitaetsflag == "converted_from_nSvh"
