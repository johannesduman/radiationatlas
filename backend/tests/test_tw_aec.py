"""
Tests fuer den TW-AEC-Adapter (app/adapters/tw_aec.py).

Nutzt die Fixture fixtures/tw_gammamonitor.csv — keine Live-Netzwerkaufrufe.
"""

import asyncio
from pathlib import Path

import pytest

from app.adapters.tw_aec import TwAecAdapter
from app.ingest.station_resolver import InMemoryStationResolver
from app.schemas.measurement import MeasurementCreate


@pytest.fixture
def adapter() -> TwAecAdapter:
    return TwAecAdapter()


@pytest.fixture
def raw_fixture(fixtures_dir) -> str:
    """Liest die TW-Fixture als Text (simuliert HTTP-Antwort, inkl. BOM)."""
    path = fixtures_dir / "tw_gammamonitor.csv"
    # BOM manuell voranstellen, da die Fixture möglicherweise ohne BOM
    # gespeichert wurde. Der echte Endpunkt liefert BOM.
    content = path.read_text(encoding="utf-8")
    if not content.startswith("﻿"):
        content = "﻿" + content
    return content


@pytest.fixture
def parsed_rows(adapter, raw_fixture):
    """Geparste CSV-Zeilen aus der Fixture."""
    return adapter.parse(raw_fixture)


# --- parse() ---

def test_parse_returns_rows(adapter, parsed_rows):
    """parse() liefert mindestens eine Zeile."""
    assert len(parsed_rows) > 0


def test_parse_returns_list_of_dicts(parsed_rows):
    """parse() liefert Liste von Dicts."""
    assert isinstance(parsed_rows, list)
    assert all(isinstance(r, dict) for r in parsed_rows)


# --- normalize() ---

def test_normalize_example_one(adapter, parsed_rows):
    """normalize() mappt EXAMPLE_ONE korrekt (erste Zeile der Fixture)."""
    row = parsed_rows[0]
    result = adapter.normalize(row)

    assert isinstance(result, MeasurementCreate)
    assert result.rohwert == 0.052
    assert result.qualitaetsflag == "raw_ok"
    assert result.station_key == "EXAMPLE_ONE"
    assert result.wert_usvh == result.rohwert
    assert result.roheinheit == "µSv/h"
    assert result.source_id == "tw_aec_gammamonitor"
    assert result.messgroesse == "Gamma-Ortsdosisleistung (Echtzeit)"


def test_normalize_timestamp_format(adapter, parsed_rows):
    """normalize() erzeugt ISO-UTC aus CSV-Zeitstempel (UTC+8 → UTC)."""
    row = parsed_rows[0]
    result = adapter.normalize(row)
    # "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
    assert result.zeitstempel == "2026-12-04T12:55:00Z"


def test_normalize_aktuelle_messung_nicht_zukunft(adapter):
    """
    Regression: Eine UTC+8-Messung, die ~30 min alt ist,
    darf von validate() NICHT als rejected_future_ts verworfen werden,
    weil der Zeitstempel korrekt nach UTC konvertiert wird.
    """
    from datetime import datetime, timedelta, timezone
    now_utc = datetime.now(timezone.utc)
    # Messung vor 30 min, in UTC+8-Lokalzeit aufgeschrieben.
    messung_utc = now_utc - timedelta(minutes=30)
    lokal_str = messung_utc.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    fake_row = {
        "監測站(英文)": "TZTEST",
        "監測值(微西弗/時)": "0.05",
        "時間": lokal_str,
        "GPS經度": "121.0",
        "GPS緯度": "25.0",
    }
    result = adapter.normalize(fake_row)
    validated = adapter.validate(result)
    assert validated.qualitaetsflag == "raw_ok"


def test_normalize_station_id_is_none(adapter, parsed_rows):
    """station_id ist None (Resolver hat sie noch nicht befuellt)."""
    result = adapter.normalize(parsed_rows[0])
    assert result.station_id is None


def test_normalize_invalid_value_no_crash(adapter):
    """normalize() crasht nicht bei ungueltigem Wert — liefert stale."""
    fake_row = {
        "監測站(英文)": "TESTSTATION",
        "監測值(微西弗/時)": "n/a",
        "時間": "2026-12-04 20:55",
        "GPS經度": "121.0",
        "GPS緯度": "25.0",
    }
    result = adapter.normalize(fake_row)
    assert result.qualitaetsflag == "stale"
    assert result.rohwert == 0.0
    assert result.wert_usvh is None


# --- extract_stations() ---

def test_extract_stations_count(adapter, parsed_rows):
    """extract_stations() liefert eindeutige Stationen."""
    stations = adapter.extract_stations(parsed_rows)
    # Alle Stationsnamen der Fixture sind eindeutig
    assert len(stations) > 0
    # Deduplizierung pruefen: alle station_key sind eindeutig
    keys = [s.station_key for s in stations]
    assert len(keys) == len(set(keys))


def test_extract_stations_lat_lon_are_floats(adapter, parsed_rows):
    """extract_stations() liefert lat/lon als float."""
    stations = adapter.extract_stations(parsed_rows)
    for st in stations:
        assert isinstance(st.lat, float)
        assert isinstance(st.lon, float)


def test_extract_stations_example_one(adapter, parsed_rows):
    """extract_stations() extrahiert EXAMPLE_ONE mit korrekten Koordinaten."""
    stations = adapter.extract_stations(parsed_rows)
    example_one = next(s for s in stations if s.station_key == "EXAMPLE_ONE")
    assert example_one.name == "EXAMPLE_ONE"
    assert abs(example_one.lat - 25.0) < 1e-6
    assert abs(example_one.lon - 121.5) < 1e-6


# --- e2e: run() mit InMemoryStationResolver ---

def test_run_with_resolver(fixtures_dir):
    """
    Ein e2e-run liefert station_id != None fuer gueltige Messungen.

    fetch() wird ueberschrieben, um Fixture-Inhalt zurueckzugeben
    (kein Netzwerk). Resolver upserted Stationen und traegt IDs ein.
    """
    adapter = TwAecAdapter()
    adapter.resolver = InMemoryStationResolver()

    # Fixture-Inhalt laden
    path = fixtures_dir / "tw_gammamonitor.csv"
    content = path.read_text(encoding="utf-8")
    if not content.startswith("﻿"):
        content = "﻿" + content

    # fetch() ueberschreiben mit Fixture-Inhalt
    async def fake_fetch():
        return content

    adapter.fetch = fake_fetch

    loop = asyncio.new_event_loop()
    try:
        results = loop.run_until_complete(adapter.run())
    finally:
        loop.close()

    assert len(results) > 0

    # Mindestens eine Messung hat station_id gesetzt (EXAMPLE_ONE)
    example_one_msgs = [m for m in results if m.station_key == "EXAMPLE_ONE"]
    assert len(example_one_msgs) > 0
    assert example_one_msgs[0].station_id is not None
