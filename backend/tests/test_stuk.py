"""
Tests fuer den STUK/FMI-Adapter (app/adapters/stuk_fmi.py).

Keine Live-Netzwerkaufrufe — Tests lesen die Fixture-Datei
(fixtures/stuk_radiation_simple.xml) und fuettern parse()/normalize() direkt.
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
    """XML-String aus der Fixture (via conftest.py)."""
    return stuk_radiation_xml


@pytest.fixture
def parsed(adapter: StukFmiAdapter, raw_xml: str):
    """parse()-Ergebnis auf der Fixture."""
    return adapter.parse(raw_xml)


# --- parse() ---

def test_parse_returns_measurements(adapter: StukFmiAdapter, raw_xml: str):
    """parse() liefert eine nicht-leere Liste von Roh-Messungen."""
    results = adapter.parse(raw_xml)
    assert len(results) > 0, "parse() muss mindestens eine Messung zurueckgeben"


def test_parse_count_matches_fixture(adapter: StukFmiAdapter, raw_xml: str):
    """8 Features in der Fixture, die Haelfte davon DR_PT10M_avg."""
    results = adapter.parse(raw_xml)
    assert len(results) == 4, (
        f"Erwartete 4 Features, erhielt {len(results)}"
    )


def test_parse_measurement_fields(adapter: StukFmiAdapter, raw_xml: str):
    """Jede Roh-Messung hat die erwarteten Schluessel."""
    results = adapter.parse(raw_xml)
    first = results[0]
    expected_keys = {"latitude", "longitude", "time", "parameter_name", "parameter_value"}
    assert set(first.keys()) == expected_keys


def test_parse_coordinates(adapter: StukFmiAdapter, raw_xml: str):
    """Koordinaten werden korrekt aus gml:pos extrahiert (lat lon)."""
    results = adapter.parse(raw_xml)
    first = results[0]
    # Erstes Feature: pos = "60.00000 25.00000"
    assert first["latitude"] == pytest.approx(60.0, abs=1e-5)
    assert first["longitude"] == pytest.approx(25.0, abs=1e-5)


def test_parse_time(adapter: StukFmiAdapter, raw_xml: str):
    """Zeitstempel wird als ISO-8601-String uebernommen."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["time"] == "2026-12-04T11:40:00Z"


def test_parse_parameter_name(adapter: StukFmiAdapter, raw_xml: str):
    """ParameterName wird korrekt extrahiert."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["parameter_name"] == "DR_PT10M_avg"


def test_parse_parameter_value(adapter: StukFmiAdapter, raw_xml: str):
    """ParameterValue wird als String uebernommen (später float)."""
    results = adapter.parse(raw_xml)
    first = results[0]
    assert first["parameter_value"] == "0.100"


# --- normalize() ---

def test_normalize_wert_usvh_equals_rohwert(adapter: StukFmiAdapter, parsed):
    """wert_usvh == rohwert (da Einheit bereits µSv/h, Faktor 1:1)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.wert_usvh == normalized.rohwert


def test_normalize_qualitaetsflag_raw_ok(adapter: StukFmiAdapter, parsed):
    """qualitaetsflag ist 'raw_ok' fuer normale Messungen."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.qualitaetsflag == "raw_ok"


def test_normalize_source_id(adapter: StukFmiAdapter, parsed):
    """source_id ist 'stuk_fmi'."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.source_id == "stuk_fmi"


def test_normalize_roheinheit(adapter: StukFmiAdapter, parsed):
    """roheinheit ist 'µSv/h' (aus FMI-Doku abgeleitet)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.roheinheit == "µSv/h"


def test_normalize_messgroesse(adapter: StukFmiAdapter, parsed):
    """messgroesse ist der dokumentierte Wert aus sources.yaml."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.messgroesse == (
        "Dosisleistung externer Strahlung (DR_PT10M_avg = 10-Min-Mittel)"
    )


def test_normalize_station_id_none(adapter: StukFmiAdapter, parsed):
    """station_id ist None (STUK liefert keine ID im Simple-Format)."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.station_id is None


def test_normalize_zeitstempel(adapter: StukFmiAdapter, parsed):
    """zeitstempel wird aus BsWfs:Time uebernommen."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert normalized.zeitstempel == "2026-12-04T11:40:00Z"


def test_normalize_rohwert_float(adapter: StukFmiAdapter, parsed):
    """rohwert ist ein float."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert isinstance(normalized.rohwert, float)
    assert normalized.rohwert == pytest.approx(0.100, abs=1e-6)


def test_normalize_returns_measurement_create(adapter: StukFmiAdapter, parsed):
    """normalize() gibt ein MeasurementCreate-Pydantic-Modell zurueck."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    assert isinstance(normalized, MeasurementCreate)


# --- validate() (geerbt von BaseAdapter) ---

def test_validate_positive_measurement(adapter: StukFmiAdapter, parsed):
    """Positive Messung bleibt raw_ok nach validate()."""
    raw_m = parsed[0]
    normalized = adapter.normalize(raw_m)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "raw_ok"


def test_validate_negative_value_rejected(adapter: StukFmiAdapter):
    """Negative ParameterValue wird zu rejected_negative."""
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
    """Bei negativen Werten bleibt wert_usvh gesetzt (wird nicht auf NULL gesetzt)."""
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
    """DRS1 (relative Unsicherheit) wird verworfen, nur DR_PT10M_avg bleibt."""
    results = adapter.parse(raw_xml)
    assert {r["parameter_name"] for r in results} == {"DR_PT10M_avg"}


def test_messgroesse_passt_in_db_spalte(adapter: StukFmiAdapter, parsed):
    """measurements.messgroesse ist VARCHAR(64)."""
    assert all(len(adapter.normalize(r).messgroesse) <= 64 for r in parsed)


# --- fehlendes ParameterValue ---

def test_parse_skips_missing_parameter_value(adapter: StukFmiAdapter):
    """parse() ueberspringt Features ohne ParameterValue."""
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
    """parse() ueberspringt Features mit leerem ParameterValue."""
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


# --- leerer Body ---

def test_parse_empty_string_returns_empty_list(adapter: StukFmiAdapter):
    """parse() gibt leere Liste bei leerem String zurueck."""
    results = adapter.parse("")
    assert results == []


def test_parse_whitespace_only_returns_empty_list(adapter: StukFmiAdapter):
    """parse() gibt leere Liste bei Whitespace-only Input zurueck."""
    results = adapter.parse("   \n  ")
    assert results == []


def test_parse_invalid_xml_returns_empty_list(adapter: StukFmiAdapter):
    """parse() gibt leere Liste bei ungueltigem XML zurueck (kein Crash)."""
    results = adapter.parse("<not valid xml<<<")
    assert results == []


# --- validate() TZ-naiv und leerer Zeitstempel ---

def test_validate_naive_timestamp_no_crash(adapter: StukFmiAdapter):
    """validate() crasht nicht bei TZ-naivem Zeitstempel."""
    raw_m = {
        "latitude": 60.0,
        "longitude": 25.0,
        "time": "2026-12-04T11:40:00",  # kein Offset → naive
        "parameter_name": "DR_PT10M_avg",
        "parameter_value": "0.108",
    }
    normalized = adapter.normalize(raw_m)
    validated = adapter.validate(normalized)
    # Darf nicht crashen; Ergebnis ist raw_ok oder rejected_future_ts
    assert validated.qualitaetsflag in ("raw_ok", "rejected_future_ts")


def test_validate_empty_timestamp_sets_stale(adapter: StukFmiAdapter):
    """validate() setzt stale bei leerem Zeitstempel."""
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
