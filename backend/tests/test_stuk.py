"""
Tests for the STUK/FMI adapter (app/adapters/stuk_fmi.py).

No live network calls — tests read the fixture file
(fixtures/stuk_radiation_simple.xml) and feed parse()/normalize() directly.
"""

from pathlib import Path

import pytest

from app.adapters.stuk_fmi import StukFmiAdapter
from app.schemas.measurement import MeasurementCreate


@pytest.fixture
def adapter() -> StukFmiAdapter:
    return StukFmiAdapter()


@pytest.fixture
def raw_xml(stuk_radiation_xml: str) -> str:
    """XML string from the fixture (via conftest.py)."""
    return stuk_radiation_xml


@pytest.fixture
def parsed(adapter: StukFmiAdapter, raw_xml: str):
    """parse() result on the fixture."""
    return adapter.parse(raw_xml)


# --- parse() ---

def test_parse_returns_measurements(adapter: StukFmiAdapter, raw_xml: str):
    """parse() returns a non-empty list of raw measurements."""
    results = adapter.parse(raw_xml)
    assert len(results) > 0, "parse() muss mindestens eine Messung zurueckgeben"


def test_parse_count_matches_fixture(adapter: StukFmiAdapter, raw_xml: str):
    """8 features in the fixture, half of them DR_PT10M_avg."""
    results = adapter.parse(raw_xml)
    assert len(results) == 4, (
        f"Erwartete 4 Features, erhielt {len(results)}"
    )


def test_parse_measurement_fields(adapter: StukFmiAdapter, raw_xml: str):
    """Every raw measurement has the expected keys."""
    results = adapter.parse(raw_xml)
    first = results[0]
    expected_keys = {"latitude", "longitude", "time", "parameter_name", "parameter_value"}
    assert set(first.keys()) == expected_keys


def test_parse_coordinates(adapter: StukFmiAdapter, raw_xml: str):
    """Coordinates are extracted correctly from gml:pos (lat lon)."""
    results = adapter.parse(raw_xml)
    first = results[0]
    # First feature: pos = "60.00000 25.00000"
    assert first["latitude"] == pytest.approx(60.0, abs=1e-5)
    assert first["longitude"] == pytest.approx(25.0, abs=1e-5)


def test_parse_time(adapter: StukFmiAdapter, raw_xml: str):
    """Timestamp is taken over as an ISO 8601 string."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["time"] == "2026-12-04T11:40:00Z"


def test_parse_parameter_name(adapter: StukFmiAdapter, raw_xml: str):
    """ParameterName is extracted correctly."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["parameter_name"] == "DR_PT10M_avg"


def test_parse_parameter_value(adapter: StukFmiAdapter, raw_xml: str):
    """ParameterValue is taken over as a string (float later)."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["parameter_value"] == "0.100"


# --- normalize() ---

def test_normalize_wert_usvh_equals_rohwert(adapter: StukFmiAdapter, parsed):
    """wert_usvh == rohwert (since the unit is already µSv/h, factor 1:1)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.wert_usvh == normalized.rohwert


def test_normalize_qualitaetsflag_raw_ok(adapter: StukFmiAdapter, parsed):
    """qualitaetsflag is 'raw_ok' for normal measurements."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.qualitaetsflag == "raw_ok"


def test_normalize_source_id(adapter: StukFmiAdapter, parsed):
    """source_id is 'stuk_fmi'."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.source_id == "stuk_fmi"


def test_normalize_roheinheit(adapter: StukFmiAdapter, parsed):
    """roheinheit is 'µSv/h' (derived from the FMI docs)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.roheinheit == "µSv/h"


def test_normalize_messgroesse(adapter: StukFmiAdapter, parsed):
    """messgroesse is the documented value from sources.yaml."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.messgroesse == (
        "Dosisleistung externer Strahlung (DR_PT10M_avg = 10-Min-Mittel)"
    )


def test_normalize_station_id_none(adapter: StukFmiAdapter, parsed):
    """station_id is None (STUK provides no ID in the simple format)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.station_id is None


def test_normalize_zeitstempel(adapter: StukFmiAdapter, parsed):
    """zeitstempel is taken from BsWfs:Time."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.zeitstempel == "2026-12-04T11:40:00Z"


def test_normalize_rohwert_float(adapter: StukFmiAdapter, parsed):
    """rohwert is a float."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert isinstance(normalized.rohwert, float)
    assert normalized.rohwert == pytest.approx(0.100, abs=1e-6)


def test_normalize_returns_measurement_create(adapter: StukFmiAdapter, parsed):
    """normalize() returns a MeasurementCreate Pydantic model."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert isinstance(normalized, MeasurementCreate)


# --- validate() (inherited from BaseAdapter) ---

