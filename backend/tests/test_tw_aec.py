"""
Tests for the TW-AEC adapter (app/adapters/tw_aec.py).

Uses the fixture fixtures/tw_gammamonitor.csv — no live network calls.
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
    """Reads the TW fixture as text (simulates an HTTP response, incl. BOM)."""
    path = fixtures_dir / "tw_gammamonitor.csv"
    # Prepend the BOM manually, since the fixture may have been saved
    # without a BOM. The real endpoint delivers a BOM.
    content = path.read_text(encoding="utf-8")
    if not content.startswith("﻿"):
        content = "﻿" + content
    return content


@pytest.fixture
def parsed_rows(adapter, raw_fixture):
    """Parsed CSV rows from the fixture."""
    return adapter.parse(raw_fixture)


# --- parse() ---

def test_parse_returns_rows(adapter, parsed_rows):
    """parse() returns at least one row."""
    assert len(parsed_rows) > 0


def test_parse_returns_list_of_dicts(parsed_rows):
    """parse() returns a list of dicts."""
    assert isinstance(parsed_rows, list)
    assert all(isinstance(r, dict) for r in parsed_rows)


# --- normalize() ---

def test_normalize_example_one(adapter, parsed_rows):
    """normalize() maps EXAMPLE_ONE correctly (first row of the fixture)."""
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
    """normalize() produces ISO UTC from the CSV timestamp (UTC+8 → UTC)."""
    row = parsed_rows[0]
    result = adapter.normalize(row)
    # "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
    assert result.zeitstempel == "2026-12-04T12:55:00Z"


def test_normalize_aktuelle_messung_nicht_zukunft(adapter):
    """
    Regression: a UTC+8 measurement that is ~30 min old
    must NOT be rejected by validate() as rejected_future_ts,
    because the timestamp is correctly converted to UTC.
    """
    from datetime import datetime, timedelta, timezone
    now_utc = datetime.now(timezone.utc)
    # Measurement from 30 min ago, written in UTC+8 local time.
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
    """station_id is None (the resolver has not filled it in yet)."""
    result = adapter.normalize(parsed_rows[0])
    assert result.station_id is None


def test_normalize_invalid_value_no_crash(adapter):
    """normalize() does not crash on an invalid value — returns stale."""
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
    """extract_stations() returns unique stations."""
    stations = adapter.extract_stations(parsed_rows)
    # All station names in the fixture are unique
    assert len(stations) > 0
    # Check deduplication: all station_key are unique
    keys = [s.station_key for s in stations]
    assert len(keys) == len(set(keys))


def test_extract_stations_lat_lon_are_floats(adapter, parsed_rows):
    """extract_stations() returns lat/lon as float."""
    stations = adapter.extract_stations(parsed_rows)
    for st in stations:
        assert isinstance(st.lat, float)
        assert isinstance(st.lon, float)


def test_extract_stations_example_one(adapter, parsed_rows):
    """extract_stations() extracts EXAMPLE_ONE with correct coordinates."""
    stations = adapter.extract_stations(parsed_rows)
    example_one = next(s for s in stations if s.station_key == "EXAMPLE_ONE")
    assert example_one.name == "EXAMPLE_ONE"
    assert abs(example_one.lat - 25.0) < 1e-6
    assert abs(example_one.lon - 121.5) < 1e-6


# --- e2e: run() with InMemoryStationResolver ---

def test_run_with_resolver(fixtures_dir):
    """
    An e2e run yields station_id != None for valid measurements.

    fetch() is overridden to return the fixture content
    (no network). The resolver upserts stations and fills in IDs.
    """
    adapter = TwAecAdapter()
    adapter.resolver = InMemoryStationResolver()

    # Load fixture content
    path = fixtures_dir / "tw_gammamonitor.csv"
    content = path.read_text(encoding="utf-8")
    if not content.startswith("﻿"):
        content = "﻿" + content

    # Override fetch() with fixture content
    async def fake_fetch():
        return content

    adapter.fetch = fake_fetch

    loop = asyncio.new_event_loop()
    try:
        results = loop.run_until_complete(adapter.run())
    finally:
        loop.close()

    assert len(results) > 0

    # At least one measurement has station_id set (EXAMPLE_ONE)
    example_one_msgs = [m for m in results if m.station_key == "EXAMPLE_ONE"]
    assert len(example_one_msgs) > 0
    assert example_one_msgs[0].station_id is not None
