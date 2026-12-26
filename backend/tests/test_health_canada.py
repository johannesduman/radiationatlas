"""
Tests fuer den Health-Canada-Adapter (app/adapters/health_canada.py).

Nutzt die Fixture fixtures/canada_layer1.json — keine Live-Netzwerkaufrufe.
Die Fixture enthaelt 3 ESRI-Features mit nSv/h-Werten und EPSG:3978-Geometrie.
Lat/Lon werden aus location_name extrahiert (WGS84).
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
    """Liest die Canada-Fixture als JSON-Text (simuliert HTTP-Antwort)."""
    path = fixtures_dir / "canada_layer1.json"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def features(adapter, raw_fixture):
    """Geparste Features aus der Fixture."""
    return adapter.parse(raw_fixture)


# --- parse() ---


def test_parse_returns_three_features(adapter, features):
    """parse() liefert 3 Features aus der Fixture."""
    assert len(features) == 3


def test_parse_returns_list_of_dicts(features):
    """parse() liefert Liste von Dicts."""
    assert isinstance(features, list)
    assert all(isinstance(f, dict) for f in features)


def test_parse_empty_on_invalid_json(adapter):
    """parse() liefert leere Liste bei ungueltigem JSON."""
    assert adapter.parse("{invalid") == []


def test_parse_empty_on_empty_string(adapter):
    """parse() liefert leere Liste bei leerem String."""
    assert adapter.parse("") == []


# --- normalize() ---


def test_normalize_first_feature(adapter, features):
    """normalize() mappt erstes Feature korrekt: rohwert=29, wert_usvh=0.029."""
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
    """normalize() konvertiert epoch-ms zu ISO-UTC mit Z-Suffix."""
    feature = features[0]
    result = adapter.normalize(feature)

    # Zeitstempel muss mit Z enden und ISO-Format haben
    assert result.zeitstempel.endswith("Z")
    assert "T" in result.zeitstempel


def test_normalize_second_feature(adapter, features):
    """normalize() mappt zweites Feature: rohwert=44, wert_usvh=0.044."""
    feature = features[1]
    result = adapter.normalize(feature)

    assert result.rohwert == 44.0
    assert abs(result.wert_usvh - 0.044) < 1e-9
    assert result.station_key == "9000_2_46.3_-76.4"


def test_normalize_missing_value_no_crash(adapter):
    """normalize() crasht nicht wenn latest_value_nSvHr fehlt — liefert stale."""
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
    """normalize() crasht nicht wenn latest_value_nSvHr=None."""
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
    """normalize() crasht nicht bei nicht-numerischem latest_value_nSvHr."""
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
    """extract_stations() liefert 3 eindeutige Stationen."""
    stations = adapter.extract_stations(features)
    assert len(stations) == 3


def test_extract_stations_coordinates(adapter, features):
    """extract_stations() extrahiert lat/lon korrekt aus location_name."""
    stations = adapter.extract_stations(features)

    # Erste Station: 9000_1_45.1_-75.2
    st0 = stations[0]
    assert abs(st0.lat - 45.1) < 1e-4
    assert abs(st0.lon - (-75.2)) < 1e-4
    assert st0.station_key == "9000_1_45.1_-75.2"
    assert st0.source_id == "health_canada_fps"


def test_extract_stations_all_have_coords(adapter, features):
    """Alle extrahierten Stationen haben gueltige Koordinaten."""
    stations = adapter.extract_stations(features)
    for st in stations:
        assert st.lat is not None
        assert st.lon is not None
        assert isinstance(st.lat, float)
        assert isinstance(st.lon, float)


def test_extract_stations_deduplication(adapter, features):
    """extract_stations() dedupliziert nach station_key."""
    # Fixture hat 3 verschiedene Stationen — keine Duplikate.
    # Verdopple die Features künstlich.
    doubled = features + features
    stations = adapter.extract_stations(doubled)
    assert len(stations) == 3


def test_extract_stations_skips_invalid_location_name(adapter):
    """extract_stations() ueberspringt Features ohne gueltige Koordinaten."""
    bad_features = [
        {"attributes": {"location_name": "invalid_no_coords"}},
        {"attributes": {"location_name": ""}},
        {"attributes": {}},
    ]
    stations = adapter.extract_stations(bad_features)
    assert len(stations) == 0


# --- e2e mit InMemoryStationResolver ---


@pytest.mark.asyncio
async def test_e2e_run_with_resolver(adapter, raw_fixture):
    """
    End-to-End-Test mit InMemoryStationResolver.

    fetch() wird ueberschrieben, um die Fixture zurueckzugeben.
    Nach run() muss station_id != None sein.
    """
    resolver = InMemoryStationResolver()
    adapter.resolver = resolver

    # fetch() ueberschreiben — kein Netzwerk
    async def fake_fetch():
        return raw_fixture

    adapter.fetch = fake_fetch

    results = await adapter.run()

    assert len(results) == 3
    for m in results:
        assert m.station_id is not None
        assert m.station_key is not None
        assert m.qualitaetsflag == "converted_from_nSvh"