def test_validate_positive_measurement(adapter: StukFmiAdapter, parsed):
    """A positive measurement stays raw_ok after validate()."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "raw_ok"


def test_validate_negative_value_rejected(adapter: StukFmiAdapter):
    """A negative ParameterValue becomes rejected_negative."""
    raw_negative = {
        "latitude": 60.0,
        "longitude": 25.0,
        "time": "2026-12-04T11:40:00Z",
        "parameter_name": "DR_PT10M_avg",
        "parameter_value": "-0.05",
    }
    normalized = adapter.normalize(raw_negative)
    assert normalized.rohwert < 0
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "rejected_negative"


def test_validate_negative_value_wert_usvh_still_set(adapter: StukFmiAdapter):
    """For negative values wert_usvh stays set (is not set to NULL)."""
    raw_negative = {
        "latitude": 60.0,
        "longitude": 25.0,
        "time": "2026-12-04T11:40:00Z",
        "parameter_name": "DR_PT10M_avg",
        "parameter_value": "-0.05",
    }
    normalized = adapter.normalize(raw_negative)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "rejected_negative"
    assert validated.wert_usvh == pytest.approx(-0.05)


# --- Edge cases ---

def test_parse_nur_dosisleistung(adapter: StukFmiAdapter, raw_xml: str):
    """DRS1 (relative uncertainty) is discarded, only DR_PT10M_avg remains."""
    results = adapter.parse(raw_xml)
    assert {r["parameter_name"] for r in results} == {"DR_PT10M_avg"}


def test_messgroesse_passt_in_db_spalte(adapter: StukFmiAdapter, parsed):
    """measurements.messgroesse is VARCHAR(64)."""
    assert all(len(adapter.normalize(r).messgroesse) <= 64 for r in parsed)


# --- missing ParameterValue ---

def test_parse_skips_missing_parameter_value(adapter: StukFmiAdapter):
    """parse() skips features without ParameterValue."""
    xml_missing = """<?xml version="1.0" encoding="UTF-8"?>
    <wfs:FeatureCollection
        xmlns:wfs="http://www.opengis.net/wfs/2.0"
        xmlns:gml="http://www.opengis.net/gml/3.2"
        xmlns:BsWfs="http://xml.fmi.fi/schema/wfs/2.0">
      <wfs:member>
        <BsWfs:BsWfsElement>
          <BsWfs:Location>
            <gml:Point gml:srsName="EPSG:4258">
              <gml:pos>60.00000 25.00000</gml:pos>
            </gml:Point>
          </BsWfs:Location>
          <BsWfs:Time>2026-12-04T11:40:00Z</BsWfs:Time>
          <BsWfs:ParameterName>DR_PT10M_avg</BsWfs:ParameterName>
        </BsWfs:BsWfsElement>
      </wfs:member>
    </wfs:FeatureCollection>"""
    results = adapter.parse(xml_missing)
    assert len(results) == 0, "Feature ohne ParameterValue muss uebersprungen werden"


def test_parse_skips_empty_parameter_value(adapter: StukFmiAdapter):
    """parse() skips features with an empty ParameterValue."""
    xml_empty = """<?xml version="1.0" encoding="UTF-8"?>
    <wfs:FeatureCollection
        xmlns:wfs="http://www.opengis.net/wfs/2.0"
        xmlns:gml="http://www.opengis.net/gml/3.2"
        xmlns:BsWfs="http://xml.fmi.fi/schema/wfs/2.0">
      <wfs:member>
        <BsWfs:BsWfsElement>
          <BsWfs:Location>
            <gml:Point gml:srsName="EPSG:4258">
              <gml:pos>60.00000 25.00000</gml:pos>
            </gml:Point>
          </BsWfs:Location>
          <BsWfs:Time>2026-12-04T11:40:00Z</BsWfs:Time>
          <BsWfs:ParameterName>DR_PT10M_avg</BsWfs:ParameterName>
          <BsWfs:ParameterValue></BsWfs:ParameterValue>
        </BsWfs:BsWfsElement>
      </wfs:member>
    </wfs:FeatureCollection>"""
    results = adapter.parse(xml_empty)
    assert len(results) == 0, "Feature mit leerem ParameterValue muss uebersprungen werden"


# --- empty body ---

def test_parse_empty_string_returns_empty_list(adapter: StukFmiAdapter):
    """parse() returns an empty list for an empty string."""
    results = adapter.parse("")
    assert results == []


def test_parse_whitespace_only_returns_empty_list(adapter: StukFmiAdapter):
    """parse() returns an empty list for whitespace-only input."""
    results = adapter.parse("   \n  ")
    assert results == []


def test_parse_invalid_xml_returns_empty_list(adapter: StukFmiAdapter):
    """parse() returns an empty list for invalid XML (no crash)."""
    results = adapter.parse("<not valid xml<<<")
    assert results == []


# --- validate() TZ-naive and empty timestamp ---

def test_validate_naive_timestamp_no_crash(adapter: StukFmiAdapter):
    """validate() does not crash on a TZ-naive timestamp."""
    raw_m = {
        "latitude": 60.0,
        "longitude": 25.0,
        "time": "2026-12-04T11:40:00",  # no offset → naive
        "parameter_name": "DR_PT10M_avg",
        "parameter_value": "0.108",
    }
    normalized = adapter.normalize(raw_m)
    validated = adapter.validate(normalized)
    # Must not crash; result is raw_ok or rejected_future_ts
    assert validated.qualitaetsflag in ("raw_ok", "rejected_future_ts")


def test_validate_empty_timestamp_sets_stale(adapter: StukFmiAdapter):
    """validate() sets stale for an empty timestamp."""
    raw_m = {
        "latitude": 60.0,
        "longitude": 25.0,
        "time": "",
        "parameter_name": "DR_PT10M_avg",
        "parameter_value": "0.108",
    }
    normalized = adapter.normalize(raw_m)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "stale"
