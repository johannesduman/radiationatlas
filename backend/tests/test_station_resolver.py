"""
Tests for the StationResolver.

Checks: InMemoryStationResolver is idempotent, deduplicates per source,
separates different sources, and BaseAdapter.run() fills in station_id
if a resolver is set.
"""

import pytest

from app.adapters.bfs import BfsAdapter
from app.ingest.station_resolver import (
    DbStationResolver,
    InMemoryStationResolver,
)
from app.schemas.station import StationCreate


# ---------------------------------------------------------------------------
# InMemoryStationResolver
# ---------------------------------------------------------------------------

def test_upsert_weist_neue_ids_zu():
    r = InMemoryStationResolver()
    stations = [
        StationCreate(source_id="bfs_odl", name="Vlotho", lat=52.17, lon=8.86, station_key="057580360"),
        StationCreate(source_id="bfs_odl", name="Bonn", lat=50.73, lon=7.10, station_key="A123"),
    ]
    key2id = r.upsert_all("bfs_odl", stations)
    assert key2id == {"057580360": 1, "A123": 2}


def test_upsert_idempotent_gleiche_station_behaelt_id():
    r = InMemoryStationResolver()
    s = [StationCreate(source_id="bfs_odl", name="Vlotho", lat=52.17, lon=8.86, station_key="K1")]
    first = r.upsert_all("bfs_odl", s)
    second = r.upsert_all("bfs_odl", s)
    assert first["K1"] == second["K1"]


def test_upsert_dedupliziert_pro_quelle():
    """Two StationCreate with the same station_key → only one ID."""
    r = InMemoryStationResolver()
    stations = [
        StationCreate(source_id="stuk_fmi", name="STUK A", lat=60.22, lon=25.17, station_key="60.2200,25.1700"),
        StationCreate(source_id="stuk_fmi", name="STUK A", lat=60.22, lon=25.17, station_key="60.2200,25.1700"),
    ]
    key2id = r.upsert_all("stuk_fmi", stations)
    assert len(key2id) == 1
    assert key2id["60.2200,25.1700"] == 1


def test_upsert_trennt_quellen():
    """Same station_key in different sources → two IDs."""
    r = InMemoryStationResolver()
    r.upsert_all("bfs_odl", [StationCreate(source_id="bfs_odl", name="X", lat=1, lon=1, station_key="K")])
    key2id = r.upsert_all("stuk_fmi", [StationCreate(source_id="stuk_fmi", name="X", lat=1, lon=1, station_key="K")])
    assert key2id["K"] == 2  # second ID, because different source


def test_upsert_station_key_faellt_auf_name_zurueck():
    r = InMemoryStationResolver()
    s = [StationCreate(source_id="tw_aec", name="HWANGTAN", lat=25.19, lon=121.64)]
    key2id = r.upsert_all("tw_aec", s)
    assert "HWANGTAN" in key2id


# ---------------------------------------------------------------------------
# DbStationResolver
# ---------------------------------------------------------------------------

def test_db_resolver_leerer_eingang_ohne_db():
    """Empty station list → {} without touching the DB (even without PostGIS)."""
    r = DbStationResolver(session=None)  # type: ignore[arg-type]
    assert r.upsert_all("bfs_odl", []) == {}


def test_db_resolver_braucht_session_fuer_echte_daten():
    """
    Real stations need a PostGIS session. Without a session (None)
    it fails on the first DB access — this is the expected contract,
    because the write path needs PostGIS.
    """
    r = DbStationResolver(session=None)  # type: ignore[arg-type]
    st = [StationCreate(source_id="bfs_odl", name="X", lat=52.0, lon=8.0)]
    with pytest.raises((AttributeError, TypeError)):
        r.upsert_all("bfs_odl", st)


# ---------------------------------------------------------------------------
# BaseAdapter.run() with resolver — station_id is filled in
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bfs_run_traegt_station_id_ein():
    """
    BfS.run() with InMemoryResolver: every measurement gets a station_id
    that matches the BfS identifier (kenn). Without a resolver, station_id stays None.
    """
    from pathlib import Path

    fixture = Path(__file__).resolve().parent.parent.parent / "fixtures" / "bfs_odl_latest.json"
    if not fixture.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    raw = fixture.read_text(encoding="utf-8")

    # With resolver
    resolver = InMemoryStationResolver()
    adapter = BfsAdapter(resolver=resolver)
    # override fetch to use the fixture (no network)
    async def _fake_fetch():
        return raw
    adapter.fetch = _fake_fetch  # type: ignore[assignment]

    results = await adapter.run()
    assert len(results) > 0
    # Every non-rejected measurement should have a station_id.
    for m in results:
        if m.qualitaetsflag not in ("stale", "rejected_negative", "rejected_future_ts"):
            assert m.station_id is not None, f"station_id None für {m.station_key}"
            assert m.station_key is not None


@pytest.mark.asyncio
async def test_bfs_run_ohne_resolver_laesst_station_id_none():
    from pathlib import Path

    fixture = Path(__file__).resolve().parent.parent.parent / "fixtures" / "bfs_odl_latest.json"
    if not fixture.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    raw = fixture.read_text(encoding="utf-8")

    adapter = BfsAdapter()  # no resolver
    async def _fake_fetch():
        return raw
    adapter.fetch = _fake_fetch  # type: ignore[assignment]

    results = await adapter.run()
    assert len(results) > 0
    assert all(m.station_id is None for m in results)
