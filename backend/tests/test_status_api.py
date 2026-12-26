"""Tests fuer /status (InMemoryRepository)."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.v1.deps import InMemoryRepository, get_repository
from app.main import app
from app.schemas.measurement import MeasurementRead
from app.schemas.source import SourceRead
from app.schemas.station import StationRead


def _client(alter: dict[str, timedelta | None], inaktiv: tuple[str, ...] = ()):
    jetzt = datetime.now(timezone.utc)
    quellen = [
        SourceRead(id=q, name=q, land="DE", typ="amtlich",
                   status="nur_link" if q in inaktiv else "aktiv")
        for q in alter
    ]
    stationen = [
        StationRead(id=i, source_id=q, name=q, lat=50.0, lon=8.0, aktiv=True, bestaetigt=True)
        for i, q in enumerate(alter, 1)
    ]
    messungen = [
        MeasurementRead(id=i, station_id=i, zeitstempel=(jetzt - vor).isoformat(), rohwert=0.1,
                        roheinheit="µSv/h", wert_usvh=0.1, qualitaetsflag="raw_ok", source_id=q)
        for i, (q, vor) in enumerate(alter.items(), 1)
        if vor is not None
    ]
    repo = InMemoryRepository(stations=stationen, measurements=messungen, sources=quellen)
    app.dependency_overrides[get_repository] = lambda: repo
    return TestClient(app)


@pytest.fixture(autouse=True)
def _aufraeumen():
    yield
    app.dependency_overrides.clear()


def test_alle_quellen_frisch():
    antwort = _client({"bfs_odl": timedelta(hours=1), "epa_radnet": timedelta(hours=12)}).get("/api/v1/status")
    assert antwort.status_code == 200
    assert antwort.json()["status"] == "ok"
    assert [q["veraltet"] for q in antwort.json()["quellen"]] == [False, False]


@pytest.mark.parametrize("vor", [timedelta(hours=7), None])
def test_veraltete_oder_leere_quelle_meldet_503(vor):
    antwort = _client({"bfs_odl": vor, "stuk_fmi": timedelta(hours=1)}).get("/api/v1/status")
    assert antwort.status_code == 503
    assert {q["id"]: q["veraltet"] for q in antwort.json()["quellen"]} == {"bfs_odl": True, "stuk_fmi": False}


def test_inaktive_quelle_zaehlt_nicht():
    antwort = _client({"bfs_odl": timedelta(hours=1), "hko": None}, inaktiv=("hko",)).get("/api/v1/status")
    assert antwort.status_code == 200
    assert [q["id"] for q in antwort.json()["quellen"]] == ["bfs_odl"]
