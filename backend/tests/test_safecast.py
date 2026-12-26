"""
Tests fuer den Safecast-Adapter (app/adapters/safecast.py).

Nutzt die Fixture fixtures/safecast_measurements.json — keine
Live-Netzwerkaufrufe. Die Fixture enthaelt 25 Messungen mit CPM-Werten,
gemischt mit und ohne device_id.
"""

import pytest

from app.adapters.safecast import SafecastAdapter
from app.ingest.station_resolver import InMemoryStationResolver
from app.schemas.measurement import MeasurementCreate


@pytest.fixture
def adapter() -> SafecastAdapter:
    return SafecastAdapter()


@pytest.fixture
def raw_fixture(fixtures_dir) -> str:
    """Liest die Safecast-Fixture als JSON-Text (simuliert HTTP-Antwort)."""
    path = fixtures_dir / "safecast_measurements.json"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def parsed(adapter, raw_fixture):
    """Geparste Messungen aus der Fixture."""
    return adapter.parse(raw_fixture)


# --- parse() ---


def test_parse_nur_strahlungsmessungen(parsed):
    """6 Eintraege in der Fixture, davon 5 mit Strahlungseinheit."""
    assert len(parsed) == 5
    assert {m["unit"] for m in parsed} <= {"cpm", "usv"}


def test_parse_returns_list_of_dicts(parsed):
    """parse() liefert Liste von Dicts."""
    assert isinstance(parsed, list)
    assert all(isinstance(m, dict) for m in parsed)


def test_parse_empty_body_returns_empty_list(adapter):
    """parse() liefert leere Liste bei leerem Body."""
    assert adapter.parse("") == []
    assert adapter.parse(None) == []


def test_parse_invalid_json_returns_empty_list(adapter):
    """parse() liefert leere Liste bei ungueltigem JSON."""
    assert adapter.parse("{kaputt") == []


# --- normalize() ---


def test_normalize_first_measurement(adapter, parsed):
    """normalize() mappt erste Messung (device_id=900001, value=46.0) korrekt."""
    result = adapter.normalize(parsed[0])

    assert isinstance(result, MeasurementCreate)
    assert result.rohwert == 46.0
    assert result.qualitaetsflag == "cpm_relative"
    assert result.wert_usvh is None
    assert result.station_key == "900001"
    assert result.roheinheit == "cpm"
    assert result.source_id == "safecast"
    assert result.messgroesse == "Gamma-Zählrate (Geiger-Müller, CPM)"
    assert result.zeitstempel == "2025-03-01T00:08:01.000Z"


def test_normalize_without_device_id_has_none_station_key(adapter, parsed):
    """Messung ohne device_id liefert station_key=None."""
    # Index 1 hat device_id=None
    result = adapter.normalize(parsed[1])
    assert result.station_key is None
    assert result.rohwert == 26.0
    assert result.qualitaetsflag == "cpm_relative"


def test_normalize_missing_value_sets_stale(adapter):
    """normalize() crasht nicht wenn 'value' fehlt — liefert stale."""
    fake = {"captured_at": "2025-03-01T00:00:00.000Z", "unit": "cpm"}
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


def test_normalize_none_value_sets_stale(adapter):
    """normalize() crasht nicht bei value=None."""
    fake = {
        "value": None,
        "unit": "cpm",
        "captured_at": "2025-03-01T00:00:00.000Z",
    }
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0


def test_normalize_non_numeric_value_sets_stale(adapter):
    """normalize() crasht nicht bei nicht-numerischem value."""
    fake = {
        "value": "n/a",
        "unit": "cpm",
        "captured_at": "2025-03-01T00:00:00.000Z",
    }
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0


def test_validate_negative_sets_rejected(adapter):
    """validate() setzt rejected_negative bei negativem CPM-Wert."""
    fake = {"value": -10.0, "unit": "cpm", "captured_at": "2025-03-01T00:00:00.000Z"}
    normalized = adapter.normalize(fake)
    validated = adapter.validate(normalized)
    assert validated.qualitaetsflag == "rejected_negative"


# --- Einheiten-spezifische Behandlung ---


def test_normalize_usv_ist_raw_ok(adapter):
    """unit='usv' ist µSv/h → raw_ok, wert_usvh=value (NICHT cpm_relative)."""
    fake = {
        "value": 0.074,
        "unit": "usv",
        "captured_at": "2025-03-01T00:18:14.000Z",
        "device_id": 900003,
        "latitude": 39.0,
        "longitude": 22.0,
    }
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "raw_ok"
    assert result.wert_usvh == pytest.approx(0.074)
    assert result.roheinheit == "µSv/h"
    assert result.rohwert == pytest.approx(0.074)


def test_normalize_fehlwert_999_ist_stale(adapter):
    """Exakt 9,99 µSv/h ist ein Fehlwert und wird nicht angezeigt; CPM bleibt."""
    basis = {"captured_at": "2026-12-25T10:00:00Z", "device_id": 1}
    m = adapter.normalize({**basis, "unit": "usv", "value": "9.99"})
    assert (m.qualitaetsflag, m.wert_usvh, m.rohwert) == ("stale", None, 9.99)
    assert adapter.normalize({**basis, "unit": "usv", "value": "9.98"}).qualitaetsflag == "raw_ok"
    assert adapter.normalize({**basis, "unit": "cpm", "value": "9.99"}).qualitaetsflag == "cpm_relative"


def test_normalize_status_ist_stale(adapter):
    """unit='status' ist Geraetestatus, keine Strahlungsmessung → stale."""
    fake = {
        "value": 20.0,
        "unit": "status",
        "captured_at": "2025-03-01T00:00:00.000Z",
        "device_id": 900004,
        "latitude": 37.5,
        "longitude": 23.0,
    }
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "stale"
    assert result.wert_usvh is None
    assert result.roheinheit == "status"


