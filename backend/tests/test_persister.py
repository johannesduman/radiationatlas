"""
Tests for the persister and its wiring in the scheduler.

The real DbPersister needs PostGIS → see test_db_integration.py.
Tested here: construction + scheduler call with a FakePersister
that satisfies the persist interface and simulates the real counters.
"""

import pytest

from app.ingest.persister import DbPersister, MeasurementPersister
from app.ingest.scheduler import IngestScheduler
from app.schemas.ingest_run import IngestRunRecord
from app.schemas.measurement import MeasurementCreate


def test_dbpersister_konstruktion_und_open_session():
    """open_session delegates to session_factory."""
    calls = []
    def factory():
        calls.append("opened")
        return object()
    p = DbPersister(factory)
    assert p.session_factory is factory
    s = p.open_session()
    assert calls == ["opened"]
    assert s is not None


class _FakePersister(MeasurementPersister):
    """Simulates persist: counts measurements and records call arguments."""

    def __init__(self, neu: int = 5, aktualisiert: int = 2) -> None:
        self.neu = neu
        self.aktualisiert = aktualisiert
        self.calls = []  # (source_id, status_vorher, n_measurements)

    def persist(self, source_id, run, measurements, session):
        self.calls.append((source_id, run.status, len(measurements)))
        run.anzahl_neu = self.neu
        run.anzahl_aktualisiert = self.aktualisiert
        return run


@pytest.mark.asyncio
async def test_scheduler_ruft_persister_bei_erfolg():
    """On success + configured persister, persist() is called."""
    from app.adapters.bfs import BfsAdapter
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "bfs_odl_latest.json"
    if not fixture.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    raw = fixture.read_text(encoding="utf-8")

    # FakePersister + fake session (real stations need PostGIS, so leave
    # the resolver at None — persist only counts calls).
    from unittest.mock import MagicMock

    fake_sessions = []

    class _FakeDbPersister(_FakePersister):
        def open_session(self):
            fake_sessions.append("session")
            return MagicMock()

    fake = _FakeDbPersister(neu=7, aktualisiert=3)

    sched = IngestScheduler(persister=fake)
    adapter = BfsAdapter()
    async def _fake_fetch():
        return raw
    adapter.fetch = _fake_fetch  # type: ignore[assignment]
    # Suppress station extraction — otherwise the real DbStationResolver
    # would touch the fake session (PostGIS path). We only test the
    # persist wiring here, not the station upsert.
    adapter.extract_stations = lambda _parsed: []  # type: ignore[assignment]

    run = await sched.run_once(adapter)
    assert run.status == "erfolgreich"
    assert run.anzahl_neu == 7
    assert run.anzahl_aktualisiert == 3
    assert len(fake.calls) == 1
    assert fake.calls[0][0] == "bfs_odl"
    assert fake_sessions == ["session"]


@pytest.mark.asyncio
async def test_scheduler_ohne_persister_zaehlt_wie_zuvor():
    """Without a persister the old counting behavior remains (compatibility)."""
    from app.adapters.bfs import BfsAdapter
    from pathlib import Path

    fixture = Path(__file__).resolve().parents[2] / "fixtures" / "bfs_odl_latest.json"
    if not fixture.exists():
        pytest.skip("fixtures/bfs_odl_latest.json nicht gefunden")
    raw = fixture.read_text(encoding="utf-8")

    sched = IngestScheduler()  # no persister
    adapter = BfsAdapter()
    async def _fake_fetch():
        return raw
    adapter.fetch = _fake_fetch  # type: ignore[assignment]

    run = await sched.run_once(adapter)
    assert run.status == "erfolgreich"
    assert run.anzahl_aktualisiert == 0  # no update counter without a DB
    assert run.anzahl_neu > 0