def test_normalize_unbekannte_einheit_ist_stale(adapter):
    fake = {"value": 5.0, "unit": "foobar", "captured_at": "2025-03-01T00:00:00.000Z"}
    result = adapter.normalize(fake)
    assert result.qualitaetsflag == "stale"
    assert result.wert_usvh is None


# --- extract_stations() ---


def test_extract_stations_returns_unique_devices(adapter, parsed):
    """extract_stations() liefert eindeutige Stationen fuer device_id+lat+lon."""
    stations = adapter.extract_stations(parsed)
    # Fixture hat 3 eindeutige device_ids mit lat/lon.
    assert len(stations) > 0
    assert len(stations) <= 3
    # Alle station_keys sind eindeutig.
    keys = [s.station_key for s in stations]
    assert len(keys) == len(set(keys))


def test_extract_stations_correct_data(adapter, parsed):
    """extract_stations() mappt Koordinaten und Hoehe korrekt."""
    stations = adapter.extract_stations(parsed)
    # Erste Station: device_id=900001, lat=35, lon=135, height=34
    st900001 = [s for s in stations if s.station_key == "900001"][0]
    assert st900001.name == "Safecast device 900001"
    assert abs(st900001.lat - 35.0) < 0.001
    assert abs(st900001.lon - 135.0) < 0.001
    assert st900001.hoehe == 34.0
    assert st900001.source_id == "safecast"


def test_extract_stations_skips_no_device_id(adapter, parsed):
    """extract_stations() ignoriert Messungen ohne device_id."""
    stations = adapter.extract_stations(parsed)
    keys = {s.station_key for s in stations}
    # Keine station_key darf None sein.
    assert None not in keys


# --- e2e mit InMemoryStationResolver ---


def test_run_with_resolver_assigns_station_id(adapter, raw_fixture):
    """
    End-to-End: run() mit InMemoryStationResolver weist station_id fuer
    Messungen mit device_id zu; ohne device_id bleibt station_id=None.
    """
    resolver = InMemoryStationResolver()
    adapter.resolver = resolver
    # fetch() ueberschreiben — kein Netzwerk.
    adapter.fetch = _make_fake_fetch(raw_fixture)

    import asyncio

    results = asyncio.run(adapter.run())

    assert len(results) == 5

    # Messungen mit device_id haben eine station_id zugewiesen bekommen.
    with_device = [r for r in results if r.station_key is not None]
    without_device = [r for r in results if r.station_key is None]

    assert len(with_device) > 0, "Erwartet Messungen mit device_id"
    assert len(without_device) > 0, "Erwartet Messungen ohne device_id"

    for r in with_device:
        assert r.station_id is not None, (
            f"Messung mit station_key={r.station_key} sollte station_id haben"
        )
    for r in without_device:
        assert r.station_id is None, (
            "Messung ohne station_key sollte station_id=None haben"
        )


def _make_fake_fetch(raw_text: str):
    """Hilfsfunktion: ersetzt fetch() mit einem Coroutine die den Fixture-Text liefert."""

    async def _fake_fetch():
        return raw_text

    return _fake_fetch


# --- devicetype_id und station_typ ---


def test_normalize_extracts_devicetype_id(adapter):
    """normalize() extrahiert devicetype_id aus der Rohmessung."""
    fake = {
        "value": 50.0,
        "unit": "cpm",
        "captured_at": "2025-03-01T00:00:00.000Z",
        "device_id": 900002,
        "devicetype_id": "Pointcast V1",
        "latitude": 35.0,
        "longitude": 139.0,
    }
    result = adapter.normalize(fake)
    assert result.devicetype_id == "Pointcast V1"


def test_normalize_devicetype_id_none_for_mobile(adapter):
    """normalize() setzt devicetype_id=None wenn Feld fehlt."""
    fake = {
        "value": 30.0,
        "unit": "cpm",
        "captured_at": "2025-03-01T00:00:00.000Z",
        "device_id": 900001,
        "latitude": 34.0,
        "longitude": 136.0,
    }
    result = adapter.normalize(fake)
    assert result.devicetype_id is None


def test_extract_stations_sets_fest_for_pointcast(adapter):
    """extract_stations() setzt station_typ='fest' bei vorhandenem devicetype_id."""
    parsed = [
        {
            "device_id": 900002,
            "latitude": 35.0,
            "longitude": 139.0,
            "devicetype_id": "Pointcast V1",
        }
    ]
    stations = adapter.extract_stations(parsed)
    assert len(stations) == 1
    st = stations[0]
    assert st.station_typ == "fest"
    assert st.bestaetigt is False


def test_extract_stations_sets_mobile_for_no_devicetype(adapter):
    """extract_stations() setzt station_typ='mobile' wenn devicetype_id fehlt."""
    parsed = [
        {
            "device_id": 900001,
            "latitude": 34.0,
            "longitude": 136.0,
        }
    ]
    stations = adapter.extract_stations(parsed)
    assert len(stations) == 1
    st = stations[0]
    assert st.station_typ == "mobile"
    assert st.bestaetigt is False


def test_fetch_fragt_nur_aktuelle_messungen_ab(adapter, monkeypatch):
    """Ohne captured_after liefert die API beliebige Altdaten."""
    import asyncio

    import httpx

    gesehen = {}

    async def fake_get(self, url, params=None, **kwargs):
        gesehen.update(params or {})
        return httpx.Response(200, text="[]", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    asyncio.run(adapter.fetch())

    assert gesehen["per_page"] == 1000
    assert gesehen["captured_after"].endswith("Z")
